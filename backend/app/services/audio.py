import threading
from collections.abc import Callable, Iterable
from dataclasses import replace
from pathlib import Path

from app.domain.audio import AudioRecord, Candidate, TextChange
from app.domain.errors import AppError, Conflict, InvalidInput, NotFound, SourceConflict
from app.ports.audio import AudioDataset, DatasetProvider, PeakReader

STATUSES = ("open", "done", "flagged")


class OpenSource:
    """A source kept in memory while the app runs, re-read when its file changes on disk."""

    def __init__(self, dataset: AudioDataset, path: Path):
        self.dataset = dataset
        self.lock = threading.RLock()
        self._path = path
        self._stamp: tuple | None = None
        self.records: list[AudioRecord] = []
        self.index: dict[str, int] = {}

    def refresh(self, force: bool = False) -> None:
        stat = self._path.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
        if force or stamp != self._stamp:
            self.records = self.dataset.records()
            self.index = {r.key: i for i, r in enumerate(self.records)}
            self._stamp = stamp

    def replace_text(self, key: str, text: str) -> None:
        i = self.index[key]
        r = self.records[i]
        self.records[i] = AudioRecord(r.key, r.title, text, r.duration, r.words)
        stat = self._path.stat()
        self._stamp = (stat.st_mtime_ns, stat.st_size)


