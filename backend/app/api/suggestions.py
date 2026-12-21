from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.suggestions import SuggestionService


class SuggestionBody(BaseModel):
    kind: str
    target_id: str
    key: str
    payload: dict[str, Any]
    author: str = Field("ajan", max_length=60)
    note: str = Field("", max_length=1000)


def build_router(service: SuggestionService) -> APIRouter:
    r = APIRouter(prefix="/api/suggestions")

    @r.get("")
    def list_(
        kind: str | None = None, target_id: str | None = None, key: str | None = None, status: str = "open"
    ):
        return service.list(kind=kind, target_id=target_id, key=key, status=status)

    @r.post("")
    def add(body: SuggestionBody):
        return service.add(body.kind, body.target_id, body.key, body.payload, body.author, body.note)

    @r.post("/{id}/accept")
    def accept(id: int):
        return service.accept(id)

    @r.post("/{id}/reject")
    def reject(id: int):
        return service.reject(id)

    return r
