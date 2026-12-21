"""Prepares images the way vision models read them best: upright and not larger than they can use."""

import io

from PIL import Image, ImageOps

LONG_SIDE = 1568


def prepare(data: bytes, region: tuple[float, float, float, float] | None = None) -> bytes:
    with Image.open(io.BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    if region:
        x, y, w, h = region
        width, height = image.size
        left, top = min(max(x, 0), 1) * width, min(max(y, 0), 1) * height
        right, bottom = min(max(x + w, 0), 1) * width, min(max(y + h, 0), 1) * height
        if right - left < 2 or bottom - top < 2:
            raise ValueError("Yakınlaştırılacak alan görselin dışında ya da çok küçük.")
        image = image.crop((round(left), round(top), round(right), round(bottom)))
        # Small crops are enlarged, otherwise a distant object stays a few pixels wide.
        if max(image.size) < LONG_SIDE // 2:
            k = LONG_SIDE / 2 / max(image.size)
            image = image.resize((round(image.width * k), round(image.height * k)), Image.Resampling.LANCZOS)
    image.thumbnail((LONG_SIDE, LONG_SIDE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=90)
    return out.getvalue()
