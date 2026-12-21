from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Word:
    text: str
    start: float
    end: float


@dataclass(frozen=True, slots=True)
class AudioRecord:
    key: str  # stable inside one source: relative audio path, or row number for parquet
    title: str
    text: str
    duration: float | None = None
    words: tuple[Word, ...] = ()  # real timestamps only, never estimated


@dataclass(frozen=True, slots=True)
class TextChange:
    key: str
    expected: str  # text the file must hold right now
    new: str


@dataclass(frozen=True, slots=True)
class Candidate:
    """Something a provider can open at a path, offered to the user before adding it."""

    kind: str
    path: str
    label: str
    records: int
    text_fields: tuple[str, ...] = ()  # choices when the format has columns
    text_field: str | None = None  # best guess
