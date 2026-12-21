from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from app.domain.audio import AudioRecord, Candidate, TextChange


class AudioDataset(Protocol):
    """One opened source: lists records, hands out audio, writes transcripts back."""

    instant: bool  # True when write() is cheap enough to run on every save

    def records(self) -> list[AudioRecord]: ...

    def audio(self, key: str) -> Path:
        """A real file holding the clip. Packed formats extract to their cache folder."""
        ...

    def write(self, changes: Sequence[TextChange]) -> None:
        """All or nothing. Raises SourceConflict when a text is neither `expected` nor `new`."""
        ...


class DatasetProvider(Protocol):
    """Adds one format. Register it in container.py; nothing else has to change."""

    kind: str

    def probe(self, path: Path) -> list[Candidate]: ...

    def open(self, path: Path, text_field: str | None, cache: Path) -> AudioDataset: ...


class PeakReader(Protocol):
    def read(self, audio: Path) -> dict: ...  # {"duration": s, "rate": buckets/s, "peaks": [0..1]}
