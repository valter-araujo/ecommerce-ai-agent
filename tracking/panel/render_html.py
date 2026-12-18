"""panel.html in the format of Valter's reference panel: boxed one-line bands, cells, tables,
collapsible blocks. Every value is escaped. No network, no secrets."""
import math
from dataclasses import replace
from base64 import b64encode
from html import escape as h
from pathlib import Path

from . import VERSION, config
from .links import IN_PROGRESS, MERGED, WAITING, named_ids
from datetime import datetime, timedelta

from . import activity, ci_runner, ci_slots, history, machines, slots_html
from .notes import OK
from .sources import Optional
from .state import State
from .view import DONE, FAIL, FLOW, NOW, OFF, WAIT, day_text, now_rows, ready_tasks, short_id, stamp_date, today_rows

BRAND = Path(__file__).resolve().parents[2] / "brand"


def _brand(name):
    """One of the logo files in brand/, or "" when it is missing (the panel still renders)."""
    try:
        return (BRAND / name).read_text(encoding="utf-8")
    except OSError:
        return ""


def _logo():
    on_light, on_dark = _brand("myonlineretail-on-light.svg"), _brand("myonlineretail-on-dark.svg")
    if not (on_light and on_dark):
        return ""
    return f'<span class="logo"><span class="logo-light">{on_light}</span><span class="logo-dark">{on_dark}</span></span>'


def _favicon():
    icon = _brand("myonlineretail-icon.svg")
    return f'<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,{b64encode(icon.encode()).decode()}">' if icon else ""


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
.logo { display:block; margin-bottom:6px } .logo svg { display:block; height:28px; width:auto }
.logo-dark { display:none }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) .logo-light { display:none } :root:not([data-theme="light"]) .logo-dark { display:block } }
:root[data-theme="dark"] .logo-light { display:none } :root[data-theme="dark"] .logo-dark { display:block }
.eyebrow { display:block; font-size:var(--t-xxs); font-weight:600; letter-spacing:0.08em; color:var(--brand); text-transform:uppercase }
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
.band { margin:4px 0 0 2px; font-size:var(--t-xs); font-weight:600; letter-spacing:0.08em; text-transform:uppercase; color:var(--soft) }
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

/* meter: the fill is what is used, the line is the limit, the arrow is how much of the window has gone */
.use { display:inline-flex; align-items:center; gap:6px; white-space:nowrap }
.meter { position:relative; display:inline-block; width:90px; height:8px; margin:6px 0; vertical-align:middle }
.meter .rail { position:absolute; inset:0; background:var(--line); border-radius:4px; overflow:hidden; box-shadow:inset 0 0 0 1px var(--edge) }
.fill { display:block; height:100%; background:var(--ok) } .fill.warn { background:var(--warn) } .fill.bad { background:var(--bad) }
.meter .stop { position:absolute; top:-4px; bottom:-4px; width:2px; margin-left:-1px; background:var(--ink) }
.meter .clock { position:absolute; top:-7px; width:0; height:0; margin-left:-4px; border-left:4px solid transparent; border-right:4px solid transparent; border-top:5px solid var(--soft) }
.num.warn { color:var(--warn) } .num.bad { color:var(--bad) }
.cells.dots i, .lines .cells.dots i { width:10px; height:10px; flex:none; border-radius:50% } .cells.slots i { width:18px; height:9px; border-radius:5px }
.cells i.bad { background:var(--bad); border-color:var(--bad) } .cells i.off { border-style:dashed }
.slotcol { display:inline-flex; align-items:center; gap:6px; width:170px; flex:none; white-space:nowrap }
.charts { display:grid; grid-template-columns:repeat(auto-fit, minmax(320px, 1fr)); gap:24px; margin:6px 0 10px }
figure.chart { margin:0 } figure.chart figcaption { font-size:var(--t-xs); color:var(--soft); margin-bottom:4px }
figure.chart svg { width:100%; height:auto } figure.chart text { font:10px var(--data); fill:var(--soft) }
figure.chart line { stroke:var(--line); stroke-width:1 } figure.chart polyline { fill:none; stroke:var(--accent); stroke-width:1.4 }
figure.chart circle { fill:var(--accent) }
.cells.flow i { width:14px; height:10px; border-radius:2px } .flow-key { margin:0 0 6px } td.nowrap { white-space:nowrap }
.nc { color:var(--soft); font-size:var(--t-sm) } .nc b { color:var(--warn); font-weight:600 }
.more { background:none; border:0; padding:0; margin:0 }
/* every Show button sits in one column at the right end of its line, and every read time in one column left of it */
.line { position:relative }
.lines .line { padding-right:156px }
.line > .more { order:99; flex-basis:100% } .line > .more:not([open]) { height:0; overflow:visible }
.line > .more > summary { position:absolute; top:5px; right:16px; min-width:124px; text-align:center }
.more > summary { display:inline-block; list-style:none; font-size:var(--t-sm); font-weight:400; border:1px solid var(--edge); border-radius:6px; padding:3px 10px }
.more > summary::-webkit-details-marker { display:none }
.line > .more[open] { margin-top:2px }
@media (max-width:640px) { .lines .line { padding-right:16px } .line > .more > summary { position:static } .line > .more:not([open]) { height:auto } }
.more p { margin:4px 0 }
.filters { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:8px }
.filter { font:inherit; font-size:var(--t-sm); padding:4px 12px; border-radius:99px; border:1px solid var(--edge); background:var(--panel); color:var(--ink); cursor:pointer; min-height:32px }
.filter[aria-pressed="true"] { background:var(--you-bg); border-color:var(--you); color:var(--you); font-weight:600 }
tr[hidden] { display:none }
svg.spark { width:80px; height:18px; vertical-align:middle } svg.spark polyline { fill:none; stroke:var(--accent); stroke-width:1.5 }
.dot { display:inline-block; width:8px; height:8px; border-radius:50%; background:var(--soft) } .dot.ok { background:var(--ok) } .dot.bad { background:var(--bad) }
html.monitor .page { max-width:none; display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); align-items:start; gap:12px 16px }
html.monitor header, html.monitor .band-reset { grid-column:1 / -1 } html.monitor .more, html.monitor .sortable-handle .grip { display:none }

