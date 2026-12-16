"""Read tracking/notes.txt and judge each note. Pure, except write_notes (atomic).

Line format: `TAG [SUBJECT]: text`, with optional `@2026-12-16T16:25Z` (written at,
UTC) and `ttl=72h`. YOU notes must carry `WHERE:` and `SAY:` or they are refused.
"""
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .links import PullRequest

TAGS = ("YOU", "NEXT", "HOLD", "DONE", "DECIDED")
DEFAULT_TTL = {
    "YOU": timedelta(hours=72),
    "NEXT": timedelta(minutes=30),
    "HOLD": timedelta(hours=48),
    "DONE": None,
    "DECIDED": timedelta(hours=24),
}
LINE = re.compile(r"^(YOU|NEXT|HOLD|DONE|DECIDED)(?:\s+([^:]+?))?\s*:\s*(.*)$")
STAMP = re.compile(r"\s@(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})Z\b")
TTL = re.compile(r"\sttl=(\d+)h\b")
PR_REF = re.compile(r"(?:#|PR\s?)(\d+)\b")
CONDITION = re.compile(r"\b(not|until|after|before|when|if|once)\b", re.I)

OK, STALE, HIDDEN, CONTRADICTED = "ok", "stale", "hidden", "contradicted"


@dataclass(frozen=True)
class Note:
    tag: str
    subject: str
    text: str
    written_at: datetime | None
    ttl: timedelta | None
    what: str = ""
    where: str = ""
    say: str = ""
    raw: str = ""


@dataclass(frozen=True)
class Judged:
    note: Note
    verdict: str
    why: str = ""


def parse_line(line: str) -> Note | None:
    line = line.rstrip("\n")
    if not line.strip() or line.lstrip().startswith("#"):
        return None
    m = LINE.match(line.strip())
    if not m:
        return None
    tag, subject, body = m.group(1), (m.group(2) or "").strip(), m.group(3)
    padded = " " + body
    stamp = STAMP.search(padded)
    written = (datetime.fromisoformat(stamp.group(1)).replace(tzinfo=timezone.utc)
               if stamp else None)
    ttl_m = TTL.search(padded)
    ttl = timedelta(hours=int(ttl_m.group(1))) if ttl_m else DEFAULT_TTL[tag]
    text = TTL.sub("", STAMP.sub("", padded)).strip()
    what, where, say = text, "", ""
    if tag == "YOU":
        parts = [p.strip() for p in text.split("|")]
        what = parts[0]
        for p in parts[1:]:
            key, _, value = p.partition(":")
            if key.strip().upper() == "WHERE":
                where = value.strip()
            elif key.strip().upper() == "SAY":
                say = value.strip()
    return Note(tag, subject, text, written, ttl, what, where, say, line)


def parse_notes(text: str) -> tuple[list[Note], list[str]]:
    """Return (notes, refused lines). A YOU without WHERE and SAY is refused."""
    notes, refused = [], []
    for line in text.splitlines():
        n = parse_line(line)
        if n is None:
            if line.strip() and not line.lstrip().startswith("#"):
                refused.append(f"unknown line: {line.strip()[:80]}")
            continue
        if n.tag == "YOU" and not (n.where and n.say):
            refused.append(f"YOU without WHERE/SAY: {line.strip()[:80]}")
            continue
        notes.append(n)
    return notes, refused


def _claims_contradicted(text: str, prs: dict[int, PullRequest]) -> str:
    low = text.lower()
    for m in PR_REF.finditer(text):
        pr = prs.get(int(m.group(1)))
        if not pr:
            continue
        before = low[max(0, m.start() - 40):m.start()]
        if CONDITION.search(before):
            continue
        after = low[m.end():m.end() + 40]
        window = before + after
        if re.search(r"\bmerged\b", window) and pr.state == "OPEN":
            return f"#{pr.number} is still open"
        if re.search(r"\bgreen\b", window) and (pr.checks != "pass" or pr.conflict):
            return f"#{pr.number} is not green ({pr.checks})"
    return ""


def judge(notes: list[Note], prs: list[PullRequest], now: datetime) -> list[Judged]:
    by_number = {p.number: p for p in prs}
    newest_decided: dict[str, datetime] = {}
    for n in notes:
        if n.tag == "DECIDED" and n.written_at:
            newest_decided[n.subject] = max(n.written_at, newest_decided.get(n.subject, n.written_at))
    out = []
    for n in notes:
        age = now - n.written_at if n.written_at else timedelta(0)
        refs = [by_number.get(int(r)) for r in PR_REF.findall(n.text)]
        refs = [r for r in refs if r]
        if refs and all(r.state in ("MERGED", "CLOSED") for r in refs) and n.tag != "DONE":
            out.append(Judged(n, HIDDEN, "every cited PR is merged or closed"))
            continue
        if n.tag != "DECIDED" and n.subject in newest_decided and n.written_at \
                and n.written_at < newest_decided[n.subject]:
            out.append(Judged(n, HIDDEN, "a newer decision replaced it"))
            continue
        why = _claims_contradicted(n.text, by_number)
        if why:
            out.append(Judged(n, CONTRADICTED, why))
            continue
        if n.ttl is not None and age > n.ttl:
            gone = (n.tag == "NEXT" and age > 4 * n.ttl) or n.tag == "DECIDED"
            out.append(Judged(n, HIDDEN if gone else STALE, f"{int(age.total_seconds() // 3600)}h old"))
            continue
        out.append(Judged(n, OK))
    return out


def done_ids(notes: list[Note]) -> set[str]:
    return {n.subject for n in notes if n.tag == "DONE" and n.subject}


def write_notes(path: str, lines: list[str]) -> None:
    """Write the whole file through a temp file and rename, so readers never see half a file."""
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".notes.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines).rstrip("\n") + "\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
