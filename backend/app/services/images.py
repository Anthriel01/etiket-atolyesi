import math
import re
import threading
import uuid
from collections.abc import Callable, Iterable
from dataclasses import asdict
from pathlib import Path
from typing import Protocol

from app.domain.errors import AppError, Conflict, InvalidInput, NotFound
from app.domain.frames import frame_of
from app.domain.images import Box, Group, ImageLabels
from app.ports.images import ImageStore, LabelExporter
from app.services.split import SplitBy, choose_validation

_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)  # device names in Windows
_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_MIN_BOX_SIZE = 1e-5  # a distant drone in a large photo is only a few pixels
_EDGE_EPS = 1e-6
_EXPORT_DIR = "disa-aktarim"


class ProjectRepo(Protocol):
    def list(self) -> list[dict]: ...

    def add(self, path: str, label: str) -> dict: ...

    def get(self, id: str) -> dict: ...

    def remove(self, id: str) -> None: ...


class ImageService:
    def __init__(
        self,
        repo: ProjectRepo,
        store_factory: Callable[[Path], ImageStore],
        exporters: Iterable[LabelExporter],
    ) -> None:
        self._repo = repo
        self._store_factory = store_factory
        self._exporters = {e.format: e for e in exporters}
        self._stores: dict[Path, ImageStore] = {}
        self._lock = threading.Lock()

    # projects

    def list_projects(self) -> list[dict]:
        return [self.summary(row) for row in self._repo.list()]

    def add_project(self, path: str, label: str = "") -> dict:
        raw = path.strip().strip('"')
        if not raw:
            raise InvalidInput("Klasör yolu boş olamaz.")
        target = Path(raw)
        if target.exists() and not target.is_dir():
            raise InvalidInput("Bu yol bir klasör değil.")
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise InvalidInput("Proje klasörü oluşturulamadı.") from e
        resolved = target.resolve()
        row = self._repo.add(str(resolved), label.strip() or resolved.name)
        return self.summary(row)

    def remove_project(self, id: str) -> None:
        self._repo.remove(id)

    def summary(self, row: dict) -> dict:
        out = {
            "id": row["id"],
            "path": row["path"],
            "label": row["label"],
            "total": 0,
            "done": 0,
            "boxes": 0,
            "error": None,
        }
        try:
            store = self._open_store(row)
            names = store.names()
            done = 0
            boxes = 0
            for name in names:
                lbl = store.labels(name)
                if lbl.done:
                    done += 1
                boxes += len(lbl.boxes)
            return out | {"total": len(names), "done": done, "boxes": boxes}
        except (AppError, OSError, ValueError) as e:
            msg = str(e) if isinstance(e, AppError) else "Proje klasörü açılamadı ya da silinmiş."
            return out | {"error": msg}

    # images & groups

    def list_images(self, id: str) -> list[dict]:
        _, store = self._store(id)
        items: list[dict] = []
        for name in store.names():
            lbl = store.labels(name)
            items.append({"name": name, "done": lbl.done, "boxes": len(lbl.boxes)})
        return items

    def get_groups(self, id: str) -> list[dict]:
        _, store = self._store(id)
        return [_group_dict(g) for g in store.groups()]

    def save_groups(self, id: str, groups: list[Group]) -> list[dict]:
        _, store = self._store(id)
        cleaned = _validate_groups(groups)
        allowed_ids = {g.id for g in cleaned}
        for name in store.names():
            lbl = store.labels(name)
            if any(b.group_id not in allowed_ids for b in lbl.boxes):
                raise Conflict("Kullanımda olan grup silinemez. Önce bu gruptaki kutuları kaldırın.")
        store.save_groups(cleaned)
        return [_group_dict(g) for g in cleaned]

    def get_image(self, id: str, name: str) -> dict:
        _, store = self._store(id)
        info = store.info(name)
        return {
            "name": info.name,
            "width": info.width,
            "height": info.height,
            "labels": _labels_dict(info.labels),
        }

    def save_image(self, id: str, name: str, labels: ImageLabels) -> dict:
        _, store = self._store(id)
        valid_groups = {g.id for g in store.groups()}
        validated_boxes = _validate_boxes(labels.boxes, valid_groups)
        saved = store.save_labels(
            name,
            ImageLabels(boxes=validated_boxes, done=bool(labels.done), revision=labels.revision),
        )
        return _labels_dict(saved)

    def named_boxes(self, id: str, boxes: list) -> tuple[Box, ...]:
        """Turns what an agent sends ({group name, x, y, w, h}) into checked boxes."""
        _, store = self._store(id)
        groups = {g.name.casefold(): g.id for g in store.groups()}
        out = []
        for b in boxes:
            try:
                name, sides = str(b["group"]), [float(b[k]) for k in ("x", "y", "w", "h")]
            except (KeyError, TypeError, ValueError):
                raise InvalidInput("Kutu group, x, y, w, h alanlarını taşımalı.") from None
            if name.casefold() not in groups:
                raise InvalidInput(f"“{name}” adında bir grup yok.")
            out.append(Box(uuid.uuid4().hex[:12], groups[name.casefold()], *sides))
        return _validate_boxes(out, set(groups.values()))

    def add_named_boxes(self, id: str, name: str, boxes: list) -> dict:
        """Adds boxes next to the existing ones, even if the user is saving the same image."""
        fresh = self.named_boxes(id, boxes)
        _, store = self._store(id)
        for attempt in range(3):
            now = store.labels(name)
            try:
                return self.save_image(id, name, ImageLabels((*now.boxes, *fresh), now.done, now.revision))
            except Conflict:
                if attempt == 2:
                    raise
        raise AssertionError

    def get_file(self, id: str, name: str) -> Path:
        _, store = self._store(id)
        return store.file(name)

    def upload(self, id: str, files: Iterable[tuple[str, bytes]]) -> list[dict]:
        _, store = self._store(id)
        items = list(files)
        if not items:
            raise InvalidInput("Yüklenecek dosya seçilmedi.")
        return [{"name": store.add(filename, data)} for filename, data in items]

    def videos(self, id: str) -> list[dict]:
        """Videos the images seem to come from, judged by their names."""
        out: dict[str, dict] = {}
        for item in self.list_images(id):
            video = frame_of(item["name"]).video
            row = out.setdefault(video, {"video": video, "images": 0, "usable": 0})
            row["images"] += 1
            row["usable"] += bool(item["done"] or item["boxes"])
        return list(out.values())

    def exports(self, id: str) -> list[dict]:
        """Earlier exports, newest first. Ones made before exports had names sit directly under the format."""
        root = Path(self._store(id)[0]["path"]) / _EXPORT_DIR
        found = []
        for fmt in self._exporters:
            for folder in [root / fmt, *root.glob(f"*/{fmt}")]:
                if not (folder / "images").is_dir() or folder.parent.name.startswith("."):
                    continue
                found.append(
                    {
                        "name": "" if folder.parent == root else folder.parent.name,
                        "format": fmt,
                        "folder": str(folder),
                        "images": sum(1 for f in (folder / "images").rglob("*") if f.is_file()),
                        "made": folder.stat().st_mtime,
                    }
                )
        return sorted(found, key=lambda e: -e["made"])

    def export(self, id: str, fmt: str, name: str, by: SplitBy = "none", share: float = 0.2) -> dict:
        exporter = self._exporters.get(fmt)
        if exporter is None:
            raise InvalidInput("Desteklenmeyen dışa aktarma biçimi.")
        row, store = self._store(id)
        name = _export_name(name, set(self._exporters))
        target = Path(row["path"]) / _EXPORT_DIR / name / exporter.format
        if target.exists():
            raise Conflict(f"“{name}” adında bir {fmt.upper()} çıktısı zaten var. Eskisi korunuyor, başka bir isim ver.")
        if not 0 < share < 1:
            raise InvalidInput("Doğrulama payı 0 ile 100 arasında olmalı.")
        names = {g.id: g.name for g in store.groups()}
        usable = {n: lbl for n in store.names() if (lbl := store.labels(n)).usable}
        val, notes = choose_validation(
            {n: {names.get(b.group_id, "?") for b in lbl.boxes} for n, lbl in usable.items()}, by, share
        )
        written = exporter.export(store, target, val)
        files = [f.stat() for f in (target / "images").rglob("*") if f.is_file()]
        # Google Drive cannot share files and reports 0 links instead of 1.
        extra = sum(f.st_size for f in files if f.st_nlink <= 1)
        return {"folder": str(target), "images": written, "val": len(val), "notes": notes, "extra_bytes": extra}

    # internals

    def _store(self, id: str) -> tuple[dict, ImageStore]:
        row = self._repo.get(id)
        return row, self._open_store(row)

    def _open_store(self, row: dict) -> ImageStore:
        root = Path(row["path"])
        if not root.is_dir():
            raise NotFound("Proje klasörü bulunamadı.")
        # One store per folder, so its lock really covers every request.
        with self._lock:
            if root not in self._stores:
                self._stores[root] = self._store_factory(root)
            return self._stores[root]


