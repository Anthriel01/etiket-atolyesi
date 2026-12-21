import re
from collections.abc import Sequence
from pathlib import Path
from threading import RLock

from app.domain.audio import AudioRecord, Candidate, TextChange
from app.domain.errors import InvalidInput, NotFound

from .layouts import CsvTable, JsonlTable, SidecarTxt, pending
from .safe_write import replace_texts

AUDIO = {".wav", ".flac", ".mp3", ".ogg", ".opus", ".aac", ".m4a", ".mp4",
         ".webm", ".wma", ".aif", ".aiff", ".amr", ".mka", ".oga", ".caf"}
TABLES = {".csv": CsvTable, ".tsv": CsvTable, ".jsonl": JsonlTable}


def scan(root: Path) -> list[Path]:
    result = []
    for parent, dirs, files in root.walk():
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (parent / d).is_junction()]
        for name in files:
            path = parent / name
            if not name.startswith(".") and not path.is_symlink():
                result.append(path)
    return sorted(result)


def _natural(key: str) -> list[tuple[int, int, str]]:
    return [(0, int(p), "") if p.isdecimal() else (1, 0, p.casefold()) for p in re.split(r"(\d+)", key) if p]


def _key(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()


class Tracks:
    def __init__(self, root: Path, files: list[Path], table: Path | None,
                 field: str | None, packed: bool = False):
        self.root = root
        self.table = table
        self.field = field
        self.packed = packed
        self.clips = {_key(p, root): p for p in files if p.suffix.lower() in AUDIO}
        self.sidecars = {p.with_suffix(""): p for p in files if p.suffix.lower() == ".txt"}
        self.by_name: dict[str, list[Path]] = {}
        for path in self.clips.values():
            self.by_name.setdefault(path.name, []).append(path)
        self.names: dict[str, str] = {}
        self.layout = None
        if table:
            self.layout = TABLES[table.suffix.lower()](table.read_bytes(), field)
            for name in self.layout.rows:
                path = self._resolve(name)
                if path:
                    key = _key(path, root)
                    if key in self.names:
                        raise InvalidInput("Bir ses dosyası birden fazla satırla eşleşiyor.")
                    self.clips[key] = path
                    self.names[key] = name
        # A table lists its own rows in its own order; a folder is sorted the way people count.
        self.order = list(self.names) or sorted(self.clips, key=_natural)

    def _resolve(self, name: str) -> Path | None:
        path = Path(name.replace("\\", "/"))
        if not self.packed or not (path.drive or path.root):
            candidate = (self.table.parent / path).resolve()
            if (not self.packed or candidate.is_relative_to(self.root)) and candidate.is_file():
                if candidate.suffix.lower() in AUDIO:
                    return candidate
        matches = self.by_name.get(path.name, [])
        if len(matches) == 1:
            return matches[0]
        return None

    def _txt(self, key: str) -> Path:
        audio = self.clips[key]
        return self.sidecars.get(audio.with_suffix(""), audio.with_suffix(".txt"))

    def _sidecar(self, key: str) -> SidecarTxt:
        path = self._txt(key)
        if path.is_symlink():
            raise InvalidInput("Metin dosyası bağlantı olamaz.")
        return SidecarTxt(path.read_bytes() if path.exists() else b"")

    def record(self, key: str) -> AudioRecord:
        path = self.clips[key]
        if key in self.names:
            row = self.layout.rows[self.names[key]]
            return AudioRecord(key, path.name, row.text, words=row.words)
        return AudioRecord(key, path.name, self._sidecar(key).text)

    def changes(self, changes: Sequence[TextChange]) -> dict[Path, bytes]:
        current = {c.key: self.record(c.key).text for c in changes if c.key in self.clips}
        edits = pending(current, changes)
        result = {}
        rows = {}
        for key, text in edits.items():
            if key in self.names:
                rows[self.names[key]] = text
            else:
                path = self._txt(key)
                if path in result:
                    raise InvalidInput("İki ses aynı metin dosyasını kullanıyor.")
                result[path] = self._sidecar(key).render(text)
        if rows:
            result[self.table] = self.layout.render(rows)
        return result


class FolderDataset:
    instant = True

    def __init__(self, path: Path, text_field: str | None, *, packed: bool = False):
        self.lock = RLock()
        self.known: dict[str, Path] = {}
        self.packed = packed
        self.field = text_field
        self.table = None
        self.single = None
        if path.is_dir():
            self.root = path
        elif path.is_file() and path.suffix.lower() in TABLES:
            self.root = path.parent
            self.table = path
        elif path.is_file() and path.suffix.lower() in AUDIO:
            self.root = path.parent
            self.single = path
        else:
            raise InvalidInput("Ses dosyası, tablo veya klasör bulunamadı.")

    def tracks(self) -> Tracks:
        files = [self.single] if self.single else scan(self.root)
        return Tracks(self.root, files, self.table, self.field, self.packed)

    def records(self) -> list[AudioRecord]:
        with self.lock:
            tracks = self.tracks()
            self.known = tracks.clips
            return [tracks.record(key) for key in tracks.order]

    def audio(self, key: str) -> Path:
        with self.lock:
            path = self.known.get(key)
            if path is None or not path.is_file():
                path = self.tracks().clips.get(key)
            if path is None or not path.is_file():
                raise NotFound("Ses kaydı bulunamadı.")
            return path

    def write(self, changes: Sequence[TextChange]) -> None:
        with self.lock:
            replace_texts(self.tracks().changes(changes))


class FolderProvider:
    kind = "folder"

    def probe(self, path: Path) -> list[Candidate]:
        path = path.resolve()
        if not path.is_dir() and (not path.is_file() or path.suffix.lower() not in AUDIO | TABLES.keys()):
            return []
        root = path if path.is_dir() else path.parent
        single = path.is_file() and path.suffix.lower() in AUDIO
        files = [path] if single else scan(root)
        audio = [p for p in files if p.suffix.lower() in AUDIO]
        tables = [p for p in files if p.suffix.lower() in TABLES] if path.is_dir() else (
            [] if single else [path]
        )
        result = []
        for table in tables:
            try:
                tracks = Tracks(table.parent, [p for p in files if p.is_relative_to(table.parent)],
                                table, None)
            except InvalidInput:
                if path == table:
                    raise
                continue
            if tracks.names:
                layout = tracks.layout
                result.append(Candidate(self.kind, str(table), f"{table.parent.name}/{table.name}", len(tracks.names),
                                        layout.text_fields, layout.text_field))
        txt = {p.with_suffix("") for p in files if p.suffix.lower() == ".txt"}
        if audio and (not result or path.is_dir() and any(p.with_suffix("") in txt for p in audio)):
            result.append(Candidate(self.kind, str(path), path.name, len(audio)))
        return result

    def open(self, path: Path, text_field: str | None, cache: Path) -> FolderDataset:
        return FolderDataset(path.resolve(), text_field)
