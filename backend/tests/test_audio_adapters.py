import io
import json
import tarfile
import wave
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.adapters.audio.folder import FolderProvider
from app.adapters.audio.parquet import ParquetProvider
from app.adapters.audio.tar import TarProvider
from app.domain.audio import TextChange
from app.domain.errors import InvalidInput, SourceConflict


def clip(n: int = 1) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(bytes([n, 0]) * 80)
    return out.getvalue()


def opened(provider, path: Path, cache: Path, field: str | None = None):
    c = provider.probe(path)[0]
    return provider.open(Path(c.path), field or c.text_field, cache)


def texts(dataset) -> dict[str, str]:
    return {r.key: r.text for r in dataset.records()}


def folder(root: Path) -> Path:
    root.mkdir()
    for n in (1, 2, 10):
        (root / f"k{n}.wav").write_bytes(clip(n))
    (root / "k1.txt").write_bytes("ışık bir\r\nikinci satır\r\n".encode())
    (root / "k2.txt").write_text("iki", encoding="utf-8")
    return root


def table(root: Path, name: str, data: bytes) -> Path:
    (root / "sesler").mkdir(parents=True)
    for n in "ba":
        (root / "sesler" / f"{n}.wav").write_bytes(clip())
    (root / name).write_bytes(data)
    return root / name


CSV = '\ufefffile_name,text,not\r\nsesler/b.wav,"virgül, ve\r\nsatır",x\r\nsesler/a.wav,düz,"y"\r\n'.encode()


def hf_schema() -> pa.Schema:
    audio = pa.struct([("bytes", pa.binary()), ("path", pa.string())])
    return pa.schema(
        [pa.field("audio", audio), pa.field("sentence", pa.string(), nullable=False)],
        metadata={"huggingface": '{"info": {"features": {"audio": {"_type": "Audio"}}}}'},
    )


def hf_parquet(path: Path) -> Path:
    rows = [{"audio": {"bytes": clip(i), "path": f"{i}.wav"}, "sentence": f"cümle {i}"} for i in range(100)]
    rows[5]["audio"] = None
    pq.write_table(pa.Table.from_pylist(rows, hf_schema()), path, compression="zstd", row_group_size=40)
    return path


def plain_parquet(path: Path) -> Path:
    data = {"id": ["x1", "x2"], "audio": [clip(1), clip(2)], "text": ["bir", None],
            "sure_sn": pa.array([1.5, 2.0], pa.float32())}
    pq.write_table(pa.table(data), path)
    return path


def archive(path: Path, members: list[tuple[str, bytes]]) -> Path:
    with tarfile.open(path, "w:gz", format=tarfile.PAX_FORMAT) as t:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.mode = len(data), 1234567.5, 0o640
            t.addfile(info, io.BytesIO(data))
    return path


def listing(path: Path) -> list[tuple]:
    with tarfile.open(path) as t:
        return [(m.name, m.mtime, m.mode, t.extractfile(m).read()) for m in t]


# folders


def test_folder_reads_in_human_order_and_writes_txt(tmp_path):
    root = folder(tmp_path / "f")
    d = opened(FolderProvider(), root, tmp_path / "c")
    assert list(texts(d).items()) == [("k1.wav", "ışık bir\nikinci satır"), ("k2.wav", "iki"), ("k10.wav", "")]
    d.write([TextChange("k1.wav", "ışık bir\nikinci satır", "İyi\nşey"), TextChange("k10.wav", "", "on")])
    assert (root / "k1.txt").read_bytes() == "İyi\r\nşey\r\n".encode()
    assert (root / "k10.txt").read_text(encoding="utf-8") == "on"
    assert (root / ".etiket-yedek" / "k1.txt").read_bytes() == "ışık bir\r\nikinci satır\r\n".encode()
    d.write([TextChange("k1.wav", "İyi\nşey", "üçüncü")])
    assert (root / ".etiket-yedek" / "k1.txt").read_bytes().startswith("ışık".encode())


def test_conflict_writes_nothing(tmp_path):
    root = folder(tmp_path / "f")
    d = opened(FolderProvider(), root, tmp_path / "c")
    before = (root / "k1.txt").read_bytes()
    with pytest.raises(SourceConflict) as e:
        d.write([TextChange("k1.wav", "ışık bir\nikinci satır", "yeni"), TextChange("k2.wav", "eski", "yeni")])
    assert e.value.keys == ["k2.wav"]
    assert (root / "k1.txt").read_bytes() == before
    d.write([TextChange("k2.wav", "bir önceki", "iki")])  # already holds the new text


