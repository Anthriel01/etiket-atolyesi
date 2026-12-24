import string
from collections.abc import Callable
from pathlib import Path

from app.domain.errors import InvalidInput, NotFound


class FileBrowser:
    """Lets the page pick a local folder or file, which a browser cannot do by itself."""

    def __init__(self, shortcuts: list[Path], drives: Callable[[], list[Path]] = list):
        self._shortcuts = shortcuts
        self._drives = drives  # asked every time: Drive may start after this app

    def drives(self) -> list[str]:
        return [str(p) for p in self._drives()]

    def list(self, path: str) -> dict:
        if not path.strip():
            roots = [p for p in self._shortcuts if p.exists()]
            roots += [d for c in string.ascii_uppercase if (d := Path(f"{c}:/")).exists()] or [Path("/")]
            cloud = [self._entry(p, f"Google Drive ({p})") for p in self._drives()]
            return {"path": "", "parent": None, "entries": cloud + [self._entry(p, str(p)) for p in roots]}
        folder = Path(path.strip().strip('"'))
        if not folder.exists():
            raise NotFound("Bu konum bulunamadı.")
        if folder.is_file():
            folder = folder.parent
        try:
            items = [p for p in folder.iterdir() if not p.name.startswith((".", "$"))]
            entries = [self._entry(p, p.name) for p in items]
        except PermissionError:
            raise InvalidInput("Bu klasörü açma izni yok.")
        entries.sort(key=lambda e: (not e["dir"], e["name"].casefold()))
        parent = str(folder.parent) if folder.parent != folder else ""
        return {"path": str(folder), "parent": parent, "entries": entries[:2000]}

    @staticmethod
    def _entry(path: Path, name: str) -> dict:
        return {"name": name, "path": str(path), "dir": path.is_dir()}
