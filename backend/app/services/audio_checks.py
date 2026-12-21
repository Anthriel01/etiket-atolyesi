import re
from collections.abc import Callable
from pathlib import Path
from statistics import median
from typing import Protocol

from app.domain.audio import AudioRecord
from app.domain.checks import Finding, report

LETTERS = "a-zçğıöşüâîûA-ZÇĞİÖŞÜÂÎÛ"
PUNCTUATION = r".,!?;:'’‘\"“”«»()…%/\-–—"


class Rule(Protocol):
    """Looks at every record of a source. A new check is one more class in RULES."""

    def run(self, records: list[AudioRecord]) -> Finding: ...


class TextRule:
    """A check that needs nothing but one transcript."""

    def __init__(self, id: str, title: str, hint: str, test: Callable[[str], str | None]):
        self._head = (id, title, hint)
        self._test = test

    def run(self, records: list[AudioRecord]) -> Finding:
        found = Finding(*self._head)
        for r in records:
            if detail := self._test(r.text):
                found.add(r.key, r.title, detail)
        return found


class SpeedRule:
    """Compares each clip with the usual pace of its own source, so slow or fast speakers are fine."""

    LOW, HIGH = 0.55, 1.5
    USUAL = 12.5  # letters per second in read Turkish, used while a source has too few clips
    ENOUGH = 20

    def run(self, records: list[AudioRecord]) -> Finding:
        found = Finding(
            "speed", "Metin ile süre uyuşmuyor",
            "Bu kaynağın normal konuşma hızına göre metin çok kısa ya da çok uzun. Eksik ya da fazla yazılmış olabilir; uzun duraklamalı okuma da olabilir, dinleyip karar ver.",
        )
        paces = [
            (r, len(re.sub(r"\s", "", r.text)) / r.duration)
            for r in records
            if r.duration and r.duration >= 1 and r.text.strip()
        ]
        usual = median(p for _, p in paces) if len(paces) >= self.ENOUGH else self.USUAL
        for r, pace in paces:
            if pace < usual * self.LOW:
                found.add(r.key, r.title, f"Metin kısa: saniyede {pace:.0f} harf, normali {usual:.0f}")
            elif pace > usual * self.HIGH:
                found.add(r.key, r.title, f"Metin uzun: saniyede {pace:.0f} harf, normali {usual:.0f}")
        return found


def _loop(text: str) -> str | None:
    """A word or short phrase said three times in a row, the usual sign of a model stuck in a loop."""
    words = re.findall(r"\w+", text.replace("İ", "i").replace("I", "ı").lower())
    for size in range(1, 7):
        run = 0
        for i in range(size, len(words)):
            run = run + 1 if words[i] == words[i - size] else 0
            if run == 2 * size:
                return "“" + " ".join(words[i - size + 1 : i + 1]) + "” art arda tekrarlanıyor"
    return None


def _found(pattern: str) -> Callable[[str], str | None]:
    compiled = re.compile(pattern)

    def test(text: str) -> str | None:
        hits = list(dict.fromkeys(compiled.findall(text)))
        return ", ".join(hits[:6]) if hits else None

    return test


def _spacing(text: str) -> str | None:
    if not text.strip():
        return None
    if text != text.strip():
        return "Başında ya da sonunda boşluk var"
    if "  " in text:
        return "Art arda boşluk var"
    return "Noktalamadan önce boşluk var" if re.search(r"\s[.,!?;:]", text) else None


RULES: tuple[Rule, ...] = (
    TextRule("empty", "Transkript boş", "Dinleyip yaz ya da sorunlu işaretle.", lambda t: None if t.strip() else "Metin yok"),
    SpeedRule(),
    TextRule("loop", "Takılıp tekrar eden metin", "Konuşma tanıma modelleri bazen aynı sözü döngüye sokar.", _loop),
    TextRule(
        "symbol", "Beklenmeyen karakter", "Türkçe metinde olmaması gereken işaret ya da harf.",
        _found(rf"[^{LETTERS}\d\s{PUNCTUATION}]"),
    ),
    TextRule("foreign", "q, w, x geçen kelime", "Yabancı ad olabilir ya da yanlış yazılmış olabilir.", _found(r"\b\w*[qwxQWX]\w*\b")),
    TextRule("digit", "Rakamla yazılmış sayı", "Eğitimde sayıları yazıyla istiyorsan okunduğu gibi yaz.", _found(r"\d[\d.,:]*")),
    TextRule("space", "Boşluk hatası", "Fazla boşlukları sil.", _spacing),
)


def check_audio(records: list[AudioRecord], length: Callable[[Path], float | None], file: Callable[[str], Path] | None) -> list[dict]:
    """`file` is given when opening clips is cheap; it fills in durations the data does not have."""
    if file:
        records = [
            r if r.duration else AudioRecord(r.key, r.title, r.text, length(file(r.key)), r.words) for r in records
        ]
    return report([rule.run(records) for rule in RULES])
