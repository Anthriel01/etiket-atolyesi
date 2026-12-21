from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Group:
    id: str
    name: str
    color: str  # "#rrggbb"
    key: str = ""  # pressing it drops a ready box under the mouse
    w: float | None = None  # size of that box as a share of the image; None: the last one drawn
    h: float | None = None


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

    @property
    def usable(self) -> bool:
        """Belongs in a training set: has boxes, or was checked and really holds nothing."""
        return self.done or bool(self.boxes)


@dataclass(frozen=True, slots=True)
class ImageInfo:
    name: str  # posix path relative to the project folder
    width: int = 0  # upright size
    height: int = 0
    labels: ImageLabels = field(default_factory=ImageLabels)
