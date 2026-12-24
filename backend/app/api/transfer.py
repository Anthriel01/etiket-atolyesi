from pathlib import Path
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.domain.errors import NotFound
from app.services.images import ImageService
from app.services.transfer import TransferService


class PullBody(BaseModel):
    path: str
    area: Literal["ses", "gorsel"]


class SendBody(BaseModel):
    project_id: str
    folder: str  # one of the project's exports
    destination: str
    packed: bool = True


def build_router(service: TransferService, images: ImageService) -> APIRouter:
    r = APIRouter(prefix="/api/transfer")

    @r.post("/pull")
    def pull(body: PullBody):
        return service.pull(body.path, body.area)

    @r.post("/send")
    def send(body: SendBody):
        export = next((e for e in images.exports(body.project_id) if e["folder"] == body.folder), None)
        if not export:
            raise NotFound("Bu çıktı artık yerinde yok.")
        return service.send(Path(export["folder"]), export["name"] or "isimsiz", body.destination, body.packed)

    @r.get("/{id}")
    def job(id: str):
        return service.job(id)

    @r.post("/{id}/cancel")
    def cancel(id: str):
        return service.cancel(id)

    return r
