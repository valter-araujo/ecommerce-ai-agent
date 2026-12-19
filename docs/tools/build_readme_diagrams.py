"""Draws the README's smaller diagrams in docs/assets/, light and dark, by hand (no layout engine).

Run from the repository root:  python3 docs/tools/build_readme_diagrams.py

- agent-flow-*.svg       how the agent decides, animated along one question (CSS, plays on GitHub)
- vector-search-*.svg    where Atlas Vector Search is used
- sharding-*.svg         suggested sharded architecture: a proposal, not implemented

Same drawing kit, colors and fonts as the architecture diagram (build_architecture.py, brand/tokens.json).
Edit the coordinates here, never the SVG files.
"""

import sys
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_architecture import OUT, Svg, logo, styles, theme  # noqa: E402

THEMES = ("light", "dark")
NODE_W, NODE_H = 220, 64
CYCLE_S = 9  # one pass of the animated question, in seconds


def markers(t) -> str:
    """Arrow heads in every line color the diagrams use."""
    return "".join(
        f'<marker id="a{c.lstrip("#")}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
        for c in {t[k] for k in ("line", "read", "write", "sub", "text")}
    )


def document(t, width: int, height: int, title: str, desc: str, body: str, extra_css: str = "") -> str:
    """The SVG root with fixed width and height, so GitHub draws it at full size and scales it down."""
    css = styles().replace("</style>", extra_css + "</style>")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" aria-labelledby="title desc">\n<title id="title">{escape(title)}</title>\n'
        f'<desc id="desc">{escape(desc)}</desc>\n<defs>{markers(t)}</defs>{css}\n'
        f'<rect width="{width}" height="{height}" fill="{t["bg"]}"/>\n{body}\n</svg>\n'
    )


def header(s: Svg, t, width: int, heading: str, note: str) -> None:
    s.add(logo(t["logo"], 24, 16, 28))
    s.text(244, 38, heading, "hd", t["text"], "start")
    s.text(width - 24, 36, note, "lg", t["sub"], "end")


# ---------------------------------------------------------------- how the agent decides

# The animated question takes this path; each step lights up in turn.
ANIMATED_PATH = ["start", "resolve_scope", "load_memory", "route", "memory_policy", "retrieve", "answer", "end"]

FLOW_NODES = {  # name: (x, y, sub-lines, calls the LLM)
    "resolve_scope": (170, 80, ["customer from the server session", "never from the message"], False),
    "load_memory": (430, 80, ["this conversation + the customer's", "long-term facts (Atlas)"], False),
    "route": (690, 80, ["rules first", "the LLM only breaks a tie"], True),
    "memory_policy": (950, 80, ["the LLM proposes facts", "code decides what is kept"], True),
    "retrieve": (40, 300, ["$vectorSearch, knowledge base", "keeps score ≥ 0.72"], False),
    "orders_lookup": (290, 300, ["the customer's own orders", "read-only user"], False),
    "refuse": (790, 300, ["write request or injection", "fixed reply, no LLM"], False),
    "forget": (1040, 300, ["deletes the customer's facts", "and writes the audit"], False),
    "answer": (290, 430, ["writes from the context given", "«not found» below the floor"], True),
}
START = (60, 96, 90)  # x, y, width of the pill
END = (860, 446, 90)
DIAMOND = (1060, 205)
DIRECT = (560, 316, 150)  # the branch with no lookup, drawn as a label


def glow_css() -> str:
    """One keyframe per step: the step is lit only during its slice of the cycle."""
    slice_pct = 100 / len(ANIMATED_PATH)
    rules = [".flow{stroke-dasharray:6 6;animation:dash 1.2s linear infinite}@keyframes dash{to{stroke-dashoffset:-12}}"]
    for i, _ in enumerate(ANIMATED_PATH):
        on, off = i * slice_pct, (i + 1) * slice_pct
        rules.append(
            f".g{i}{{opacity:0;animation:k{i} {CYCLE_S}s linear infinite}}"
            f"@keyframes k{i}{{0%,{on:.1f}%{{opacity:0}}{on + 0.5:.1f}%,{off:.1f}%{{opacity:1}}"
            f"{off + 0.5:.1f}%,100%{{opacity:0}}}}"
        )
    return "".join(rules)


def glow(s: Svg, t, step: str, x: float, y: float, w: float, h: float, r: int = 8) -> None:
    index = ANIMATED_PATH.index(step)
    s.add(f'<rect class="g{index}" x="{x - 4}" y="{y - 4}" width="{w + 8}" height="{h + 8}" rx="{r + 4}" '
          f'fill="none" stroke="{t["read"]}" stroke-width="3"/>')


