import io
import json
import shutil
from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from PIL import Image

from app.adapters.images.exporters import CocoExporter, YoloExporter
from app.adapters.images.folder_store import FolderImageStore
from app.api.images import build_router
from app.domain.errors import Conflict, FileBusy, InvalidInput, NotFound
from app.domain.images import Box, Group, ImageLabels
from app.services.images import ImageService


class MemoryProjectRepo:
    def __init__(self) -> None:
        self._items: dict[str, dict] = {}
        self._seq = 0

    def list(self) -> list[dict]:
        return list(self._items.values())

    def add(self, path: str, label: str) -> dict:
        self._seq += 1
        row = {"id": f"p{self._seq}", "path": path, "label": label}
        self._items[row["id"]] = row
        return row

    def get(self, id: str) -> dict:
        if id not in self._items:
            raise NotFound("Proje bulunamadı.")
        return self._items[id]

    def remove(self, id: str) -> None:
        self._items.pop(id, None)


def _image_bytes(
    size: tuple[int, int] = (80, 60),
    fmt: str = "PNG",
    color: tuple[int, int, int] = (90, 120, 150),
    orientation: int | None = None,
) -> bytes:
    buf = io.BytesIO()
    with Image.new("RGB", size, color) as img:
        kwargs: dict[str, object] = {}
        if orientation is not None:
            exif = Image.Exif()
            exif[274] = orientation
            kwargs["exif"] = exif.tobytes()
        img.save(buf, format=fmt, **kwargs)
    return buf.getvalue()


def _make_service() -> tuple[MemoryProjectRepo, ImageService]:
    repo = MemoryProjectRepo()
    service = ImageService(
        repo=repo,
        store_factory=FolderImageStore,
        exporters=[YoloExporter(), CocoExporter()],
    )
    return repo, service


def _make_client(service: ImageService) -> TestClient:
    app = FastAPI()

    @app.exception_handler(NotFound)
    def _not_found(_: Request, exc: NotFound):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(Conflict)
    def _conflict(_: Request, exc: Conflict):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(InvalidInput)
    def _invalid(_: Request, exc: InvalidInput):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(FileBusy)
    def _busy(_: Request, exc: FileBusy):
        return JSONResponse(status_code=423, content={"detail": str(exc)})

    app.include_router(build_router(service))
    return TestClient(app)


def test_groups_boxes_and_revision_conflict(tmp_path: Path):
    proj_dir = tmp_path / "proje"
    proj_dir.mkdir()
    (proj_dir / "a.png").write_bytes(_image_bytes((100, 80)))

    _, service = _make_service()
    proj = service.add_project(str(proj_dir), "Deneme")
    pid = proj["id"]

    groups = [Group("g1", "Kedi", "#d8bd6a"), Group("g2", "Köpek", "#8fb58a")]
    saved_groups = service.save_groups(pid, groups)
    assert len(saved_groups) == 2
    assert (proj_dir / ".etiket" / "gruplar.json").is_file()

    box = Box("b1", "g1", 0.1, 0.2, 0.4, 0.3)
    res1 = service.save_image(pid, "a.png", ImageLabels(boxes=(box,), done=True, revision=0))
    assert res1["revision"] == 1
    assert res1["done"] is True
    assert len(res1["boxes"]) == 1
    assert (proj_dir / ".etiket" / "kutular" / "a.png.json").is_file()

    with pytest.raises(Conflict):
        service.save_image(pid, "a.png", ImageLabels(boxes=(box,), done=True, revision=0))

    res2 = service.save_image(pid, "a.png", ImageLabels(boxes=(box,), done=False, revision=1))
    assert res2["revision"] == 2
    assert res2["done"] is False

    # Used group cannot be deleted
    with pytest.raises(Conflict):
        service.save_groups(pid, [Group("g2", "Köpek", "#8fb58a")])

    # Invalid boxes rejected
    with pytest.raises(InvalidInput):
        service.save_image(
            pid,
            "a.png",
            ImageLabels(boxes=(Box("b2", "missing", 0.1, 0.1, 0.2, 0.2),), revision=2),
        )
    with pytest.raises(InvalidInput):
        service.save_image(
            pid,
            "a.png",
            ImageLabels(boxes=(Box("b2", "g1", 0.8, 0.1, 0.5, 0.2),), revision=2),
        )
    with pytest.raises(InvalidInput):
        service.save_image(
            pid,
            "a.png",
            ImageLabels(boxes=(Box("b2", "g1", 0.1, 0.1, 1e-6, 0.2),), revision=2),
        )


