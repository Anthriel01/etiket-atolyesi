"""The whole app over HTTP: real files, real database, agents included."""

import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.agent.cli import parser, run
from app.agent.client import AtolyeClient
from app.config import Config
from app.main import create_app


def tone(path: Path, seconds: float = 0.5) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x20\x00\xe0" * int(4000 * seconds))


@pytest.fixture
def web(tmp_path):
    app = create_app(Config(data=tmp_path / "data", drop=tmp_path / "veri", static=tmp_path / "yok"))
    with TestClient(app) as client:
        yield client


@pytest.fixture
def source(web, tmp_path):
    folder = tmp_path / "ses"
    tone(folder / "bir.wav")
    (folder / "bir.txt").write_text("çok güzel bi gün\n", encoding="utf-8")
    found = web.post("/api/audio/probe", json={"path": str(folder)}).json()
    body = {k: found[0][k] for k in ("kind", "path", "text_field", "label")}
    return web.post("/api/audio/sources", json=body).json()["id"], folder


def test_edit_reaches_the_file(web, source):
    id, folder = source
    item = web.get(f"/api/audio/sources/{id}/records").json()["items"][0]
    at = {"key": item["key"]}
    body = {"text": "çok güzel bir gün", "expected": "çok güzel bi gün", "status": "done"}
    r = web.put(f"/api/audio/sources/{id}/record", params=at, json=body)
    assert r.status_code == 200, r.text
    assert (folder / "bir.txt").read_text(encoding="utf-8") == "çok güzel bir gün\n"
    assert web.put(f"/api/audio/sources/{id}/record", params=at, json=body | {"text": "x"}).status_code == 409


def test_audio_supports_seeking_and_peaks(web, source):
    id, _ = source
    at = {"key": web.get(f"/api/audio/sources/{id}/records").json()["items"][0]["key"]}
    part = web.get(f"/api/audio/sources/{id}/audio", params=at, headers={"Range": "bytes=0-3"})
    assert (part.status_code, part.content) == (206, b"RIFF")
    peaks = web.get(f"/api/audio/sources/{id}/peaks", params=at).json()
    assert peaks["duration"] == pytest.approx(0.5, abs=0.01)
    assert max(peaks["peaks"]) == 1


def test_agent_only_suggests_until_accepted(web, source):
    id, folder = source
    agent = AtolyeClient("deneme", http=web)
    key = agent.audio_records(id)["items"][0]["key"]
    args = parser().parse_args(["suggest-text", id, key, "çok güzel bir gün", "--note", "bi -> bir"])
    s = run(args, agent)
    assert (folder / "bir.txt").read_text(encoding="utf-8") == "çok güzel bi gün\n"
    assert [x["id"] for x in web.get("/api/suggestions").json()] == [s["id"]]
    assert web.post(f"/api/suggestions/{s['id']}/accept").status_code == 200
    assert (folder / "bir.txt").read_text(encoding="utf-8") == "çok güzel bir gün\n"
    assert web.get("/api/suggestions").json() == []
    assert web.post(f"/api/suggestions/{s['id']}/accept").status_code == 409


def test_stale_suggestion_cannot_undo_the_user(web, source):
    id, folder = source
    agent = AtolyeClient(http=web)
    key = agent.audio_records(id)["items"][0]["key"]
    s = agent.suggest_transcript(id, key, "ajanın metni")
    web.put(f"/api/audio/sources/{id}/record", params={"key": key},
            json={"text": "benim metnim", "expected": "çok güzel bi gün"})
    assert web.post(f"/api/suggestions/{s['id']}/accept").status_code == 409
    assert (folder / "bir.txt").read_text(encoding="utf-8") == "benim metnim\n"


def test_suggested_boxes_are_added(web, tmp_path):
    folder = tmp_path / "foto"
    folder.mkdir()
    Image.new("RGB", (40, 20)).save(folder / "a.jpg")
    id = web.post("/api/images/projects", json={"path": str(folder), "label": ""}).json()["id"]
    web.put(f"/api/images/projects/{id}/groups", json=[{"id": "g1", "name": "Drone", "color": "#ff8800"}])
    agent = AtolyeClient(http=web)
    with pytest.raises(RuntimeError, match="roket"):
        agent.suggest_boxes(id, "a.jpg", [{"group": "roket", "x": 0, "y": 0, "w": 0.5, "h": 0.5}])
    s = agent.suggest_boxes(id, "a.jpg", [{"group": "drone", "x": 0.1, "y": 0.1, "w": 0.5, "h": 0.5}])
    assert agent.image(id, "a.jpg")["labels"]["boxes"] == []
    assert web.post(f"/api/suggestions/{s['id']}/accept").status_code == 200
    assert agent.image(id, "a.jpg")["labels"]["boxes"][0]["group_id"] == "g1"


@pytest.mark.parametrize(
    "headers",
    [{"Origin": "https://kotu.example"}, {"Host": "kotu.example"}, {"Sec-Fetch-Site": "cross-site"}],
)
def test_other_websites_are_refused(web, headers):
    assert web.get("/api/fs", headers=headers).status_code == 403


def test_mcp_lists_its_tools():
    import asyncio

    from app.agent.mcp_server import server

    names = {t.name for t in asyncio.run(server.list_tools())}
    assert {"suggest_transcript", "suggest_boxes", "list_audio_sources"} <= names
