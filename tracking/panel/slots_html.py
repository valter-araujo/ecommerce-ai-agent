"""The Slots block of the Mac line, drawn like the reference panel (ravis-wt/panel/render_html.py, _slot_row and
_pace_dial): one row per slot with its work, «step N of M», a bar with one segment per step, the step in progress, the
minutes against the time limit, and the Pace dial at the right. Every value is escaped."""
import math
from html import escape as h

from . import ci_runner, ci_slots
from .ci_slots import FREE, NEAR, NOT_READ, RUNNING, STOPPED

SLOT_MARK = {RUNNING: ("▶", "ok"), NEAR: ("▲", "warn"), FREE: ("⏸", "sub"), STOPPED: ("■", "bad"), NOT_READ: ("?", "sub")}
SLOT_HINT = {RUNNING: "Running, and a step finished in the last 2 minutes (green). Pace is on the dial at the right",
             NEAR: "Near its time limit: past 80% of the minutes the workflow gives this job",
             FREE: "Free: no job on this slot",
             STOPPED: "Stopped: the CI runner is not on, so no job can start here",
             NOT_READ: "The jobs of the slot were not read"}
QUIET_HINT = "Running, on the same step for more than 2 minutes (grey). A long step is not a stuck job"
LIMIT_HINT = "Minutes this job has run / minutes after which GitHub cancels it (timeout-minutes in ci.yml)"
STEP_WORD = {"done": "done", "now": "running now", "todo": "not started"}
SITUATION_HINT = {ci_slots.STARTING: "Starting: the job began and no step of it finished yet",
                  ci_slots.ADVANCING: "Advancing: a step finished in the last 2 minutes",
                  ci_slots.NO_CHANGE: "No change: no step finished in the last 2 minutes; a long step is not a stuck job",
                  ci_slots.STUCK: "Stuck: no step finished in the last 2 minutes and the job is past 80% of its time limit"}
SITUATION_TONE = {ci_slots.ADVANCING: "ok", ci_slots.STUCK: "warn"}
TITLE_CHARS = 40
QUEUE_SHOWN = 4

PACE_HINT = ("How fast the job goes against its own earlier green runs: the usual time to reach the step it is on, over the time "
             "it took now. Read left to right: the tick in the middle = usual pace; left = slower; right = faster.")
PACE_SLOW, PACE_FAST = 0.8, 1.2
DIAL_SPAN = 0.5
DIAL_RADIUS, DIAL_CENTER = 30.5, (40, 35)
DIAL_HALF_WIDTH = 2.5
DIAL_GAP_PX = 2
QUARTER_TURN = 90
MARKER_TURN_LIMIT = 78
MARKER_RADIUS = 23.3
FULL_PERCENT = 100


def _dial_point(pace, radius=DIAL_RADIUS):
    turn = (max(1 - DIAL_SPAN, min(1 + DIAL_SPAN, pace)) - 1) / DIAL_SPAN * math.pi / 2
    return DIAL_CENTER[0] + radius * math.sin(turn), DIAL_CENTER[1] - radius * math.cos(turn)


def _dial_pace_of(length_px):
    return length_px / DIAL_RADIUS / (math.pi / 2) * DIAL_SPAN


def _dial_part(start, end, tone, round_start=False, round_end=False):
    outer, inner = DIAL_RADIUS + DIAL_HALF_WIDTH, DIAL_RADIUS - DIAL_HALF_WIDTH
    (ox1, oy1), (ox2, oy2) = _dial_point(start, outer), _dial_point(end, outer)
    (ix1, iy1), (ix2, iy2) = _dial_point(start, inner), _dial_point(end, inner)
    cap = f"A{DIAL_HALF_WIDTH} {DIAL_HALF_WIDTH} 0 0 1"
    far_edge = f"{cap} {ix2:.2f} {iy2:.2f}" if round_end else f"L{ix2:.2f} {iy2:.2f}"
    near_edge = f"{cap} {ox1:.2f} {oy1:.2f}" if round_start else "Z"
    return (f'<path class="{tone}" d="M{ox1:.2f} {oy1:.2f} A{outer} {outer} 0 0 1 {ox2:.2f} {oy2:.2f} {far_edge} '
            f'A{inner} {inner} 0 0 0 {ix1:.2f} {iy1:.2f} {near_edge}"/>')


DIAL_TICK = (f'<line class="tick" x1="{DIAL_CENTER[0]}" y1="{DIAL_CENTER[1] - DIAL_RADIUS - DIAL_HALF_WIDTH}" '
             f'x2="{DIAL_CENTER[0]}" y2="{DIAL_CENTER[1] - DIAL_RADIUS + DIAL_HALF_WIDTH}"/>')


