import wave
from pathlib import Path


def length(audio: Path) -> float | None:
    """Clip length from the file header alone. None for formats that would need decoding."""
    try:
        match audio.suffix.lower():
            case ".wav":
                with wave.open(str(audio), "rb") as w:
                    return w.getnframes() / w.getframerate()
            case ".flac":
                with audio.open("rb") as f:
                    head = f.read(26)
                bits = int.from_bytes(head[18:26])
                rate, samples = bits >> 44, bits & 0xFFFFFFFFF
                return samples / rate if head[:4] == b"fLaC" and rate and samples else None
    except (OSError, EOFError, wave.Error, ZeroDivisionError):
        return None
    return None