def flow_edge(s: Svg, t, pts, on_path: bool) -> None:
    if not on_path:
        s.line(pts)
        return
    d = " ".join(f"{'M' if i == 0 else 'L'}{x},{y}" for i, (x, y) in enumerate(pts))
    s.add(f'<path class="flow" d="{d}" fill="none" stroke="{t["read"]}" stroke-width="2" '
          f'marker-end="url(#a{t["read"].lstrip("#")})"/>')


def agent_flow(t) -> str:
    width, height = 1300, 560
    s = Svg(t)
    header(s, t, width, "How the agent decides", "LLM chip = step that calls OpenAI · everything else is code")
    for name, (x, y, subs, llm) in FLOW_NODES.items():
        if name in ANIMATED_PATH:
            glow(s, t, name, x, y, NODE_W, NODE_H)
        s.node(x, y, NODE_W, NODE_H, name, subs, badge="LLM" if llm else None)
    for step, (x, y, w) in (("start", START), ("end", END)):
        glow(s, t, step, x, y, w, 24, 12)
        s.pill(x, y, w, step.upper())

    flow_edge(s, t, [(150, 108), (170, 108)], True)
    flow_edge(s, t, [(390, 112), (430, 112)], True)
    flow_edge(s, t, [(650, 112), (690, 112)], True)
    flow_edge(s, t, [(910, 112), (950, 112)], True)
    flow_edge(s, t, [(1060, 144), (1060, DIAMOND[1] - 16)], True)

    dx, dy = DIAMOND
    s.add(f'<path d="M{dx},{dy - 16} L{dx + 16},{dy} L{dx},{dy + 16} L{dx - 16},{dy} Z" fill="{t["chip"]}" '
          f'stroke="{t["text"]}" stroke-width="1.2"/>')
    s.text(dx + 26, dy + 4, "conditional edge", "lg", t["sub"], "start")

    bus_y = 260
    s.line([(dx, dy + 16), (dx, bus_y)], arrow=False)
    s.line([(150, bus_y), (1150, bus_y)], arrow=False)
    flow_edge(s, t, [(dx, bus_y), (150, bus_y), (150, 300)], True)
    for x_center, top in ((400, 300), (DIRECT[0] + DIRECT[2] / 2, DIRECT[1]), (900, 300), (1150, 300)):
        s.line([(x_center, bus_y), (x_center, top)])
    s.pill(*DIRECT, "direct (no lookup)")

    flow_edge(s, t, [(150, 364), (150, 462), (290, 462)], True)
    s.line([(400, 364), (400, 430)])
    s.line([(635, 340), (635, 410), (470, 410), (470, 430)])
    flow_edge(s, t, [(510, 458), (860, 458)], True)
    s.line([(900, 364), (900, 446)])
    s.line([(1150, 364), (1150, 452), (950, 452)])

    s.text(40, 530, "Animated: «Can I return a coat bought 40 days ago?» goes START → resolve_scope → load_memory → "
                    "route → memory_policy → retrieve ($vectorSearch) → answer → END (moving line)", "lg", t["sub"], "start")
    desc = ("How the agent decides each turn. START, resolve_scope (customer from the server session), load_memory, "
            "route (rules first, the LLM only breaks a tie), memory_policy (the LLM proposes facts, code decides), "
            "then a conditional edge to one branch: retrieve ($vectorSearch on the knowledge base) or orders_lookup, "
            "both followed by answer; direct to answer; refuse or forget, which end the turn. Only route, "
            "memory_policy and answer call the LLM. The animation follows one return-policy question.")
    return document(t, width, height, "How the agent decides", desc, "\n".join(s.parts), glow_css())


# ---------------------------------------------------------------- where Atlas Vector Search is used

VECTOR_USES = [  # (title, lines)
    ("Smart search", ["$vectorSearch on products_vector", "filters: region, category, material…"]),
    ("Combined search", ["$rankFusion: words ($search) + meaning", "demo mode: $scoreFusion by score"]),
    ("Similar products", ["$vectorSearch from the product's vector", "in stock in the shopper's region"]),
    ("Knowledge base", ["$vectorSearch on knowledge_vector", "tenant + region + language, score ≥ 0.72"]),
]
SCREENS = [  # (y, height, screen): the store search box serves the first two uses
    (100, 154, "Store search box"),
    (280, 64, "Product page"),
    (370, 64, "Mira, simulated WhatsApp, operations panel"),
]