def _export_name(name: str, formats: set[str]) -> str:
    """The name becomes a folder, so it has to be one Windows accepts."""
    clean = name.strip()
    if not clean:
        raise InvalidInput("Dışa aktarmaya bir isim ver.")
    if len(clean) > 80 or re.search(r'[<>:"/\\|?*\x00-\x1f]', clean) or clean[0] == "." or clean[-1] == ".":
        raise InvalidInput('İsimde < > : " / \\ | ? * olamaz, nokta ile başlayıp bitemez ve 80 karakteri geçemez.')
    if clean.casefold() in formats or _RESERVED.fullmatch(clean):
        raise InvalidInput(f"“{clean}” klasör adı olarak kullanılamıyor, başka bir isim ver.")
    return clean


def _validate_groups(groups: list[Group]) -> list[Group]:
    seen: set[str] = set()
    names: set[str] = set()
    keys: set[str] = set()
    cleaned: list[Group] = []
    for g in groups:
        gid = g.id.strip()
        name = g.name.strip()
        color = g.color.strip()
        if not gid:
            raise InvalidInput("Grup kimliği boş olamaz.")
        if gid in seen:
            raise InvalidInput("Grup kimlikleri benzersiz olmalı.")
        if not name:
            raise InvalidInput("Grup adı boş olamaz.")
        if name.casefold() in names:
            raise InvalidInput(f"“{name}” adında bir grup zaten var.")
        if not _COLOR_RE.fullmatch(color):
            raise InvalidInput("Grup rengi #rrggbb biçiminde olmalı.")
        if g.key and (len(g.key) != 1 or not g.key.isalnum()):
            raise InvalidInput("Kısayol tek bir harf ya da rakam olmalı.")
        if g.key in keys:
            raise InvalidInput(f"“{g.key}” tuşu başka bir grupta kullanılıyor.")
        if any(v is not None and not _MIN_BOX_SIZE <= v <= 1 for v in (g.w, g.h)):
            raise InvalidInput("Hazır kutu boyutu görselin %100'ünü aşamaz.")
        if g.key:
            keys.add(g.key)
        seen.add(gid)
        names.add(name.casefold())
        cleaned.append(Group(gid, name, color, g.key, g.w, g.h))
    return cleaned


