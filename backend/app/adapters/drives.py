import ctypes
import string
import sys
from pathlib import Path

# "My Drive" as Google names it in Turkish, in English, and inside Colab.
HOMES = ("Drive'ım", "Drive’ım", "My Drive", "MyDrive")


def google_drives() -> list[Path]:
    """Folders of Google Drive that this computer sees as ordinary folders."""
    roots = [Path("/content/drive")]
    if sys.platform == "win32":
        roots = [d for c in string.ascii_uppercase if "google drive" in _label(d := Path(f"{c}:/")).lower()]
        roots.append(Path.home())  # the app can also mirror Drive into the user folder
    return [home for root in roots if (home := home_of(root))]


def home_of(root: Path) -> Path | None:
    return next((p for name in HOMES if (p := root / name).is_dir()), None)


def _label(drive: Path) -> str:
    text = ctypes.create_unicode_buffer(261)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(str(drive), text, 261, None, None, None, None, 0)
    return text.value if ok else ""
