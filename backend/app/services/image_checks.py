from itertools import combinations

from app.domain.checks import Finding, report
from app.domain.errors import AppError
from app.services.images import ImageService

SAME = 0.85  # overlap above which two boxes describe one object
TINY = 3  # pixels
HUGE = 0.9  # share of the image


def check_images(images: ImageService, project_id: str) -> list[dict]:
    names = {g["id"]: g["name"] for g in images.get_groups(project_id)}
    double = Finding("double", "Üst üste iki kutu", "Aynı nesne iki kez etiketlenmiş olabilir, birini sil.")
    tiny = Finding("tiny", "Çok küçük kutu", "Yanlışlıkla çizilmiş olabilir ya da nesne ayırt edilemeyecek kadar uzakta.")
    huge = Finding("huge", "Görselin neredeyse tamamı kutu", "Yanlışlıkla çizilmiş olabilir.")
    unread = Finding("unread", "Açılamayan görsel", "Dosya bozuk. Klasörden çıkar ya da yenisiyle değiştir.")
    open_ = Finding("open", "Kontrol edilmemiş kutular", "Ajanın ya da ara doldurmanın koyduğu kutular olabilir. Bakıp tamam işaretle.")
    for item in images.list_images(project_id):
        name = item["name"]
        try:
            info = images.get_image(project_id, name)
        except AppError as e:
            unread.add(name, name, str(e))
            continue
        boxes = info["labels"]["boxes"]
        for a, b in combinations(boxes, 2):
            if overlap(a, b) >= SAME:
                pair = " ve ".join(sorted({names.get(a["group_id"], "?"), names.get(b["group_id"], "?")}))
                double.add(name, name, pair)
        for b in boxes:
            w, h = b["w"] * info["width"], b["h"] * info["height"]
            if min(w, h) < TINY:
                tiny.add(name, name, f"{names.get(b['group_id'], '?')}, {w:.0f} × {h:.0f} piksel")
            if b["w"] * b["h"] > HUGE:
                huge.add(name, name, names.get(b["group_id"], "?"))
        if boxes and not info["labels"]["done"]:
            open_.add(name, name, f"{len(boxes)} kutu")
    return report([unread, double, tiny, huge, open_])


def overlap(a: dict, b: dict) -> float:
    """Intersection over union."""
    w = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    h = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / (a["w"] * a["h"] + b["w"] * b["h"] - w * h)
