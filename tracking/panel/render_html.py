"""panel.html in the format of Valter's reference panel: boxed one-line bands, cells, tables,
collapsible blocks. Every value is escaped. No network, no secrets."""
from html import escape as h

from . import VERSION, config
from .links import IN_PROGRESS, MERGED, WAITING
from .notes import OK
from .state import State
from .view import day_text, now_rows, short_id, stamp_date

CSS = """
:root { --bg:#eceff3; --brand:#0e7c74; --panel:#ffffff; --ink:#14202b; --soft:#45525f; --line:#8793a0; --edge:#56636f;
  --accent:#0b5c94; --ok:#1f7a4d; --warn:#7a4e00; --warn-bg:#fdf1d3; --bad:#a8231c; --bad-bg:#fbe4e2; --you:#0b5c94; --you-bg:#e2eff8;
  --text:system-ui, -apple-system, "Segoe UI", sans-serif; --data:ui-monospace, "SF Mono", Menlo, monospace;
  --t-xxs:10px; --t-xs:12px; --t-sm:14px; --t-md:15px; --t-lg:16px; --t-clock:22px; --t-title:30px; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --bg:#0f151b; --brand:#2a8c81; --panel:#182129; --ink:#e6edf3;
  --soft:#a3b1be; --line:#2f3c49; --edge:#75838f; --accent:#6dbcf0; --ok:#6fd3a0; --warn:#f0c768; --warn-bg:#3a2f12; --bad:#ff9a92;
  --bad-bg:#402020; --you:#6dbcf0; --you-bg:#16303f; color-scheme:dark } }
:root[data-theme="dark"] { --bg:#0f151b; --brand:#2a8c81; --panel:#182129; --ink:#e6edf3; --soft:#a3b1be; --line:#2f3c49; --edge:#75838f;
  --accent:#6dbcf0; --ok:#6fd3a0; --warn:#f0c768; --warn-bg:#3a2f12; --bad:#ff9a92; --bad-bg:#402020; --you:#6dbcf0; --you-bg:#16303f; color-scheme:dark }
* { box-sizing:border-box; min-width:0 }
body { margin:0; background:var(--bg); color:var(--ink); font-family:var(--text); font-size:var(--t-md); line-height:1.4;
  font-variant-numeric:tabular-nums; padding:20px 16px 40px; overflow-x:clip }
.page { max-width:1280px; margin:0 auto; display:flex; flex-direction:column; gap:16px }
header { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:flex-end; gap:12px; padding:6px 0 4px }
h1 { font-size:var(--t-title); line-height:1.15; letter-spacing:-0.015em; margin:0 }
h1 .version { display:block; font-family:var(--data); font-size:9px; font-weight:400; color:var(--soft) }
.eyebrow { display:block; font-size:var(--t-sm); font-weight:600; letter-spacing:0.08em; color:var(--brand); text-transform:uppercase }
.right { display:flex; flex-wrap:wrap; justify-content:flex-end; align-items:flex-end; gap:8px 12px }
.stamp { margin:0; text-align:right; font-family:var(--data); color:var(--soft) }
.stamp .eyebrow { font-family:var(--text); font-size:var(--t-xs); color:var(--soft) }
.stamp b { display:block; font-size:var(--t-clock); line-height:1.15; color:var(--ink) }
.tools { display:inline-flex; align-items:center; gap:8px; margin-bottom:4px; color:var(--soft) }
.tools button { font:inherit; color:var(--soft); background:none; border:0; cursor:pointer; min-width:28px; min-height:28px; padding:0 }
.tools .seconds { font-family:var(--data); font-size:var(--t-sm); text-decoration:underline dotted; text-underline-offset:3px }
.tools svg { width:16px; height:16px; fill:none; stroke:currentColor; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round }
.countdown { border:1px solid var(--edge); border-radius:10px; padding:0 8px; font-size:var(--t-sm); white-space:nowrap; color:var(--ink) }
.countdown.key { border-color:var(--warn); color:var(--warn) }
.band { margin:4px 0 -8px 2px; font-size:var(--t-xs); font-weight:600; letter-spacing:0.08em; text-transform:uppercase; color:var(--soft) }
.box, .lines, details { background:var(--panel); border:1px solid var(--line); border-radius:6px; padding:12px 16px }
.lines { padding:0 }
.line { display:flex; flex-wrap:wrap; align-items:center; gap:4px 14px; padding:6px 16px; min-height:40px }
.line + .line { border-top:1px solid var(--line) }
.line > strong { display:inline-block; min-width:8.6em; white-space:nowrap }
.line .sub, .sub { color:var(--soft) } .line .sub.small { font-size:var(--t-xxs) }
.read { font-size:var(--t-xxs); color:var(--soft); margin-left:auto; white-space:nowrap }
.tag { font-size:var(--t-xxs); font-weight:600; border:1px solid var(--edge); border-radius:9px; padding:0 7px; color:var(--soft) }
.tag.warn { color:var(--warn); border-color:var(--warn) }
.cells { display:inline-flex; flex-wrap:wrap; gap:2px; vertical-align:middle }
.cells i { width:11px; height:11px; border-radius:2px; border:1px solid var(--edge) }
.lines .cells i { width:7px; height:10px; border-radius:1px }
.cells i.done { background:var(--ok); border-color:var(--ok) }
.cells i.run { border-color:var(--ok); background:repeating-linear-gradient(135deg, var(--ok) 0 2px, transparent 2px 4px) }
.cells i.you { border-color:var(--you); background:var(--you-bg) }
h2 { font-size:var(--t-lg); margin:0 0 8px } h2 .sub { font-weight:400; font-size:var(--t-sm) }
.scroll { overflow-x:auto } table { border-collapse:collapse; width:100% }
th { text-align:left; font-size:var(--t-sm); font-weight:600; color:var(--soft); padding:3px 10px 4px 0; border-bottom:1px solid var(--line); white-space:nowrap }
td { padding:3px 10px 3px 0; border-bottom:1px solid var(--line); vertical-align:top }
td.id, .mono { font-family:var(--data); font-size:var(--t-sm); white-space:nowrap }
td.wrap { overflow-wrap:anywhere }
.state { font-weight:600; white-space:nowrap } .state.ok { color:var(--ok) } .state.warn { color:var(--warn) } .state.bad { color:var(--bad) }
.state.you { color:var(--you) } .state.soft { color:var(--soft); font-weight:400 }
summary { cursor:pointer; font-weight:600; min-height:28px } details > *:not(summary) { margin-top:10px }
a { color:var(--accent) } a:focus-visible, summary:focus-visible, button:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
details.you { border-color:var(--you); background:var(--you-bg) } details.you > summary { color:var(--you) }
.blink { animation:blink .6s ease-in-out 8 alternate } @keyframes blink { to { opacity:.35 } }
@media (prefers-reduced-motion: reduce) { .blink { animation:none } }
ul.ck { list-style:none; margin:0; padding:0; columns:2 260px } ul.ck li { break-inside:avoid; padding:1px 0 }
ul.ck li.head { font-weight:600; color:var(--soft); margin-top:6px }
@media (max-width:640px) { body { padding:12px 12px 32px } h1 { font-size:24px } .hide-sm { display:none } .line > strong { min-width:0 }
  header { align-items:flex-start } .right { justify-content:flex-start } .stamp { text-align:left }
  .stack thead { display:none } .stack tr { display:grid; padding:6px 0; border-bottom:1px solid var(--line) }
  .stack td { border:0; padding:1px 0 } }
"""

