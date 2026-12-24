import os
import shutil
import threading
import uuid
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from app.domain.errors import AppError, Conflict, InvalidInput, NotFound

CHUNK = 1 << 20
SKIPPED_DIRS = {"disa-aktarim", ".etiket-yedek"}
ONLINE_ONLY = {".gdoc", ".gsheet", ".gslides", ".gform", ".gdraw", ".gmap", ".gsite", ".gjam"}
TABLES = {".csv", ".tsv", ".jsonl"}  # useless without the audio next to them
SOURCE_NOTE = ".etiket-kaynak"


class Cancelled(Exception):
    pass


@dataclass
class Job:
    id: str
    kind: str  # pull | send
    state: str = "running"  # running | done | failed | cancelled
    done: int = 0  # bytes
    total: int = 0
    path: str = ""  # where the result is
    kept: int = 0  # files already there and left alone
    message: str = ""


class TransferService:
    """Copies between this computer and any folder it can see, such as a mounted Google Drive.

    One rule both ways: nothing that already exists at the other end is overwritten.
    """

    def __init__(self, inbox: Mapping[str, Path]):
        self._inbox = inbox
        self._jobs: dict[str, Job] = {}
        self._stop: dict[str, threading.Event] = {}

    def job(self, id: str) -> dict:
        if id not in self._jobs:
            raise NotFound("Aktarım bulunamadı.")
        return asdict(self._jobs[id])

    def cancel(self, id: str) -> dict:
        self.job(id)
        self._stop[id].set()
        return self.job(id)

    def pull(self, path: str, area: str) -> dict:
        """Brings a file or folder into the user's own data folder. Running it again continues."""
        source = Path(path.strip().strip('"'))
        if area not in self._inbox:
            raise InvalidInput("Bilinmeyen çalışma alanı.")
        if not source.exists():
            raise NotFound("Bu konum bulunamadı.")
        chosen = source
        if source.is_file() and source.suffix.lower() in TABLES:
            source = source.parent
        if not source.name:
            raise InvalidInput("Bütün diski değil, içinden bir klasör seç.")
        target = self._landing(source, self._inbox[area])

        def work(job: Job, stop: threading.Event) -> None:
            files = [(source, target)] if source.is_file() else _pairs(source, target)
            wanted = [(a, b) for a, b in files if not b.exists()]
            job.kept = len(files) - len(wanted)
            job.total = sum(a.stat().st_size for a, _ in wanted)
            _need(target.parent, job.total)
            if source.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                (target / SOURCE_NOTE).write_text(str(source), encoding="utf-8")
            for a, b in wanted:
                b.parent.mkdir(parents=True, exist_ok=True)
                _copy(a, b, job, stop)
            job.path = str(target if chosen == source else target / chosen.name)

        return self._start("pull", work)

    def send(self, folder: Path, name: str, destination: str, packed: bool) -> dict:
        """Puts a finished export somewhere else, as one zip or as a folder."""
        goal = Path(destination.strip().strip('"'))
        if not destination.strip() or not goal.is_absolute():
            raise InvalidInput("Nereye gönderileceğini seç.")
        if not goal.is_dir() and not goal.parent.is_dir():
            raise NotFound("Hedef klasör bulunamadı.")
        project = folder.parents[2] if folder.parent.name != "disa-aktarim" else folder.parents[1]
        if goal.resolve().is_relative_to(project.resolve()):
            raise InvalidInput("Hedef, proje klasörünün içinde olamaz: gönderilen görseller projeye karışır.")
        final = goal / f"{name}-{folder.name}.zip" if packed else goal / name / folder.name
        if final.exists():
            raise Conflict(f"Hedefte “{final.name if packed else name}” zaten var. Üstüne yazılmadı.")

        def work(job: Job, stop: threading.Event) -> None:
            files = [f for f in sorted(folder.rglob("*")) if f.is_file()]
            job.total = sum(f.stat().st_size for f in files)
            goal.mkdir(exist_ok=True)
            _need(goal, job.total)
            # Built under another name, so a broken upload is never mistaken for a whole one.
            part = goal / f".{name}-{folder.name}.{job.id}.part"
            try:
                if packed:
                    _zip(files, folder, name, part, job, stop)
                else:
                    for f in files:
                        to = part / f.relative_to(folder)
                        to.parent.mkdir(parents=True, exist_ok=True)
                        _copy(f, to, job, stop)
                    final.parent.mkdir(exist_ok=True)
                if final.exists():
                    raise Conflict("Hedefte aynı isim sonradan oluşmuş. Üstüne yazılmadı.")
                os.rename(part, final)
            finally:
                if part.is_dir():
                    shutil.rmtree(part, ignore_errors=True)
                else:
                    part.unlink(missing_ok=True)
            job.path = str(final)

        return self._start("send", work)

    # internals

    def _start(self, kind: str, work: Callable[[Job, threading.Event], None]) -> dict:
        job, stop = Job(uuid.uuid4().hex[:10], kind), threading.Event()
        self._jobs[job.id], self._stop[job.id] = job, stop

        def run() -> None:
            try:
                work(job, stop)
                job.state = "done"
            except Cancelled:
                job.state = "cancelled"
            except AppError as e:
                job.state, job.message = "failed", str(e)
            except OSError as e:
                job.state = "failed"
                job.message = f"Aktarım yarıda kaldı: {e.strerror or e}. Drive bağlantısını kontrol edip yeniden dene."

        threading.Thread(target=run, daemon=True).start()
        return asdict(job)

    @staticmethod
    def _landing(source: Path, inbox: Path) -> Path:
        """Same source, same folder, so an interrupted copy continues. Another source gets its own."""
        n = 1
        while True:
            name = source.name if n == 1 else f"{source.stem}-{n}{source.suffix}"
            target = inbox / name
            if not target.exists():
                return target
            if source.is_file():
                if target.is_file() and target.stat().st_size == source.stat().st_size:
                    return target
            else:
                note = target / SOURCE_NOTE
                if note.is_file() and note.read_text(encoding="utf-8") == str(source):
                    return target
            n += 1


