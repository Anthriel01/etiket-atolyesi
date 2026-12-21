import hashlib
import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from threading import RLock

import pyarrow as pa
import pyarrow.parquet as pq

from app.domain.audio import AudioRecord, Candidate, TextChange, Word
from app.domain.errors import InvalidInput, NotFound

from .layouts import AUDIO_NAMES, DURATION_NAMES, TEXT_NAMES, fields, pending, select
from .safe_write import replace_file

BATCH = 32  # clips held in memory at once
AHEAD = 24  # following clips extracted together, because listening is sequential
SIGNATURES = ((b"fLaC", ".flac"), (b"OggS", ".ogg"), (b"ID3", ".mp3"), (b"\x1aE\xdf\xa3", ".webm"))


@contextmanager
def _file(path: Path) -> Iterator[pq.ParquetFile]:
    # Without a memory map Windows lets the file be replaced once this closes.
    try:
        opened = pq.ParquetFile(path, memory_map=False)
    except pa.ArrowInvalid as exc:
        raise InvalidInput("Parquet dosyası okunamadı.") from exc
    with opened:
        yield opened


def _suffix(data: bytes) -> str:
    if data[:4] == b"RIFF":
        return ".wav"
    if data[4:8] == b"ftyp":
        return ".m4a"
    for magic, suffix in SIGNATURES:
        if data.startswith(magic):
            return suffix
    if len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0:
        return ".mp3"
    return ".bin"


def _is_text(kind: pa.DataType) -> bool:
    return pa.types.is_string(kind) or pa.types.is_large_string(kind)


def _is_bytes(kind: pa.DataType) -> bool:
    return pa.types.is_binary(kind) or pa.types.is_large_binary(kind)


class Columns:
    """Which column plays which role. Accepts plain binary audio and Hugging Face structs."""

    def __init__(self, schema: pa.Schema, text_field: str | None = None):
        def holds_audio(field: pa.Field) -> bool:
            if pa.types.is_struct(field.type):
                return any(f.name == "bytes" and _is_bytes(f.type) for f in field.type)
            return _is_bytes(field.type)

        audio = [f.name for f in schema if holds_audio(f)]
        if not audio:
            raise InvalidInput("Parquet dosyasında gömülü ses sütunu yok.")
        self.audio = (fields(audio, AUDIO_NAMES) or tuple(audio))[0]
        self.nested = pa.types.is_struct(schema.field(self.audio).type)
        self.has_path = self.nested and any(f.name == "path" for f in schema.field(self.audio).type)
        strings = [f.name for f in schema if _is_text(f.type)]
        self.texts = fields(strings, TEXT_NAMES) or tuple(s for s in strings if s != "id")
        self.text = select(self.texts, text_field)
        self.id = "id" if "id" in schema.names else None
        self.duration = next(iter(fields(schema.names, DURATION_NAMES)), None)
        self.words = next((n for n in ("words", "segments") if n in schema.names), None)

    def light(self) -> list[str]:
        """Everything the list needs, leaving the audio bytes on disk."""
        names = [self.text, self.id, self.duration, self.words]
        if self.has_path and not self.id:
            names.append(f"{self.audio}.path")
        return [n for n in names if n]


def _words(cells: object) -> tuple[Word, ...]:
    out = []
    for c in cells if isinstance(cells, list) else ():
        text = isinstance(c, dict) and (c.get("word") or c.get("text"))
        if text and c.get("start") is not None and c.get("end") is not None:
            out.append(Word(str(text), float(c["start"]), float(c["end"])))
    return tuple(out)