/* blocks: drag a title to move the block; Alt + arrow keys too; the order is kept in this browser */
.block { position:relative } .page > .block { order:var(--o, 50) }
.sortable-handle { cursor:grab; width:fit-content; border-radius:4px; position:relative }
.sortable-handle:focus-visible { outline:2px solid var(--you); outline-offset:2px }
.sortable-handle .grip { position:absolute; left:-16px; top:0; opacity:0; transition:opacity .15s; font-weight:400 }
details > summary.sortable-handle .grip { left:-28px }
.block:hover > .sortable-handle .grip, .sortable-handle:focus-visible .grip { opacity:.7 }
.block.dragging { opacity:.45 }
.block.drop-before { box-shadow:0 -3px 0 0 var(--you) } .block.drop-after { box-shadow:0 3px 0 0 var(--you) }
.band-reset { display:block; margin:-12px 0 -8px auto; background:none; border:0; color:var(--soft); font:inherit; font-size:var(--t-xs); cursor:pointer; text-decoration:underline; order:0 }
.band-reset[hidden] { display:none }
.band-box .band { margin:0 0 6px 2px }
"""

JS = """
{
const root = document.documentElement, KEY = 'panel-theme', SKEY = 'panel-reload';
const get = k => { try { return localStorage.getItem(k) } catch (e) { return null } };
const set = (k, v) => { try { localStorage.setItem(k, v) } catch (e) {} };

const ORDER_KEY = 'panel-block-order', OPEN_KEY = 'panel-open';
const blocks = () => Array.from(document.querySelectorAll('.page > .block'));
const STANDARD = blocks().map(b => b.dataset.block);
const handleOf = b => b.querySelector(':scope > .band, :scope > h2, :scope > summary');
const savedOrder = () => {
  try { const s = JSON.parse(get(ORDER_KEY)); if (Array.isArray(s)) return s.filter(k => STANDARD.includes(k)).concat(STANDARD.filter(k => !s.includes(k))) } catch (e) {}
  return STANDARD;
};
const visual = () => blocks().sort((a, b) => (+a.style.getPropertyValue('--o') || 0) - (+b.style.getPropertyValue('--o') || 0)).map(b => b.dataset.block);
const applyOrder = () => {
  const order = savedOrder();
  blocks().forEach(b => {
    b.style.setProperty('--o', String(order.indexOf(b.dataset.block) + 1));
    const hd = handleOf(b);
    if (hd && !hd.classList.contains('sortable-handle')) {
      hd.classList.add('sortable-handle'); if (hd.tagName !== 'SUMMARY') hd.tabIndex = 0;
      hd.title = 'Drag to move this block (Alt + arrow keys also work)';
      const g = document.createElement('span'); g.className = 'grip'; g.textContent = '⠿'; g.setAttribute('aria-hidden', 'true'); hd.prepend(g);
    }
  });
  document.getElementById('band-reset').hidden = order.join() === STANDARD.join();
};
const keepOrder = keys => { set(ORDER_KEY, JSON.stringify(keys)); applyOrder() };
let dragged = null;
const clearMarks = () => blocks().forEach(b => b.classList.remove('drop-before', 'drop-after', 'dragging'));
const blockOf = t => t.closest ? t.closest('.page > .block') : null;
document.addEventListener('mousedown', e => { const b = blockOf(e.target); if (b && e.target.closest('.sortable-handle')) b.draggable = true });
document.addEventListener('mouseup', () => { if (!dragged) blocks().forEach(b => { b.draggable = false }) });
document.addEventListener('dragstart', e => {
  const b = blockOf(e.target); if (!b || !b.draggable) return;
  dragged = b; b.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', b.dataset.block);
});
document.addEventListener('dragover', e => {
  const over = blockOf(e.target); if (!dragged || !over || over === dragged) return;
  e.preventDefault();
  const r = over.getBoundingClientRect(), after = e.clientY > r.top + r.height / 2;
  blocks().forEach(b => b.classList.remove('drop-before', 'drop-after'));
  over.classList.add(after ? 'drop-after' : 'drop-before');
});
document.addEventListener('drop', e => {
  const over = blockOf(e.target); if (!dragged || !over || over === dragged) return;
  e.preventDefault();
  const after = over.classList.contains('drop-after');
  const keys = visual().filter(k => k !== dragged.dataset.block);
  keys.splice(keys.indexOf(over.dataset.block) + (after ? 1 : 0), 0, dragged.dataset.block);
  keepOrder(keys);
});
document.addEventListener('dragend', () => { if (dragged) dragged.draggable = false; dragged = null; clearMarks() });
document.addEventListener('keydown', e => {
  const hd = e.target.closest && e.target.closest('.sortable-handle');
  if (!hd || !e.altKey || (e.key !== 'ArrowUp' && e.key !== 'ArrowDown')) return;
  const b = blockOf(hd), keys = visual(), at = keys.indexOf(b.dataset.block), to = at + (e.key === 'ArrowUp' ? -1 : 1);
  if (to < 0 || to >= keys.length) return;
  e.preventDefault(); keys.splice(at, 1); keys.splice(to, 0, b.dataset.block); keepOrder(keys); hd.focus();
});
document.getElementById('band-reset').addEventListener('click', () => { try { localStorage.removeItem(ORDER_KEY) } catch (e) {} applyOrder() });
applyOrder();
// the page reloads every minute: a block the reader opened or shut stays that way
let opened = {}; try { opened = JSON.parse(get(OPEN_KEY)) || {} } catch (e) {}
document.querySelectorAll('details[id]').forEach(d => {
  if (d.id in opened) d.open = opened[d.id];
  // a Show button says Hide while its part is open, so the button always says what a click does
  const label = () => { const s = d.querySelector(':scope > summary'); if (s && d.classList.contains('more')) s.textContent = s.textContent.replace(/^(Show|Hide) /, d.open ? 'Hide ' : 'Show ') };
  label();
  d.addEventListener('toggle', () => { opened[d.id] = d.open; set(OPEN_KEY, JSON.stringify(opened)); label() });
});

const theme = get(KEY); if (theme) root.dataset.theme = theme;
document.getElementById('theme').addEventListener('click', () => {
  const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  root.dataset.theme = dark ? 'light' : 'dark'; set(KEY, root.dataset.theme);
});
// a choice equal to the Mac's own theme is no choice: the page follows the Mac again
if (theme && (theme === 'dark') === matchMedia('(prefers-color-scheme: dark)').matches) { delete root.dataset.theme; try { localStorage.removeItem(KEY) } catch (e) {} }
// reload for the next reading, but never while the reader types; the focus comes back where it was
const allowed = v => Math.min(3600, Math.max(10, parseInt(v, 10) || 60));
let seconds = allowed(get(SKEY + '-seconds')), left = seconds, paused = get(SKEY) === 'paused';
const sec = document.getElementById('seconds'), pause = document.getElementById('pause');
const draw = () => { sec.textContent = paused ? 'paused' : left + 's'; pause.setAttribute('aria-pressed', paused) };
const reload = () => { try { sessionStorage.setItem('panel-focus', document.activeElement && document.activeElement.id || '') } catch (e) {} location.reload() };
try { const f = sessionStorage.getItem('panel-focus'); if (f && document.getElementById(f)) document.getElementById(f).focus({ preventScroll: true }) } catch (e) {}
pause.addEventListener('click', () => { paused = !paused; set(SKEY, paused ? 'paused' : 'on'); draw() });
sec.addEventListener('click', () => {
  const input = document.createElement('input'); input.type = 'number'; input.min = 10; input.max = 3600; input.value = seconds;
  input.id = 'seconds-input'; input.setAttribute('aria-label', 'Seconds between reloads');
  sec.replaceWith(input); input.focus(); input.select();
  const done = () => { seconds = allowed(input.value); left = seconds; set(SKEY + '-seconds', seconds); input.replaceWith(sec); draw() };
  input.addEventListener('keydown', e => { if (e.key === 'Enter') done(); if (e.key === 'Escape') { input.replaceWith(sec); draw() } });
  input.addEventListener('blur', done);
});
document.getElementById('now').addEventListener('click', reload);
draw(); setInterval(() => {
  if (paused || /^(INPUT|TEXTAREA|SELECT)$/.test((document.activeElement || {}).tagName || '')) return;
  left -= 1; if (left <= 0) reload(); else draw();
}, 1000);
// one table of what asks for attention, filtered by status; the choice is remembered
const FKEY = 'panel-filter', filters = Array.from(document.querySelectorAll('.filter'));
const applyFilter = f => {
  filters.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.filter === f)));
  document.querySelectorAll('#attention-rows tr[data-kind]').forEach(tr => { tr.hidden = f !== 'all' && tr.dataset.kind !== f });
};
filters.forEach(b => b.addEventListener('click', () => { set(FKEY, b.dataset.filter); applyFilter(b.dataset.filter) }));
applyFilter(filters.some(b => b.dataset.filter === get(FKEY)) ? get(FKEY) : 'all');
// monitor mode (#monitor or the M key): the blocks in two columns, in the reader's order, details closed but attention
const kiosk = document.getElementById('kiosk');
const inMonitor = () => location.hash === '#monitor';
const drawMonitor = () => { root.classList.toggle('monitor', inMonitor()); kiosk.setAttribute('aria-pressed', String(inMonitor())) };
const toggleKiosk = () => { if (inMonitor()) { history.replaceState(null, '', location.pathname + location.search); drawMonitor() } else location.hash = '#monitor' };
kiosk.addEventListener('click', toggleKiosk);
addEventListener('hashchange', drawMonitor);
document.addEventListener('keydown', e => { if (e.key === 'm' && !e.ctrlKey && !e.metaKey && !e.altKey && !/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) toggleKiosk() });
drawMonitor();
}
"""

STATE_CLASS = {MERGED: "ok", IN_PROGRESS: "warn", WAITING: "soft", "waits for you": "you", "failed": "bad",
               "late": "warn", "status old": "warn", "waits for review": "warn", "waits for CI": "warn",
               "ready to merge": "warn", "waits for the Mac": "warn", "done so far": "ok", "on the Mac": "ok", "merged": "ok", "opened": "warn",
               "closed": "soft", "done": "ok", "decided": "soft",
               "stale": "warn", "contradicted": "bad", OK: "soft", "normal": "soft", "busy": "warn", "overloaded": "bad",
               "not connected": "warn", "no answer": "bad", "working": "ok", "pushed in the last 2 h": "soft", "idle": "soft"}
GIB = 1024 ** 3


def _state(word: str) -> str:
    return f'<span class="state {STATE_CLASS.get(word, "soft")}">{h(word)}</span>'


def _cells(states: list[str], you: set[int] = frozenset(), kind: str = "") -> str:
    cls = {MERGED: "done", IN_PROGRESS: "run", WAITING: "", "bad": "bad", "off": "off"}
    return f'<span class="cells {kind}">' + "".join(
        f'<i class="{"you" if i in you and s == WAITING else cls.get(s, "")}"></i>' for i, s in enumerate(states)) + "</span>"


FLOW_CLASS = {DONE: "done", NOW: "run", WAIT: "", FAIL: "bad", OFF: "off"}
FLOW_WORD = {DONE: "done", NOW: "now", WAIT: "not yet", FAIL: "failed", OFF: "not connected"}


def _flow(steps) -> str:
    return '<span class="cells flow">' + "".join(
        f'<i class="{FLOW_CLASS[x.state]}" title="{h(x.name)}: {h(FLOW_WORD[x.state])}{(" · " + h(x.why)) if x.why else ""}"></i>'
        for x in steps) + "</span>"


def _flow_key() -> str:
    return " ".join(f'<span class="cells flow"><i class="{FLOW_CLASS[k]}"></i></span> {FLOW_WORD[k]}'
                    for k in (DONE, NOW, WAIT, FAIL, OFF))


def _pr_link(n: int) -> str:
    return f'<a href="https://github.com/{config.REPO}/pull/{n}">#{n}</a>'


def _local(dt) -> str:
    if dt is None:
        return "never"
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    return f"{dt.astimezone(config.TIMEZONE):%H:%M:%S}"


def _meter(pct: float | None, stop: float | None = None, clock: float | None = None) -> str:
    p = max(0.0, min(100.0, pct or 0))
    level = "bad" if p >= 95 else "warn" if p >= 80 else ""
    return (f'<span class="meter" role="img" aria-label="{p:.0f}%"><span class="rail"><span class="fill {level}" style="width:{p:.0f}%"></span></span>'
            + (f'<span class="stop" style="left:{stop:.0f}%"></span>' if stop is not None else "")
            + (f'<span class="clock" style="left:{clock:.0f}%"></span>' if clock is not None else "") + "</span>")


def _spark(values: list[float]) -> str:
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    pts = " ".join(f"{i * 80 / (len(values) - 1):.1f},{17 - (v - lo) * 16 / span:.1f}" for i, v in enumerate(values))
    return f'<svg class="spark" viewBox="0 0 80 18" aria-hidden="true"><polyline points="{pts}"/></svg>'


def _range(rows, key: str, since, unit: str = "", scale: float = 1, fmt: str = "{:.0f}") -> str:
    ex = history.extremes(rows, key, since)
    if not ex:
        return "no history yet"
    now, lo, lo_at, hi, hi_at = ex
    f = lambda v: fmt.format(v / scale) + unit
    return (f"now {f(now)} · lowest {f(lo)} at {lo_at.astimezone(config.TIMEZONE):%H:%M}"
            f" · highest {f(hi)} at {hi_at.astimezone(config.TIMEZONE):%H:%M}")


def _not_connected(why: str) -> str:
    return f'<span class="nc"><b>not connected</b> · {h(why.replace("not connected: ", ""))}</span>'


def _load_word(m) -> str:
    if m.load is None or not m.cpus:
        return "normal"
    r = m.load / m.cpus
    return "overloaded" if r > 2 else "busy" if r > 1 else "normal"


def _chart(rows, key: str, since, title: str, unit: str, top: float, value=lambda v: v) -> str:
    """A 24 h line chart of one history key, like the reference panel: 0, half and top on the left, every 6 h below."""
    pts = [(datetime.fromisoformat(r["at"]).astimezone(config.TIMEZONE), value(r[key])) for r in rows
           if r.get(key) is not None and datetime.fromisoformat(r["at"]) >= since]
    if len(pts) < 2:
        return f'<figure class="chart"><figcaption>{h(title)}, last 24 h</figcaption><p class="sub">no history yet</p></figure>'
    start, end = since.astimezone(config.TIMEZONE), pts[-1][0]
    W, H, L, B = 420, 170, 46, 24
    x = lambda t: L + (t - start).total_seconds() / 86400 * (W - L - 10)
    y = lambda v: 8 + (1 - max(0.0, min(v, top)) / top) * (H - B - 8)
    fmt = (lambda v: f"{v:.0f}{unit}") if unit == "%" else (lambda v: f"{v:.1f}{unit}")
    grid = "".join(f'<line x1="{L}" x2="{W - 10}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
                   f'<text x="{L - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{v:g}{unit}</text>' for v in (0, top / 2, top))
    ticks, t = "", start.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    while t <= end:
        if t.hour % 6 == 0:
            label = f"{t:%b %d}" if t.hour == 0 else f"{t:%H}:00"
            anchor = "end" if x(t) > W - 40 else "middle"  # the last label stays inside the chart
            ticks += f'<text x="{x(t):.1f}" y="{H - 6}" text-anchor="{anchor}">{label}</text>'
        t += timedelta(hours=1)
    line = " ".join(f"{x(a):.1f},{y(v):.1f}" for a, v in pts)
    lo, hi = min(pts, key=lambda p: p[1]), max(pts, key=lambda p: p[1])
    return (f'<figure class="chart"><figcaption>{h(title)}, last 24 h</figcaption>'
            f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{h(title)}, last 24 h">{grid}{ticks}<polyline points="{line}"/>'
            f'<circle cx="{x(end):.1f}" cy="{y(pts[-1][1]):.1f}" r="3"/></svg>'
            f'<p class="sub">now {fmt(pts[-1][1])} · lowest {fmt(lo[1])} at {lo[0]:%H:%M} · highest {fmt(hi[1])} at {hi[0]:%H:%M}</p></figure>')


RUNNER_WORD = {"not installed": "runner not installed", "stopped": "runner stopped"}


def _slot(runner: str | None, slots: ci_slots.SlotReading | None = None, ci=None) -> tuple[str, str]:
    """(the slot cell of the line, the Slots part of the details). "none" = a machine with no CI runner by design.
    With the jobs of the slot read (ci_slots), the details draw them like the reference panel (slots_html)."""
    if runner == "none":
        return ('<span class="slotcol"><span class="sub small">no CI runner (by design)</span></span>',
                '<p class="sub">This machine runs the demo only; CI never runs here.</p>')
    if runner in (None, "not read"):
        return '<span class="slotcol"><span class="sub small">slot not read</span></span>', ""
    if runner == "in vm":
        return '<span class="slotcol"><span class="sub">CI runs in the Mac VM</span></span>', ""
    if slots is not None and not slots.error:
        pill, word = slots_html.slot_cell(slots)
        tone = {"off": "bad", "warn": "warn"}.get(pill, "")
        cell = f'<span class="cells slots"><i class="{pill}"></i></span><span class="{tone}">{h(word)}</span>'
        return f'<span class="slotcol">{cell}</span>', slots_html.slots_block(slots, ci, _local)
    busy = runner == "busy"
    pill = f'<span class="cells slots"><i class="{"done" if busy else "" if runner == "free" else "off"}"></i></span>'
    word = f'<span>{int(busy)}/1 slots</span>' if runner in ("free", "busy") else f'<span class="sub small">{h(RUNNER_WORD[runner])}</span>'
    detail = (f'<div class="band">Slots</div><p class="sub"><b>s1</b> · {h(RUNNER_WORD.get(runner, runner))}</p>'
              '<p class="sub">Measured on this computer: the Lima VM retail-ci, the tmux session retail-ci and the CI_RUNNER '
              'variable at GitHub; busy = a GitHub runner with the retail-ci label runs a job. See the CI runner line.</p>')
    return f'<span class="slotcol">{pill}{word}</span>', detail


def _with_sprint(slots, plan, prs, today):
    """The slot named like the reference panel: the sprint of the task its pull request names, else the sprint of today
    (the reference rule: a slot always says a sprint)."""
    if slots is None or slots.slot.state not in (ci_slots.RUNNING, ci_slots.NEAR):
        return slots
    slot, known = slots.slot, plan.ids()
    sprint_of = {t.id: t.sprint for t in plan.tasks}
    pr = next((p for p in prs if p.number == slot.pull_request), None)
    ids = [i for i in named_ids(pr, known) if i in sprint_of] if pr else []
    current = plan.current_sprint(today)
    key = sprint_of[ids[0]] if ids else (current.key if current else "")
    return replace(slots, slot=replace(slot, sprint=f"S{key}" if key else ""))


def _vm_down_line(m, key: str, slots, ci, now) -> str:
    """The CI VM when it is not running: why (Lima status), the CI runner parts and its Slots with the jobs that wait."""
    slot_cell, slot_detail = _slot(m.runner, slots, ci)
    tags, ci_block = _ci_runner_parts(ci, now) if ci and now else ("", "")
    return (f'<div class="line"><strong>{h(m.name)}</strong>{slot_cell}'
            f'<span class="sub small">{h(m.why)}</span>{tags}'
            f'<details class="more" id="more-{key}"><summary>Show details</summary>{ci_block}{slot_detail}</details>'
            f'<span class="read">read {_local(slots.read_at) if slots.read_at else "never"}</span></div>')


def _machine_line(m, rows, since, key: str, runner: str | None = None, slots=None, ci=None, now=None) -> str:
    """One machine. The Mac VM (slots given) also carries the CI runner: its tags on the line, its parts in the details."""
    if not m.connected and slots is not None:
        return _vm_down_line(m, key, slots, ci, now)
    if not m.connected:
        return f'<div class="line"><strong>{h(m.name)}</strong>{_not_connected(m.why)}</div>'
    if m.read_at is None:
        return (f'<div class="line"><strong>{h(m.name)}</strong>{_state("no answer")}'
                f'<span class="nc">{h(m.error)}</span><span class="read">never read</span></div>')
    mem = (f"{(m.mem_total - m.mem_used) / GIB:.1f} GiB free of {m.mem_total / GIB:.1f}"
           if m.mem_total and m.mem_used is not None else "memory not read")
    facts = [f"load {m.load:g} (ok ≤ {m.cpus})" if m.load is not None else "", mem,
             f"disk {m.disk_pct}%" if m.disk_pct is not None else "",
             f"{m.oom_1h} OOM/1h" if m.oom_1h is not None else ""]
    stale = f' <span class="tag warn">old · {h(m.error)}</span>' if m.error else ""
    cpu_series = history.series(rows, f"{key}_cpu", since)
    slot_cell, slot_detail = _slot(runner if runner is not None else m.runner, slots, ci)
    tags, ci_block = _ci_runner_parts(ci, now) if ci and now else ("", "")
    total = m.mem_total / GIB if m.mem_total else None
    ram = (_chart(rows, key + "_mem", since, f"{m.name} free memory (RAM)", " GiB", float(math.ceil(total)),
                  lambda v: total - v / GIB) if total else "")
    details = (f'<details class="more" id="more-{key}"><summary>Show details</summary><div class="band">CPU and memory</div>'
               f'<div class="charts">{_chart(rows, key + "_cpu", since, f"{m.name} CPU", "%", 100.0)}{ram}</div>'
               f'{ci_block}{slot_detail}</details>')
    return (f'<div class="line"><strong>{h(m.name)}</strong>{_state(_load_word(m))}{slot_cell}'
            f'<span class="use">CPU {_spark(cpu_series)} {m.cpu_pct if m.cpu_pct is not None else "?"}%</span>'
            f'<span class="sub small">{h(" · ".join(x for x in facts if x))}</span>{stale}{tags}'
            f'{details}<span class="read">read {_local(m.read_at)}</span></div>')


def _container_cpu(cpu: float | None) -> str:
    """docker stats counts one core as 100%, so the meter is per core and small values keep one decimal."""
    return "" if cpu is None else f'{_meter(cpu)} {cpu:.1f}%'


def _container_mem(c, m) -> str:
    if c.mem is None:
        return ""
    base = f" of {m.mem_total / GIB:.1f} GiB" if m.mem_total else ""
    used = f"{c.mem_bytes / 1024 ** 2:.0f} MiB · " if c.mem_bytes is not None else ""
    return f'<span title="{c.mem:.2f}%{h(base)}">{_meter(c.mem)} {used}{c.mem:.1f}%</span>'


def _docker_line(mac, vps, expected: list[str], projects: set[str], fixed: dict | None = None) -> str:
    """Only this project's containers count. The VPS must run every service of the compose files; this computer is
    the fallback, so it only reports what runs. Containers of other projects are shown apart."""
    sources = [m for m in (vps, mac) if m.connected and m.containers is not None]
    if not sources:
        return f'<div class="line"><strong>Docker</strong>{_not_connected("no container list read on the VPS or this computer")}</div>'
    rows, marks, parts, others = [], [], [], []
    for m in sources:
        mine = [(c, machines.service_of(c.name, expected, projects, fixed)) for c in m.containers]
        mine = [(c, svc) for c, svc in mine if svc]
        others.append(f"{len(m.containers) - len(mine)} on {m.name}")
        up = [c for c, _ in mine if c.state == "running"]
        commits = sorted({c.commit for c, _ in mine if c.commit})
        if m is vps:
            missing = [s for s in expected if s not in {svc for _, svc in mine}]
            marks += [MERGED if c.state == "running" else "bad" for c, _ in mine] + ["off"] * len(missing)
            parts.append(f"VPS {len(up)}/{len(expected)} up" + (f", commit {', '.join(commits)}" if commits else "")
                         + (f", not started: {', '.join(missing)}" if missing else ""))
        else:
            marks += [MERGED if c.state == "running" else "bad" for c, _ in mine]
            parts.append(f"{m.name}: {len(up)} up" + (f", commit {', '.join(commits)}" if commits else "")
                         + ("" if mine else " (fallback, not started)"))
        for c, svc in mine:
            ok = c.state == "running"
            rows.append(f'<tr><td><span class="dot {"ok" if ok else "bad"}"></span></td><td class="mono">{h(m.name)}</td>'
                        f'<td class="wrap">{h(c.name)}</td><td>{h(c.status)}</td><td class="mono">{h(c.commit)}</td>'
                        f'<td>{_container_cpu(c.cpu)}</td><td>{_container_mem(c, m)}</td></tr>')
    running = marks.count(MERGED)
    return (f'<div class="line"><strong>Docker</strong>{_cells(marks)}<span>{running}/{len(marks)} running</span>'
            f'<span class="sub small">{h(" · ".join(parts))} · expected from the compose files: {h(", ".join(expected) or "none")}'
            f' · other projects, not counted: {h(", ".join(others))}</span>'
            f'<details class="more" id="more-docker"><summary>Show details</summary><div class="scroll"><table>'
            f'<thead><tr><th></th><th>Where</th><th>Container</th><th>Status</th><th>Commit</th><th title="docker stats: percent of one CPU core">CPU (of 1 core)</th><th title="docker stats: memory used, and its share of the machine RAM (no container has a memory limit)">Memory (MiB · % of RAM)</th></tr></thead>'
            f'<tbody>{"".join(rows) or "<tr><td colspan=7 class=sub>no container of this project yet</td></tr>"}</tbody></table></div></details></div>')


def _github_line(g) -> str:
    """One line like the reference panel: where jobs run, how many run now, and the paid amount when it is readable."""
    if g.error:
        return f'<div class="line"><strong>GitHub</strong>{_state("no answer")}<span class="nc">{h(g.error)}</span></div>'
    where = '<span class="tag" title="every job asks for the runner on this Mac (runs-on: self-hosted), so no hosted minute is spent">self-hosted only</span>' \
        if g.self_hosted_only else '<span class="tag">hosted</span>'
    wf = "" if g.workflows is None else f'<span class="use">workflows <strong>{g.workflows}</strong></span>'
    if g.paid_used is not None:
        cost = f" · US$ {g.paid_cost:.2f}" if g.paid_cost is not None else ""
        paid = f'<span class="use">Paid <strong>{g.paid_used:g}</strong> min this month<span class="sub">{h(cost)}</span></span>'
    elif g.workflows == 0:  # measured: nothing in this repository can use Actions minutes
        paid = '<span class="use">Paid <span class="sub">none: this repository has no workflows</span></span>'
    else:
        paid = f'<span class="use" title="{h(g.paid_why)}">Paid <span class="sub">not readable · billing permission missing</span></span>'
    return (f'<div class="line"><strong>GitHub</strong>{where}{wf}'
            f'<span class="use">jobs running <strong>{g.running}</strong></span><span class="use">queued <strong>{g.queued}</strong></span>'
            f'{paid}<span class="read">read {_local(g.read_at)}</span></div>')


def _ci_runner_parts(ci, now) -> tuple[str, str]:
    """The CI runner as part of the Mac VM line, as in the reference panel (no line of its own): the tags for the line
    (turn-off reminder, read error) and the «CI runner» block of its details, part by part, with its last run."""
    word = activity.ci_word(ci)
    mark = {"on": MERGED, "off": "off"}.get(word, IN_PROGRESS)
    reminder = activity.ci_reminder(ci, now)
    due = f'turn off by {ci_runner.OFF_BY:%b %d %H:%M} · {activity.countdown(now)}'
    tag = f'<span class="tag warn" title="{h(reminder)}">{"LATE · " if reminder.startswith("LATE") else ""}{h(due)}</span>' if reminder else ""
    warn = f'<span class="tag warn">{h(ci.error)}</span>' if ci.error else ""
    run = ci.last_run
    link = f' <a href="{h(run["url"])}">open</a>' if run and run.get("url") else ""
    how = f'<p class="sub"><b>To turn it off</b> (on the Mac; stops a job that is running): <span class="mono">{h(ci_runner.TURN_OFF)}</span></p>' if reminder else ""
    block = (f'<div class="band">CI runner</div><p class="sub">{_cells([mark])} <b>{h(word)}</b> · {h(" · ".join(activity.ci_parts(ci)))} · '
             f'{h(activity.last_run(ci))}{link}</p>{how}'
             f'<p class="sub">On needs all three: VM {h(ci_runner.VM_NAME)} Running, tmux session {h(ci_runner.TMUX_SESSION)} '
             f'(the loop that hands one job at a time to the VM) and the repository variable {h(ci_runner.VARIABLE)}={h(ci_runner.VM_NAME)}. '
             f'Read only: limactl list, tmux has-session, gh api.</p>')
    return tag + warn, block


def _usage_line(u, now) -> str:
    if not u.connected:
        return f'<div class="line"><strong>Usage</strong>{_not_connected(u.why)}</div>'
    parts = []
    for w in u.items:
        resets = w.get("resets_at")
        until = (f'until {datetime.fromisoformat(resets.replace("Z", "+00:00")).astimezone(config.TIMEZONE):%b %d %H:%M}'
                 if resets else "")
        tip = f'{w["pct"]:.0f}% used' + (f'; arrow: {w["passed"]:.0f}% of the window has passed' if w.get("passed") is not None else "")
        parts.append(f'<span class="use" title="{h(tip)}"><strong>{h(w["label"])}</strong>{_meter(w["pct"], None, w.get("passed"))}'
                     f'<span class="num">{w["pct"]:.0f}%</span><span class="sub">{h(until)}</span></span>')
    old = '<span class="tag warn">STALE</span>' if u.stale else ""
    return (f'<div class="line"><strong>Usage</strong>{"".join(parts)}{old}'
            f'<span class="read" title="{h(u.source)}">read {_local(u.read_at)}</span></div>')


def _ready_line(st, plan) -> str:
    """Waiting tasks whose dependencies are all merged: they can start now, in parallel."""
    ready, blocked = ready_tasks(st, plan)
    agent = [t for t, _ in ready if "agent" in t.owner.lower()]
    valter = [t for t, _ in ready if "agent" not in t.owner.lower()]
    ids = lambda ts: ", ".join(t.id for t in ts)
    sub = " · ".join(x for x in (f"agent: {ids(agent)}" if agent else "", f"Valter: {ids(valter)}" if valter else "") if x)
    detail = "".join(f'<p class="sub"><b>{h(t.id)}</b> {h(t.text)} · {h(t.owner)} · due {t.due:%b %d}</p>' if t.due else
                     f'<p class="sub"><b>{h(t.id)}</b> {h(t.text)} · {h(t.owner)}</p>' for t, _ in ready)
    waits = " · ".join(f"{t.id} waits for {', '.join(m)}" for t, m in blocked)
    return (f'<div class="line"><strong>Ready to start</strong>{_cells([WAITING] * len(ready))}'
            f'<span>{len(ready)} can start now, in parallel</span><span class="sub small">· {h(sub) or "none"} · {len(blocked)} blocked by a dependency</span>'
            f'<details class="more" id="more-ready"><summary>Show details</summary>{detail or "<p class=sub>none</p>"}'
            f'<p class="sub"><b>Blocked:</b> {h(waits) or "none"}</p></details></div>')


AGENT_SLOTS = 10  # parallel agents, as in the reference panel (fixed cap, not a measured capacity)


def _agent_table(a, sessions, now) -> str:
    rows = "".join(
        f'<tr><td class="mono">{h(x["name"])}</td><td>{_state(activity.STATE_WORD.get(x["state"], x["state"]))}</td>'
        f'<td class="wrap">{h(x.get("doing") or "")}</td><td>{_pr_link(x["pr"]) if x.get("pr") else ""}</td>'
        f'<td>{h(x.get("ci") or "")}</td><td class="nowrap">{h(activity.age(x.get("last_push"), now))}</td></tr>'
        for x in activity.agent_rows(a.items))
    rows += "".join(f'<tr><td class="mono">Mac session</td><td>{_state(s["state"])}</td><td class="wrap">{h(s["name"])}</td>'
                    f'<td></td><td></td><td></td></tr>' for s in sessions.items) if sessions.connected else ""
    return ('<div class="scroll"><table><thead><tr><th>Thread (branch)</th><th>State</th><th>Doing now (PR title, else last commit)</th>'
            f'<th>PR</th><th>CI</th><th>Last push</th></tr></thead><tbody>'
            f'{rows or "<tr><td colspan=6 class=sub>nobody pushed in the last 2 h</td></tr>"}</tbody></table></div>')


def _agents_line(a, you_count: int, sessions=None, now=None) -> str:
    """N/10 = agents working now (a push in the last 15 min on a claude/* or t/* branch). Waits are counts only.
    The details say what each thread is doing: its PR title (else its last commit), the CI of its newest run and when it pushed."""
    sessions = sessions or Optional(False, why="not read")
    now = now or a.read_at
    if not a.connected:
        return f'<div class="line"><strong>Agents</strong>{_not_connected(a.why)}</div>'
    working = [x for x in a.items if x["state"] == "working"]
    open_pr = [x for x in a.items if x["state"] == "PR open"]
    ci_running = [x for x in a.items if x.get("ci") in ("running", "queued")]
    n = len(working)
    marks = [MERGED] * min(AGENT_SLOTS, n) + [WAITING] * (AGENT_SLOTS - min(AGENT_SLOTS, n))
    you = f'<b class="state you">{you_count}</b>' if you_count else "0"
    dots = _cells(marks, kind="dots").replace("<span ", '<span title="filled = working now (push in the last 15 min) · empty = free slot" ', 1)
    local = (f"Mac sessions here {len(sessions.items)}" if sessions.connected else "Mac sessions not read")
    doing = "".join(f'<p class="sub small"><b>{h(x["name"])}</b> · {h(activity.short(x.get("doing") or "?"))}</p>'
                    for x in activity.agent_rows(working))
    return (f'<div class="line"><strong>Agents</strong>{dots}<span title="working = a push in the last 15 min; a thread that thinks without pushing is not counted">{n}/{AGENT_SLOTS} working</span>'
            f'<span class="sub small">· {"nobody pushing now · " if n == 0 else ""}waiting on you {you} · open PRs {len(open_pr)}'
            f' · CI running or queued {len(ci_running)} · {h(local)}</span>'
            f'<details class="more" id="agents-details"><summary>Show details</summary>{_agent_table(a, sessions, now)}'
            f'<p class="sub">working = a push in the last 15 min · waits for review = open PR · quiet = pushed in the last 2 h, nothing since. Measured: GitHub branches claude/* and t/*, open pull requests, the newest workflow run of each branch, '
            f'and the Claude sessions on this computer working in this folder (claude agents --json). Not readable from the Mac: '
            f'this project\'s cloud thread list, so a thread that thinks without pushing is not shown.</p></details>'
            f'<span class="read">read {_local(a.read_at)}</span>{doing}</div>')


def render(st: State, plan, prs, ext=None) -> str:
    c, e = st.counts, st.extra_counts
    today = st.now_local.date()
    now_utc = st.now_local.astimezone(config.TIMEZONE)
    since = now_utc - timedelta(hours=24)
    rows_h = ext.history if ext else []
    sprint = plan.current_sprint(today)
    you_items = [a for a in st.attention if a.status == "waits for you"]
    you_tasks = {a.id[3:] for a in you_items}
    plan_states = [st.tasks[t.id].state for t in plan.tasks]
    no_id = [n for x in st.extras if x.name.startswith("PR#") for n in x.prs]
    title = f"Sprint {sprint.key} · {sprint.name}" if sprint and sprint.key.isdigit() else (sprint.name if sprint else "Sprints")
    key_day = bool(st.day_label) or st.days_left <= 2

    parts = [f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sprint panel · MyOnlineRetail · Retail Operations Copilot</title>{_favicon()}<style>{CSS}{slots_html.CSS}</style></head>
<body><div class="page">
<header><h1>{_logo()}<span class="eyebrow">Retail Operations Copilot</span>{h(title)}<small class="version">v{VERSION} · read {st.now_local:%b %d %H:%M}</small></h1>
<div class="right"><span class="tools">
<button type="button" id="theme" title="Light or dark theme" aria-label="Light or dark theme"><svg viewBox="0 0 16 16"><path d="M13.5 9.6A5.8 5.8 0 0 1 6.4 2.5a5.8 5.8 0 1 0 7.1 7.1z"/></svg></button>
<button type="button" id="kiosk" title="Monitor mode (M)" aria-label="Monitor mode (M)" aria-pressed="false"><svg viewBox="0 0 16 16"><rect x="1.8" y="2.4" width="12.4" height="8.4" rx="1.4"/><path d="M5.6 13.6h4.8M8 10.8v2.8"/></svg></button>
<button type="button" id="seconds" class="seconds" title="Change the seconds between reloads"></button>
<button type="button" id="pause" title="Pause reloading" aria-label="Pause reloading"><svg viewBox="0 0 16 16"><path d="M6 4v8M10 4v8"/></svg></button>
<button type="button" id="now" title="Reload now" aria-label="Reload now"><svg viewBox="0 0 16 16"><path d="M13 8a5 5 0 1 1-1.5-3.6"/><path d="M13 2.5v3h-3"/></svg></button>
</span><span class="countdown{' key' if key_day else ''}">{h(day_text(st))} · demo Wed Dec 23, 2 pm</span>
<p class="stamp"><span class="eyebrow">{h(stamp_date(st))}</span><b>{st.now_local:%H:%M:%S}</b></p></div></header>
<button type="button" class="band-reset" id="band-reset" hidden>Reset block order</button>
<div class="block band-box" data-block="sprint"><div class="band">Sprint</div>
<div class="lines">
<div class="line"><strong>Tasks planned</strong>{_cells(plan_states, {i for i, t in enumerate(plan.tasks) if t.id in you_tasks})}
<span>{c[MERGED]}/{c['total']} merged <span class="sub small">· {c[IN_PROGRESS]} in progress · {c[WAITING]} waiting</span></span>
{'' if st.plan_approved else '<span class="tag warn">plan: PROPOSAL</span>'}
<details class="more" id="more-tasks"><summary>Show history</summary><p class="sub">Merged: {h(_range(rows_h, "planned_merged", since))}</p>
<p class="sub">{_spark(history.series(rows_h, "planned_merged", since))}</p></details><span class="read">plan read {st.now_local:%H:%M:%S}</span></div>
<div class="line"><strong>Tasks extra</strong>{_cells([x.state for x in st.extras])}
<span>{e[MERGED]}/{e['total']} merged <span class="sub small">· {e[IN_PROGRESS]} in progress{(' · no task id: ' + ' '.join(f'#{n}' for n in no_id[:6]) + (f' +{len(no_id) - 6}' if len(no_id) > 6 else '')) if no_id else ''}</span></span></div>
{_ready_line(st, plan)}
{_agents_line(ext.agents, len(you_items), ext.sessions, now_utc) if ext else ''}
<div class="line"><strong>Waits for you</strong><span class="state you">{len(you_items)}</span><span class="sub small">asks with where and what to say, in Needs attention</span></div>
</div></div>"""]

    if ext:
        parts.append(f"""<div class="block band-box" data-block="limits"><div class="band">Limits</div><div class="lines">{_usage_line(ext.usage, now_utc)}</div></div>
<div class="block band-box" data-block="machines"><div class="band">Machines</div><div class="lines">
{_github_line(ext.machines.github)}
{_machine_line(ext.machines.vm, rows_h, since, "vm", slots=_with_sprint(ext.slots, plan, prs, st.now_local.date()), ci=ext.ci, now=now_utc) if ext.machines.vm else ""}
{_machine_line(ext.machines.vps, rows_h, since, "vps", runner="none")}
{_docker_line(ext.machines.mac, ext.machines.vps, ext.machines.expected_services, ext.machines.projects, ext.machines.fixed_names)}
</div></div>""")

    rows = now_rows(st, plan, prs, ext.mac_flow if ext else None)
    body = "".join(f'<tr><td class="mono">{h(r.sprint)}</td><td>{_state(r.status)}</td><td class="wrap"><b>{h(r.task)}</b></td>'
                   f'<td class="nowrap">{_flow(r.steps)} <span class="sub small">{h(r.step)}</span></td><td>{_pr_link(r.pr)}</td>'
                   f'<td class="hide-sm sub small">{h(r.detail)}</td></tr>' for r in rows)
    n_open = sum(1 for p in prs if p.state == "OPEN")
    parts.append(f"""<section class="box block" data-block="now"><h2>Now <span class="sub">({n_open} open · {len(rows) - n_open} merged in the last hour or not on the Mac yet · all of today in Today)</span></h2>
<p class="sub small flow-key">Flow: {' → '.join(FLOW)} · {_flow_key()}</p>
<div class="scroll"><table class="stack"><thead><tr><th>S</th><th>Status</th><th>Task</th><th>Flow · step</th><th>PR</th><th class="hide-sm">Times</th></tr></thead>
<tbody>{body or '<tr><td colspan="6" class="sub">nothing open, and every merge of today is on the Mac</td></tr>'}</tbody></table></div></section>""")

    trows = today_rows(st, plan, prs)
    tbody = "".join(f'<tr><td class="mono">{r.at:%H:%M}</td><td>{_state(r.what)}</td><td>{_pr_link(r.pr) if r.pr else ""}</td>'
                    f'<td class="wrap">{h(r.text)}</td><td class="sub hide-sm">{h(r.tasks)}</td></tr>' for r in trows)
    counts = {w: sum(1 for r in trows if r.what == w) for w in ("merged", "opened", "done", "decided")}
    parts.append(f"""<details class="block" data-block="today" id="d-today" open><summary>Today ({counts['merged']} merged · {counts['opened']} opened · {counts['done']} done · {counts['decided']} decided)</summary>
<div class="scroll"><table class="stack"><thead><tr><th>Time</th><th>What</th><th>PR</th><th>Title or note</th><th class="hide-sm">Plan task</th></tr></thead>
<tbody>{tbody or '<tr><td colspan="5" class="sub">nothing yet today</td></tr>'}</tbody></table></div></details>""")

    srows = []
    for s in plan.sprint_list:
        ts = [t for t in plan.tasks if t.sprint == s.key]
        states = [st.tasks[t.id].state for t in ts]
        done = states.count(MERGED)
        now_mark = ' <span class="tag">today</span>' if sprint and s.key == sprint.key else ""
        srows.append(f'<tr><td class="mono">{h(s.key)}</td><td><b>{h(s.name)}</b>{now_mark}</td>'
                     f'<td>{_cells(states, {i for i, t in enumerate(ts) if t.id in you_tasks})}</td><td>{done}/{len(ts)}</td>'
                     f'<td class="mono hide-sm">{s.start:%b %d}–{s.end:%b %d}</td>'
                     f'<td class="sub hide-sm">{states.count(IN_PROGRESS)} in progress · {states.count(WAITING)} waiting</td></tr>')
    parts.append(f"""<section class="box block" data-block="sprints"><h2>Sprints</h2><div class="scroll"><table><thead><tr><th>S</th><th>Sprint</th><th>Progress</th><th>Done</th><th class="hide-sm">Dates</th><th class="hide-sm">Status</th></tr></thead>
<tbody>{''.join(srows)}</tbody></table></div></section>""")

    kind = {"waits for you": "you", "failed": "alert", "late": "alert", "status old": "old"}
    arows = []
    for a in st.attention:
        k = kind.get(a.status, "alert")
        why = (f'<b>Where:</b> {h(a.where)}<br><b>Say:</b> {h(a.say)}' if a.status == "waits for you" else h(a.why))
        arows.append(f'<tr data-kind="{k}"><td class="id">{h(short_id("A", a.what + a.why))}</td><td>{_state(a.status)}</td>'
                     f'<td class="wrap"><b>{h(a.what)}</b></td><td class="wrap">{why}</td></tr>')
    counts = {k: sum(1 for a in st.attention if kind.get(a.status, "alert") == k) for k in ("you", "alert", "old")}
    fbtn = lambda key, label, n: f'<button type="button" class="filter" id="filter-{key}" data-filter="{key}" aria-pressed="false">{label} ({n})</button>'
    parts.append(f"""<details class="block{' you' if you_items else ''}" data-block="attention" id="d-attention" open><summary class="{'blink' if you_items else ''}">Needs attention ({len(st.attention)})</summary>
<div class="filters">{fbtn('all', 'All', len(st.attention))}{fbtn('you', 'Waits for you', counts['you'])}{fbtn('alert', 'Alert', counts['alert'])}{fbtn('old', 'Status old', counts['old'])}</div>
<div class="scroll"><table class="stack"><thead><tr><th>ID</th><th>Status</th><th>What</th><th>How long / why</th></tr></thead><tbody id="attention-rows">{''.join(arows) or '<tr><td colspan="4" class="sub">nothing</td></tr>'}</tbody></table></div></details>""")

    trows = []
    for t in plan.tasks:
        ts = st.tasks[t.id]
        word = "waits for you" if t.id in you_tasks and ts.state == WAITING else ts.state
        pr = " ".join(_pr_link(n) for n in ts.prs) or ("DONE note" if ts.by_note else "")
        due = f"{t.due:%b %d}" if t.due else ""
        trows.append(f'<tr><td class="id">{h(t.id)}</td><td class="mono">{h(t.sprint)}</td><td>{_state(word)}</td>'
                     f'<td class="wrap">{h(t.text)}</td><td class="hide-sm sub">{h(t.owner)}</td>'
                     f'<td class="mono">{due}</td><td>{pr}</td></tr>')
    parts.append(f"""<details class="block" data-block="tasks" id="d-tasks"><summary>Tasks ({c['total']})</summary><div class="scroll"><table><thead><tr><th>ID</th><th>S</th><th>Status</th><th>Task</th><th class="hide-sm">Owner</th><th>Due</th><th>PR</th></tr></thead>
<tbody>{''.join(trows)}</tbody></table></div></details>""")

    total = sum(len(g.items) for g in st.checklist)
    done = sum(g.done for g in st.checklist)
    items = "".join(f'<li class="head">{h(g.name)} {g.done}/{len(g.items)}</li>' +
                    "".join(f'<li>{"[x]" if ok else "[ ]"} {h(text)}</li>' for ok, text in g.items) for g in st.checklist)
    parts.append(f'<details class="block" data-block="checklist" id="d-checklist"><summary>Demo checklist ({done}/{total})</summary><ul class="ck">{items}</ul></details>')

    visible = [j for j in st.notes if j.verdict != "hidden" and j.note.tag != "YOU"]
    nrows = "".join(f'<tr><td class="id">{h(short_id("N", j.note.raw))}</td><td class="mono">{h(j.note.tag.lower())}</td>'
                    f'<td>{_state(j.verdict)}</td><td class="wrap">{h(j.note.text)}</td><td class="sub">{h(j.why)}</td></tr>'
                    for j in visible)
    parts.append(f"""<details class="block" data-block="notes" id="d-notes"><summary>Notes and decisions ({len(visible)})</summary><div class="scroll"><table><thead><tr><th>ID</th><th>Type</th><th>Verdict</th><th>Note</th><th>Why</th></tr></thead>
<tbody>{nrows or '<tr><td colspan="5" class="sub">none</td></tr>'}</tbody></table></div></details>""")

    evs = ext.events if ext else []
    erows = "".join(f'<tr><td class="id">{h(short_id("E", ev.kind + ev.text + ev.at.isoformat()))}</td><td class="mono">{ev.at.astimezone(config.TIMEZONE):%H:%M}</td>'
                    f'<td>{h(ev.kind)}</td><td class="wrap">{h(ev.text)}</td></tr>' for ev in evs)
    parts.append(f"""<details class="block" data-block="events" id="d-events"><summary>Events of the last 24 h ({len(evs)})</summary><div class="scroll"><table><thead><tr><th>ID</th><th>When</th><th>Type</th><th>Event</th></tr></thead>
<tbody>{erows or '<tr><td colspan="4" class="sub">none</td></tr>'}</tbody></table></div></details>""")

    fnd, nchecks = (ext.findings, ext.checks) if ext else ([], 0)
    frows = "".join(f'<tr><td class="id">{h(short_id("F", f.check + f.detail))}</td><td>{h(f.check)}</td><td class="wrap">{h(f.detail)}</td></tr>' for f in fnd)
    kinds = {}
    for j in st.notes:
        k = kinds.setdefault(j.note.tag, {"written": 0, OK: 0, "old": 0, "ended": 0})
        k["written"] += 1
        k[OK if j.verdict == OK else "ended" if j.verdict == "hidden" else "old"] += 1
    krows = "".join(f'<tr><td class="mono">{h(t)}</td><td>{k["written"]}</td><td>{k[OK]}</td><td>{k["old"]}</td><td>{k["ended"]}</td></tr>' for t, k in kinds.items())
    gh = "never read" if st.github_read_at is None else f"{st.github_read_at.astimezone(config.TIMEZONE):%b %d %H:%M:%S}"
    src = [("GitHub (pull requests)", gh, "STALE" if st.github_stale else "ok"),
           ("Plan, notes and checklist", f"{st.now_local:%b %d %H:%M:%S}", "ok"), (".env", "never read", "by design")]
    if ext:
        m = ext.machines
        src += [("GitHub Actions", _local(m.github.read_at), m.github.error or "ok"),
                (m.mac.name, _local(m.mac.read_at), m.mac.error or "ok"),
                ("VPS Hostinger", _local(m.vps.read_at) if m.vps.connected else "—", (m.vps.error or "ok") if m.vps.connected else "not connected"),
                ("Claude usage", _local(ext.usage.read_at) if ext.usage.connected else "—", ("stale" if ext.usage.stale else "ok") if ext.usage.connected else "not connected"),
                ("Agents (threads)", _local(ext.agents.read_at) if ext.agents.connected else "—", "ok" if ext.agents.connected else "not connected")]
    srcrows = "".join(f'<tr><td>{h(a)}</td><td class="mono">{h(b)}</td><td>{_state(c2) if c2 in STATE_CLASS else h(c2)}</td></tr>' for a, b, c2 in src)
    refused = "".join(f"<li>{h(r)}</li>" for r in st.refused_notes)
    parts.append(f"""<details class="block" data-block="about" id="d-about"><summary>About the panel ({len(fnd)} findings)</summary>
<div class="scroll"><table><thead><tr><th>ID</th><th>Check</th><th>Finding</th></tr></thead><tbody>{frows or f'<tr><td colspan="3" class="sub">none in {nchecks} checks</td></tr>'}</tbody></table></div>
<div class="scroll"><table><thead><tr><th>Kind</th><th>Written</th><th>Shown as true</th><th>Old</th><th>Ended</th></tr></thead><tbody>{krows}</tbody></table></div>
<div class="scroll"><table><thead><tr><th>Source</th><th>Read at</th><th>State</th></tr></thead><tbody>{srcrows}</tbody></table></div>
{f'<ul>{refused}</ul>' if refused else ''}<p class="sub">built in {ext.build_s:.1f} s{f' (slowest: {h(ext.slowest)})' if ext and ext.slowest else ''}</p></details>""" if ext else "</details>")
    parts.append(f"</div><script>{JS}</script></body></html>")
    return "\n".join(parts)