def _dial_arcs(known):
    low, high = 1 - DIAL_SPAN, 1 + DIAL_SPAN
    cap, half_gap = _dial_pace_of(DIAL_HALF_WIDTH), _dial_pace_of(DIAL_GAP_PX / 2)
    if not known:
        return _dial_part(low + cap, high - cap, "usual", True, True)
    return (_dial_part(low + cap, PACE_SLOW - half_gap, "slow", round_start=True)
            + _dial_part(PACE_SLOW + half_gap, PACE_FAST - half_gap, "usual")
            + _dial_part(PACE_FAST + half_gap, high - cap, "fast", round_end=True) + DIAL_TICK)


def _dial_marker(pace):
    turn = max(-MARKER_TURN_LIMIT, min(MARKER_TURN_LIMIT, (pace - 1) / DIAL_SPAN * QUARTER_TURN))
    x, y = _dial_point(1 + turn / QUARTER_TURN * DIAL_SPAN, MARKER_RADIUS)
    return f'<path class="marker" transform="translate({x:.1f} {y:.1f}) rotate({turn:.0f})" d="M0 -3.3 L3.3 2.7 L-3.3 2.7 Z"/>'


def pace_dial(slot: ci_slots.Slot) -> str:
    """The reference dial: a marker under the arc says where the job is against its usual pace, the percent in the centre."""
    arcs = _dial_arcs(slot.pace is not None)
    percent = ""
    if slot.pace is None:
        idle = slot.state in (FREE, STOPPED, NOT_READ)
        centre = "" if idle else '<text class="mid unknown" x="40" y="34.7" text-anchor="middle">?</text>'
        tone, word = "sub", slot.state if idle else "learning"
        hint = (SLOT_HINT[slot.state] if idle else
                f"Learning: the dial needs {ci_slots.PACE_RUNS_NEEDED} earlier green runs of this job to know its usual pace")
    else:
        percent = f"{slot.pace * FULL_PERCENT:.0f}%"
        centre = f'{_dial_marker(slot.pace)}<text class="mid" x="40" y="34.7" text-anchor="middle">{percent}</text>'
        tone, word, band = (("warn", "slow", f"Slow: under {PACE_SLOW:.0%}") if slot.pace < PACE_SLOW
                            else ("ok", "fast", f"Fast: over {PACE_FAST:.0%}") if slot.pace > PACE_FAST
                            else ("", "usual", f"Usual: {PACE_SLOW:.0%} to {PACE_FAST:.0%}"))
        hint = f"{slot.job}: at {percent} of its usual pace. {band}. The arc runs from 50% to 150%, 100% at the tick"
    said = f'<span class="narrow-only"> · {percent}</span>' if percent else ""
    return (f'<figure class="dial" title="{h(hint)}"><svg viewBox="0 0 80 40" role="img" aria-label="{h(hint)}">{arcs}{centre}</svg>'
            f'<figcaption class="{tone}"><span class="narrow-only sub">pace: </span>{h(word)}{said}</figcaption></figure>')


def _steps_bar(slot) -> tuple[int, str]:
    current = min(slot.steps_done + 1, slot.steps)
    marks = ["done"] * slot.steps_done + ["now"] * (current - slot.steps_done) + ["todo"] * (slot.steps - current)
    segments = "".join(f'<i class="{mark}" title="{h(f"Step {n} of {slot.steps}: {slot.step_names[n - 1]} · {STEP_WORD[mark]}")}"></i>'
                       for n, mark in enumerate(marks, start=1))
    return current, f'<p class="steps">{segments}</p>'


def _work(slot) -> str:
    """What the slot works on, as the reference panel names it: «S2 · #144 · short title», else «S2 · main»."""
    sprint = f"{slot.sprint} · " if slot.sprint else ""
    if not slot.pull_request:
        return f"{sprint}{slot.branch}"
    short = slot.title if len(slot.title) <= TITLE_CHARS else slot.title[:TITLE_CHARS - 1].rstrip() + "…"
    return f"{sprint}#{slot.pull_request} · {short}" if short else f"{sprint}#{slot.pull_request}"


def _stopped_cause(ci) -> str:
    """Which part of the CI runner is off, as measured (ci_runner.CiRunner)."""
    parts = []  # the Lima status of the VM is on its own line already
    if not ci.loop:
        parts.append(f"loop off (tmux {ci_runner.TMUX_SESSION})")
    if ci.variable != ci_runner.VM_NAME:
        parts.append(f"{ci_runner.VARIABLE} not set")
    return " · ".join(parts)