def test_path_traversal_and_invalid_upload_rejected(tmp_path: Path):
    outside = tmp_path / "outside.png"
    outside.write_bytes(_image_bytes())
    proj_dir = tmp_path / "proje"
    proj_dir.mkdir()
    store = FolderImageStore(proj_dir)

    for bad in (
        "../outside.png",
        "..\\outside.png",
        str(outside),
        "/etc/passwd.png",
        ".etiket/gruplar.json",
        ".hidden.png",
        "disa-aktarim/yolo/images/a.png",
    ):
        with pytest.raises(InvalidInput):
            store.file(bad)
        with pytest.raises(InvalidInput):
            store.info(bad)
        with pytest.raises(InvalidInput):
            store.labels(bad)

    with pytest.raises(InvalidInput):
        store.add("../escape.png", _image_bytes())
    with pytest.raises(InvalidInput):
        store.add("fake.jpg", b"not-an-image")


def test_natural_sort_exclusions_and_upload_collision(tmp_path: Path):
    proj_dir = tmp_path / "proje"
    (proj_dir / "sub").mkdir(parents=True)
    (proj_dir / ".hidden_dir").mkdir()
    (proj_dir / "disa-aktarim" / "yolo" / "images").mkdir(parents=True)

    raw = _image_bytes()
    (proj_dir / "img10.png").write_bytes(raw)
    (proj_dir / "img2.png").write_bytes(raw)
    (proj_dir / "sub" / "img1.png").write_bytes(raw)
    (proj_dir / ".dot.png").write_bytes(raw)
    (proj_dir / ".hidden_dir" / "skip.png").write_bytes(raw)
    (proj_dir / "disa-aktarim" / "yolo" / "images" / "skip.png").write_bytes(raw)
    (proj_dir / "not_image.txt").write_text("merhaba", encoding="utf-8")

    store = FolderImageStore(proj_dir)
    assert store.names() == ["img2.png", "img10.png", "sub/img1.png"]

    assert store.add("foto.png", raw) == "foto.png"
    assert store.add("foto.png", raw) == "foto-2.png"
    assert store.add("foto.png", raw) == "foto-3.png"


