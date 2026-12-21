import hashlib
import io
import os
import shutil
import tarfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path, PurePosixPath, PureWindowsPath
from tempfile import TemporaryDirectory
from threading import RLock

from app.domain.audio import AudioRecord, Candidate, TextChange
from app.domain.errors import InvalidInput, NotFound

from .folder import AUDIO, TABLES, Tracks, scan
from .safe_write import replace_file


def _name(member: tarfile.TarInfo) -> str:
    path = PurePosixPath(member.name)
    if (path.is_absolute() or PureWindowsPath(member.name).anchor
            or "\\" in member.name or ".." in path.parts
            or any(":" in s or s.endswith((" ", ".")) or os.path.isreserved(s) for s in path.parts)
            or not (member.isfile() or member.isdir())):
        raise InvalidInput("Arşiv güvenli olmayan bir yol veya bağlantı içeriyor.")
    return path.as_posix()


@contextmanager
def _read(path: Path) -> Iterator[tarfile.TarFile]:
    try:
        with tarfile.open(path, "r:*", stream=True) as archive:
            yield archive
    except (tarfile.TarError, EOFError) as exc:
        raise InvalidInput("Tar arşivi okunamadı.") from exc


def _visible(name: str) -> bool:
    return not any(part.startswith(".") for part in PurePosixPath(name).parts)


def _extract(path: Path, root: Path) -> None:
    with TemporaryDirectory(dir=root.parent) as temp:
        with _read(path) as archive:
            for member in archive:
                name = _name(member)
                if member.isfile() and _visible(name):
                    archive.extract(member, temp, filter="data")
        os.replace(temp, root)


def _rewrite(source: Path, output: Path, changes: dict[str, bytes]) -> int:
    last = {}
    count = 0
    with _read(source) as archive:
        for member in archive:
            name = _name(member)
            if member.isfile() and name in changes:
                last[name] = count
            count += 1
    with source.open("rb") as file:
        mode = "w:gz" if file.read(2) == b"\x1f\x8b" else "w"
    with _read(source) as archive, tarfile.open(output, mode, format=tarfile.PAX_FORMAT) as dest:
        for index, member in enumerate(archive):
            name = _name(member)
            if index == last.get(name):
                data = changes[name]
                member.size = len(data)
                if "size" in member.pax_headers:
                    member.pax_headers["size"] = str(len(data))
                dest.addfile(member, io.BytesIO(data))
            elif member.isfile():
                with archive.extractfile(member) as stream:
                    dest.addfile(member, stream)
            else:
                dest.addfile(member)
        for name, data in changes.items():
            if name not in last:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                dest.addfile(info, io.BytesIO(data))
                count += 1
    return count


def _verify(path: Path, count: int, changes: dict[str, bytes]) -> None:
    found = {}
    with _read(path) as archive:
        for member in archive:
            count -= 1
            name = _name(member)
            if name in changes and member.isfile():
                with archive.extractfile(member) as stream:
                    found[name] = stream.read()
    if count or found != changes:
        raise InvalidInput("Yeni arşivin üye sayısı veya metinleri doğrulanamadı.")


class TarDataset:
    instant = False

    def __init__(self, path: Path, field: str | None, cache: Path):
        self.path = path
        self.field = field
        self.lock = RLock()
        self.cache = cache / ("tar-" + hashlib.sha256(str(path).encode()).hexdigest()[:24])
        self.cache.mkdir(parents=True, exist_ok=True)
        self.root = self._ensure()

    def _version(self) -> Path:
        stat = self.path.stat()
        return self.cache / f"{stat.st_mtime_ns}-{stat.st_size}"

    def _ensure(self) -> Path:
        root = self._version()
        if not root.is_dir():
            _extract(self.path, root)
        return root

    def _tracks(self) -> Tracks:
        self.root = self._ensure()
        files = scan(self.root)
        for table in files:
            if table.suffix.lower() in TABLES:
                try:
                    tracks = Tracks(self.root, files, table, self.field, packed=True)
                except InvalidInput:
                    continue
                if tracks.names:
                    return tracks
        if self.field:
            raise InvalidInput("Arşivde seçilen metin sütunu bulunamadı.")
        return Tracks(self.root, files, None, None, packed=True)

    def records(self) -> list[AudioRecord]:
        with self.lock:
            tracks = self._tracks()
            return [tracks.record(key) for key in tracks.order]

    def audio(self, key: str) -> Path:
        with self.lock:
            path = self._tracks().clips.get(key)
            if path is None:
                raise NotFound("Arşivde ses kaydı bulunamadı.")
            return path

    def write(self, changes: Sequence[TextChange]) -> None:
        with self.lock:
            files = self._tracks().changes(changes)
            if not files:
                return
            edits = {p.relative_to(self.root).as_posix(): data for p, data in files.items()}
            count = 0

            def produce(temp: Path) -> None:
                nonlocal count
                count = _rewrite(self.path, temp, edits)

            replace_file(self.path, produce, lambda p: _verify(p, count, edits))
            try:
                for path, data in files.items():
                    path.write_bytes(data)
                self.root.rename(self._version())
            except OSError:
                # A player can still hold the old directory open on Windows.
                shutil.rmtree(self.root, ignore_errors=True)
            self.root = self._ensure()


class TarProvider:
    kind = "tar"

    def probe(self, path: Path) -> list[Candidate]:
        if not path.is_file() or not path.name.lower().endswith((".tar", ".tar.gz", ".tgz")):
            return []
        audio = set()
        layouts = {}
        with _read(path) as archive:
            for member in archive:
                name = _name(member)
                if not member.isfile() or not _visible(name):
                    continue
                suffix = PurePosixPath(name).suffix.lower()
                if suffix in AUDIO:
                    audio.add(name)
                elif suffix in TABLES:
                    with archive.extractfile(member) as stream:
                        try:
                            layouts[name] = TABLES[suffix](stream.read())
                        except InvalidInput:
                            layouts.pop(name, None)
        if not audio:
            return []
        layout = layouts[min(layouts)] if layouts else None
        return [Candidate(self.kind, str(path.resolve()), path.name, len(audio),
                          layout.text_fields if layout else (), layout.text_field if layout else None)]

    def open(self, path: Path, text_field: str | None, cache: Path) -> TarDataset:
        return TarDataset(path.resolve(), text_field, cache.resolve())
