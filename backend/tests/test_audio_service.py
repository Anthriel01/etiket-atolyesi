from pathlib import Path

import pytest

from app.adapters.database import AudioSourceRepo, Database, ReviewRepo
from app.domain.audio import AudioRecord, Candidate
from app.domain.errors import Conflict, FileBusy, SourceConflict
from app.services.audio import AudioService


class FakeDataset:
    def __init__(self, instant: bool):
        self.instant = instant
        self.texts = {"a.wav": "bir", "b.wav": "IŞIK iki"}
        self.busy = False

    def records(self):
        return [AudioRecord(k, k, t) for k, t in self.texts.items()]

    def audio(self, key):
        return Path(key)

    def write(self, changes):
        if self.busy:
            raise FileBusy("Dosya kilitli.")
        bad = [c.key for c in changes if self.texts[c.key] not in (c.expected, c.new)]
        if bad:
            raise SourceConflict(bad)
        self.texts |= {c.key: c.new for c in changes}


class FakeProvider:
    kind = "fake"

    def __init__(self, dataset):
        self.dataset = dataset

    def probe(self, path):
        return [Candidate("fake", str(path), "sahte", 2)]

    def open(self, path, text_field, cache):
        return self.dataset


def make(tmp_path: Path, instant: bool):
    source = tmp_path / "kaynak"
    source.write_text("x")
    data = FakeDataset(instant)

    def service():
        db = Database(tmp_path / "t.db")
        return AudioService(
            AudioSourceRepo(db), ReviewRepo(db), [FakeProvider(data)], None, lambda p, c: p, tmp_path / "cache"
        )

    s = service()
    return s, data, s.add("fake", str(source), None, "")["id"], service


def test_instant_source_writes_on_save(tmp_path):
    s, data, id, _ = make(tmp_path, instant=True)
    r = s.save(id, "a.wav", "bir düzeltildi", "bir", "done")
    assert data.texts["a.wav"] == "bir düzeltildi"
    assert (r["status"], r["pending"], r["file_text"]) == ("done", False, "bir düzeltildi")


def test_packed_source_waits_for_apply_and_survives_restart(tmp_path):
    s, data, id, restart = make(tmp_path, instant=False)
    s.save(id, "a.wav", "ara", "bir")
    s.save(id, "a.wav", "son", "ara")
    assert data.texts["a.wav"] == "bir"
    s = restart()
    assert s.record(id, "a.wav")["text"] == "son"
    assert s.apply(id) == 1
    assert data.texts["a.wav"] == "son"
    assert s.apply(id) == 0
    assert s.list()[0]["pending"] == 0


def test_stale_page_cannot_overwrite(tmp_path):
    s, _, id, _ = make(tmp_path, instant=False)
    s.save(id, "a.wav", "yeni", "bir")
    with pytest.raises(Conflict):
        s.save(id, "a.wav", "başka", "bir")


def test_outside_change_is_not_lost(tmp_path):
    s, data, id, _ = make(tmp_path, instant=True)
    s.record(id, "a.wav")
    data.texts["a.wav"] = "dışarıdan"
    with pytest.raises(SourceConflict):
        s.save(id, "a.wav", "benim", "bir")
    assert data.texts["a.wav"] == "dışarıdan"
    assert s.record(id, "a.wav")["text"] == "dışarıdan"


def test_locked_file_keeps_the_edit(tmp_path):
    s, data, id, _ = make(tmp_path, instant=True)
    data.busy = True
    with pytest.raises(FileBusy):
        s.save(id, "a.wav", "yeni", "bir")
    assert s.record(id, "a.wav")["text"] == "yeni"
    data.busy = False
    assert s.apply(id) == 1
    assert data.texts["a.wav"] == "yeni"


def test_revert_drops_only_that_record(tmp_path):
    s, _, id, _ = make(tmp_path, instant=False)
    s.save(id, "a.wav", "x", "bir")
    s.save(id, "b.wav", "y", "IŞIK iki")
    assert s.revert(id, "a.wav")["text"] == "bir"
    assert s.record(id, "b.wav")["text"] == "y"


def test_filter_and_turkish_search(tmp_path):
    s, _, id, _ = make(tmp_path, instant=False)
    s.save(id, "a.wav", status="flagged")
    assert [i["key"] for i in s.records(id, 0, 10, "flagged", None)["items"]] == ["a.wav"]
    assert [i["key"] for i in s.records(id, 0, 10, None, "ışık")["items"]] == ["b.wav"]