JS = """
{
const root = document.documentElement, KEY = 'panel-theme', SKEY = 'panel-reload';
const get = k => { try { return localStorage.getItem(k) } catch (e) { return null } };
const set = (k, v) => { try { localStorage.setItem(k, v) } catch (e) {} };
const theme = get(KEY); if (theme) root.dataset.theme = theme;
document.getElementById('theme').addEventListener('click', () => {
  const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  root.dataset.theme = dark ? 'light' : 'dark'; set(KEY, root.dataset.theme);
});
let left = 60, paused = get(SKEY) === 'paused';
const sec = document.getElementById('seconds'), pause = document.getElementById('pause');
const draw = () => { sec.textContent = paused ? 'pausado' : left + 's'; pause.setAttribute('aria-pressed', paused) };
pause.addEventListener('click', () => { paused = !paused; set(SKEY, paused ? 'paused' : 'on'); draw() });
document.getElementById('now').addEventListener('click', () => location.reload());
draw(); setInterval(() => { if (paused) return; left -= 1; if (left <= 0) location.reload(); else draw() }, 1000);
}
"""

STATE_CLASS = {MERGED: "ok", IN_PROGRESS: "warn", WAITING: "soft", "waits for you": "you", "failed": "bad",
               "late": "warn", "status old": "warn", "waits for review": "warn", "waits for CI": "warn",
               "stale": "warn", "contradicted": "bad", OK: "soft"}


