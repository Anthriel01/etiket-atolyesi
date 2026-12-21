"""What an image name says about the video it was cut from."""

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

# goruntu-isleme writes "<video>_<order>_<milliseconds>ms".
_STAMPED = re.compile(r"^(?P<video>.+)_\d+_(?P<ms>\d+)ms$")
_NUMBERED = re.compile(r"^(?P<video>.*?)[ _.\-]*(?:frame|kare)?[ _.\-]*(?P<n>\d+)$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Frame:
    name: str
    video: str  # images of one video share it; a lone photo is its own video
    time: float | None  # only comparable inside one video


def frame_of(name: str) -> Frame:
    path = PurePosixPath(name)
    folder = "" if path.parent == PurePosixPath(".") else f"{path.parent}/"
    if m := _STAMPED.match(path.stem):
        return Frame(name, folder + m["video"], float(m["ms"]))
    if m := _NUMBERED.match(path.stem):
        return Frame(name, folder + m["video"], float(m["n"]))
    return Frame(name, folder + path.stem, None)
