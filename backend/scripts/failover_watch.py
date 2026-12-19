"""Watch the cluster during the live primary failover (DIF-04).

Once a second, with the API's own user (copilot_app) and the API's own driver settings:
one read of the knowledge base and one insert in memory_audit (op "resilience_probe").
Each line shows the primary, the latency of both, and any error. When Atlas restarts
the primary, the screen shows the election and whether a read or write was lost.

Run: python -m scripts.failover_watch [--seconds 300]   (Ctrl-C stops; exit 1 if a write was lost)
"""

import argparse
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import datetime

from pymongo.errors import PyMongoError

from copilot import db
from copilot.cluster import PrimaryWatch, utc_now
from copilot.config import get_settings
from copilot.memory.long_term import AuditEntry, Origin

TICK_SECONDS = 1.0
DEFAULT_SECONDS = 300  # Atlas starts the election ~2 min after the click (measured on the M10)


@dataclass(frozen=True)
class Step:
    """One timed operation: its latency, or the error that stopped it."""

    millis: float | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass(frozen=True)
class Tick:
    at: datetime
    primary: str | None
    read: Step
    write: Step


def timed(operation) -> Step:
    started = time.monotonic()
    try:
        operation()
    except PyMongoError as error:
        return Step(None, type(error).__name__)
    return Step((time.monotonic() - started) * 1000)


class Probe:
    """One read and one write per tick, both retried by the driver like the API's."""

    def __init__(self, read, write, watch: PrimaryWatch, clock=utc_now):
        self._read, self._write, self._watch, self._clock = read, write, watch, clock

    def tick(self, number: int) -> Tick:
        read = timed(self._read)
        write = timed(lambda: self._write(number))
        return Tick(self._clock(), self._watch.primary, read, write)


def step_text(step: Step) -> str:
    return f"{step.millis:7.0f} ms" if step.ok else f"FAIL {step.error}"


def tick_line(tick: Tick) -> str:
    primary = tick.primary or "(no primary: election)"
    return f"{tick.at:%H:%M:%S}  primary {primary:<48} read {step_text(tick.read):<22} write {step_text(tick.write)}"


def summary(ticks: list[Tick], watch: PrimaryWatch) -> list[str]:
    """Final lines: primary changes, lost operations and the slowest write."""
    lost_reads = sum(not tick.read.ok for tick in ticks)
    lost_writes = sum(not tick.write.ok for tick in ticks)
    slowest = max((tick.write.millis for tick in ticks if tick.write.ok), default=0.0)
    lines = [f"primary change {change.at:%H:%M:%S}: {change.old} -> {change.new}" for change in watch.changes()]
    lines.append(
        f"{len(ticks)} ticks: {lost_reads} reads lost, {lost_writes} writes lost, slowest write {slowest:.0f} ms"
    )
    return lines


def probe_writer(audit, tenant_id: str, run_id: str):
    def write(number: int) -> None:
        entry = AuditEntry(
            op="resilience_probe",
            namespace=(tenant_id, "failover-watch", run_id),
            key="tick",
            before=None,
            after=str(number),
            reason="DIF-04 live primary failover probe",
            origin=Origin(run_id),
        )
        audit.insert_one(entry.document())

    return write


def parse_args(argv) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seconds", type=int, default=DEFAULT_SECONDS, help="how long to watch")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    settings = get_settings()
    watch = PrimaryWatch()
    ticks: list[Tick] = []
    with db.connect(settings, settings.app_user, listeners=[watch]) as client:
        app_db = client[settings.mongodb_db]
        probe = Probe(
            read=lambda: app_db[db.KNOWLEDGE].find_one({}, {"_id": 1}),
            write=probe_writer(app_db[db.MEMORY_AUDIT], settings.tenant_id, uuid.uuid4().hex[:8]),
            watch=watch,
        )
        client.admin.command("ping")  # waits until the driver has found the primary, so tick 0 is not "election"
        print(f"watching for {args.seconds} s; now start the failover in Atlas (Ctrl-C stops)")
        try:
            for number in range(int(args.seconds / TICK_SECONDS)):
                ticks.append(probe.tick(number))
                print(tick_line(ticks[-1]), flush=True)
                time.sleep(TICK_SECONDS)
        except KeyboardInterrupt:
            pass
        lines = summary(ticks, watch)
    print("\n".join(lines))
    return 1 if any(not tick.write.ok for tick in ticks) else 0


if __name__ == "__main__":
    sys.exit(main())
