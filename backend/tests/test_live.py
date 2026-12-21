import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.adapters.images.folder_store import FolderImageStore
from app.agent.cli import parser, run
from app.agent.client import AtolyeClient
from app.config import Config
from app.domain.errors import Conflict, InvalidInput
from app.domain.images import Group
from app.main import create_app
from app.services.images import ImageService
from app.services.live import LiveService

BOX = {"group": "Drone", "x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2}


class OneProject:
    def __init__(self, path: Path):
        self.row = {"id": "p", "path": str(path), "label": "x"}

    def get(self, id):
        return self.row

    def list(self):
        return [self.row]


@pytest.fixture
def live(tmp_path):
    for i in range(4):
        Image.new("RGB", (40, 20)).save(tmp_path / f"{i}.jpg")
    images = ImageService(OneProject(tmp_path), FolderImageStore, [])
    images.save_groups("p", [Group("g", "drone", "#ff0000")])
    return LiveService(images, pause=0), images


def boxes(images, name):
    return images.get_image("p", name)["labels"]["boxes"]


def test_auto_stops_at_the_limit_and_leaves_review_to_the_user(live):
    service, images = live
    images.add_named_boxes("p", "0.jpg", [BOX])  # already labelled: skipped
    service.start("p", "auto", 2)
    for name in ("1.jpg", "2.jpg"):
        assert service.claim("codex", 0)["name"] == name
        service.place(name, [BOX])
    assert service.claim("codex", 0)["state"] == "finished"
    assert service.state()["labelled"] == ["1.jpg", "2.jpg"]
    assert images.get_image("p", "1.jpg")["labels"]["done"] is False
    assert boxes(images, "3.jpg") == []


def test_step_waits_for_the_user(live):
    service, _ = live
    service.start("p", "step", None)
    service.claim("codex", 0)
    service.place("0.jpg", [])
    assert service.state()["phase"] == "review"
    assert service.claim("codex", 0)["state"] == "wait"
    got = []
    agent = threading.Thread(target=lambda: got.append(service.claim("codex", 5)))
    agent.start()
    service.advance()
    agent.join(3)
    assert got[0]["name"] == "1.jpg"


def test_nothing_is_written_after_stop_or_outside_a_session(live):
    service, images = live
    with pytest.raises(Conflict):
        service.place("0.jpg", [BOX])
    assert service.claim("codex", 0)["state"] == "wait"
    service.start("p", "auto", None)
    service.claim("codex", 0)
    with pytest.raises(Conflict):
        service.place("3.jpg", [BOX])  # not the image it was given
    service.stop()
    with pytest.raises(Conflict):
        service.place("0.jpg", [BOX])
    assert boxes(images, "0.jpg") == boxes(images, "3.jpg") == []


def test_bad_boxes_can_be_corrected(live):
    service, images = live
    service.start("p", "auto", 1)
    service.claim("codex", 0)
    with pytest.raises(InvalidInput):
        service.place("0.jpg", [BOX, BOX | {"group": "kuş"}])
    assert boxes(images, "0.jpg") == []
    assert service.claim("codex", 0)["name"] == "0.jpg"
    service.place("0.jpg", [BOX])
    assert len(boxes(images, "0.jpg")) == 1


def test_command_line_loop(tmp_path, monkeypatch):
    monkeypatch.setenv("ATOLYE_DATA", str(tmp_path / "data"))
    folder = tmp_path / "foto"
    folder.mkdir()
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (3000, 1000)).save(folder / "a.jpg", exif=exif)
    app = create_app(Config(data=tmp_path / "data", drop=tmp_path / "veri", static=tmp_path / "yok"))
    with TestClient(app) as web:
        id = web.post("/api/images/projects", json={"path": str(folder)}).json()["id"]
        web.put(f"/api/images/projects/{id}/groups", json=[{"id": "g", "name": "drone", "color": "#ff0000"}])
        assert web.post("/api/live", json={"project_id": id, "mode": "auto", "limit": 5}).status_code == 200
        agent = AtolyeClient("cli", http=web)
        task = run(parser().parse_args(["live-next", "--wait", "0"]), agent)
        with Image.open(task["view"]) as seen:
            assert seen.height == 1568 and seen.width < 600  # upright and reduced
        with Image.open(run(parser().parse_args(["live-zoom", "0", "0", "0.1", "0.01"]), agent)["view"]) as part:
            assert max(part.size) == 784
        text = "[{'group':'drone','x':0.1,'y':0.1,'w':0.2,'h':0.2}]"
        assert run(parser().parse_args(["live-place", task["name"], text]), agent)["state"] == "finished"
        assert "live_next" in web.get("/api/live/prompt").json()["text"]
