import os
import shutil
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from pathlib import Path

from app.domain.errors import FileBusy, InvalidInput


def _retry(action: Callable[[], None]) -> None:
    for attempt in range(5):
        try:
            action()
            return
        except PermissionError as exc:
            if attempt == 4:
                raise FileBusy("Dosya kullanımda. Dosyayı kapatıp yeniden deneyin.") from exc
            time.sleep(0.05 * (attempt + 1))


def _backup(target: Path) -> None:
    backup = target.parent / ".etiket-yedek" / target.name
    if backup.exists():
        return
    backup.parent.mkdir(exist_ok=True)
    try:
        os.link(target, backup)
    except FileExistsError:
        return
    except OSError:
        try:
            with target.open("rb") as src, backup.open("xb") as dst:
                try:
                    shutil.copyfileobj(src, dst)
                    dst.flush()
                    os.fsync(dst.fileno())
                except BaseException:
                    dst.close()
                    backup.unlink(missing_ok=True)
                    raise
        except FileExistsError:
            return


@contextmanager
def _stage(target: Path, produce: Callable[[Path], None],
           verify: Callable[[Path], None] | None, size: int = 0) -> Iterator[Path]:
    previous = target.stat().st_size if target.exists() else 0
    if shutil.disk_usage(target.parent).free < max(previous, size, 1):
        raise InvalidInput("Kaydetmek için yeterli boş disk alanı yok.")
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".etiket-", delete=False) as f:
        temp = Path(f.name)
    try:
        produce(temp)
        with temp.open("r+b") as output:
            os.fsync(output.fileno())
        if verify:
            verify(temp)
        if target.exists():
            _retry(lambda: _backup(target))
        yield temp
    finally:
        temp.unlink(missing_ok=True)


def _replace(temp: Path, target: Path) -> None:
    _retry(lambda: os.replace(temp, target))


def replace_file(target: Path, produce: Callable[[Path], None],
                 verify: Callable[[Path], None] | None = None) -> None:
    with _stage(target, produce, verify) as temp:
        _replace(temp, target)


def replace_texts(files: Mapping[Path, bytes]) -> None:
    """Stage the whole edit before publishing any of its sidecars."""
    with ExitStack() as stack:
        staged = {}
        originals = {}
        for path, data in files.items():
            originals[path] = path.read_bytes() if path.exists() else None
            staged[path] = stack.enter_context(
                _stage(path, lambda p: p.write_bytes(data), lambda p: _check(p, data), len(data))
            )
        published = []
        try:
            for path, temp in staged.items():
                _replace(temp, path)
                published.append(path)
        except BaseException:
            for path in reversed(published):
                old = originals[path]
                if old is None:
                    path.unlink()
                else:
                    replace_file(path, lambda p: p.write_bytes(old))
            raise


def _check(path: Path, data: bytes) -> None:
    if path.read_bytes() != data:
        raise InvalidInput("Yazılan metin doğrulanamadı.")