def _state(word: str) -> str:
    return f'<span class="state {STATE_CLASS.get(word, "soft")}">{h(word)}</span>'


def _cells(states: list[str], you: set[int] = frozenset()) -> str:
    cls = {MERGED: "done", IN_PROGRESS: "run", WAITING: ""}
    return '<span class="cells">' + "".join(
        f'<i class="{"you" if i in you and s == WAITING else cls[s]}"></i>' for i, s in enumerate(states)) + "</span>"


def _pr_link(n: int) -> str:
    return f'<a href="https://github.com/{config.REPO}/pull/{n}">#{n}</a>'


def render(st: State, plan, prs) -> str:
    c, e = st.counts, st.extra_counts
    today = st.now_local.date()
    sprint = plan.current_sprint(today)
    you_items = [a for a in st.attention if a.status == "waits for you"]
    you_tasks = {a.id[3:] for a in you_items}
    plan_states = [st.tasks[t.id].state for t in plan.tasks]
    no_id = [n for x in st.extras if x.name.startswith("PR#") for n in x.prs]
    title = f"Sprint {sprint.key} · {sprint.name}" if sprint and sprint.key.isdigit() else (sprint.name if sprint else "Sprints")
    key_day = bool(st.day_label) or st.days_left <= 2

    parts = [f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Painel de sprints · Retail Operations Copilot</title><style>{CSS}</style></head>
<body><div class="page">
<header><h1><span class="eyebrow">Retail Operations Copilot</span>{h(title)}<small class="version">v{VERSION} · lido {st.now_local:%d/%m %H:%M}</small></h1>
<div class="right"><span class="tools">
<button type="button" id="theme" title="Tema claro ou escuro" aria-label="Tema claro ou escuro"><svg viewBox="0 0 16 16"><path d="M13.5 9.6A5.8 5.8 0 0 1 6.4 2.5a5.8 5.8 0 1 0 7.1 7.1z"/></svg></button>
<span id="seconds" class="seconds" title="Segundos até recarregar"></span>
<button type="button" id="pause" title="Pausar a recarga" aria-label="Pausar a recarga"><svg viewBox="0 0 16 16"><path d="M6 4v8M10 4v8"/></svg></button>
<button type="button" id="now" title="Recarregar agora" aria-label="Recarregar agora"><svg viewBox="0 0 16 16"><path d="M13 8a5 5 0 1 1-1.5-3.6"/><path d="M13 2.5v3h-3"/></svg></button>
</span><span class="countdown{' key' if key_day else ''}">{h(day_text(st))} · demo qua 23/12 14h</span>
<p class="stamp"><span class="eyebrow">{h(stamp_date(st))}</span><b>{st.now_local:%H:%M:%S}</b></p></div></header>
<div class="band">Sprint</div>
<div class="lines">
<div class="line"><strong>Tarefas do plano</strong>{_cells(plan_states, {i for i, t in enumerate(plan.tasks) if t.id in you_tasks})}
<span>{c[MERGED]}/{c['total']} merged <span class="sub small">· {c[IN_PROGRESS]} in progress · {c[WAITING]} waiting</span></span>
{'' if st.plan_approved else '<span class="tag warn">plano: PROPOSTA</span>'}<span class="read">plano lido {st.now_local:%H:%M:%S}</span></div>
<div class="line"><strong>Tarefas extra</strong>{_cells([x.state for x in st.extras])}
<span>{e[MERGED]}/{e['total']} merged <span class="sub small">· {e[IN_PROGRESS]} in progress{(' · sem id de tarefa: ' + ' '.join(f'#{n}' for n in no_id[:6]) + (f' +{len(no_id) - 6}' if len(no_id) > 6 else '')) if no_id else ''}</span></span></div>
<div class="line"><strong>Precisa de você</strong><span class="state you">{len(you_items)}</span><span class="sub small">pedidos com onde e frase exata, abaixo</span></div>
</div>"""]

    rows = now_rows(st, plan, prs)
    body = "".join(f'<tr><td class="mono">{h(r.sprint)}</td><td>{_state(r.status)}</td><td class="wrap"><b>{h(r.task)}</b></td>'
                   f'<td>{h(r.step)}</td><td>{_pr_link(r.pr)}</td><td class="hide-sm sub">{h(r.detail)}</td></tr>' for r in rows)
    parts.append(f"""<section class="box"><h2>Agora <span class="sub">({c[IN_PROGRESS]} in progress no plano · +{len([r for r in rows if r.sprint == 'EX'])} fora do plano)</span></h2>
<div class="scroll"><table class="stack"><thead><tr><th>S</th><th>Status</th><th>Tarefa</th><th>Step</th><th>PR</th><th class="hide-sm">Detalhe</th></tr></thead>
<tbody>{body or '<tr><td colspan="6" class="sub">nada em andamento</td></tr>'}</tbody></table></div></section>""")

    you_rows = "".join(f'<tr><td class="id">{h(short_id("A", a.what))}</td><td class="wrap"><b>{h(a.what)}</b></td>'
                       f'<td class="wrap">{h(a.where)}</td><td class="wrap">{_state("waits for you")}<br>{h(a.say)}</td></tr>'
                       for a in you_items)
    other = [a for a in st.attention if a.status != "waits for you"]
    other_rows = "".join(f'<tr><td class="id">{h(short_id("A", a.what + a.why))}</td><td>{_state(a.status)}</td>'
                         f'<td class="wrap">{h(a.what)}</td><td class="wrap sub">{h(a.why)}</td></tr>' for a in other)
    parts.append(f"""<details class="you" open><summary class="{'blink' if you_items else ''}">Precisa de você ({len(you_items)})</summary>
<div class="scroll"><table class="stack"><thead><tr><th>ID</th><th>O quê</th><th>Onde</th><th>Frase exata</th></tr></thead><tbody>{you_rows or '<tr><td colspan="4" class="sub">nada</td></tr>'}</tbody></table></div></details>
<details{' open' if other else ''}><summary>Precisa de atenção ({len(other)})</summary>
<div class="scroll"><table><thead><tr><th>ID</th><th>Status</th><th>O quê</th><th>Por quê</th></tr></thead><tbody>{other_rows or '<tr><td colspan="4" class="sub">nada</td></tr>'}</tbody></table></div></details>""")

    srows = []
    for s in plan.sprint_list:
        ts = [t for t in plan.tasks if t.sprint == s.key]
        states = [st.tasks[t.id].state for t in ts]
        done = states.count(MERGED)
        now_mark = ' <span class="tag">hoje</span>' if sprint and s.key == sprint.key else ""
        srows.append(f'<tr><td class="mono">{h(s.key)}</td><td><b>{h(s.name)}</b>{now_mark}</td>'
                     f'<td>{_cells(states, {i for i, t in enumerate(ts) if t.id in you_tasks})}</td><td>{done}/{len(ts)}</td>'
                     f'<td class="mono hide-sm">{s.start:%d/%m}–{s.end:%d/%m}</td>'
                     f'<td class="sub hide-sm">{states.count(IN_PROGRESS)} in progress · {states.count(WAITING)} waiting</td></tr>')
    parts.append(f"""<section class="box"><h2>Sprints</h2><div class="scroll"><table><thead><tr><th>S</th><th>Sprint</th><th>Progresso</th><th>Feito</th><th class="hide-sm">Datas</th><th class="hide-sm">Status</th></tr></thead>
<tbody>{''.join(srows)}</tbody></table></div></section>""")

    trows = []
    for t in plan.tasks:
        ts = st.tasks[t.id]
        word = "waits for you" if t.id in you_tasks and ts.state == WAITING else ts.state
        pr = " ".join(_pr_link(n) for n in ts.prs) or ("nota DONE" if ts.by_note else "")
        trows.append(f'<tr><td class="id">{h(t.id)}</td><td class="mono">{h(t.sprint)}</td><td>{_state(word)}</td>'
                     f'<td class="wrap">{h(t.text)}</td><td class="hide-sm sub">{h(t.owner)}</td>'
                     f'<td class="mono">{t.due:%d/%m}</td><td>{pr}</td></tr>' if t.due else "")
    parts.append(f"""<details><summary>Tarefas ({c['total']})</summary><div class="scroll"><table><thead><tr><th>ID</th><th>S</th><th>Status</th><th>Tarefa</th><th class="hide-sm">Dono</th><th>Prazo</th><th>PR</th></tr></thead>
<tbody>{''.join(trows)}</tbody></table></div></details>""")

    total = sum(len(g.items) for g in st.checklist)
    done = sum(g.done for g in st.checklist)
    items = "".join(f'<li class="head">{h(g.name)} {g.done}/{len(g.items)}</li>' +
                    "".join(f'<li>{"[x]" if ok else "[ ]"} {h(text)}</li>' for ok, text in g.items) for g in st.checklist)
    parts.append(f'<details><summary>Checklist da demo ({done}/{total})</summary><ul class="ck">{items}</ul></details>')

    visible = [j for j in st.notes if j.verdict != "hidden" and j.note.tag != "YOU"]
    nrows = "".join(f'<tr><td class="id">{h(short_id("N", j.note.raw))}</td><td class="mono">{h(j.note.tag.lower())}</td>'
                    f'<td>{_state(j.verdict)}</td><td class="wrap">{h(j.note.text)}</td><td class="sub">{h(j.why)}</td></tr>'
                    for j in visible)
    parts.append(f"""<details><summary>Notas e decisões ({len(visible)})</summary><div class="scroll"><table><thead><tr><th>ID</th><th>Tag</th><th>Veredito</th><th>Texto</th><th>Por quê</th></tr></thead>
<tbody>{nrows or '<tr><td colspan="5" class="sub">nenhuma</td></tr>'}</tbody></table></div></details>""")

    gh = "nunca lido" if st.github_read_at is None else \
        f"{st.github_read_at.astimezone(config.TIMEZONE):%d/%m %H:%M:%S}" + (" · STALE" if st.github_stale else "")
    refused = "".join(f"<li>{h(r)}</li>" for r in st.refused_notes)
    parts.append(f"""<details><summary>Sobre o painel ({len(st.refused_notes)} notas recusadas)</summary>
<table><tbody><tr><td>GitHub (PRs)</td><td class="mono">{h(gh)}</td></tr>
<tr><td>Plano, notas e checklist</td><td class="mono">{st.now_local:%d/%m %H:%M:%S} · tracking/</td></tr>
<tr><td>.env</td><td>nunca lido</td></tr></tbody></table>{f'<ul>{refused}</ul>' if refused else ''}</details>""")
    parts.append(f"</div><script>{JS}</script></body></html>")
    return "\n".join(parts)
