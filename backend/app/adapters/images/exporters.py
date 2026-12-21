import json
import os
import shutil
import time
import uuid
from pathlib import Path, PurePosixPath

from PIL import Image, ImageOps

from app.domain.errors import FileBusy, InvalidInput
from app.domain.images import Group, ImageLabels
from app.ports.images import ImageStore

_EXIF_ORIENTATION_TAG = 274
_ORIENTATIONS_TO_FIX = frozenset({2, 3, 4, 5, 6, 7, 8})
_EXIF_FORMATS = frozenset({"JPEG", "WEBP", "PNG"})


class YoloExporter:
    format = "yolo"

    def export(self, store: ImageStore, target: Path, val: frozenset[str] = frozenset()) -> int:
        groups = store.groups()
        group_index = {g.id: i for i, g in enumerate(groups)}
        selected = _selected_images(store)

        staging = _create_staging(target)
        try:
            images_dir = staging / "images"
            labels_dir = staging / "labels"
            images_dir.mkdir(parents=True, exist_ok=True)
            labels_dir.mkdir(parents=True, exist_ok=True)

            taken: set[str] = set()
            for name, labels in selected:
                part = "" if not val else "val" if name in val else "train"
                out = str(PurePosixPath(part, _unique_stem(name, taken)))
                _export_image(store.file(name), images_dir / out)
                label_file = (labels_dir / out).with_suffix(".txt")
                label_file.parent.mkdir(parents=True, exist_ok=True)
                lines: list[str] = []
                for b in labels.boxes:
                    cls_id = group_index.get(b.group_id)
                    if cls_id is None:
                        raise InvalidInput(f"Bilinmeyen grup kimliği: {b.group_id}")
                    cx = b.x + b.w / 2.0
                    cy = b.y + b.h / 2.0
                    lines.append(f"{cls_id} {cx:.6f} {cy:.6f} {b.w:.6f} {b.h:.6f}")
                text = ("\n".join(lines) + "\n") if lines else ""
                label_file.write_text(text, encoding="utf-8")

            (staging / "data.yaml").write_text(_build_yaml(groups, bool(val)), encoding="utf-8")
            _commit_staging(staging, target)
            return len(selected)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise


class CocoExporter:
    format = "coco"

    def export(self, store: ImageStore, target: Path, val: frozenset[str] = frozenset()) -> int:
        groups = store.groups()
        cat_index = {g.id: i + 1 for i, g in enumerate(groups)}
        selected = _selected_images(store)

        staging = _create_staging(target)
        try:
            images_dir = staging / "images"
            images_dir.mkdir(parents=True, exist_ok=True)

            coco_images: list[dict] = []
            coco_annotations: list[dict] = []
            ann_id = 1

            for img_id, (name, labels) in enumerate(selected, start=1):
                width, height = _export_image(store.file(name), images_dir / name)
                coco_images.append(
                    {
                        "id": img_id,
                        "file_name": name,
                        "width": width,
                        "height": height,
                    }
                )
                for b in labels.boxes:
                    cat_id = cat_index.get(b.group_id)
                    if cat_id is None:
                        raise InvalidInput(f"Bilinmeyen grup kimliği: {b.group_id}")
                    x = b.x * width
                    y = b.y * height
                    w = b.w * width
                    h = b.h * height
                    coco_annotations.append(
                        {
                            "id": ann_id,
                            "image_id": img_id,
                            "category_id": cat_id,
                            "bbox": [x, y, w, h],
                            "area": w * h,
                            "iscrowd": 0,
                        }
                    )
                    ann_id += 1

            categories = [{"id": i + 1, "name": g.name, "supercategory": ""} for i, g in enumerate(groups)]
            held = {i["id"] for i in coco_images if i["file_name"] in val}
            parts = {"annotations": None} if not val else {"train": False, "val": True}
            for part, in_val in parts.items():
                payload = {
                    "images": [i for i in coco_images if in_val is None or (i["id"] in held) == in_val],
                    "annotations": [
                        a for a in coco_annotations if in_val is None or (a["image_id"] in held) == in_val
                    ],
                    "categories": categories,
                }
                (staging / f"{part}.json").write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            _commit_staging(staging, target)
            return len(selected)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise


def _unique_stem(name: str, taken: set[str]) -> str:
    """YOLO pairs files by stem, so a.jpg and a.png must not share one label file."""
    path = PurePosixPath(name)
    out, n = path, 2
    while str(out.with_suffix("")).casefold() in taken:
        out = path.with_name(f"{path.stem}-{n}{path.suffix}")
        n += 1
    taken.add(str(out.with_suffix("")).casefold())
    return str(out)


def _selected_images(store: ImageStore) -> list[tuple[str, ImageLabels]]:
    out: list[tuple[str, ImageLabels]] = []
    for name in store.names():
        labels = store.labels(name)
        if labels.usable:
            out.append((name, labels))
    return out


def _export_image(src: Path, dst: Path) -> tuple[int, int]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    with Image.open(src) as img:
        try:
            orientation = img.getexif().get(_EXIF_ORIENTATION_TAG, 1)
        except (OSError, ValueError):
            orientation = 1
        if orientation in _ORIENTATIONS_TO_FIX:
            upright = ImageOps.exif_transpose(img)
            try:
                size = upright.size
                fmt = img.format
                save_kwargs: dict[str, object] = {}
                if fmt == "JPEG":
                    save_kwargs["quality"] = 95
                if fmt in _EXIF_FORMATS:
                    exif = upright.getexif()
                    if exif:
                        exif[_EXIF_ORIENTATION_TAG] = 1
                        save_kwargs["exif"] = exif.tobytes()
                upright.save(dst, format=fmt, **save_kwargs)
                return size
            finally:
                if upright is not img:
                    upright.close()
        size = img.size
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)
    return size


def _build_yaml(groups: list[Group], split: bool) -> str:
    # No "path": Ultralytics then resolves the folders next to this file.
    if split:
        lines = ["train: images/train", "val: images/val"]
    else:
        lines = [
            "# val, train ile aynı klasör. Gerçek başarıyı ölçmek için ayrı bir doğrulama seti ver.",
            "train: images",
            "val: images",
        ]
    if groups:
        lines.append("names:")
        for idx, g in enumerate(groups):
            lines.append(f"  {idx}: {json.dumps(g.name, ensure_ascii=False)}")
    else:
        lines.append("names: {}")
    return "\n".join(lines) + "\n"


def _create_staging(target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.parent / f".{target.name}.tmp-{uuid.uuid4().hex[:8]}"
    staging.mkdir(parents=True, exist_ok=False)
    return staging


def _commit_staging(staging: Path, target: Path) -> None:
    backup: Path | None = None
    try:
        if target.exists():
            backup = target.parent / f".{target.name}.old-{uuid.uuid4().hex[:8]}"
            _rename_with_retry(target, backup)
        try:
            _rename_with_retry(staging, target)
        except BaseException:
            if backup is not None and backup.exists() and not target.exists():
                _rename_with_retry(backup, target)
            raise
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        if backup is not None and backup.exists():
            if backup.is_dir():
                shutil.rmtree(backup, ignore_errors=True)
            else:
                backup.unlink(missing_ok=True)


def _rename_with_retry(src: Path, dst: Path) -> None:
    for attempt in range(8):
        try:
            os.rename(src, dst)
            return
        except OSError as e:
            if getattr(e, "winerror", None) not in (5, 32):
                raise
            if attempt == 7:
                raise FileBusy("Dışa aktarma klasörü başka bir program tarafından kullanılıyor.") from e
            time.sleep(0.05 * (attempt + 1))