def _idle_row(slot, ci) -> str:
    mark, tone = SLOT_MARK[slot.state]
    words = {FREE: "free · the loop waits for a job", STOPPED: f"stopped · {_stopped_cause(ci)}", NOT_READ: "not read"}
    word = f'<span class="{tone}">{h(words[slot.state])}</span>' if slot.state == STOPPED else f'<span class="sub">· {h(words[slot.state])}</span>'
    return (f'<li><div><p class="slot-head"><span><span class="{tone}" title="{h(SLOT_HINT[slot.state])}">{mark}</span> '
            f'<strong>s1</strong> {word}</span></p></div>{pace_dial(slot)}</li>')


def _busy_row(slot) -> str:
    mark, tone = SLOT_MARK[slot.state]
    hint = SLOT_HINT[slot.state]
    if slot.state == RUNNING and slot.situation != ci_slots.ADVANCING:
        tone, hint = "sub", QUIET_HINT
    current, bar = _steps_bar(slot)
    situation = (f'<span class="chip {SITUATION_TONE.get(slot.situation, "")}" title="{h(SITUATION_HINT[slot.situation])}'
                 f'{h(f" (on this step for {slot.step_minutes} min)") if slot.step_minutes else ""}">{h(slot.situation)}</span>')
    limit = f"{slot.minutes}/{slot.limit_minutes} min" if slot.limit_minutes else f"{slot.minutes} min, no time limit"
    job = (f'<a href="{h(slot.url)}" title="{h(slot.job)}">{h(slot.short_job)}</a>' if slot.url
           else f'<span title="{h(slot.job)}">{h(slot.short_job)}</span>')
    return (f'<li><div><p class="slot-head"><span><span class="{tone}" title="{h(hint)}">{mark}</span> <strong>s1</strong> · '
            f'{h(_work(slot))} · {job}</span><span class="situation">{situation}'
            f'<span class="{tone}" title="{h(hint)}">step {current} of {slot.steps}</span></span></p>{bar}'
            f'<p class="slot-foot sub"><span>{h(slot.step)}</span><span class="{"warn" if slot.state == NEAR else ""}" '
            f'title="{h(LIMIT_HINT)}">{h(limit)}</span></p></div>{pace_dial(slot)}</li>')


