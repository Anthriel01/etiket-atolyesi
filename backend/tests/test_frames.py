import json
from pathlib import Path

import pytest
from PIL import Image

from app.adapters.images.exporters import CocoExporter, YoloExporter
from app.adapters.images.folder_store import FolderImageStore
from app.domain.errors import InvalidInput
from app.domain.frames import frame_of
from app.domain.images import Box, Group, ImageLabels
from app.services.fill import FillService
from app.services.images import ImageService
from app.services.split import choose_validation


class OneProject:
    def __init__(self, path: Path):
        self.row = {"id": "p", "path": str(path), "label": "x"}

    def get(self, id):
        return self.row


def project(root: Path, names: list[str]) -> ImageService:
    for n in names:
        (root / n).parent.mkdir(exist_ok=True)
        Image.new("RGB", (100, 50)).save(root / n)
    service = ImageService(OneProject(root), FolderImageStore, [YoloExporter(), CocoExporter()])
    service.save_groups("p", [Group("d", "drone", "#ff0000"), Group("r", "roket", "#00ff00")])
    return service


def put(service, name, *boxes, done=False):
    made = tuple(Box(str(i), g, x, y, w, w) for i, (g, x, y, w) in enumerate(boxes))
    service.save_image("p", name, ImageLabels(made, done, 0))


def at(service, name):
    return [(b["group_id"], round(b["x"], 4), round(b["w"], 4)) for b in service.get_image("p", name)["labels"]["boxes"]]


@pytest.mark.parametrize(
    ("name", "video", "time"),
    [
        ("ucus_1_00012_00004500ms.jpg", "ucus_1", 4500),
        ("a/ucus_00001_00000000ms.jpg", "a/ucus", 0),
        ("kayit_frame_0042.png", "kayit", 42),
        ("12.jpg", "", 12),
        ("portre.jpg", "portre", None),
    ],
)
def test_names_tell_video_and_time(name, video, time):
    f = frame_of(name)
    assert (f.video, f.time) == (video, time)


def names(video, *ms):
    return [f"{video}_{i:05d}_{t:08d}ms.jpg" for i, t in enumerate(ms, 1)]


def test_fill_follows_real_time_and_pairs_the_nearest(tmp_path):
    a = names("ucus", 0, 1000, 4000)
    other = names("baska", 0)
    s = project(tmp_path, a + other)
    put(s, a[0], ("d", 0.1, 0.1, 0.1), ("d", 0.8, 0.1, 0.1), ("r", 0.5, 0.5, 0.1))
    put(s, a[2], ("d", 0.7, 0.1, 0.1), ("d", 0.5, 0.1, 0.2))
    out = FillService(s).fill("p", a[2])
    assert [i["name"] for i in out["images"]] == [a[1]]
    assert (out["objects"], out["unmatched"]) == (2, 1)
    # 1000 of 4000 ms is a quarter of the way, not half
    assert sorted(at(s, a[1])) == [("d", 0.2, 0.125), ("d", 0.775, 0.1)]
    assert s.get_image("p", a[1])["labels"]["done"] is False
    assert at(s, other[0]) == []


def test_fill_refuses_when_it_would_guess(tmp_path):
    a = names("ucus", 0, 1000, 2000, 3000)
    s = project(tmp_path, a)
    fill = FillService(s)
    with pytest.raises(InvalidInput):  # nothing on this frame
        fill.fill("p", a[3])
    put(s, a[3], ("d", 0.1, 0.1, 0.1))
    with pytest.raises(InvalidInput):  # no earlier labelled frame
        fill.fill("p", a[3])
    put(s, a[0], ("d", 0.1, 0.1, 0.1))
    put(s, a[1], done=True)  # the user said: nothing here
    with pytest.raises(InvalidInput):
        fill.fill("p", a[3])
    assert at(s, a[2]) == []


def test_split_keeps_videos_whole_and_every_group_in_training():
    groups = {f"{v}_{i}.jpg": {"drone"} for v, n in (("a", 10), ("b", 6), ("c", 4)) for i in range(n)}
    groups["c_0.jpg"] = {"drone", "roket"}  # only c has a rocket, so c must stay in training
    val, notes = choose_validation(groups, "video", 0.2)
    assert {frame_of(n).video for n in val} == {"b"}
    assert any("roket" in n for n in notes)
    assert choose_validation({"a_1.jpg": {"x"}, "a_2.jpg": {"x"}}, "video", 0.2)[0] == frozenset()
    mixed, _ = choose_validation(groups, "mixed", 0.2)
    assert len(mixed) == 4
    assert mixed == choose_validation(groups, "mixed", 0.2)[0]


def test_split_export(tmp_path):
    a, b = names("a", 0, 1, 2, 3), names("b", 0)
    s = project(tmp_path, a + b)
    for n in a + b:
        put(s, n, ("d", 0.1, 0.1, 0.1))
    yolo = s.export("p", "yolo", "set", "video", 0.2)
    root = Path(yolo["folder"])
    assert (yolo["images"], yolo["val"], yolo["notes"]) == (5, 1, [])
    assert [p.name for p in (root / "images/val").iterdir()] == b
    assert len(list((root / "labels/train").iterdir())) == 4
    assert "val: images/val" in (root / "data.yaml").read_text(encoding="utf-8")
    coco = Path(s.export("p", "coco", "set", "video", 0.2)["folder"])
    val = json.loads((coco / "val.json").read_text(encoding="utf-8"))
    assert [i["file_name"] for i in val["images"]] == b
    assert len(val["annotations"]) == 1
    assert len(json.loads((coco / "train.json").read_text(encoding="utf-8"))["images"]) == 4
    assert s.videos("p") == [{"video": "a", "images": 4, "usable": 4}, {"video": "b", "images": 1, "usable": 1}]
