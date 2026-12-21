import uuid
from typing import Protocol

from app.domain.errors import Conflict, InvalidInput
from app.domain.images import Box, ImageLabels
from app.services.audio import AudioService
from app.services.images import ImageService


class SuggestionKind(Protocol):
    """How one kind of proposal is checked when it arrives and applied when accepted."""

    def prepare(self, target_id: str, key: str, payload: dict) -> dict: ...

    def apply(self, target_id: str, key: str, payload: dict, author: str) -> None: ...


class TranscriptSuggestions:
    def __init__(self, audio: AudioService):
        self._audio = audio

    def prepare(self, target_id: str, key: str, payload: dict) -> dict:
        text = payload.get("text")
        if not isinstance(text, str):
            raise InvalidInput("Öneride metin yok.")
        base = self._audio.record(target_id, key)["text"]
        if text == base:
            raise InvalidInput("Önerilen metin zaten kayıtlı olanla aynı.")
        return {"text": text, "base": base}

    def apply(self, target_id: str, key: str, payload: dict, author: str) -> None:
        self._audio.save(target_id, key, payload["text"], payload["base"], author=author)


class BoxSuggestions:
    def __init__(self, images: ImageService):
        self._images = images

    def prepare(self, target_id: str, key: str, payload: dict) -> dict:
        self._images.get_image(target_id, key)
        boxes = payload.get("boxes")
        if not isinstance(boxes, list) or not boxes:
            raise InvalidInput("Öneride kutu yok.")
        self._build(target_id, boxes)
        return {"boxes": boxes}

    def apply(self, target_id: str, key: str, payload: dict, author: str) -> None:
        labels = self._images.get_image(target_id, key)["labels"]
        boxes = (*(Box(**b) for b in labels["boxes"]), *self._build(target_id, payload["boxes"]))
        self._images.save_image(target_id, key, ImageLabels(boxes, labels["done"], labels["revision"]))

    def _build(self, target_id: str, boxes: list) -> list[Box]:
        groups = {g["name"].casefold(): g["id"] for g in self._images.get_groups(target_id)}
        out = []
        for b in boxes:
            try:
                name, sides = str(b["group"]), [float(b[k]) for k in ("x", "y", "w", "h")]
            except (KeyError, TypeError, ValueError):
                raise InvalidInput("Kutu group, x, y, w, h alanlarını taşımalı.") from None
            if name.casefold() not in groups:
                raise InvalidInput(f"“{name}” adında bir grup yok.")
            out.append(Box(uuid.uuid4().hex[:12], groups[name.casefold()], *sides))
        self._images.check_boxes(target_id, out)
        return out


class SuggestionService:
    """Agents propose, the user decides. Nothing here writes a file before accept()."""

    def __init__(self, repo, kinds: dict[str, SuggestionKind]):
        self._repo = repo
        self._kinds = kinds

    def list(self, **filters: str | None) -> list[dict]:
        return self._repo.list(**filters)

    def add(self, kind: str, target_id: str, key: str, payload: dict, author: str, note: str) -> dict:
        if kind not in self._kinds:
            raise InvalidInput("Bilinmeyen öneri türü.")
        ready = self._kinds[kind].prepare(target_id, key, payload)
        return self._repo.add(kind, target_id, key, ready, author, note)

    def accept(self, id: int) -> dict:
        s = self._open(id)
        self._kinds[s["kind"]].apply(s["target_id"], s["key"], s["payload"], s["author"])
        self._repo.resolve(id, "accepted")
        return self._repo.get(id)

    def reject(self, id: int) -> dict:
        self._open(id)
        self._repo.resolve(id, "rejected")
        return self._repo.get(id)

    def _open(self, id: int) -> dict:
        s = self._repo.get(id)
        if s["status"] != "open":
            raise Conflict("Bu öneri zaten yanıtlanmış.")
        return s