def test_exif_orientation_6_and_yolo_coco_export(tmp_path: Path):
    proj_dir = tmp_path / "proje"
    (proj_dir / "sub").mkdir(parents=True)

    # Raw 100x60 with EXIF orientation 6 -> upright size 60x100
    rotated_bytes = _image_bytes(size=(100, 60), fmt="JPEG", orientation=6)
    (proj_dir / "sub" / "rotated.jpg").write_bytes(rotated_bytes)
    (proj_dir / "neg.png").write_bytes(_image_bytes(size=(80, 40), fmt="PNG"))
    (proj_dir / "skip.png").write_bytes(_image_bytes(size=(50, 50), fmt="PNG"))

    _, service = _make_service()
    pid = service.add_project(str(proj_dir), "EXIF")["id"]

    info = service.get_image(pid, "sub/rotated.jpg")
    assert info["width"] == 60
    assert info["height"] == 100

    group_name = 'Çiçek "gül"'
    service.save_groups(pid, [Group("g1", group_name, "#d8bd6a")])
    service.save_image(
        pid,
        "sub/rotated.jpg",
        ImageLabels(boxes=(Box("b1", "g1", 0.1, 0.2, 0.5, 0.4),), done=True, revision=0),
    )
    service.save_image(pid, "neg.png", ImageLabels(boxes=(), done=True, revision=0))

    # YOLO export
    yolo_res = service.export(pid, "yolo", "ilk")
    yolo_dir = Path(yolo_res["folder"])
    assert yolo_dir == (proj_dir / "disa-aktarim" / "ilk" / "yolo").resolve()
    assert yolo_res["images"] == 2

    exported_rot = yolo_dir / "images" / "sub" / "rotated.jpg"
    assert exported_rot.is_file()
    with Image.open(exported_rot) as img:
        assert img.size == (60, 100)
        assert img.getexif().get(274, 1) == 1

    assert not (yolo_dir / "images" / "skip.png").exists()
    assert (yolo_dir / "labels" / "neg.txt").read_text(encoding="utf-8") == ""

    yolo_line = (yolo_dir / "labels" / "sub" / "rotated.txt").read_text(encoding="utf-8").strip()
    parts = yolo_line.split()
    assert parts[0] == "0"
    assert [float(p) for p in parts[1:]] == pytest.approx([0.35, 0.4, 0.5, 0.4])

    yaml_text = (yolo_dir / "data.yaml").read_text(encoding="utf-8")
    assert '0: "Çiçek \\"gül\\""' in yaml_text

    # COCO export
    coco_res = service.export(pid, "coco", "ilk")
    coco_dir = Path(coco_res["folder"])
    assert coco_dir == (proj_dir / "disa-aktarim" / "ilk" / "coco").resolve()
    assert coco_res["images"] == 2

    with Image.open(coco_dir / "images" / "sub" / "rotated.jpg") as img:
        assert img.size == (60, 100)
        assert img.getexif().get(274, 1) == 1

    coco = json.loads((coco_dir / "annotations.json").read_text(encoding="utf-8"))
    assert coco["categories"] == [{"id": 1, "name": group_name, "supercategory": ""}]
    assert len(coco["images"]) == 2

    img_by_name = {im["file_name"]: im for im in coco["images"]}
    assert img_by_name["sub/rotated.jpg"]["width"] == 60
    assert img_by_name["sub/rotated.jpg"]["height"] == 100
    assert img_by_name["neg.png"]["width"] == 80
    assert img_by_name["neg.png"]["height"] == 40

    assert len(coco["annotations"]) == 1
    ann = coco["annotations"][0]
    assert ann["image_id"] == img_by_name["sub/rotated.jpg"]["id"]
    assert ann["category_id"] == 1
    assert ann["iscrowd"] == 0
    assert ann["bbox"] == pytest.approx([6.0, 20.0, 30.0, 40.0])
    assert ann["area"] == pytest.approx(1200.0)


def test_reexport_does_not_corrupt_hardlinked_source(tmp_path: Path):
    proj_dir = tmp_path / "proje"
    proj_dir.mkdir()
    src = proj_dir / "a.png"
    original = _image_bytes(size=(64, 48), fmt="PNG", color=(10, 200, 30))
    src.write_bytes(original)

    _, service = _make_service()
    pid = service.add_project(str(proj_dir), "Tekrar")["id"]
    service.save_image(pid, "a.png", ImageLabels(boxes=(), done=True, revision=0))

    r1 = service.export(pid, "yolo", "bir")
    assert r1["images"] == 1
    r2 = service.export(pid, "yolo", "iki")
    assert r2["images"] == 1

    c1 = service.export(pid, "coco", "bir")
    assert c1["images"] == 1
    c2 = service.export(pid, "coco", "iki")
    assert c2["images"] == 1

    assert src.read_bytes() == original
    with Image.open(src) as img:
        assert img.size == (64, 48)

    # A later, emptier export leaves the earlier ones and the source alone
    service.save_image(pid, "a.png", ImageLabels(boxes=(), done=False, revision=1))
    r3 = service.export(pid, "yolo", "üç")
    assert r3["images"] == 0
    assert not (Path(r3["folder"]) / "images" / "a.png").exists()
    assert (Path(r1["folder"]) / "images" / "a.png").read_bytes() == original
    assert src.read_bytes() == original


def test_deleted_project_folder_returns_error_in_list(tmp_path: Path):
    d1 = tmp_path / "p1"
    d2 = tmp_path / "p2"
    d1.mkdir()
    d2.mkdir()
    (d2 / "ok.png").write_bytes(_image_bytes())

    _, service = _make_service()
    p1 = service.add_project(str(d1), "Silinecek")
    p2 = service.add_project(str(d2), "Saglam")
    shutil.rmtree(d1)

    rows = {r["id"]: r for r in service.list_projects()}
    assert set(rows) == {p1["id"], p2["id"]}
    assert rows[p1["id"]]["error"]
    assert rows[p2["id"]]["error"] is None
    assert rows[p2["id"]]["total"] == 1


