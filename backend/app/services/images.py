import math
import re
import threading
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Protocol

from app.domain.errors import AppError, Conflict, InvalidInput, NotFound
from app.domain.images import Box, Group, ImageLabels
from app.ports.images import ImageStore, LabelExporter

_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_MIN_BOX_SIZE = 1e-5  # a distant drone in a large photo is only a few pixels
_EDGE_EPS = 1e-6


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

    def check_boxes(self, id: str, boxes: Iterable[Box]) -> None:
        _, store = self._store(id)
        _validate_boxes(boxes, {g.id for g in store.groups()})

    def get_file(self, id: str, name: str) -> Path:
        _, store = self._store(id)
        return store.file(name)

    def upload(self, id: str, files: Iterable[tuple[str, bytes]]) -> list[dict]:
        _, store = self._store(id)
        items = list(files)
        if not items:
            raise InvalidInput("Yüklenecek dosya seçilmedi.")
        return [{"name": store.add(filename, data)} for filename, data in items]

    def export(self, id: str, fmt: str) -> dict:
        exporter = self._exporters.get(fmt)
        if exporter is None:
            raise InvalidInput("Desteklenmeyen dışa aktarma biçimi.")
        row, store = self._store(id)
        target = Path(row["path"]) / "disa-aktarim" / exporter.format
        written = exporter.export(store, target)
        return {"folder": str(target), "images": written}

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


def _validate_groups(groups: list[Group]) -> list[Group]:
    seen: set[str] = set()
    names: set[str] = set()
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
        seen.add(gid)
        names.add(name.casefold())
        cleaned.append(Group(id=gid, name=name, color=color))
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
    return {"id": g.id, "name": g.name, "color": g.color}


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
