"""Entry point: `python -m tracking.panel [--watch] [--offline]` from the repository root."""
import argparse
import os
import sys
import tempfile
import time
from datetime import datetime, timezone

from . import render_html, render_text
from .checklist import parse_checklist
from .github import Reading, _load_cache, read_prs, to_prs
from .notes import judge, parse_notes
from .plan import PlanNotUnderstood, parse_plan
from .state import build

TRACKING = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(TRACKING, ".panel-cache", "prs.json")
OUT = os.path.join(TRACKING, "panel.html")


def _read(name: str) -> str:
    with open(os.path.join(TRACKING, name), encoding="utf-8") as fh:
        return fh.read()


def _write_atomic(path: str, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def once(offline: bool) -> str:
    now = datetime.now(timezone.utc)
    try:
        plan = parse_plan(_read("plan.md"))
    except PlanNotUnderstood as exc:
        return f"plano não entendido: {exc}"
    if offline:
        raw, read_at = _load_cache(CACHE)
        reading = Reading(to_prs(raw), read_at, error="offline")
    else:
        reading = read_prs(CACHE, now=now)
    notes, refused = parse_notes(_read("notes.txt"))
    judged = judge(notes, reading.prs, now)
    st = build(plan, reading, judged, refused, parse_checklist(_read("checklist.md")), now)
    _write_atomic(OUT, render_html.render(st, plan, reading.prs))
    return render_text.render(st, plan, reading.prs)


def main() -> int:
    ap = argparse.ArgumentParser(description="Sprint panel: terminal board and tracking/panel.html")
    ap.add_argument("--watch", action="store_true", help="recompute every 30 s")
    ap.add_argument("--offline", action="store_true", help="do not call gh; use the last good answer")
    args = ap.parse_args()
    while True:
        board = once(args.offline)
        if args.watch:
            sys.stdout.write("\033[2J\033[H")
        print(board)
        print(f"\npágina: {OUT}")
        if not args.watch:
            return 0
        time.sleep(30)


if __name__ == "__main__":
    sys.exit(main())
