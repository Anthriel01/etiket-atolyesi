import random
from collections import Counter, defaultdict
from collections.abc import Mapping
from typing import Literal

from app.domain.frames import frame_of

SplitBy = Literal["none", "video", "mixed"]


def choose_validation(groups: Mapping[str, set[str]], by: SplitBy, share: float) -> tuple[frozenset[str], list[str]]:
    """Picks validation images. `groups` maps every image to the names of the groups on it."""
    if by == "none":
        return frozenset(), []
    if by == "mixed":
        names = sorted(groups)
        count = min(max(1, round(len(names) * share)), len(names) - 1)
        val = frozenset(random.Random(0).sample(names, count)) if count > 0 else frozenset()
        notes = [] if val else ["Ayırmak için en az 2 etiketli görsel gerekir."]
        return val, notes + _missing(groups, val)
    videos: dict[str, list[str]] = defaultdict(list)
    for name in groups:
        videos[frame_of(name).video].append(name)
    if len(videos) < 2:
        return frozenset(), ["Etiketli görsellerin hepsi tek videodan. Videoya göre doğrulama ayrılamadı."]
    chosen = _pick(videos, groups, share)
    val = frozenset(n for v in chosen for n in videos[v])
    if not val:
        return val, ["Her grup tek bir videoda geçtiği için doğrulama ayrılamadı. Başka videolar ekle."]
    notes = []
    real = len(val) / len(groups)
    if abs(real - share) > 0.1:
        notes.append(f"Videolar bölünmediği için doğrulama payı %{real * 100:.0f} oldu.")
    return val, notes + _missing(groups, val)


def _pick(videos: Mapping[str, list[str]], groups: Mapping[str, set[str]], share: float) -> set[str]:
    """Whole videos whose size comes closest to the share, leaving every group some training images."""
    holders = Counter(g for names in videos.values() for g in {g for n in names for g in groups[n]})
    free = [v for v in sorted(videos) if all(holders[g] > 1 for n in videos[v] for g in groups[n])]
    target = share * len(groups)
    reachable: dict[int, tuple[str, ...]] = {0: ()}
    for v in free:
        for size, used in list(reachable.items()):
            reachable.setdefault(size + len(videos[v]), (*used, v))
    everything = {g for gs in groups.values() for g in gs}
    for size in sorted(reachable, key=lambda s: (abs(s - target), s)):
        used = set(reachable[size])
        left = {g for v, names in videos.items() if v not in used for n in names for g in groups[n]}
        if used and len(used) < len(videos) and left == everything:
            return used
    return set()


def _missing(groups: Mapping[str, set[str]], val: frozenset[str]) -> list[str]:
    if not val:
        return []
    everything = {g for gs in groups.values() for g in gs}
    seen = {g for n in val for g in groups[n]}
    lost = sorted(everything - seen)
    return [f"Doğrulamada hiç örneği olmayan grup: {', '.join(lost)}."] if lost else []
