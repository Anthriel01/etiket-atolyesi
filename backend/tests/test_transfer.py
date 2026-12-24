import time
import zipfile
from pathlib import Path

import pytest

from app.adapters.drives import google_drives, home_of
from app.domain.errors import Conflict, InvalidInput, NotFound
from app.services import transfer
from app.services.files import FileBrowser
from app.services.transfer import TransferService


def finish(service: TransferService, job: dict) -> dict:
    for _ in range(500):
        now = service.job(job["id"])
        if now["state"] != "running":
            return now
        time.sleep(0.01)
    raise AssertionError("bitmedi")


@pytest.fixture
def place(tmp_path):
    inbox = {"ses": tmp_path / "veri/ses", "gorsel": tmp_path / "veri/gorsel"}
    for p in inbox.values():
        p.mkdir(parents=True)
    drive = tmp_path / "G" / "Drive'ım"
    drive.mkdir(parents=True)
    return TransferService(inbox), drive, inbox


def photos(root: Path) -> Path:
    for name, data in {
        "a.jpg": b"a" * 3000, "alt/b.jpg": b"b", ".etiket/kutular/a.jpg.json": b"{}",
        "disa-aktarim/x/yolo/data.yaml": b"x", "not.gdoc": b"{}", "desktop.ini": b"x",
    }.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    return root


def exported(root: Path) -> Path:
    folder = root / "disa-aktarim" / "set 1" / "yolo"
    (folder / "images").mkdir(parents=True)
    (folder / "images" / "çok güzel.jpg").write_bytes(b"resim" * 1000)
    (folder / "data.yaml").write_text("train: images")
    return folder


def test_pull_brings_photos_and_labels_and_continues(place):
    service, drive, inbox = place
    source = photos(drive / "ucus")
    job = finish(service, service.pull(str(source), "gorsel"))
    assert job["state"] == "done"
    here = inbox["gorsel"] / "ucus"
    assert Path(job["path"]) == here
    got = {p.relative_to(here).as_posix() for p in here.rglob("*") if p.is_file()}
    assert got == {"a.jpg", "alt/b.jpg", ".etiket/kutular/a.jpg.json", ".etiket-kaynak"}
    # The user labels locally, new photos arrive on Drive, one file went missing here.
    (here / ".etiket/kutular/a.jpg.json").write_text("benim")
    (here / "a.jpg").unlink()
    (source / "c.jpg").write_bytes(b"c")
    again = finish(service, service.pull(str(source), "gorsel"))
    assert (again["path"], again["kept"], again["done"]) == (job["path"], 2, 3001)
    assert (here / ".etiket/kutular/a.jpg.json").read_text() == "benim"


def test_two_folders_with_one_name_stay_apart(place):
    service, drive, inbox = place
    for parent in ("x", "y"):
        photos(drive / parent / "ucus")
        finish(service, service.pull(str(drive / parent / "ucus"), "gorsel"))
    assert sorted(p.name for p in inbox["gorsel"].iterdir()) == ["ucus", "ucus-2"]


def test_pulling_a_table_brings_its_audio(place):
    service, drive, _ = place
    (drive / "set").mkdir()
    (drive / "set" / "meta.csv").write_text("file_name,text")
    (drive / "set" / "a.wav").write_bytes(b"x")
    job = finish(service, service.pull(str(drive / "set" / "meta.csv"), "ses"))
    path = Path(job["path"])
    assert path.name == "meta.csv" and (path.parent / "a.wav").exists()


def test_send_as_zip_and_as_folder(place, tmp_path):
    service, drive, _ = place
    folder = exported(tmp_path / "proje")
    job = finish(service, service.send(folder, "set 1", str(drive / "setler"), True))
    assert job["state"] == "done" and job["done"] == job["total"] > 0
    with zipfile.ZipFile(job["path"]) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == {"set 1/data.yaml", "set 1/images/çok güzel.jpg"}
    job = finish(service, service.send(folder, "set 1", str(drive / "setler"), False))
    assert (Path(job["path"]) / "images" / "çok güzel.jpg").read_bytes() == b"resim" * 1000
    assert sorted(p.name for p in (drive / "setler").iterdir()) == ["set 1", "set 1-yolo.zip"]
    for packed in (True, False):
        with pytest.raises(Conflict):
            service.send(folder, "set 1", str(drive / "setler"), packed)


def test_send_refuses_bad_places(place, tmp_path):
    service, drive, _ = place
    folder = exported(tmp_path / "proje")
    with pytest.raises(InvalidInput):
        service.send(folder, "set 1", str(tmp_path / "proje" / "yeni"), False)
    with pytest.raises(NotFound):
        service.send(folder, "set 1", str(drive / "yok" / "yok"), True)
    with pytest.raises(InvalidInput):
        service.send(folder, "set 1", "", True)


def test_failed_or_cancelled_send_leaves_nothing_behind(place, tmp_path, monkeypatch):
    service, drive, _ = place
    folder = exported(tmp_path / "proje")

    def broken(*_):
        raise OSError(5, "Drive koptu")

    monkeypatch.setattr("app.services.transfer._pump", broken)
    for packed in (True, False):
        job = finish(service, service.send(folder, "set 1", str(drive), packed))
        assert job["state"] == "failed" and "Drive koptu" in job["message"]
    monkeypatch.undo()
    real = transfer._pump

    def wait_for_cancel(a, b, job, stop):
        stop.wait(5)
        real(a, b, job, stop)

    monkeypatch.setattr("app.services.transfer._pump", wait_for_cancel)
    job = service.send(folder, "set 1", str(drive), True)
    service.cancel(job["id"])
    assert finish(service, job)["state"] == "cancelled"
    assert list(drive.iterdir()) == []


def test_drive_is_recognised_and_listed_first(tmp_path):
    (tmp_path / "Drive'ım").mkdir()
    home = home_of(tmp_path)
    assert home and home.name == "Drive'ım"
    entry = FileBrowser([tmp_path], lambda: [home]).list("")["entries"][0]
    assert entry["name"].startswith("Google Drive") and entry["path"] == str(home)
    assert isinstance(google_drives(), list)
