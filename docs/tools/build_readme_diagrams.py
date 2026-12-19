"""Draws the README's smaller diagrams in docs/assets/, light and dark, by hand (no layout engine).

Run from the repository root:  python3 docs/tools/build_readme_diagrams.py

- agent-flow-*.svg       how the agent decides, animated along one question (CSS, plays on GitHub)
- vector-search-*.svg    where Atlas Vector Search is used
- sharding-*.svg         suggested sharded architecture: a proposal, not implemented

Same drawing kit, colors and fonts as the architecture diagram (build_architecture.py, brand/tokens.json).
world_dots.txt is a land mask on a dot grid, made from Natural Earth 110m land (public domain).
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
        for c in sorted({t[k] for k in ("line", "read", "write", "sub", "text")})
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
    "resolve_scope": (170, 80, ["customer from the server session", "· never from the message"], False),
    "load_memory": (430, 80, ["this conversation + the customer's", "long-term facts (Atlas)"], False),
    "route": (690, 80, ["rules first", "· the LLM only breaks a tie"], True),
    "memory_policy": (950, 80, ["the LLM proposes facts", "· code decides what is kept"], True),
    "retrieve": (40, 300, ["$vectorSearch, knowledge base", "keeps score ≥ 0.72"], False),
    "orders_lookup": (290, 300, ["the customer's own orders", "read-only user"], False),
    "refuse": (790, 300, ["write request or injection", "fixed reply, no LLM"], False),
    "forget": (1040, 300, ["deletes the customer's facts", "and writes the audit"], False),
    "answer": (290, 430, ["writes from the context given", "· 'not found' when score < 0.72"], True),
}
START = (60, 96, 90)  # x, y, width of the pill
END = (860, 446, 90)
DIAMOND = (1060, 205)
DIRECT = (560, 316, 150)  # the branch with no lookup, drawn as a label


def glow_css() -> str:
    """One keyframe per step: the step is lit only during its slice of the cycle."""
    slice_pct = 100 / len(ANIMATED_PATH)
    flowing_dashes = ".flow{stroke-dasharray:6 6;animation:dash 1.2s linear infinite}"
    rules = [flowing_dashes + "@keyframes dash{to{stroke-dashoffset:-12}}"]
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
    s.text(dx + 26, dy + 4, "branch chosen by route", "lg", t["sub"], "start")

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

    s.text(40, 530, "Highlighted path: 'Can I return a coat bought 40 days ago?' goes START → resolve_scope → "
                    "load_memory → route → memory_policy → retrieve ($vectorSearch) → answer → END",
           "lg", t["sub"], "start")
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
    header(s, t, width, "Where Atlas Vector Search is used", "all four run on the same Atlas cluster")
    s.text(40, 82, "Screen", "ct", t["text"], "start")
    s.text(460, 82, "Use", "ct", t["text"], "start")
    s.text(940, 82, "Atlas (and the embedding model)", "ct", t["text"], "start")
    s.node(940, 100, 320, 64, "products · products_vector", ["50 products, 1536-dim embedding, cosine"],
           stroke=t["read"])
    s.node(940, 300, 320, 64, "knowledge_documents · knowledge_vector", ["70 chunks in en + 70 in pt-BR"],
           stroke=t["read"])
    s.node(940, 200, 320, 64, "OpenAI text-embedding-3-small", ["outside Atlas: turns the shopper's words",
                                                               "into a vector (smart, combined, knowledge)"],
           dashed=True)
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

WORLD_DOTS = (Path(__file__).resolve().parent / "world_dots.txt").read_text(encoding="utf-8").split()
MAP_LON_LAT = (-180, 72, 360, 130)  # the dot grid covers lon -180..180 and lat 72..-58 (Natural Earth land)
ZONES = [  # (zone, cloud region, longitude, latitude, bubble radius)
    ("US", "us-east-1", -98, 39, 26),
    ("EU", "eu-west-1", 10, 50, 26),
    ("LATAM", "sa-east-1", -55, -15, 16),
    ("APAC", "ap-southeast-1", 110, 2, 16),
]
SHARDED = ["orders", "checkout_events", "agent_traces"]
UNSHARDED = ["products", "knowledge_documents", "customers", "inventory", "fx_rates"]


def world_map(s: Svg, t, x: float, y: float, step: float) -> None:
    """Land as dots, from a fixed grid (docs/tools/world_dots.txt), plus one bubble per zone."""
    for row, line in enumerate(WORLD_DOTS):
        for col, land in enumerate(line):
            if land == "1":
                s.add(f'<circle cx="{x + col * step:.1f}" cy="{y + row * step:.1f}" r="{step * 0.3:.2f}" '
                      f'fill="{t["border"]}" opacity="0.55"/>')
    lon0, lat0, lon_span, lat_span = MAP_LON_LAT
    cols, rows = len(WORLD_DOTS[0]), len(WORLD_DOTS)
    for zone, _, lon, lat, radius in ZONES:
        cx = x + (lon - lon0) / lon_span * cols * step
        cy = y + (lat0 - lat) / lat_span * rows * step
        s.add(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius}" fill="{t["read"]}" fill-opacity="0.22" '
              f'stroke="{t["read"]}" stroke-width="1.5"/>')
        s.add(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3" fill="{t["read"]}"/>')
        s.text(cx, cy - radius - 6, zone, "nt", t["text"])


def shard_card(s: Svg, t, x: float, y: float, zone: str, region: str) -> None:
    s.rect(x, y, 176, 190, stroke=t["read"])
    s.text(x + 88, y + 22, f"Shard {zone}", "nt", t["text"])
    s.text(x + 88, y + 38, region, "ns")
    for i, member in enumerate(("primary", "secondary", "secondary")):
        top = y + 50 + i * 28
        strong = i == 0
        s.add(f'<rect x="{x + 14}" y="{top}" width="148" height="22" rx="11" '
              f'fill="{t["read"] if strong else t["box"]}" fill-opacity="{0.22 if strong else 1}" '
              f'stroke="{t["read"] if strong else t["border"]}" stroke-width="1"/>')
        s.text(x + 88, top + 15, member, "ns", t["text"] if strong else t["sub"])
    for i, name in enumerate(SHARDED):
        s.text(x + 88, y + 148 + i * 14, name, "mo", t["sub"])


def sharding(t) -> str:
    width, height = 1300, 560
    s = Svg(t)
    header(s, t, width, "Suggested sharded architecture", "")
    s.add(f'<rect x="640" y="18" width="250" height="26" rx="13" fill="{t["chip"]}" stroke="{t["text"]}" '
          'stroke-width="1"/>')
    s.text(765, 36, "PROPOSED · NOT IMPLEMENTED", "el", t["text"])
    s.text(24, 84, "Shard key { location: 1, customerId: 1 } · location = the customer's ISO country code",
           "ct", t["text"], "start")

    s.rect(24, 104, 500, 300, fill=t["band"], dashed=True)
    s.text(274, 128, "Global sharding · one zone per region", "zt", t["text"])
    world_map(s, t, 40, 150, 3.6)
    s.text(274, 390, "each customer's orders stay in their region", "lg", t["sub"])

    s.node(780, 104, 240, 44, "API (FastAPI + agent)", ["same code, same database users"])
    s.line([(900, 148), (900, 166)])
    s.pill(760, 166, 280, "mongos router")
    bus_y, first_x, gap = 204, 548, 188
    s.line([(900, 190), (900, bus_y)], arrow=False)
    s.line([(first_x + 88, bus_y), (first_x + 3 * gap + 88, bus_y)], arrow=False)
    for i, (zone, region, *_rest) in enumerate(ZONES):
        x = first_x + i * gap
        s.line([(x + 88, bus_y), (x + 88, 214)])
        shard_card(s, t, x, 214, zone, region)
    s.text(916, 422, "each shard is a replica set: 1 primary + 2 secondaries, automatic failover", "lg", t["sub"])

    s.rect(24, 440, 1252, 96, dashed=True)
    s.text(44, 466, "Not sharded · primary shard", "ct", t["text"], "start")
    s.text(44, 488, ", ".join(UNSHARDED) + ": small, or read by every region", "mo", t["sub"], "start")
    s.text(44, 512, "Atlas Search and Vector Search indexes stay with their collection; on a sharded collection each "
                    "shard indexes its own documents and mongos merges the results", "lg", t["sub"], "start")
    desc = ("Proposal, not implemented: a Global Cluster with one zone per region (US, EU, LATAM, APAC) and the "
            "shard key { location, customerId }, where location is the customer's ISO country code. Each zone is a "
            "replica set shard holding orders, checkout_events and agent_traces for its customers; a mongos router "
            "sends each write to its zone. products, knowledge_documents, customers, inventory and fx_rates stay "
            "unsharded on the primary shard, with their search indexes.")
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
