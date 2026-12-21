import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from app.domain.errors import Conflict, InvalidInput, NotFound
from app.services.images import ImageService

Mode = Literal["auto", "step"]
ACTIVE = ("working", "review")


@dataclass
class Session:
    project_id: str
    mode: Mode
    limit: int | None  # auto only; None: until the user stops it
    queue: list[str]
    phase: str = "working"  # working | review | finished | stopped
    author: str | None = None  # None until an agent joins
    current: str | None = None  # handed to the agent, boxes not back yet
    last: str | None = None  # boxes just arrived
    placed: int = 0  # how many boxes `last` got
    labelled: list[str] = field(default_factory=list)
    empty: int = 0
    ready_at: float = 0.0
    seen: float = 0.0


class LiveService:
    """The user opens a session, an agent works through its images one by one while the page follows.

    Unlike suggestions, boxes are saved at once: opening the session is the user's consent, it covers
    one project, and it ends the moment the user stops it. Images are never marked done here.
    """

    def __init__(self, images: ImageService, pause: float = 1.5, clock: Callable[[], float] = time.monotonic):
        self._images = images
        self._pause = pause  # keeps finished boxes on screen long enough to be seen
        self._clock = clock
        self._session: Session | None = None
        self._changed = threading.Condition()

    # user

    def start(self, project_id: str, mode: Mode, limit: int | None) -> dict:
        if limit is not None and limit < 1:
            raise InvalidInput("Görsel sayısı en az 1 olmalı.")
        if not self._images.get_groups(project_id):
            raise InvalidInput("Önce en az bir grup oluştur. Ajan yalnız var olan gruplarla etiketler.")
        queue = [i["name"] for i in self._images.list_images(project_id) if self._untouched(i)]
        if not queue:
            raise InvalidInput("Etiketlenecek görsel kalmadı: hepsinde kutu ya da tamam işareti var.")
        with self._changed:
            if self._session and self._session.phase in ACTIVE:
                raise Conflict("Zaten süren bir canlı oturum var. Önce onu durdur.")
            self._session = Session(project_id, mode, limit if mode == "auto" else None, queue)
            self._changed.notify_all()
            return self._view(self._session)

    def state(self) -> dict | None:
        with self._changed:
            return self._view(self._session) if self._session else None

    def advance(self) -> dict:
        with self._changed:
            s = self._active()
            if s.phase != "review":
                raise Conflict("Ajan henüz bu görseli bitirmedi.")
            s.phase = "working" if s.queue else "finished"
            self._changed.notify_all()
            return self._view(s)

    def stop(self) -> dict:
        with self._changed:
            s = self._active()
            s.phase, s.current = "stopped", None
            self._changed.notify_all()
            return self._view(s)

    # agent

    def claim(self, author: str, wait: float) -> dict:
        """Next image for the agent. Waits for the user up to `wait` seconds, then says "wait"."""
        until = self._clock() + wait
        with self._changed:
            while True:
                s, now = self._session, self._clock()
                if s:
                    s.seen = now
                    if s.phase in ACTIVE:
                        s.author = author
                    if s.phase not in ACTIVE:
                        return {"state": "finished", "message": "Canlı oturum bitti. Yeni görsel isteme."}
                    if s.phase == "working" and now >= s.ready_at:
                        if s.current or self._take(s):
                            return self._task(s)
                        s.phase = "finished"
                        continue
                left = until - now
                if s and s.phase == "working":
                    left = min(left, max(0.0, s.ready_at - now))
                if until <= now:
                    return {"state": "wait", "message": self._why(s)}
                self._changed.wait(left)

    def place(self, name: str, boxes: list) -> dict:
        with self._changed:
            s = self._active()
            s.seen = self._clock()
            if s.current != name:
                raise Conflict(f"Sıradaki görsel bu değil. Beklenen: {s.current or 'yok, önce sıradakini iste'}.")
            if boxes:
                self._images.add_named_boxes(s.project_id, name, boxes)
            else:
                s.empty += 1
            s.labelled.append(name)
            s.current, s.last, s.placed = None, name, len(boxes)
            s.ready_at = self._clock() + self._pause
            if s.mode == "step":
                s.phase = "review"
            elif not s.queue or (s.limit is not None and len(s.labelled) >= s.limit):
                s.phase = "finished"
            self._changed.notify_all()
            return {"state": s.phase, "placed": len(boxes), "labelled": len(s.labelled)}

    # internals

    def _take(self, s: Session) -> bool:
        """Skips images the user labelled or removed since the session began."""
        while s.queue:
            name = s.queue.pop(0)
            try:
                labels = self._images.get_image(s.project_id, name)["labels"]
            except (NotFound, InvalidInput):
                continue
            if not labels["boxes"] and not labels["done"]:
                s.current = name
                return True
        return False

    def _task(self, s: Session) -> dict:
        assert s.current
        info = self._images.get_image(s.project_id, s.current)
        return {
            "state": "image",
            "project_id": s.project_id,
            "name": s.current,
            "width": info["width"],
            "height": info["height"],
            "groups": [g["name"] for g in self._images.get_groups(s.project_id)],
        }

    def _active(self) -> Session:
        if not self._session or self._session.phase not in ACTIVE:
            raise Conflict("Süren bir canlı oturum yok. Kullanıcı durdurmuş ya da hiç başlatmamış.")
        return self._session

    def _view(self, s: Session) -> dict:
        return {
            "project_id": s.project_id, "mode": s.mode, "limit": s.limit, "phase": s.phase,
            "author": s.author, "current": s.current, "last": s.last, "placed": s.placed, "labelled": list(s.labelled),
            "empty": s.empty, "left": len(s.queue) + bool(s.current),
            "silent": round(self._clock() - s.seen) if s.seen else None,
        }

    @staticmethod
    def _untouched(item: dict) -> bool:
        return not item["done"] and not item["boxes"]

    @staticmethod
    def _why(s: Session | None) -> str:
        if not s:
            return "Kullanıcı henüz oturum açmadı: Görsel ekranında “Ajanla etiketle” düğmesine basmalı. Yeniden iste."
        return "Kullanıcı son görseli kontrol ediyor. Yeniden iste."
