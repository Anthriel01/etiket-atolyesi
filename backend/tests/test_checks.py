import wave
from pathlib import Path

from app.adapters.audio.length import length
from app.adapters.images.folder_store import FolderImageStore
from app.domain.audio import AudioRecord
from app.domain.images import Box, Group, ImageLabels
from app.services.audio_checks import check_audio
from app.services.image_checks import check_images
from app.services.images import ImageService
from PIL import Image


def audio(*texts, seconds=None):
    records = [AudioRecord(str(i), f"k{i}", t, seconds) for i, t in enumerate(texts)]
    return {f["id"]: [(i["key"], i["detail"]) for i in f["items"]] for f in check_audio(records, length, None)}


def test_clean_turkish_raises_nothing():
    assert audio("Araba Galatasaray'a geldiğinde Avni, “dur” dedi… Rüzgâr mı? Evet; çok çok güzel!") == {}


def test_text_problems():
    out = audio("  ", "gel gel gel buraya", "bir iki bir iki bir iki", "fiyat 1.250 lira", "Max geldi", "ne � oldu €", "ev  güzel", "dur .")
    assert [k for k, _ in out["empty"]] == ["0"]
    assert [k for k, _ in out["loop"]] == ["1", "2"]
    assert "bir iki" in out["loop"][1][1]
    assert out["digit"] == [("3", "1.250")]
    assert out["foreign"] == [("4", "Max")]
    assert out["symbol"] == [("5", "�, €")]
    assert [k for k, _ in out["space"]] == ["6", "7"]


def test_speed_is_judged_against_the_source_itself():
    slow = [AudioRecord(str(i), "", "a" * 60, 10) for i in range(30)]  # 6 letters a second is normal here
    odd = [AudioRecord("kısa", "", "a" * 20, 10), AudioRecord("uzun", "", "a" * 120, 10)]
    found = check_audio(slow + odd, length, None)
    assert [i["key"] for f in found if f["id"] == "speed" for i in f["items"]] == ["kısa", "uzun"]


def test_length_from_headers(tmp_path):
    path = tmp_path / "a.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0" * 4 * 12000)
    assert length(path) == 1.5
    flac = tmp_path / "a.flac"
    flac.write_bytes(b"fLaC" + b"\0" * 14 + ((16000 << 44) | (1 << 41) | (15 << 36) | 40000).to_bytes(8))
    assert length(flac) == 2.5
    (tmp_path / "b.wav").write_bytes(b"bozuk")
    assert length(tmp_path / "b.wav") is None


def test_image_problems(tmp_path):
    class OneProject:
        def get(self, id):
            return {"id": "p", "path": str(tmp_path), "label": "x"}

    for n in "abc":
        Image.new("RGB", (100, 100)).save(tmp_path / f"{n}.jpg")
    (tmp_path / "d.jpg").write_bytes(b"bozuk")
    s = ImageService(OneProject(), FolderImageStore, [])
    s.save_groups("p", [Group("g", "drone", "#ff0000"), Group("r", "roket", "#00ff00")])
    s.save_image("p", "a.jpg", ImageLabels((Box("1", "g", 0.1, 0.1, 0.2, 0.2), Box("2", "r", 0.1, 0.1, 0.2, 0.21)), True))
    s.save_image("p", "b.jpg", ImageLabels((Box("1", "g", 0.1, 0.1, 0.02, 0.2), Box("2", "g", 0, 0, 1, 1))))
    out = {f["id"]: [(i["key"], i["detail"]) for i in f["items"]] for f in check_images(s, "p")}
    assert out["double"] == [("a.jpg", "drone ve roket")]
    assert out["tiny"] == [("b.jpg", "drone, 2 × 20 piksel")]
    assert out["huge"] == [("b.jpg", "drone")]
    assert out["open"] == [("b.jpg", "2 kutu")]
    assert [k for k, _ in out["unread"]] == ["d.jpg"]