def vector_search(t) -> str:
    width, height = 1300, 470
    s = Svg(t)
    header(s, t, width, "Where Atlas Vector Search is used", "all four run on the M10 behind the store")
    s.text(40, 82, "Screen", "ct", t["text"], "start")
    s.text(460, 82, "Use", "ct", t["text"], "start")
    s.text(940, 82, "Atlas", "ct", t["text"], "start")
    s.node(940, 100, 320, 64, "products · products_vector", ["50 products, 1536-dim embedding, cosine"],
           stroke=t["read"])
    s.node(940, 300, 320, 64, "knowledge_documents · knowledge_vector", ["70 chunks in en + 70 in pt-BR"],
           stroke=t["read"])
    s.node(940, 200, 320, 64, "OpenAI text-embedding-3-small", ["vector of the shopper's words:", "smart, combined, knowledge base"])
    for i, (title, lines) in enumerate(VECTOR_USES):
        y = 100 + i * 90
        s.node(460, y, 380, 64, title, lines, stroke=t["read"], sw=1.8, badge="$vectorSearch")
        s.line([(370, y + 32), (460, y + 32)])
        target_y = 132 if i < 3 else 332
        s.line([(840, y + 32), (890, y + 32), (890, target_y), (940, target_y)], color=t["read"])
    for top, box_height, screen in SCREENS:
        s.rect(40, top, 330, box_height)
        s.text(205, top + box_height / 2 + 5, screen, "nt", t["text"])
    desc = ("Where Atlas Vector Search is used: the store's smart search and the vector half of the combined "
            "search ($rankFusion, or $scoreFusion in demo mode) on products_vector; similar products on the "
            "product page, from the product's own vector; and the knowledge base of the assistant on "
            "knowledge_vector, pre-filtered by tenant, region and language, keeping scores of 0.72 or more.")
    return document(t, width, height, "Where Atlas Vector Search is used", desc, "\n".join(s.parts))


# ---------------------------------------------------------------- suggested sharded architecture

ZONES = [("Zone Europe", "eu-west-1", "ES, DE, FR…"), ("Zone Latin America", "sa-east-1", "BR, MX, AR…"),
         ("Zone United States", "us-east-1", "US"), ("Zone Asia Pacific", "ap-southeast-1", "SG, AU…")]


def sharding(t) -> str:
    width, height = 1300, 470
    s = Svg(t)
    header(s, t, width, "Suggested sharded architecture", "proposed · not implemented · the demo runs on one M10")
    s.node(40, 90, 230, 64, "api (FastAPI + agent)", ["same code, same users"])
    s.node(40, 200, 230, 64, "mongos routers", ["route by the shard key", "search: scatter-gather"])
    s.line([(155, 154), (155, 200)])
    s.line([(270, 232), (320, 232)])
    s.rect(320, 80, 940, 256, fill=t["band"], dashed=True)
    s.text(340, 104, "Global Cluster · shard key { location: 1, customerId: 1 }", "ct", t["text"], "start")
    s.text(1240, 104, "location = ISO country code", "lg", t["sub"], "end")
    for i, (zone, region, countries) in enumerate(ZONES):
        x = 340 + i * 228
        s.node(x, 124, 212, 236 - 44, zone, [f"cloud region {region}", f"countries {countries}", "",
                                        "replica set, 3 members", "", "sharded here:", "orders",
                                        "checkout_events", "agent_traces", "+ their Search indexes"],
               stroke=t["read"])
    s.rect(320, 356, 940, 90, dashed=True)
    s.text(340, 380, "Primary shard · unsharded collections", "ct", t["text"], "start")
    s.text(340, 404, "products, knowledge_documents, customers, inventory, fx_rates: small or read everywhere",
           "lg", t["sub"], "start")
    s.text(340, 424, "their Atlas Search and Vector Search indexes stay with them", "lg", t["sub"], "start")
    desc = ("Proposal, not implemented: a Global Cluster with zones by region and the shard key "
            "{ location, customerId }, where location is the customer's ISO country code. orders, checkout_events "
            "and agent_traces are sharded and live in their zone; products, knowledge_documents and the other small "
            "collections stay unsharded on the primary shard. mongos routers send writes to the zone and run "
            "search queries on every shard.")
    return document(t, width, height, "Suggested sharded architecture", desc, "\n".join(s.parts))


DIAGRAMS = {"agent-flow": agent_flow, "vector-search": vector_search, "sharding": sharding}


def main() -> None:
    for name, draw in DIAGRAMS.items():
        for theme_name in THEMES:
            path = OUT / f"{name}-{theme_name}.svg"
            path.write_text(draw(theme(theme_name)), encoding="utf-8")
            print(f"wrote {path.relative_to(OUT.parents[1])}")


if __name__ == "__main__":
    main()
