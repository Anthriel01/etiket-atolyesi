import subprocess
import sys
from pathlib import Path

import numpy as np

from app.domain.errors import InvalidInput

RATE = 8000
PER_SECOND = 50
MAX_BUCKETS = 6000
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


class FfmpegPeaks:
    """Loudness curve of a clip, decoded as a stream so hour-long files stay cheap."""

    def read(self, audio: Path) -> dict:
        cmd = ["ffmpeg", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"]
        size = RATE // PER_SECOND
        levels: list[np.ndarray] = []
        rest = b""
        samples = 0
        with subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW
        ) as proc:
            assert proc.stdout
            while chunk := proc.stdout.read(1 << 20):
                rest += chunk
                whole = len(rest) // (2 * size) * (2 * size)
                block = np.frombuffer(rest[:whole], "<i2").astype(np.float32)
                samples += block.size
                levels.append(np.sqrt((block.reshape(-1, size) ** 2).mean(axis=1)))
                rest = rest[whole:]
        samples += len(rest) // 2
        if not samples:
            raise InvalidInput("Bu ses dosyası çözülemedi.")
        curve = np.concatenate(levels) if levels else np.zeros(1, np.float32)
        step = max(1, -(-curve.size // MAX_BUCKETS))
        if step > 1:
            curve = np.pad(curve, (0, -curve.size % step)).reshape(-1, step).max(axis=1)
        top = float(np.percentile(curve, 99.5)) or 1.0
        return {
            "duration": samples / RATE,
            "rate": PER_SECOND / step,
            "peaks": [round(float(v), 3) for v in np.clip(curve / top, 0, 1)],
        }


PLAYABLE = {".wav", ".flac", ".mp3", ".ogg", ".opus", ".m4a", ".mp4", ".webm", ".aac"}


def playable(audio: Path, cache: Path) -> Path:
    """Browsers cannot play every container; convert the rest once."""
    if audio.suffix.lower() in PLAYABLE:
        return audio
    stat = audio.stat()
    out = cache / f"{audio.stem}-{stat.st_mtime_ns:x}-{stat.st_size:x}.flac"
    if not out.exists():
        cache.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".part.flac")
        done = subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(audio), str(tmp)], creationflags=NO_WINDOW
        )
        if done.returncode:
            raise InvalidInput("Bu ses dosyası tarayıcı için dönüştürülemedi.")
        tmp.replace(out)
    return out