def _validate_boxes(boxes: Iterable[Box], valid_groups: set[str]) -> tuple[Box, ...]:
    seen_ids: set[str] = set()
    out: list[Box] = []
    for b in boxes:
        bid = b.id.strip()
        if not bid:
            raise InvalidInput("Kutu kimliği boş olamaz.")
        if bid in seen_ids:
            raise InvalidInput("Kutu kimlikleri benzersiz olmalı.")
        if b.group_id not in valid_groups:
            raise InvalidInput("Kutu geçersiz bir gruba bağlı.")
        if not all(math.isfinite(v) for v in (b.x, b.y, b.w, b.h)):
            raise InvalidInput("Kutu koordinatları geçersiz.")
        if b.x < 0.0 or b.y < 0.0 or b.x > 1.0 or b.y > 1.0:
            raise InvalidInput("Kutu koordinatları 0 ile 1 arasında olmalı.")
        if b.w < _MIN_BOX_SIZE or b.h < _MIN_BOX_SIZE:
            raise InvalidInput("Kutu boyutu çok küçük.")
        if b.x + b.w > 1.0 + _EDGE_EPS or b.y + b.h > 1.0 + _EDGE_EPS:
            raise InvalidInput("Kutu görüntü sınırlarının dışına taşamaz.")
        w = min(b.w, 1.0 - b.x)
        h = min(b.h, 1.0 - b.y)
        seen_ids.add(bid)
        out.append(Box(id=bid, group_id=b.group_id, x=b.x, y=b.y, w=w, h=h))
    return tuple(out)


def _group_dict(g: Group) -> dict:
    return asdict(g)


def _labels_dict(labels: ImageLabels) -> dict:
    return {
        "boxes": [
            {
                "id": b.id,
                "group_id": b.group_id,
                "x": b.x,
                "y": b.y,
                "w": b.w,
                "h": b.h,
            }
            for b in labels.boxes
        ],
        "done": labels.done,
        "revision": labels.revision,
    }
