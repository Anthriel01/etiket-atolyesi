from dataclasses import asdict, dataclass, field


@dataclass(slots=True)
class Finding:
    """One kind of possible mistake and where it occurs."""

    id: str
    title: str
    hint: str
    items: list[dict] = field(default_factory=list)  # {key, label, detail}

    def add(self, key: str, label: str, detail: str) -> None:
        self.items.append({"key": key, "label": label, "detail": detail})


LIMIT = 300  # listed per kind; the total is still reported


def report(findings: list[Finding]) -> list[dict]:
    return [asdict(f) | {"items": f.items[:LIMIT], "total": len(f.items)} for f in findings if f.items]
