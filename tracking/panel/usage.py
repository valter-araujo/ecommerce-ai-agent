"""Refresh the Claude plan usage: `python3 -m tracking.panel.usage` (from the repository root).

Runs `claude -p "/usage" --no-session-persistence` in an empty folder. The CLI answers the slash command itself,
with its own login: no model call, and no token passes through this script. Its lines look like
  Current session: 48% used · resets Oct 28 at 10:30pm (America/Sao_Paulo)
  Current week (all models): 72% used · resets Nov 3 at 12am (America/Sao_Paulo)
  Current week (Fable): 47% used · resets Nov 2 at 11:59pm (America/Sao_Paulo)
The reading goes to tracking/.panel-cache/claude-usage.json. A failed try keeps the old reading.
"""
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(os.path.dirname(HERE), ".panel-cache")
OUT = os.path.join(CACHE_DIR, "claude-usage.json")
EMPTY_FOLDER = os.path.join(CACHE_DIR, "usage-cwd")  # no project, memory or hooks for the CLI to pick up
TIMEOUT_S = 120
LINES = {
    "five": r"Current session:\s*(\d+)% used\s*·\s*resets (.+?) \(",
    "week": r"Current week \(all models\):\s*(\d+)% used\s*·\s*resets (.+?) \(",
    "fable": r"Current week \(Fable\):\s*(\d+)% used(?:\s*·\s*resets (.+?) \()?",
}
OPTIONAL = {"five", "fable"}  # no active 5 h window, or no per-model line on this plan
RESET = re.compile(r"([A-Z][a-z]{2}) (\d{1,2}) at (\d{1,2})(?::(\d{2}))?(am|pm)$")


def reset_iso(text: str, now: float) -> str:
    """«Oct 28 at 10:30pm», local time of this Mac -> ISO UTC. A date more than a day past is next year."""
    m = RESET.match(text.strip())
    if not m:
        raise ValueError(f"reset text {text!r}")
    year = datetime.fromtimestamp(now).year
    local = datetime.strptime(f"{year} {m.group(1)} {m.group(2)} {m.group(3)}:{m.group(4) or '00'}{m.group(5)}",
                              "%Y %b %d %I:%M%p")
    if local.timestamp() < now - 86400:
        local = local.replace(year=year + 1)
    return datetime.fromtimestamp(local.timestamp(), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(text: str, now: float) -> dict:
    reading = {"ts": int(now)}
    for key, pattern in LINES.items():
        m = re.search(pattern, text)
        if not m:
            if key in OPTIONAL:
                continue
            raise ValueError(f"no {key} line in the /usage answer")
        reading[key] = int(m.group(1))
        if m.lastindex and m.lastindex >= 2 and m.group(2):
            reading[f"{key}_resets"] = reset_iso(m.group(2), now)
    if "five" not in reading:
        reading["five"] = 0
    return reading


def main() -> int:
    os.makedirs(EMPTY_FOLDER, exist_ok=True)
    try:
        out = subprocess.run(["claude", "-p", "/usage", "--no-session-persistence"], cwd=EMPTY_FOLDER,
                             capture_output=True, text=True, timeout=TIMEOUT_S, stdin=subprocess.DEVNULL, check=True)
        reading = parse(out.stdout, time.time())
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        print(f"usage not read: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(reading, fh)
    os.replace(tmp, OUT)
    print(json.dumps(reading))
    return 0


if __name__ == "__main__":
    sys.exit(main())
