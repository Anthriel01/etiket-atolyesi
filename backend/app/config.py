import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Config:
    """Everything that differs between this computer and, say, Colab."""

    data: Path  # database and cache
    drop: Path  # default folder for the user's own files
    static: Path = ROOT / "backend" / "app" / "static"
    allowed_hosts: frozenset[str] = frozenset()

    @classmethod
    def from_env(cls) -> "Config":
        hosts = os.environ.get("ATOLYE_HOSTS", "")
        return cls(
            data=Path(os.environ.get("ATOLYE_DATA", ROOT / "data")),
            drop=Path(os.environ.get("ATOLYE_VERI", ROOT / "veri")),
            allowed_hosts=frozenset(h.strip() for h in hosts.split(",") if h.strip()),
        )