def test_csv_keeps_every_other_byte(tmp_path):
    path = table(tmp_path / "t", "meta.csv", CSV)
    d = opened(FolderProvider(), path, tmp_path / "c")
    assert list(texts(d).items()) == [("sesler/b.wav", "virgül, ve\r\nsatır"), ("sesler/a.wav", "düz")]
    d.write([TextChange("sesler/a.wav", "düz", 'tırnak " ve, virgül')])
    assert path.read_bytes() == CSV.replace("düz".encode(), '"tırnak "" ve, virgül"'.encode())
    assert texts(opened(FolderProvider(), path, tmp_path / "c"))["sesler/a.wav"] == 'tırnak " ve, virgül'


def test_jsonl_words_and_untouched_lines(tmp_path):
    first = '{"audio":"sesler/b.wav",  "text":"bir iki","words":[{"word":"bir","start":0,"end":0.5}]}\n'
    second = json.dumps({"audio": "sesler/a.wav", "text": "üç", "x": [1]}, ensure_ascii=False) + "\n"
    path = table(tmp_path / "t", "meta.jsonl", (first + second).encode())
    d = opened(FolderProvider(), path, tmp_path / "c")
    assert d.records()[0].words[0].end == 0.5
    d.write([TextChange("sesler/a.wav", "üç", "dört")])
    assert path.read_text(encoding="utf-8") == first + second.replace("üç", "dört")


# parquet


def test_huggingface_parquet_round_trip(tmp_path):
    path = hf_parquet(tmp_path / "p.parquet")
    old = pq.read_table(path)
    d = opened(ParquetProvider(), path, tmp_path / "c")
    r = d.records()[42]
    assert (r.key, r.title, r.text) == ("42", "42.wav", "cümle 42")
    assert d.audio("42").read_bytes() == clip(42)
    d.write([TextChange("42", "cümle 42", "ığüşöç"), TextChange("99", "cümle 99", "son")])
    new = pq.read_table(path)
    assert new.schema.equals(old.schema, check_metadata=True)
    assert new.column("audio").equals(old.column("audio"))
    expected = old.column("sentence").to_pylist()
    expected[42], expected[99] = "ığüşöç", "son"
    assert new.column("sentence").to_pylist() == expected
    meta = pq.read_metadata(path)
    assert [meta.row_group(i).num_rows for i in range(3)] == [40, 40, 20]
    assert {meta.row_group(0).column(i).compression for i in range(3)} == {"ZSTD"}
    assert pq.read_table(tmp_path / ".etiket-yedek" / "p.parquet").equals(old)
    assert d.audio("43").read_bytes() == clip(43)
    assert texts(d)["42"] == "ığüşöç"


def test_plain_binary_parquet(tmp_path):
    path = plain_parquet(tmp_path / "p.parquet")
    d = opened(ParquetProvider(), tmp_path, tmp_path / "c")
    a, b = d.records()
    assert (a.title, a.duration, b.text) == ("x1", 1.5, "")
    d.write([TextChange("1", "", "iki")])
    assert pq.read_table(path).column("text").to_pylist() == ["bir", "iki"]
    with pytest.raises(SourceConflict):
        d.write([TextChange("0", "başka", "x")])


# archives


def test_tar_round_trip(tmp_path):
    members = [("./a/1.wav", clip(1)), ("./a/1.txt", "bir\n".encode()), ("./a/çok uzun ad.wav", clip(2))]
    path = archive(tmp_path / "x.tar.gz", members)
    before = listing(path)
    d = opened(TarProvider(), path, tmp_path / "c")
    assert texts(d) == {"a/1.wav": "bir", "a/çok uzun ad.wav": ""}
    d.write([TextChange("a/1.wav", "bir", "düzeldi")])
    after = listing(path)
    assert path.read_bytes()[:2] == b"\x1f\x8b"
    assert [m[:3] for m in after] == [m[:3] for m in before]
    assert after[1][3] == "düzeldi\n".encode()
    assert (after[0], after[2]) == (before[0], before[2])
    assert texts(d)["a/1.wav"] == "düzeldi"
    assert d.audio("a/1.wav").read_bytes() == clip(1)


def test_tar_with_table(tmp_path):
    path = archive(tmp_path / "x.tgz", [("meta.csv", CSV), ("sesler/a.wav", clip()), ("sesler/b.wav", clip())])
    d = opened(TarProvider(), path, tmp_path / "c")
    d.write([TextChange("sesler/a.wav", "düz", "eğri")])
    assert dict((m[0], m[3]) for m in listing(path))["meta.csv"] == CSV.replace("düz".encode(), "eğri".encode())


@pytest.mark.parametrize("name", ["../kacak.wav", "/kok.wav", "C:/kok.wav", "a\\..\\..\\b.wav"])
def test_tar_escape_is_refused(tmp_path, name):
    path = archive(tmp_path / "x.tar.gz", [(name, clip())])
    with pytest.raises(InvalidInput):
        TarProvider().probe(path)
    with pytest.raises(InvalidInput):
        TarProvider().open(path, None, tmp_path / "c")
    assert not (tmp_path / "kacak.wav").exists()