def _queue(reading, local) -> str:
    if not reading.queue:
        return ""
    oldest = reading.queue[0]
    minutes = int((reading.read_at - oldest.since).total_seconds() // 60) if reading.read_at and oldest.since else 0
    jobs, runs = sum(len(w.jobs) for w in reading.queue), len(reading.queue)
    rows = "".join(
        f'<tr><td class="nowrap">#{w.run} · {h(w.branch)}{h(f" · PR #{w.pull_request}" if w.pull_request else "")}</td>'
        f'<td class="jobs">{h(", ".join(w.jobs) if w.jobs else "none yet")}</td>'
        f'<td class="nowrap">{int((reading.read_at - w.since).total_seconds() // 60) if w.since else "?"}\u00a0min</td></tr>'
        for w in reading.queue[:QUEUE_SHOWN])
    more = f'<tr class="sub"><td colspan="3">+{len(reading.queue) - QUEUE_SHOWN} more</td></tr>' if len(reading.queue) > QUEUE_SHOWN else ""
    jobs_word = f"{jobs} job{'' if jobs == 1 else 's'}" if jobs else "no job yet (waits for its concurrency group)"
    age = f"{minutes}\u00a0min" if minutes else "<1\u00a0min"
    return (f'<div class="queue"><p class="sub"><b>Queue</b> · {runs} run{"" if runs == 1 else "s"} waiting for s1 · {h(jobs_word)} · oldest {h(age)}</p>'
            f'<table><tr><th>Run · branch</th><th class="jobs">Jobs</th><th>Waiting</th></tr>{rows}{more}</table></div>')


def slots_block(reading: ci_slots.SlotReading, ci, local) -> str:
    """The «Slots · read hh:mm:ss · Pace» band, the row of s1 and the queue behind it."""
    if reading.error:
        return f'<div class="band">Slots</div><p class="sub">{h(reading.error)}</p>'
    slot = reading.slot
    row = _idle_row(slot, ci) if slot.state in (FREE, STOPPED, NOT_READ) else _busy_row(slot)
    read = f"read {local(reading.read_at)}" if reading.read_at else "no reading"
    return (f'<div class="cut"><p class="band slot-bands"><span class="slot-band">Slots <span class="sub read">{read}</span></span>'
            f'<span class="pace-band" title="{h(PACE_HINT)}">Pace</span></p><ul class="vm-slots">{row}</ul>{_queue(reading, local)}</div>')


def slot_cell(reading: ci_slots.SlotReading) -> tuple[str, str]:
    """(pill class, words) for the one-line Mac row: «1/1 slots · 2 queued», «stopped · 6 queued»."""
    slot = reading.slot
    queued = sum(len(w.jobs) for w in reading.queue)
    tail = f" · {queued} queued" if queued else ""
    if slot.state == STOPPED:
        return "off", f"stopped{tail}"
    if slot.state in (RUNNING, NEAR):
        stuck = slot.situation == ci_slots.STUCK
        return ("warn" if stuck else "done"), f"1/1 slots{' · stuck' if stuck else ''}{tail}"
    return "", f"0/1 slots{tail}"


CSS = """
.slot-bands, .vm-slots > li { display:grid; grid-template-columns:minmax(0, 1fr) 96px; column-gap:16px; max-width:900px; align-items:center }
.slot-band { display:flex; align-items:baseline; gap:8px } .pace-band { text-align:center; font-size:10px; white-space:nowrap } .narrow-only { display:none }
.vm-slots { list-style:none; margin:0; padding:0; display:grid; grid-template-columns:minmax(0, 1fr); gap:10px }
.vm-slots .ok { color:var(--ok) } .vm-slots .warn { color:var(--warn); font-weight:600 } .vm-slots .bad { color:var(--bad); font-weight:600 }
.vm-slots .chip { border:1px solid var(--edge); border-radius:10px; padding:0 8px; font-size:var(--t-sm); font-weight:400; color:var(--soft) }
.vm-slots .chip.ok { border-color:var(--ok); color:var(--ok) } .vm-slots .chip.warn { border-color:var(--warn); color:var(--warn) }
.slot-head, .slot-foot { display:flex; justify-content:space-between; gap:12px; margin:0; flex-wrap:wrap } .slot-foot { font-size:var(--t-sm) }
.situation { display:flex; max-width:100%; margin-left:auto; flex-wrap:wrap; justify-content:flex-end; align-items:center; gap:4px 8px }
.situation > span, .slot-foot > span:last-child { white-space:nowrap } .situation > span:last-child { text-align:right }
@media (min-width:641px) { .situation > span:last-child { min-width:7.2em } }
.steps { display:flex; gap:2px; margin:4px 0 } .steps i { flex:1; min-width:2px; height:7px; border-radius:3px; box-sizing:border-box }
.steps i.done { background:var(--ok) } .steps i.todo { border:1px solid var(--edge) }
.steps i.now { border:1px solid var(--warn); background:repeating-linear-gradient(135deg, var(--warn) 0 3px, transparent 3px 6px) }
.dial { margin:0; text-align:center; font-size:11px; line-height:1.2; white-space:nowrap } .dial svg { width:80px; height:40px; display:block; margin:0 auto 2px }
.dial path { stroke:none } .dial path.slow { fill:var(--warn) } .dial path.usual { fill:var(--edge) } .dial path.fast { fill:var(--ok) }
.dial .tick { stroke:var(--ink); stroke-width:1 } .dial path.marker { fill:var(--ink) }
.dial .mid { fill:var(--ink); font-size:13px; font-weight:600 } .dial .mid.unknown { fill:var(--soft) }
.dial .ok { color:var(--ok) } .dial .warn { color:var(--warn) } .dial figcaption { font-size:11px; font-weight:400 }
.queue { max-width:900px; margin-top:10px; border-top:1px dashed var(--line); padding-top:6px } .queue table { max-width:640px }
.slotcol .bad { color:var(--bad); font-weight:600 } .slotcol .warn { color:var(--warn); font-weight:600 } .queue td.nowrap { white-space:nowrap }
@media (min-width:641px) { .vm-slots .slot-head { flex-wrap:nowrap } .vm-slots .slot-head > span:first-child { flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap } }
.wrap-any { overflow-wrap:anywhere; word-break:break-all }
.cells.slots i.warn { background:var(--warn); border-color:var(--warn) }
@media (max-width:640px) { .slot-bands, .vm-slots > li { grid-template-columns:minmax(0, 1fr) } .pace-band { display:none } .narrow-only { display:inline }
  .dial { display:flex; align-items:center; gap:10px; margin-top:4px } .dial svg { width:56px; height:28px; margin:0 } .dial .mid { display:none } .dial figcaption { font-size:var(--t-xs) } .queue .jobs { display:none }
  .slot-foot { flex-wrap:nowrap } .slot-foot > span:first-child { flex:1; min-width:0 } .line .dial figcaption { font-size:var(--t-xs) } }
"""
