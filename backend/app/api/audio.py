from collections.abc import Callable
from typing import Literal

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.services.audio import AudioService


class ProbeBody(BaseModel):
    path: str


class SourceBody(BaseModel):
    kind: str
    path: str
    text_field: str | None = None
    label: str = ""


class RecordBody(BaseModel):
    text: str | None = None
    expected: str | None = None
    status: Literal["open", "done", "flagged"] | None = None


def build_router(service: AudioService, checks: Callable[[str], list[dict]] | None = None) -> APIRouter:
    r = APIRouter(prefix="/api/audio")

    @r.post("/probe")
    def probe(body: ProbeBody):
        return service.probe(body.path)

    @r.get("/sources")
    def sources():
        return service.list()

    @r.post("/sources")
    def add(body: SourceBody):
        return service.add(body.kind, body.path, body.text_field, body.label)

    @r.delete("/sources/{id}", status_code=204)
    def remove(id: str):
        service.remove(id)

    @r.get("/sources/{id}/records")
    def records(
        id: str, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
        status: str | None = None, q: str | None = None,
    ):
        return service.records(id, offset, limit, status, q)

    if checks:

        @r.get("/sources/{id}/checks")
        def check(id: str):
            return checks(id)

    @r.get("/sources/{id}/record")
    def record(id: str, key: str):
        return service.record(id, key)

    @r.put("/sources/{id}/record")
    def save(id: str, key: str, body: RecordBody):
        return service.save(id, key, body.text, body.expected, body.status)

    @r.get("/sources/{id}/audio")
    def audio(id: str, key: str):
        return FileResponse(service.audio(id, key))

    @r.get("/sources/{id}/peaks")
    def peaks(id: str, key: str):
        return service.peaks(id, key)

    @r.post("/sources/{id}/revert")
    def revert(id: str, key: str):
        return service.revert(id, key)

    @r.post("/sources/{id}/reload")
    def reload(id: str):
        return service.reload(id)

    @r.post("/sources/{id}/apply")
    def apply(id: str):
        return {"applied": service.apply(id)}

    return r