def test_router_end_to_end(tmp_path: Path):
    _, service = _make_service()
    client = _make_client(service)

    proj_dir = tmp_path / "yeni_proje"
    r = client.post("/api/images/projects", json={"path": str(proj_dir), "label": "Atölye"})
    assert r.status_code == 200
    assert proj_dir.is_dir()
    pid = r.json()["id"]

    # Upload (both `files` and `files[]` field names)
    png = _image_bytes(size=(120, 90), fmt="PNG")
    r = client.post(
        f"/api/images/projects/{pid}/upload",
        files=[("files[]", ("ornek.png", png, "image/png"))],
    )
    assert r.status_code == 200
    assert r.json() == [{"name": "ornek.png"}]

    # Fetch file
    r = client.get(f"/api/images/projects/{pid}/file", params={"name": "ornek.png"})
    assert r.status_code == 200
    assert r.content == png

    # Groups
    r = client.put(
        f"/api/images/projects/{pid}/groups",
        json=[{"id": "g1", "name": "Araç", "color": "#d8bd6a"}],
    )
    assert r.status_code == 200
    assert client.get(f"/api/images/projects/{pid}/groups").json() == [
        {"id": "g1", "name": "Araç", "color": "#d8bd6a", "key": "", "w": None, "h": None}
    ]

    # Get & save image
    r = client.get(f"/api/images/projects/{pid}/image", params={"name": "ornek.png"})
    assert r.status_code == 200
    body = r.json()
    assert body["width"] == 120
    assert body["height"] == 90
    assert body["labels"]["revision"] == 0

    save_payload = {
        "boxes": [{"id": "b1", "group_id": "g1", "x": 0.2, "y": 0.25, "w": 0.3, "h": 0.5}],
        "done": True,
        "revision": 0,
    }
    r = client.put(
        f"/api/images/projects/{pid}/image",
        params={"name": "ornek.png"},
        json=save_payload,
    )
    assert r.status_code == 200
    assert r.json()["revision"] == 1

    # Stale revision -> 409
    r = client.put(
        f"/api/images/projects/{pid}/image",
        params={"name": "ornek.png"},
        json=save_payload,
    )
    assert r.status_code == 409
    assert "detail" in r.json()

    # Deleting used group -> 409
    r = client.put(f"/api/images/projects/{pid}/groups", json=[])
    assert r.status_code == 409

    # List images & projects summary
    assert client.get(f"/api/images/projects/{pid}/images").json() == [
        {"name": "ornek.png", "done": True, "boxes": 1}
    ]
    projects = client.get("/api/images/projects").json()
    assert projects[0]["total"] == 1
    assert projects[0]["done"] == 1
    assert projects[0]["boxes"] == 1

    # Export
    r = client.post(f"/api/images/projects/{pid}/export", json={"format": "yolo", "name": "set"})
    assert r.status_code == 200
    assert r.json()["images"] == 1

    r = client.post(f"/api/images/projects/{pid}/export", json={"format": "coco", "name": "set"})
    assert r.status_code == 200
    assert r.json()["images"] == 1

    # Delete project removes from list only, leaves folder on disk
    r = client.delete(f"/api/images/projects/{pid}")
    assert r.status_code == 204
    assert client.get("/api/images/projects").json() == []
    assert proj_dir.is_dir()


def test_yolo_same_stem_images_keep_their_own_labels(tmp_path: Path) -> None:
    for name in ("a.jpg", "a.png"):
        Image.new("RGB", (10, 10)).save(tmp_path / name)
    store = FolderImageStore(tmp_path)
    store.save_groups([Group("g", "drone", "#ff0000")])
    store.save_labels("a.jpg", ImageLabels((Box("1", "g", 0, 0, 0.5, 0.5),)))
    store.save_labels("a.png", ImageLabels(done=True))
    out = tmp_path / "out"
    assert YoloExporter().export(store, out) == 2
    texts = {p.name: p.read_text() for p in (out / "labels").iterdir()}
    assert texts == {"a.txt": "0 0.250000 0.250000 0.500000 0.500000\n", "a-2.txt": ""}
    assert {p.name for p in (out / "images").iterdir()} == {"a.jpg", "a-2.png"}
    assert "path:" not in (out / "data.yaml").read_text(encoding="utf-8")


