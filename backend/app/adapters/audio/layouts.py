import csv
import io
import json
import re
from codecs import BOM_UTF8
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from app.domain.audio import TextChange, Word
from app.domain.errors import InvalidInput, SourceConflict

AUDIO_NAMES = ("audio", "audio_path", "path", "file", "file_name", "filename", "wav",
               "ses", "dosya", "audio_filepath")
TEXT_NAMES = ("text", "transcript", "transcription", "sentence", "metin", "transkript",
              "raw_text", "normalized_text")
DURATION_NAMES = ("sure_sn", "duration", "duration_s", "sure")


csv.field_size_limit(10_000_000)  # an hour of speech fits in one cell


def fields(names: Iterable[str], choices: tuple[str, ...]) -> tuple[str, ...]:
    actual = {name.strip().lower(): name for name in names}
    return tuple(actual[name] for name in choices if name in actual)


def select(options: tuple[str, ...], requested: str | None) -> str:
    if not options or requested is not None and requested not in options:
        raise InvalidInput("Uygun metin sütunu bulunamadı.")
    return requested or options[0]


def pending(current: Mapping[str, str], changes: Sequence[TextChange]) -> dict[str, str]:
    conflicts = []
    edits = {}
    for change in changes:
        value = current.get(change.key)
        if value == change.new:
            continue
        if value != change.expected:
            conflicts.append(change.key)
        else:
            edits[change.key] = change.new
    if conflicts:
        raise SourceConflict(conflicts)
    return edits


def _split_end(value: str) -> tuple[str, str]:
    for end in ("\r\n", "\n", "\r"):
        if value.endswith(end):
            return value[:-len(end)], end
    return value, ""


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidInput("Metin dosyası UTF-8 biçiminde olmalı.") from exc


class SidecarTxt:
    def __init__(self, data: bytes):
        self.bom = BOM_UTF8 if data.startswith(BOM_UTF8) else b""
        text, self.end = _split_end(_decode(data))
        # The page only knows \n; Windows line ends are put back on write.
        self.crlf = "\r\n" in text
        self.text = text.replace("\r\n", "\n")

    def render(self, text: str) -> bytes:
        if self.crlf:
            text = text.replace("\n", "\r\n")
        return self.bom + (text + self.end).encode()


@dataclass(frozen=True, slots=True)
class Caption:
    text: str
    words: tuple[Word, ...] = ()


def _words(row: dict) -> tuple[Word, ...]:
    words = []
    for entry in row.get("words") or row.get("segments") or ():
        if not isinstance(entry, dict):
            continue
        text = entry.get("word") or entry.get("text")
        if isinstance(text, str):
            try:
                words.append(Word(text, float(entry["start"]), float(entry["end"])))
            except (KeyError, TypeError, ValueError):
                continue
    return tuple(words)


class _Table:
    def __init__(self, data: bytes):
        self.bom = BOM_UTF8 if data.startswith(BOM_UTF8) else b""
        self.lines = io.StringIO(_decode(data), newline="").readlines()
        self.rows: dict[str, Caption] = {}

    def _columns(self, names: Sequence[str], requested: str | None) -> None:
        audio = fields(names, AUDIO_NAMES)
        if not audio:
            raise InvalidInput("Ses sütunu bulunamadı.")
        self.audio_field = audio[0]
        self.text_fields = fields(names, TEXT_NAMES)
        self.text_field = select(self.text_fields, requested)

    def _add(self, name: str, caption: Caption) -> None:
        if name in self.rows:
            raise InvalidInput("Tabloda aynı ses yolu birden fazla kez geçiyor.")
        self.rows[name] = caption

    def _encode(self, lines: list[str]) -> bytes:
        return self.bom + "".join(lines).encode()


class JsonlTable(_Table):
    def __init__(self, data: bytes, text_field: str | None = None):
        super().__init__(data)
        self.positions: dict[str, int] = {}
        for i, line in enumerate(self.lines):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError as exc:
                raise InvalidInput(f"JSONL dosyasında {i + 1}. satır geçersiz.") from exc
            if not isinstance(row, dict):
                raise InvalidInput("JSONL satırları nesne olmalı.")
            if not hasattr(self, "text_field"):
                self._columns(list(row), text_field)
            name = row.get(self.audio_field)
            if isinstance(name, str) and name:
                self._add(name, Caption(str(row.get(self.text_field) or ""), _words(row)))
                self.positions[name] = i
        if not self.rows:
            raise InvalidInput("JSONL dosyasında ses kaydı bulunamadı.")

    def render(self, edits: Mapping[str, str]) -> bytes:
        lines = self.lines.copy()
        for name, text in edits.items():
            i = self.positions[name]
            row = json.loads(lines[i])
            row[self.text_field] = text
            lines[i] = json.dumps(row, ensure_ascii=False) + _split_end(lines[i])[1]
        return self._encode(lines)


class CsvTable(_Table):
    def __init__(self, data: bytes, text_field: str | None = None):
        super().__init__(data)
        self.positions: dict[str, tuple[int, int]] = {}
        for sep in (",", "\t", ";", "|"):
            reader = csv.reader(self.lines, delimiter=sep)
            header = next((row for row in reader if row), [])
            if fields(header, AUDIO_NAMES) and fields(header, TEXT_NAMES):
                break
        else:
            raise InvalidInput("Tabloda ses ve metin sütunları bulunamadı.")
        self._columns(header, text_field)
        audio = header.index(self.audio_field)
        self.column = header.index(self.text_field)
        self.sep = sep
        start = reader.line_num
        try:
            for row in reader:
                if len(row) > audio and row[audio]:
                    name = row[audio]
                    self._add(name, Caption(row[self.column] if len(row) > self.column else ""))
                    self.positions[name] = start, reader.line_num
                start = reader.line_num
        except csv.Error as exc:
            raise InvalidInput("Tablo satırı okunamadı.") from exc

    def render(self, edits: Mapping[str, str]) -> bytes:
        lines = self.lines.copy()
        sep = re.escape(self.sep)
        cell = re.compile(rf'("(?:[^"]|"")*"|[^{sep}]*)(?:{sep}|$)')
        for name, text in edits.items():
            start, stop = self.positions[name]
            row, end = _split_end("".join(lines[start:stop]))
            offset = 0
            for _ in range(self.column):
                match = cell.match(row, offset)
                if match.end(1) == len(row):
                    row += self.sep
                offset = match.end(1) + 1
            match = cell.match(row, offset)
            if match[1].startswith('"') or any(c in text for c in (self.sep, '"', "\n", "\r")):
                text = '"' + text.replace('"', '""') + '"'
            lines[start:stop] = [row[:offset] + text + row[match.end(1):] + end] + [""] * (stop - start - 1)
        return self._encode(lines)
