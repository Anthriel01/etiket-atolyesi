"""MCP server (stdio): connects Claude, Codex, agy and similar agents to the running app."""

import os
from typing import Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver import Image
from pydantic import BaseModel, Field

from app.agent.client import AtolyeClient

server = MCPServer(
    "etiket-atolyesi",
    instructions=(
        "Yerel ses transkripti ve görsel etiketleme aracı. Okuma serbest. Değişiklikler öneri olarak "
        "gider ve kullanıcı arayüzde onaylayana kadar hiçbir dosyaya yazılmaz. Kullanıcı canlı etiketleme "
        "isterse: live_next çağır, görsele bak, live_place ile kutula, 'finished' gelene kadar yinele. "
        "'wait' gelirse kullanıcı kontrol ediyordur, live_next'i yeniden çağır."
    ),
)
client = AtolyeClient(author=os.environ.get("ATOLYE_AJAN", "ajan"))


class SuggestedBox(BaseModel):
    group: str = Field(description="Projede var olan grubun adı, ör. drone")
    x: float = Field(description="Sol üst köşe, 0..1", ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)


@server.tool()
def list_audio_sources() -> Any:
    """Ses kaynaklarını ve ilerleme sayılarını listeler."""
    return client.audio_sources()


@server.tool()
def list_audio_records(
    source_id: str, offset: int = 0, limit: int = 50,
    status: Literal["open", "done", "flagged"] | None = None, query: str | None = None,
) -> Any:
    """Bir kaynağın kayıtlarını sayfa sayfa verir. preview kısaltılmış metindir."""
    return client.audio_records(source_id, offset, limit, status, query)


@server.tool()
def get_audio_record(source_id: str, key: str) -> Any:
    """Bir kaydın tam transkriptini verir."""
    return client.audio_record(source_id, key)


@server.tool()
def suggest_transcript(source_id: str, key: str, text: str, note: str = "") -> Any:
    """Bir kayıt için düzeltilmiş tam metin önerir. note: neyi neden değiştirdiğin."""
    return client.suggest_transcript(source_id, key, text, note)


@server.tool()
def list_image_projects() -> Any:
    """Görsel projelerini listeler."""
    return client.image_projects()


@server.tool()
def list_images(project_id: str) -> Any:
    """Bir projenin gruplarını ve görsellerini verir."""
    return client.images(project_id)


@server.tool()
def get_image(project_id: str, name: str) -> Any:
    """Bir görselin boyutunu ve kutularını verir (0..1, sol üst köşe)."""
    return client.image(project_id, name)


@server.tool()
def suggest_boxes(project_id: str, name: str, boxes: list[SuggestedBox], note: str = "") -> Any:
    """Bir görsele eklenecek kutular önerir. Var olan kutulara dokunmaz."""
    return client.suggest_boxes(project_id, name, [b.model_dump() for b in boxes], note)


@server.tool()
def live_next() -> Any:
    """Canlı oturumda sıradaki görseli ve kullanılabilecek grupları verir. Görsel yanıta eklidir."""
    task = client.live_next()
    return [task, Image(data=client.live_view(), format="jpeg")] if task["state"] == "image" else task


@server.tool()
def live_zoom(x: float, y: float, w: float, h: float) -> Any:
    """Açık görselin bir bölümünü büyütür. Koordinatlar 0..1, tüm görsele göre. Küçük nesnelerde kullan."""
    return Image(data=client.live_view((x, y, w, h)), format="jpeg")


@server.tool()
def live_place(name: str, boxes: list[SuggestedBox]) -> Any:
    """Açık görsele kutuları yazar, kullanıcı ekranda görür. Nesne yoksa boş liste gönder."""
    return client.live_place(name, [b.model_dump() for b in boxes])


if __name__ == "__main__":
    server.run()
