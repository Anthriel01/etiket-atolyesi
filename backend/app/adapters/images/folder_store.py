import io
import json
import os
import re
import tempfile
import threading
import time
from dataclasses import asdict
from pathlib import Path, PurePosixPath, PureWindowsPath

from PIL import Image, UnidentifiedImageError

from app.domain.errors import Conflict, FileBusy, InvalidInput, NotFound
from app.domain.images import Box, Group, ImageInfo, ImageLabels

IMAGE_EXTS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp"})
_ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "WEBP", "BMP"})
_TRANSPOSED_ORIENTATIONS = frozenset({5, 6, 7, 8})
_EXIF_ORIENTATION_TAG = 274
_META_DIR = ".etiket"
_GROUPS_FILE = "gruplar.json"
_LABELS_DIR = "kutular"
_EXPORT_DIR = "disa-aktarim"
_NUM_RE = re.compile(r"(\d+)")


class FolderImageStore:
    """Stores images in a project folder and labels under `.etiket/`."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        self._meta = self.root / _META_DIR
        self._groups_path = self._meta / _GROUPS_FILE
        self._labels_root = self._meta / _LABELS_DIR
        self._lock = threading.RLock()

    def names(self) -> list[str]:
        self._ensure_root()
        found: list[str] = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            rel_dir = Path(dirpath).relative_to(self.root)
            is_root = rel_dir == Path(".")
            dirnames[:] = [
                d
                for d in dirnames
                if not d.startswith(".") and not (is_root and d.lower() == _EXPORT_DIR)
            ]
            for fname in filenames:
                if fname.startswith("."):
                    continue
                if Path(fname).suffix.lower() not in IMAGE_EXTS:
                    continue
                rel = fname if is_root else (rel_dir / fname).as_posix()
                found.append(rel)
        found.sort(key=lambda s: (_natural_key(s), s))
        return found

    def info(self, name: str) -> ImageInfo:
        rel, path = self._resolve_image(name)
        width, height = _upright_size(path)
        return ImageInfo(name=rel, width=width, height=height, labels=self._read_labels(rel))

    def file(self, name: str) -> Path:
        _, path = self._resolve_image(name)
        return path

    def add(self, filename: str, data: bytes) -> str:
        self._ensure_root()
        clean = _validate_upload_name(filename)
        _verify_image_bytes(data)
        stem = Path(clean).stem
        suffix = Path(clean).suffix
        with self._lock:
            target = self.root / f"{stem}{suffix}"
            n = 2
            while target.exists():
                target = self.root / f"{stem}-{n}{suffix}"
                n += 1
            _atomic_write_bytes(target, data)
            return target.name

    def groups(self) -> list[Group]:
        self._ensure_root()
        if not self._groups_path.exists():
            return []
        raw = _read_json(self._groups_path, "Grup dosyası okunamadı.")
        if not isinstance(raw, list):
            raise InvalidInput("Grup dosyası bozuk.")
        try:
            return [
                Group(
                    id=str(item["id"]), name=str(item["name"]), color=str(item["color"]),
                    key=str(item.get("key") or ""), w=item.get("w"), h=item.get("h"),
                )
                for item in raw
            ]
        except (KeyError, TypeError) as e:
            raise InvalidInput("Grup dosyası bozuk.") from e

    def save_groups(self, groups: list[Group]) -> None:
        self._ensure_root()
        payload = [asdict(g) for g in groups]
        with self._lock:
            _atomic_write_json(self._groups_path, payload)

    def labels(self, name: str) -> ImageLabels:
        rel, _ = self._resolve_image(name)
        return self._read_labels(rel)

    def save_labels(self, name: str, labels: ImageLabels) -> ImageLabels:
        with self._lock:
            rel, _ = self._resolve_image(name)
            current = self._read_labels(rel)
            if labels.revision != current.revision:
                raise Conflict("Etiketler başka bir yerde değişmiş. Yenileyip tekrar dene.")
            saved = ImageLabels(
                boxes=tuple(labels.boxes),
                done=bool(labels.done),
                revision=current.revision + 1,
            )
            payload = {
                "revision": saved.revision,
                "done": saved.done,
                "boxes": [
                    {
                        "id": b.id,
                        "group_id": b.group_id,
                        "x": b.x,
                        "y": b.y,
                        "w": b.w,
                        "h": b.h,
                    }
                    for b in saved.boxes
                ],
            }
            _atomic_write_json(self._label_path(rel), payload)
            return saved

    def _ensure_root(self) -> None:
        if not self.root.is_dir():
            raise NotFound("Proje klasörü bulunamadı.")

    def _resolve_image(self, name: str) -> tuple[str, Path]:
        self._ensure_root()
        rel = _validate_rel_name(name)
        candidate = (self.root / rel).resolve()
        if not candidate.is_relative_to(self.root) or candidate == self.root:
            raise InvalidInput("Geçersiz dosya yolu.")
        if candidate.suffix.lower() not in IMAGE_EXTS:
            raise InvalidInput("Desteklenmeyen görüntü biçimi.")
        if not candidate.is_file():
            raise NotFound("Görüntü bulunamadı.")
        return rel, candidate

    def _label_path(self, rel: str) -> Path:
        path = (self._labels_root / f"{rel}.json").resolve()
        if not path.is_relative_to(self._labels_root.resolve()):
            raise InvalidInput("Geçersiz etiket yolu.")
        return path

    def _read_labels(self, rel: str) -> ImageLabels:
        path = self._label_path(rel)
        if not path.exists():
            return ImageLabels()
        raw = _read_json(path, "Etiket dosyası okunamadı.")
        if not isinstance(raw, dict):
            raise InvalidInput("Etiket dosyası bozuk.")
        try:
            boxes = tuple(
                Box(
                    id=str(b["id"]),
                    group_id=str(b["group_id"]),
                    x=float(b["x"]),
                    y=float(b["y"]),
                    w=float(b["w"]),
                    h=float(b["h"]),
                )
                for b in raw.get("boxes", [])
            )
            return ImageLabels(
                boxes=boxes,
                done=bool(raw.get("done", False)),
                revision=int(raw.get("revision", 0)),
            )
        except (KeyError, TypeError, ValueError) as e:
            raise InvalidInput("Etiket dosyası bozuk.") from e


def _validate_rel_name(name: str) -> str:
    if not name or "\x00" in name or "\\" in name:
        raise InvalidInput("Geçersiz dosya yolu.")
    if PurePosixPath(name).is_absolute() or PureWindowsPath(name).is_absolute() or PureWindowsPath(name).drive:
        raise InvalidInput("Geçersiz dosya yolu.")
    parts = name.split("/")
    if any(p in ("", ".", "..") or p.startswith(".") for p in parts):
        raise InvalidInput("Geçersiz dosya yolu.")
    if parts[0].lower() == _EXPORT_DIR:
        raise InvalidInput("Geçersiz dosya yolu.")
    return "/".join(parts)


def _validate_upload_name(filename: str) -> str:
    if not filename or "\x00" in filename or "/" in filename or "\\" in filename:
        raise InvalidInput("Geçersiz dosya adı.")
    if PureWindowsPath(filename).drive or filename in (".", "..") or filename.startswith("."):
        raise InvalidInput("Geçersiz dosya adı.")
    p = Path(filename)
    if not p.stem or p.suffix.lower() not in IMAGE_EXTS:
        raise InvalidInput("Desteklenmeyen dosya uzantısı (jpg, jpeg, png, webp, bmp).")
    return filename


def _verify_image_bytes(data: bytes) -> None:
    if not data:
        raise InvalidInput("Dosya boş.")
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            if fmt not in _ALLOWED_FORMATS:
                raise InvalidInput("Desteklenmeyen görüntü biçimi (jpg, jpeg, png, webp, bmp).")
            img.load()
    except InvalidInput:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as e:
        raise InvalidInput("Dosya geçerli bir görüntü değil.") from e


def _upright_size(path: Path) -> tuple[int, int]:
    try:
        with Image.open(path) as img:
            width, height = img.size
            try:
                orientation = img.getexif().get(_EXIF_ORIENTATION_TAG, 1)
            except (OSError, ValueError):
                orientation = 1
    except (UnidentifiedImageError, OSError) as e:
        raise InvalidInput("Görüntü okunamadı.") from e
    if orientation in _TRANSPOSED_ORIENTATIONS:
        return height, width
    return width, height


def _natural_key(text: str) -> list[tuple[int, int | str]]:
    return [
        (0, int(part)) if part.isdigit() else (1, part.casefold())
        for part in _NUM_RE.split(text)
        if part
    ]


def _read_json(path: Path, err_msg: str) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise InvalidInput(err_msg) from e


def _atomic_write_json(path: Path, payload: object) -> None:
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    _atomic_write_bytes(path, raw)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        _replace_with_retry(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _replace_with_retry(src: Path, dst: Path) -> None:
    for attempt in range(8):
        try:
            os.replace(src, dst)
            return
        except OSError as e:
            if getattr(e, "winerror", None) not in (5, 32):
                raise
            if attempt == 7:
                raise FileBusy("Dosya başka bir program tarafından kullanılıyor.") from e
            time.sleep(0.05 * (attempt + 1))