def _pairs(source: Path, target: Path) -> list[tuple[Path, Path]]:
    out = []
    for parent, dirs, names in source.walk():
        dirs[:] = [d for d in dirs if d not in SKIPPED_DIRS]
        for name in names:
            if Path(name).suffix.lower() in ONLINE_ONLY or name == "desktop.ini" or name.endswith(".part"):
                continue
            out.append((parent / name, target / (parent / name).relative_to(source)))
    return sorted(out)


def _need(folder: Path, size: int) -> None:
    if shutil.disk_usage(folder).free < size:
        raise InvalidInput(f"Hedefte yer yok: {size / 1048576:.0f} MB gerekiyor.")


def _copy(source: Path, target: Path, job: Job, stop: threading.Event) -> None:
    part = target.with_name(f"{target.name}.part")
    try:
        with source.open("rb") as a, part.open("wb") as b:
            _pump(a, b, job, stop)
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)


def _zip(files: list[Path], folder: Path, name: str, part: Path, job: Job, stop: threading.Event) -> None:
    # Photos are compressed already; storing them keeps this as fast as copying.
    with zipfile.ZipFile(part, "x", zipfile.ZIP_STORED) as z:
        for f in files:
            info = zipfile.ZipInfo.from_file(f, f"{name}/{f.relative_to(folder).as_posix()}")
            with f.open("rb") as a, z.open(info, "w", force_zip64=True) as b:
                _pump(a, b, job, stop)


def _pump(a, b, job: Job, stop: threading.Event) -> None:
    while chunk := a.read(CHUNK):
        if stop.is_set():
            raise Cancelled
        b.write(chunk)
        job.done += len(chunk)
    if stop.is_set():
        raise Cancelled
