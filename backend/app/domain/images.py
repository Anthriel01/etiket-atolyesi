from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Group:
    id: str
    name: str
    color: str  # "#rrggbb"


@dataclass(frozen=True, slots=True)
class Box:
    """Normalised 0..1, top-left origin, relative to the EXIF-upright image."""

    id: str
    group_id: str
    x: float
    y: float
    w: float
    h: float


@dataclass(frozen=True, slots=True)
class ImageLabels:
    boxes: tuple[Box, ...] = ()
    done: bool = False
    revision: int = 0


@dataclass(frozen=True, slots=True)
class ImageInfo:
    name: str  # posix path relative to the project folder
    width: int = 0  # upright size
    height: int = 0
    labels: ImageLabels = field(default_factory=ImageLabels)
