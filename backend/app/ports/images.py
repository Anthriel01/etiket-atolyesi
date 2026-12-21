from pathlib import Path
from typing import Protocol

from app.domain.images import Group, ImageInfo, ImageLabels


class ImageStore(Protocol):
    """Images and their labels inside one project folder."""

    def names(self) -> list[str]: ...

    def info(self, name: str) -> ImageInfo: ...

    def file(self, name: str) -> Path: ...

    def add(self, filename: str, data: bytes) -> str: ...

    def groups(self) -> list[Group]: ...

    def save_groups(self, groups: list[Group]) -> None: ...

    def labels(self, name: str) -> ImageLabels: ...

    def save_labels(self, name: str, labels: ImageLabels) -> ImageLabels: ...


class LabelExporter(Protocol):
    format: str

    def export(self, store: ImageStore, target: Path, val: frozenset[str] = frozenset()) -> int:
        """Writes every usable image, those in `val` as the validation part. Returns the count."""
        ...
