"""Classic terminal board: 100 columns, local time, no colour when NO_COLOR is set."""
import textwrap

from . import config
from .links import IN_PROGRESS, MERGED, WAITING
from .state import State
from .view import day_text, now_rows, short_id

WIDTH = 100
RULE = "─" * WIDTH


def _fit(line: str) -> list[str]:
    return textwrap.wrap(line, WIDTH, subsequent_indent="          ") or [""]


def render(st: State, plan, prs) -> str:
    c, e = st.counts, st.extra_counts
    sprint = plan.current_sprint(st.now_local.date())
    out = [f"Retail Operations Copilot · Sprint {sprint.key} {sprint.name}" if sprint else "Retail Operations Copilot",
           f"{st.now_local:%d/%m %H:%M:%S} BRT · {day_text(st)} para a demo (23/12 14h)"
           + ("" if st.plan_approved else " · PLANO: PROPOSTA"),
           f"Plano {c[MERGED]}/{c['total']} merged · {c[IN_PROGRESS]} in progress · {c[WAITING]} waiting"
           f"    Extra {e[MERGED]}/{e['total']} merged · {e[IN_PROGRESS]} in progress",
           RULE]
    you = [a for a in st.attention if a.status == "waits for you"]
    other = [a for a in st.attention if a.status != "waits for you"]
    out.append(f"PRECISA DE VOCÊ ({len(you)})")
    for a in you:
        out += _fit(f" {short_id('A', a.what):8} {a.what}")
        out += _fit(f"          ONDE: {a.where}")
        out += _fit(f"          FRASE: {a.say}")
    if other:
        out += [RULE, f"ATENÇÃO ({len(other)})"]
        for a in other:
            out += _fit(f" {short_id('A', a.what + a.why):8} {a.status} · {a.what} · {a.why}")
    out += [RULE, "AGORA"]
    rows = now_rows(st, plan, prs)
    for r in rows:
        label = "EX" if r.sprint == "EX" else f"S{r.sprint}"
        out += _fit(f" {label} · {r.status} · {r.task} · {r.step} · #{r.pr} · {r.detail}")
    if not rows:
        out.append(" nada em andamento")
    out += [RULE, "SPRINTS"]
    for s in plan.sprint_list:
        ids = [t.id for t in plan.tasks if t.sprint == s.key]
        done = sum(1 for i in ids if st.tasks[i].state == MERGED)
        cells = "".join("█" if st.tasks[i].state == MERGED else "▒" if st.tasks[i].state == IN_PROGRESS
                        else "░" for i in ids)
        mark = "  ← hoje" if sprint and s.key == sprint.key else ""
        out.append(f" {s.key:2} {s.name:20} {cells:10} {done}/{len(ids)}   {s.start:%d/%m}–{s.end:%d/%m}{mark}")
    total = sum(len(g.items) for g in st.checklist)
    done = sum(g.done for g in st.checklist)
    out += [RULE, f"CHECKLIST {done}/{total} · " + " · ".join(f"{g.name} {g.done}/{len(g.items)}" for g in st.checklist)]
    gh = "nunca lido" if st.github_read_at is None else \
        f"{st.github_read_at.astimezone(config.TIMEZONE):%H:%M:%S}" + (" STALE" if st.github_stale else "")
    out.append(f"Fontes: GitHub {gh} · plano, notas e checklist {st.now_local:%H:%M:%S}")
    if st.refused_notes:
        out.append(f"Notas recusadas: {len(st.refused_notes)} (veja a página)")
    return "\n".join(line[:WIDTH] for line in out)
