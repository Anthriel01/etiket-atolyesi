import os
from typing import Any

import httpx

from app.agent.vision import prepare

DEFAULT_URL = "http://127.0.0.1:8790"


class AtolyeClient:
    """What an agent may do: read everything, propose changes, and label live while the user's session is open."""

    def __init__(self, author: str = "ajan", http: httpx.Client | None = None):
        self._author = author
        self._http = http or httpx.Client(base_url=os.environ.get("ATOLYE_URL", DEFAULT_URL), timeout=60)

    def audio_sources(self) -> Any:
        return self._call("GET", "/api/audio/sources")

    def audio_records(self, source_id: str, offset: int = 0, limit: int = 50, status: str | None = None,
                      query: str | None = None) -> Any:
        params = {"offset": offset, "limit": limit, "status": status, "q": query}
        return self._call("GET", f"/api/audio/sources/{source_id}/records", params=params)

    def audio_record(self, source_id: str, key: str) -> Any:
        return self._call("GET", f"/api/audio/sources/{source_id}/record", params={"key": key})

    def suggest_transcript(self, source_id: str, key: str, text: str, note: str = "") -> Any:
        return self._suggest("transcript", source_id, key, {"text": text}, note)

    def image_projects(self) -> Any:
        return self._call("GET", "/api/images/projects")

    def images(self, project_id: str) -> Any:
        return {
            "groups": self._call("GET", f"/api/images/projects/{project_id}/groups"),
            "images": self._call("GET", f"/api/images/projects/{project_id}/images"),
        }

    def image(self, project_id: str, name: str) -> Any:
        return self._call("GET", f"/api/images/projects/{project_id}/image", params={"name": name})

    def suggest_boxes(self, project_id: str, name: str, boxes: list[dict], note: str = "") -> Any:
        return self._suggest("boxes", project_id, name, {"boxes": boxes}, note)

    def live_next(self, wait: float = 20) -> Any:
        return self._call("POST", "/api/live/claim", json={"author": self._author, "wait": wait})

    def live_place(self, name: str, boxes: list[dict]) -> Any:
        return self._call("POST", "/api/live/place", json={"name": name, "boxes": boxes})

    def live_view(self, region: tuple[float, float, float, float] | None = None) -> bytes:
        """The image being labelled right now, or an enlarged part of it."""
        state = self._call("GET", "/api/live")
        if not state or not state["current"]:
            raise RuntimeError("Şu an açık bir görsel yok. Önce live-next ile sıradakini iste.")
        path = f"/api/images/projects/{state['project_id']}/file"
        res = self._http.get(path, params={"name": state["current"]})
        if res.is_error:
            raise RuntimeError(f"Görsel okunamadı: {res.status_code}")
        return prepare(res.content, region)

    def _suggest(self, kind: str, target_id: str, key: str, payload: dict, note: str) -> Any:
        body = {"kind": kind, "target_id": target_id, "key": key, "payload": payload,
                "author": self._author, "note": note}
        return self._call("POST", "/api/suggestions", json=body)

    def _call(self, method: str, path: str, params: dict | None = None, json: Any = None) -> Any:
        params = {k: v for k, v in (params or {}).items() if v is not None}
        try:
            res = self._http.request(method, path, params=params, json=json)
        except httpx.ConnectError:
            raise RuntimeError("Etiket Atölyesi çalışmıyor. Önce baslat.bat açılmalı.") from None
        if res.is_error:
            try:
                raise RuntimeError(str(res.json()["detail"]))
            except (ValueError, KeyError):
                raise RuntimeError(f"Sunucu hatası: {res.status_code}") from None
        return res.json()