class ParquetDataset:
    instant = False

    def __init__(self, path: Path, text_field: str | None, cache: Path):
        self._path = path
        self._cache = cache / "parquet"
        self._lock = RLock()
        with _file(path) as f:
            self._columns = Columns(f.schema_arrow, text_field)

    def records(self) -> list[AudioRecord]:
        c = self._columns
        with self._lock, _file(self._path) as f:
            rows = f.read(columns=c.light()).to_pylist()
        out = []
        for i, row in enumerate(rows):
            title = row.get(c.id) if c.id else (row.get(c.audio) or {}).get("path") if c.has_path else None
            seconds = row.get(c.duration) if c.duration else None
            out.append(
                AudioRecord(
                    str(i), str(title or i + 1), row[c.text] or "",
                    float(seconds) if isinstance(seconds, (int, float)) else None,
                    _words(row.get(c.words)) if c.words else (),
                )
            )
        return out

    def audio(self, key: str) -> Path:
        with self._lock:
            folder = self._clips()
            if not (found := self._cached(folder, key)):
                self._extract(folder, int(key))
                found = self._cached(folder, key)
        if not found:
            raise NotFound("Bu satırda ses yok.")
        return found

    def write(self, changes: Sequence[TextChange]) -> None:
        with self._lock:
            current = {r.key: r.text for r in self.records()}
            edits = {int(k): text for k, text in pending(current, changes).items()}
            if not edits:
                return
            clips = self._clips()
            digests: list[str] = []
            replace_file(
                self._path,
                lambda temp: digests.append(self._rewrite(temp, edits)),
                lambda temp: self._verify(temp, edits, digests[0]),
            )
            # Only text changed, so clips already extracted stay valid for the new file.
            if clips.is_dir():
                try:
                    clips.rename(self._clips())
                except OSError:
                    pass

    # clips

    def _clips(self) -> Path:
        stat = self._path.stat()
        return self._cache / f"{stat.st_mtime_ns:x}-{stat.st_size:x}"

    @staticmethod
    def _cached(folder: Path, key: str) -> Path | None:
        return next((p for p in folder.glob(f"{key}.*") if p.suffix != ".part"), None)

    def _extract(self, folder: Path, row: int) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        with _file(self._path) as f:
            start = 0
            for group in range(f.num_row_groups):
                size = f.metadata.row_group(group).num_rows
                if row < start + size:
                    break
                start += size
            else:
                raise NotFound("Kayıt bulunamadı.")
            at = start
            for batch in f.iter_batches(BATCH, row_groups=[group], columns=[self._columns.audio]):
                if at + batch.num_rows > row:
                    for i in range(max(0, row - at), batch.num_rows):
                        if at + i > row + AHEAD:
                            return
                        self._store(folder, at + i, self._bytes(batch.column(0)[i]))
                at += batch.num_rows

    def _bytes(self, cell: pa.Scalar) -> bytes | None:
        value = cell.as_py()
        return value["bytes"] if self._columns.nested and value else value

    @staticmethod
    def _store(folder: Path, row: int, data: bytes | None) -> None:
        if data:
            part = folder / f"{row}.part"
            part.write_bytes(data)
            os.replace(part, folder / f"{row}{_suffix(data)}")

    # writing

    def _rewrite(self, temp: Path, edits: dict[int, str]) -> str:
        """Copies the file in small batches and returns a digest of the audio it copied."""
        digest = hashlib.blake2b()
        with _file(self._path) as f:
            schema = f.schema_arrow
            column = schema.get_field_index(self._columns.text)
            with pq.ParquetWriter(temp, schema, **_settings(f)) as out:
                at = 0
                for group in range(f.num_row_groups):
                    batches = []
                    for batch in f.iter_batches(BATCH, row_groups=[group]):
                        self._feed(digest, batch.column(self._columns.audio))
                        touched = {r - at: edits[r] for r in range(at, at + batch.num_rows) if r in edits}
                        if touched:
                            cells = batch.column(column).to_pylist()
                            for i, text in touched.items():
                                cells[i] = text
                            batch = batch.set_column(
                                column, schema.field(column), pa.array(cells, schema.field(column).type)
                            )
                        batches.append(batch)
                        at += batch.num_rows
                    # One write per group keeps the original row group boundaries.
                    table = pa.Table.from_batches(batches, schema)
                    out.write_table(table, row_group_size=max(1, table.num_rows))
        return digest.hexdigest()

    def _verify(self, temp: Path, edits: dict[int, str], audio: str) -> None:
        digest = hashlib.blake2b()
        with _file(self._path) as old, _file(temp) as new:
            same = old.schema_arrow.equals(new.schema_arrow, check_metadata=True)
            same = same and old.metadata.num_rows == new.metadata.num_rows
            if same:
                name = self._columns.text
                before = old.read(columns=[name]).column(0).to_pylist()
                for row, text in edits.items():
                    before[row] = text
                same = before == new.read(columns=[name]).column(0).to_pylist()
            if same:
                for batch in new.iter_batches(BATCH, columns=[self._columns.audio]):
                    self._feed(digest, batch.column(0))
        if not same or digest.hexdigest() != audio:
            raise InvalidInput("Yeni parquet dosyası doğrulanamadı. Orijinal dosya değişmedi.")

    def _feed(self, digest, column: pa.Array) -> None:
        cells = column.field("bytes") if self._columns.nested else column
        for cell in cells:
            data = cell.as_buffer()
            digest.update(b"\0" if data is None else len(data).to_bytes(8) + memoryview(data))


def _settings(f: pq.ParquetFile) -> dict:
    """Writer options that reproduce how the original was stored."""
    if not f.num_row_groups:
        return {}
    group = f.metadata.row_group(0)
    columns = [group.column(i) for i in range(group.num_columns)]
    return {
        "compression": {
            c.path_in_schema: "NONE" if c.compression == "UNCOMPRESSED" else c.compression for c in columns
        },
        "use_dictionary": [
            c.path_in_schema for c in columns if any("DICTIONARY" in e for e in c.encodings)
        ],
        "version": f.metadata.format_version,
    }


class ParquetProvider:
    kind = "parquet"

    def probe(self, path: Path) -> list[Candidate]:
        files = sorted(path.glob("*.parquet")) if path.is_dir() else [path]
        out = []
        for file in files:
            if file.suffix.lower() != ".parquet":
                continue
            try:
                with _file(file) as f:
                    c = Columns(f.schema_arrow)
                    rows = f.metadata.num_rows
            except InvalidInput:
                if path.is_dir():
                    continue
                raise
            out.append(Candidate(self.kind, str(file.resolve()), file.name, rows, c.texts, c.text))
        return out

    def open(self, path: Path, text_field: str | None, cache: Path) -> ParquetDataset:
        return ParquetDataset(path.resolve(), text_field, cache)

