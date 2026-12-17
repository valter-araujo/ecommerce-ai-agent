"""Classic terminal board: 100 columns, local time, no colour when NO_COLOR is set."""
import textwrap

from datetime import datetime, timezone

from . import activity, config
from .links import IN_PROGRESS, MERGED, WAITING
from .state import State
from .view import FLOW, day_text, now_rows, ready_tasks, short_id, today_rows

WIDTH = 100
RULE = "─" * WIDTH


def _fit(line: str) -> list[str]:
    return textwrap.wrap(line, WIDTH, subsequent_indent="          ") or [""]


def ci_text(ci) -> str:
    reminder = activity.ci_reminder(ci, datetime.now(timezone.utc))
    return (f"CI runner (Mac): {activity.ci_word(ci)} · " + " · ".join(activity.ci_parts(ci)) + f" · {activity.last_run(ci)}"
            + (f" · {reminder}" if reminder else ""))


def agents_text(agents, sessions) -> list[str]:
    if not agents.connected:
        lines = [f" GitHub: not read ({agents.why})"]
    else:
        lines = [" " + activity.agent_line(x) for x in activity.agent_rows(agents.items)] or [" nobody pushed in the last 2 h"]
    if sessions.connected:
        lines += [f" Mac session: {s['name']} · {s['state']}" for s in sessions.items] or [" Mac sessions in this folder: none"]
    else:
        lines.append(f" Mac sessions: not read ({sessions.why})")
    return lines


def render(st: State, plan, prs, ext=None) -> str:
    c, e = st.counts, st.extra_counts
    sprint = plan.current_sprint(st.now_local.date())
    out = [f"Retail Operations Copilot · Sprint {sprint.key} {sprint.name}" if sprint else "Retail Operations Copilot",
           f"{st.now_local:%b %d %H:%M:%S} BRT · {day_text(st)} to the demo (Wed Dec 23, 2 pm)"
           + ("" if st.plan_approved else " · PLAN: PROPOSAL"),
           f"Planned {c[MERGED]}/{c['total']} merged · {c[IN_PROGRESS]} in progress · {c[WAITING]} waiting"
           f"    Extra {e[MERGED]}/{e['total']} merged · {e[IN_PROGRESS]} in progress",
           RULE]
    you = [a for a in st.attention if a.status == "waits for you"]
    other = [a for a in st.attention if a.status != "waits for you"]
    out.append(f"WAITS FOR YOU ({len(you)})")
    for a in you:
        out += _fit(f" {short_id('A', a.what):8} {a.what}")
        out += _fit(f"          WHERE: {a.where}")
        out += _fit(f"          SAY: {a.say}")
    if other:
        out += [RULE, f"NEEDS ATTENTION ({len(other)})"]
        for a in other:
            out += _fit(f" {short_id('A', a.what + a.why):8} {a.status} · {a.what} · {a.why}")
    ready, blocked = ready_tasks(st, plan)
    out += [RULE, f"READY TO START ({len(ready)} in parallel · {len(blocked)} blocked)"]
    for t, _ in ready:
        out += _fit(f" {t.id:8} {t.text} · {t.owner}")
    out += [RULE, "NOW"]
    rows = now_rows(st, plan, prs, ext.mac_flow if ext else None)
    mark = {"done": "█", "now": "▒", "wait": "░", "fail": "✗", "off": "·"}
    out.append(f" flow: {' → '.join(FLOW)}   █ done ▒ now ░ not yet ✗ failed · not connected")
    for r in rows:
        label = "EX" if r.sprint == "EX" else f"S{r.sprint}"
        cells = "".join(mark[x.state] for x in r.steps)
        out += _fit(f" {label} #{r.pr:<4} {cells} {r.step:6} {r.status} · {r.task} · {r.detail}")
    if not rows:
        out.append(" nothing open, and every merge of today is on the Mac")
    trows = today_rows(st, plan, prs)
    out += [RULE, f"TODAY ({len(trows)})"]
    for r in trows[:10]:
        out += _fit(f" {r.at:%H:%M} {r.what:8} {('#' + str(r.pr)) if r.pr else '':5} {r.text}")
    if len(trows) > 10:
        out.append(f" +{len(trows) - 10} more on the page")
    out += [RULE, "SPRINTS"]
    for s in plan.sprint_list:
        ids = [t.id for t in plan.tasks if t.sprint == s.key]
        done = sum(1 for i in ids if st.tasks[i].state == MERGED)
        cells = "".join("█" if st.tasks[i].state == MERGED else "▒" if st.tasks[i].state == IN_PROGRESS
                        else "░" for i in ids)
        mark = "  ← today" if sprint and s.key == sprint.key else ""
        out.append(f" {s.key:2} {s.name:22} {cells:10} {done}/{len(ids)}   {s.start:%b %d}–{s.end:%b %d}{mark}")
    total = sum(len(g.items) for g in st.checklist)
    done = sum(g.done for g in st.checklist)
    out += [RULE, f"CHECKLIST {done}/{total} · " + " · ".join(f"{g.name} {g.done}/{len(g.items)}" for g in st.checklist)]
    if ext:
        m = ext.machines
        def mline(x):
            if not x.connected:
                return f"{x.name}: not connected"
            if x.read_at is None:
                return f"{x.name}: no answer ({x.error})"
            mem = f" · {(x.mem_total - x.mem_used) / 1024 ** 3:.1f} GiB free" if x.mem_total and x.mem_used is not None else ""
            return f"{x.name}: CPU {x.cpu_pct}% · load {x.load}{mem}" + (f" · OLD ({x.error})" if x.error else "")
        gha = "GitHub: no answer" if m.github.error else f"GitHub: {m.github.running} running · {m.github.queued} queued"
        out += [RULE, "MACHINES", " " + gha, " " + ci_text(ext.ci), " " + mline(m.mac), " " + mline(m.vps),
                " Agents: " + ("not connected" if not ext.agents.connected else
                                f"{sum(1 for x in ext.agents.items if x['state'] == 'working')}/10 working")
                + " · Usage: " + ("not connected" if not ext.usage.connected else "read")]
    if ext:
        out += [RULE, "AGENTS"] + agents_text(ext.agents, ext.sessions)
    gh = "never read" if st.github_read_at is None else \
        f"{st.github_read_at.astimezone(config.TIMEZONE):%H:%M:%S}" + (" STALE" if st.github_stale else "")
    out.append(f"Sources: GitHub {gh} · plan, notes and checklist {st.now_local:%H:%M:%S}")
    if st.refused_notes:
        out.append(f"Refused notes: {len(st.refused_notes)} (see the page)")
    return "\n".join(line[:WIDTH] for line in out)