def test_group_shortcuts_and_ready_box_size(tmp_path: Path) -> None:
    service = ImageService(MemoryProjectRepo(), FolderImageStore, [])
    pid = service.add_project(str(tmp_path))["id"]
    drone = Group("g1", "drone", "#ff0000", key="d", w=0.05, h=0.02)
    assert service.save_groups(pid, [drone, Group("g2", "roket", "#00ff00")])[0]["key"] == "d"
    again = ImageService(service._repo, FolderImageStore, []).get_groups(pid)
    assert (again[0]["w"], again[0]["h"], again[1]["key"], again[1]["w"]) == (0.05, 0.02, "", None)
    for bad in (Group("g2", "roket", "#00ff00", key="d"), Group("g2", "x", "#00ff00", key="?"), Group("g2", "x", "#00ff00", w=2)):
        with pytest.raises(InvalidInput):
            service.save_groups(pid, [drone, bad])


def test_groups_saved_before_shortcuts_still_open(tmp_path: Path) -> None:
    (tmp_path / ".etiket").mkdir()
    (tmp_path / ".etiket" / "gruplar.json").write_text('[{"id":"g","name":"drone","color":"#ff0000"}]', encoding="utf-8")
    assert FolderImageStore(tmp_path).groups() == [Group("g", "drone", "#ff0000")]


def test_exports_are_named_and_never_lost(tmp_path: Path) -> None:
    for n in ("a.jpg", "b.jpg"):
        Image.new("RGB", (30, 30)).save(tmp_path / n)
    old = tmp_path / "disa-aktarim" / "yolo" / "images"  # made before exports had names
    old.mkdir(parents=True)
    (old / "eski.jpg").write_bytes(b"x")
    _, service = _make_service()
    pid = service.add_project(str(tmp_path))["id"]
    for n in ("a.jpg", "b.jpg"):
        service.save_image(pid, n, ImageLabels(done=True))
    first = service.export(pid, "yolo", " drone seti 1 ")
    folder = Path(first["folder"])
    assert folder == tmp_path.resolve() / "disa-aktarim" / "drone seti 1" / "yolo"
    assert first["extra_bytes"] == 0  # same files under a second name
    kept = (folder / "images" / "a.jpg").read_bytes()

    (tmp_path / "a.jpg").unlink()
    with pytest.raises(Conflict):
        service.export(pid, "yolo", "Drone Seti 1")  # Windows sees the same folder
    assert (folder / "images" / "a.jpg").read_bytes() == kept
    assert service.export(pid, "coco", "drone seti 1")["images"] == 1
    assert service.export(pid, "yolo", "drone seti 2")["images"] == 1
    listed = {(e["name"], e["format"]): e["images"] for e in service.exports(pid)}
    assert listed == {("", "yolo"): 1, ("drone seti 1", "yolo"): 2, ("drone seti 1", "coco"): 1, ("drone seti 2", "yolo"): 1}
    assert [i["name"] for i in service.list_images(pid)] == ["b.jpg"]


@pytest.mark.parametrize("name", ["", "  ", "..", "../kacak", "a/b", "a\\b", "c:x", "yolo", "COCO", "nul", "con.txt", "son.", "x" * 81])
def test_bad_export_names_are_refused(tmp_path: Path, name: str) -> None:
    _, service = _make_service()
    pid = service.add_project(str(tmp_path))["id"]
    with pytest.raises(InvalidInput):
        service.export(pid, "yolo", name)
    assert not (tmp_path / "disa-aktarim").exists()


def test_export_reports_real_copies_where_files_cannot_be_shared(tmp_path: Path, monkeypatch) -> None:
    Image.new("RGB", (30, 30)).save(tmp_path / "a.jpg")
    _, service = _make_service()
    pid = service.add_project(str(tmp_path))["id"]
    service.save_image(pid, "a.jpg", ImageLabels(done=True))

    def refuse(*_):
        raise OSError(1, "Google Drive")

    monkeypatch.setattr("os.link", refuse)
    assert service.export(pid, "yolo", "drive")["extra_bytes"] == (tmp_path / "a.jpg").stat().st_size
