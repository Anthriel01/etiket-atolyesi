import sys
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.config import ROOT
from app.services.live import LiveService


class StartBody(BaseModel):
    project_id: str
    mode: Literal["auto", "step"]
    limit: int | None = None


class ClaimBody(BaseModel):
    author: str = Field("ajan", max_length=60)
    wait: float = Field(20, ge=0, le=25)


class PlaceBody(BaseModel):
    name: str
    boxes: list[dict[str, Any]] = Field(max_length=500)


def build_router(service: LiveService) -> APIRouter:
    r = APIRouter(prefix="/api/live")

    @r.get("")
    def state():
        return service.state()

    @r.post("")
    def start(body: StartBody):
        return service.start(body.project_id, body.mode, body.limit)

    @r.post("/next")
    def advance():
        return service.advance()

    @r.post("/stop")
    def stop():
        return service.stop()

    @r.get("/prompt")
    def prompt():
        """What the user pastes to any agent."""
        return {"text": PROMPT.format(backend=ROOT / "backend", python=sys.executable)}

    @r.post("/claim")
    def claim(body: ClaimBody):
        return service.claim(body.author, body.wait)

    @r.post("/place")
    def place(body: PlaceBody):
        return service.place(body.name, body.boxes)

    return r


PROMPT = """Etiket Atölyesi bilgisayarımda açık ve canlı etiketleme oturumu başlattım. Görselleri gözümün önünde sen etiketle.

Döngü:
1. Sıradaki görseli iste (live_next).
2. Görsele gerçekten bak. Yalnız verilen gruplardaki nesneleri kutula. Küçük ya da uzak nesnede önce live_zoom ile yakından bak.
3. Kutuları gönder (live_place). Koordinatlar 0-1 arası orandır: x,y sol üst köşe; w,h genişlik ve yükseklik. Kutu nesneye sıkı otursun. Nesne yoksa boş liste gönder, emin olmadığını uydurma.
4. "wait" gelirse kontrol ediyorum demektir, 1. adımı yinele. "finished" gelene kadar bana sormadan sürdür.

etiket-atolyesi MCP araçların varsa onları kullan. Yoksa aynı işi "{backend}" klasöründe şu komutlarla yap:
"{python}" -m app.agent.cli --author ADIN live-next
"{python}" -m app.agent.cli live-zoom X Y W H
"{python}" -m app.agent.cli live-place GÖRSEL_ADI "[{{'group':'drone','x':0.41,'y':0.2,'w':0.05,'h':0.03}}]"
live-next ve live-zoom, bakacağın resmin yolunu "view" alanında verir."""
