from dataclasses import replace
from itertools import pairwise

from app.domain.errors import InvalidInput
from app.domain.frames import Frame, frame_of
from app.domain.images import Box, ImageLabels
from app.services.images import ImageService


class FillService:
    """Labels the untouched frames between two labelled ones by moving each box in a straight line."""

    def __init__(self, images: ImageService):
        self._images = images

    def fill(self, project_id: str, end: str) -> dict:
        start, gap = self._gap(project_id, end)
        first, last = self._boxes(project_id, start.name), self._boxes(project_id, end)
        pairs = match(first, last)
        if not pairs:
            raise InvalidInput(f"{start.name} ile bu karede aynı gruptan kutu yok, ara doldurulamadı.")
        filled = []
        for frame, share in zip(gap, shares([start, *gap, frame_of(end)]), strict=True):
            boxes = tuple(between(a, b, share, n) for n, (a, b) in enumerate(pairs))
            now = self._images.get_image(project_id, frame.name)["labels"]
            saved = self._images.save_image(project_id, frame.name, ImageLabels(boxes, False, now["revision"]))
            filled.append({"name": frame.name, "revision": saved["revision"]})
        return {
            "start": start.name,
            "images": filled,
            "objects": len(pairs),
            "unmatched": len(first) + len(last) - 2 * len(pairs),
        }

    def _gap(self, project_id: str, end: str) -> tuple[Frame, list[Frame]]:
        video = frame_of(end).video
        items = [(frame_of(i["name"]), i) for i in self._images.list_images(project_id)]
        same = [(f, i) for f, i in items if f.video == video]
        at = next((n for n, (f, _) in enumerate(same) if f.name == end), None)
        if at is None or not same[at][1]["boxes"]:
            raise InvalidInput("Önce bu kareye kutu koy. Doldurma, etiketli iki karenin arasında çalışır.")
        gap: list[Frame] = []
        for frame, item in reversed(same[:at]):
            if item["boxes"]:
                if not gap:
                    raise InvalidInput("Hemen önceki kare zaten etiketli, arada boş kare yok.")
                return frame, gap[::-1]
            if item["done"]:
                raise InvalidInput(f"{frame.name} kutusuz tamamlanmış. Nesne arada kaybolduğu için doldurulmadı.")
            gap.append(frame)
        raise InvalidInput("Bu videoda daha önce etiketlenmiş bir kare yok.")

    def _boxes(self, project_id: str, name: str) -> list[Box]:
        return [Box(**b) for b in self._images.get_image(project_id, name)["labels"]["boxes"]]


def shares(frames: list[Frame]) -> list[float]:
    """Where the inner frames sit between the outer two: by time when known, else by order."""
    times = [f.time for f in frames]
    if None in times or any(b <= a for a, b in pairwise(times)):
        times = list(range(len(frames)))
    span = times[-1] - times[0]
    return [(t - times[0]) / span for t in times[1:-1]]


def match(first: list[Box], last: list[Box]) -> list[tuple[Box, Box]]:
    """Pairs boxes of one group, nearest first."""

    def distance(a: Box, b: Box) -> float:
        return abs(a.x + a.w / 2 - b.x - b.w / 2) + abs(a.y + a.h / 2 - b.y - b.h / 2) + abs(a.w - b.w) + abs(a.h - b.h)

    options = sorted(
        ((distance(a, b), i, j) for i, a in enumerate(first) for j, b in enumerate(last) if a.group_id == b.group_id)
    )
    used_a: set[int] = set()
    used_b: set[int] = set()
    out = []
    for _, i, j in options:
        if i not in used_a and j not in used_b:
            used_a.add(i)
            used_b.add(j)
            out.append((first[i], last[j]))
    return out


def between(a: Box, b: Box, share: float, number: int) -> Box:
    def mix(p: float, q: float) -> float:
        return p + (q - p) * share

    return replace(a, id=f"ara-{number}", x=mix(a.x, b.x), y=mix(a.y, b.y), w=mix(a.w, b.w), h=mix(a.h, b.h))
