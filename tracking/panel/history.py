"""One line per panel run in tracking/.panel-cache/history.jsonl: the numbers behind
«Show history», «Show details» and «Show merge history». Kept for 48 h."""
import json
import os
from datetime import datetime, timedelta

KEEP = timedelta(hours=48)


def append(path: str, now: datetime, values: dict) -> list[dict]:
    rows = load(path)
    rows = [r for r in rows if now - datetime.fromisoformat(r["at"]) <= KEEP]
    rows.append({"at": now.isoformat(), **values})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(json.dumps(r) for r in rows) + "\n")
    os.replace(tmp, path)
    return rows


def load(path: str) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]
    except (OSError, ValueError):
        return []


def extremes(rows: list[dict], key: str, since: datetime) -> tuple | None:
    """(now, lowest, lowest_at, highest, highest_at) over the rows since a time."""
    pts = [(datetime.fromisoformat(r["at"]), r[key]) for r in rows
           if r.get(key) is not None and datetime.fromisoformat(r["at"]) >= since]
    if not pts:
        return None
    lo = min(pts, key=lambda p: p[1])
    hi = max(pts, key=lambda p: p[1])
    return pts[-1][1], lo[1], lo[0], hi[1], hi[0]


def series(rows: list[dict], key: str, since: datetime) -> list[float]:
    return [r[key] for r in rows if r.get(key) is not None and datetime.fromisoformat(r["at"]) >= since]
