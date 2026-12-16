"""Read tracking/checklist.md: `## Section` headings and `- [ ]` / `- [x]` items."""
import re
from dataclasses import dataclass

ITEM = re.compile(r"^\s*-\s*\[( |x|X)\]\s*(.+)$")


@dataclass(frozen=True)
class Group:
    name: str
    items: tuple[tuple[bool, str], ...]

    @property
    def done(self) -> int:
        return sum(1 for ok, _ in self.items if ok)


def parse_checklist(text: str) -> list[Group]:
    groups: list[tuple[str, list[tuple[bool, str]]]] = []
    for line in text.splitlines():
        if line.startswith("## "):
            groups.append((line[3:].strip(), []))
            continue
        m = ITEM.match(line)
        if m:
            if not groups:
                groups.append(("Geral", []))
            groups[-1][1].append((m.group(1).lower() == "x", m.group(2).strip()))
    return [Group(name, tuple(items)) for name, items in groups]
