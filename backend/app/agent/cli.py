"""Command line for agents and scripts. Every command prints JSON."""

import argparse
import json
import sys
import time

from app.agent.client import AtolyeClient
from app.config import Config


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="atolye", description="Etiket Atölyesi komut satırı")
    p.add_argument("--author", default="cli", help="önerinin kimden geldiği")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sources", help="ses kaynakları")
    c = sub.add_parser("records", help="kaynağın kayıtları")
    c.add_argument("source")
    c.add_argument("--offset", type=int, default=0)
    c.add_argument("--limit", type=int, default=50)
    c.add_argument("--status", choices=["open", "done", "flagged"])
    c.add_argument("--query")
    c = sub.add_parser("record", help="tek kayıt")
    c.add_argument("source")
    c.add_argument("key")
    c = sub.add_parser("suggest-text", help="metin öner; metin '-' ise stdin'den okunur")
    c.add_argument("source")
    c.add_argument("key")
    c.add_argument("text")
    c.add_argument("--note", default="")
    sub.add_parser("projects", help="görsel projeleri")
    c = sub.add_parser("images", help="projenin grupları ve görselleri")
    c.add_argument("project")
    c = sub.add_parser("image", help="tek görsel")
    c.add_argument("project")
    c.add_argument("name")
    c = sub.add_parser("suggest-boxes", help='kutu öner: [{"group":"drone","x":0,"y":0,"w":0.1,"h":0.1}]')
    c.add_argument("project")
    c.add_argument("name")
    c.add_argument("boxes", help="JSON ya da stdin için '-'")
    c.add_argument("--note", default="")
    c = sub.add_parser("live-next", help="canlı oturumda sıradaki görsel; resmin yolu 'view' alanında")
    c.add_argument("--wait", type=float, default=20)
    c = sub.add_parser("live-zoom", help="açık görselin bir bölümünü büyüt (0..1 oranlar)")
    for side in "xywh":
        c.add_argument(side, type=float)
    c = sub.add_parser("live-place", help="açık görsele kutuları yaz; boş liste: nesne yok")
    c.add_argument("name")
    c.add_argument("boxes", help="JSON ya da stdin için '-'")
    return p


def run(a: argparse.Namespace, api: AtolyeClient):
    match a.cmd:
        case "sources":
            return api.audio_sources()
        case "records":
            return api.audio_records(a.source, a.offset, a.limit, a.status, a.query)
        case "record":
            return api.audio_record(a.source, a.key)
        case "suggest-text":
            return api.suggest_transcript(a.source, a.key, _text(a.text), a.note)
        case "projects":
            return api.image_projects()
        case "images":
            return api.images(a.project)
        case "image":
            return api.image(a.project, a.name)
        case "suggest-boxes":
            return api.suggest_boxes(a.project, a.name, _boxes(a.boxes), a.note)

        case "live-next":
            task = api.live_next(a.wait)
            return task | {"view": _view(api.live_view(), "gorsel")} if task["state"] == "image" else task
        case "live-zoom":
            return {"view": _view(api.live_view((a.x, a.y, a.w, a.h)), "yakin")}
        case "live-place":
            return api.live_place(a.name, _boxes(a.boxes))


def _view(data: bytes, kind: str) -> str:
    """Agents on the command line look at files, so the picture is left in the data folder."""
    folder = Config.from_env().data / "ajan"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(f"{kind}-*.jpg"):
        old.unlink(missing_ok=True)
    path = folder / f"{kind}-{time.time_ns()}.jpg"
    path.write_bytes(data)
    return str(path)


def _boxes(value: str) -> list[dict]:
    """JSON, also with the single quotes that survive every Windows shell."""
    text = _text(value)
    try:
        return json.loads(text)
    except ValueError:
        return json.loads(text.replace("'", '"'))


def _text(value: str) -> str:
    return sys.stdin.read().rstrip("\r\n") if value == "-" else value


def main() -> int:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    args = parser().parse_args()
    try:
        print(json.dumps(run(args, AtolyeClient(args.author)), ensure_ascii=False, indent=2))
    except (RuntimeError, ValueError) as e:
        print(f"Hata: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