class AudioService:
    def __init__(
        self,
        sources,
        reviews,
        providers: Iterable[DatasetProvider],
        peaks: PeakReader,
        playable: Callable[[Path, Path], Path],
        cache: Path,
    ):
        self._sources = sources
        self._reviews = reviews
        self._providers = {p.kind: p for p in providers}
        self._peaks = peaks
        self._playable = playable
        self._cache = cache
        self._open: dict[str, OpenSource] = {}
        self._lock = threading.RLock()

    # sources

    def probe(self, path: str) -> list[Candidate]:
        target = Path(path.strip().strip('"'))
        if not target.exists():
            raise NotFound("Bu konum bulunamadı.")
        found = [c for p in self._providers.values() for c in p.probe(target)]
        if not found:
            raise InvalidInput("Burada tanınan bir ses verisi yok (wav, flac, mp3, parquet, tar.gz).")
        return found

    def add(self, kind: str, path: str, text_field: str | None, label: str) -> dict:
        if kind not in self._providers:
            raise InvalidInput("Bilinmeyen kaynak türü.")
        row = self._sources.add(kind, path, text_field, label.strip() or Path(path).name)
        return self.summary(row)

    def list(self) -> list[dict]:
        return [self.summary(row) for row in self._sources.list()]

    def remove(self, id: str) -> None:
        self._sources.remove(id)
        with self._lock:
            self._open.pop(id, None)

    def summary(self, row: dict) -> dict:
        out = {k: row[k] for k in ("id", "kind", "path", "label", "text_field")}
        out |= {"instant": True, "total": 0, "done": 0, "flagged": 0, "error": None}
        out["pending"] = len({e["key"] for e in self._reviews.open_edits(row["id"])})
        try:
            src = self._get(row["id"])
        except (AppError, OSError, ValueError) as e:
            return out | {"error": str(e) if isinstance(e, AppError) else "Kaynak açılamadı ya da taşınmış."}
        marks = [s for k, s in self._reviews.marks(row["id"]).items() if k in src.index]
        return out | {
            "instant": src.dataset.instant,
            "total": len(src.records),
            "done": marks.count("done"),
            "flagged": marks.count("flagged"),
        }

    # records

    def records(self, id: str, offset: int, limit: int, status: str | None, q: str | None) -> dict:
        src = self._get(id)
        marks, texts = self._reviews.marks(id), self._texts(id)
        needle = _fold(q) if q else None
        rows = []
        for i, r in enumerate(src.records):
            text, mark = texts.get(r.key, r.text), marks.get(r.key, "open")
            if status and mark != status:
                continue
            if needle and needle not in _fold(text) and needle not in _fold(r.title):
                continue
            rows.append((i, r, text, mark))
        items = [
            {
                "index": i, "key": r.key, "title": r.title, "preview": text[:140],
                "duration": r.duration, "status": mark, "pending": r.key in texts,
            }
            for i, r, text, mark in rows[offset : offset + limit]
        ]
        return {"total": len(rows), "items": items}

    def record(self, id: str, key: str) -> dict:
        src = self._get(id)
        r = self._find(src, key)
        texts = self._texts(id)
        return {
            "index": src.index[key], "key": key, "title": r.title,
            "text": texts.get(key, r.text), "file_text": r.text, "duration": r.duration,
            "words": [{"text": w.text, "start": w.start, "end": w.end} for w in r.words],
            "status": self._reviews.marks(id).get(key, "open"), "pending": key in texts,
        }

    def save(
        self, id: str, key: str, text: str | None = None, expected: str | None = None,
        status: str | None = None, author: str = "ben",
    ) -> dict:
        if status is not None and status not in STATUSES:
            raise InvalidInput("Geçersiz durum.")
        src = self._get(id)
        with src.lock:
            r = self._find(src, key)
            current = self._texts(id).get(key, r.text)
            if text is not None and text != current:
                if expected is None or expected != current:
                    raise Conflict("Bu kayıt sen açtıktan sonra değişti. Yenileyip tekrar dene.")
                self._reviews.add_edit(id, key, current, text, author)
                if src.dataset.instant:
                    self._write_through(id, src)
            if status is not None:
                self._reviews.mark(id, key, status)
        return self.record(id, key)

    def revert(self, id: str, key: str) -> dict:
        """Forget edits that have not reached the file yet."""
        src = self._get(id)
        with src.lock:
            self._find(src, key)
            for e in self._reviews.open_edits(id):
                if e["key"] == key:
                    self._reviews.drop_edit(e["id"])
        return self.record(id, key)

    def reload(self, id: str) -> dict:
        self._get(id).refresh(force=True)
        return self.summary(self._sources.get(id))

    def apply(self, id: str) -> int:
        src = self._get(id)
        with src.lock:
            return self._flush(id, src)

    def current(self, id: str) -> tuple[list[AudioRecord], AudioDataset]:
        """Every record with the user's latest text, saved to the file or not."""
        src = self._get(id)
        texts = self._texts(id)
        return [replace(r, text=texts.get(r.key, r.text)) for r in src.records], src.dataset

    # media

    def audio(self, id: str, key: str) -> Path:
        src = self._get(id)
        self._find(src, key)
        return self._playable(src.dataset.audio(key), self._cache / id / "oynat")

    def peaks(self, id: str, key: str) -> dict:
        src = self._get(id)
        self._find(src, key)
        return self._peaks.read(src.dataset.audio(key))

    # internals

    def _write_through(self, id: str, src: OpenSource) -> None:
        try:
            self._flush(id, src)
        except SourceConflict:
            # The file moved on under us: keep nothing half-saved, show the new text instead.
            self._reviews.drop_edit(self._reviews.open_edits(id)[-1]["id"])
            src.refresh(force=True)
            raise

    def _flush(self, id: str, src: OpenSource) -> int:
        edits = self._reviews.open_edits(id)
        if not edits:
            return 0
        first, last = {}, {}
        for e in edits:
            first.setdefault(e["key"], e["old"])
            last[e["key"]] = e["new"]
        changes = [TextChange(k, first[k], last[k]) for k in last]
        src.dataset.write(changes)
        self._reviews.close_edits(id, edits[-1]["id"])
        for c in changes:
            src.replace_text(c.key, c.new)
        return len(changes)

    def _texts(self, id: str) -> dict[str, str]:
        return {e["key"]: e["new"] for e in self._reviews.open_edits(id)}

    def _find(self, src: OpenSource, key: str) -> AudioRecord:
        if key not in src.index:
            raise NotFound("Kayıt bulunamadı.")
        return src.records[src.index[key]]

    def _get(self, id: str) -> OpenSource:
        with self._lock:
            row = self._sources.get(id)
            path = Path(row["path"])
            if not path.exists():
                raise NotFound("Kaynak dosya yerinde yok.")
            if id not in self._open:
                provider = self._providers[row["kind"]]
                dataset = provider.open(path, row["text_field"], self._cache / id)
                self._open[id] = OpenSource(dataset, path)
            src = self._open[id]
        with src.lock:
            src.refresh()
        return src


def _fold(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()
