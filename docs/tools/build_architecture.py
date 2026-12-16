"""Draws docs/assets/architecture-{light,dark}.svg by hand (no layout engine).

Run from the repository root:  python3 docs/tools/build_architecture.py

Solid lines and boxes = in the code on main. Dashed = planned (not built yet).
Edit the coordinates here, never the SVG files.
"""

from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parents[1] / "assets"
W, H = 1600, 1290

THEMES = {
    "light": dict(bg="#ffffff", band="#f6f8fa", box="#ffffff", text="#1f2328", sub="#59636e", line="#8c959f",
                  border="#d0d7de", read="#0f766e", write="#b45309", llm="#8250df", sec="#cf222e",
                  obs="#0969da", fail="#9a6700", api_bg="#f0fdfa", atlas_bg="#f3fbf6", atlas="#1a7f37"),
    "dark": dict(bg="#0e1116", band="#161b22", box="#0e1116", text="#e6eaf0", sub="#9aa4b2", line="#6e7781",
                 border="#30363d", read="#2dd4bf", write="#f5b544", llm="#c297ff", sec="#ff7b72",
                 obs="#58a6ff", fail="#e3b341", api_bg="#0f1f1d", atlas_bg="#10201a", atlas="#3fb950"),
}

DESC = (
    "Architecture of the Retail Operations Copilot on December 16, 2026. Solid = in the code on main; "
    "dashed = planned. Top band, outside the server: Grafana Cloud (planned), the visitor's phone or the "
    "projector browser (planned React screen, opened by a QR code with an access code), the OpenAI API "
    "(gpt-4o-mini and text-embedding-3-small; the LLM never calls tools and never touches the database) and "
    "Valter's laptop, which runs the seed and index scripts with the seed_admin user. Left: the Hostinger VPS "
    "running Docker Compose: an HTTPS proxy, the React container and the Grafana Alloy collector are planned; "
    "the api container (FastAPI + LangGraph) exists. Inside the api, the LangGraph graph: START, resolve_scope "
    "(customer from the server session), load_memory, route (rules first, the LLM only breaks ties), then a "
    "conditional edge to retrieve, orders_lookup, refuse, forget or straight to answer; retrieve and "
    "orders_lookup go to answer; answer goes to memory_policy (the LLM proposes facts, code decides); refuse, "
    "forget and memory_policy end the turn. Right: MongoDB Atlas M10 in sa-east-1, database retail_demo, with "
    "collections by capability: knowledge_documents with the vector index (read by retrieve with "
    "$vectorSearch, filter on tenantId and region, score floor 0.72), the retail collections (read only by the "
    "retail_ro user), short-term memory (short_term_memory and checkpoint_writes, TTL 7 days, written by the "
    "checkpointer after every node) and long-term memory (agent_memories, TTL 180 days, and the append-only "
    "memory_audit). A second M30 cluster with 2 shards exists only on December 22 and 23 for the Atlas tour. "
    "Bottom: the security, observability and failure-handling boundaries, each item marked as in code or planned."
)


class Svg:
    def __init__(self, t):
        self.t = t
        self.parts = []

    def add(self, s):
        self.parts.append(s)

    def rect(self, x, y, w, h, fill=None, stroke=None, dashed=False, r=8, sw=1.2):
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill or self.t["box"]}" '
                 f'stroke="{stroke or self.t["border"]}" stroke-width="{sw}"{dash}/>')

    def text(self, x, y, s, cls="ns", fill=None, anchor="middle", weight=None):
        wt = f' font-weight="{weight}"' if weight else ""
        self.add(f'<text x="{x}" y="{y}" class="{cls}" fill="{fill or self.t["sub"]}" text-anchor="{anchor}"{wt}>'
                 f'{escape(s)}</text>')

    def line(self, pts, color=None, dashed=False, arrow=True, sw=1.6, back=False):
        d = " ".join(f"{'M' if i == 0 else 'L'}{x},{y}" for i, (x, y) in enumerate(pts))
        color = color or self.t["line"]
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        key = color.lstrip("#")
        end = f' marker-end="url(#a{key})"' if arrow else ""
        start = f' marker-start="url(#b{key})"' if back else ""
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{dash}{end}{start}/>')

    def node(self, x, y, w, h, title, subs, dashed=False, badge=None, stroke=None, fill=None):
        """A box with a bold title and grey sub-lines, centered."""
        self.rect(x, y, w, h, fill=fill, stroke=stroke, dashed=dashed)
        cx = x + w / 2
        self.text(cx, y + 20, title, "nt", self.t["text"])
        for i, s in enumerate(subs):
            self.text(cx, y + 37 + i * 15, s)
        if badge:
            label, color = badge
            bw = 8 + 7 * len(label)
            self.add(f'<rect x="{x + w - bw - 6}" y="{y + 6}" width="{bw}" height="16" rx="8" fill="{color}"/>')
            self.text(x + w - bw / 2 - 6, y + 18, label, "bd", self.t["bg"])

    def pill(self, x, y, w, label):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="24" rx="12" fill="{self.t["band"]}" '
                 f'stroke="{self.t["line"]}" stroke-width="1.2"/>')
        self.text(x + w / 2, y + 16, label, "nt", self.t["text"])


def draw(t) -> str:
    s = Svg(t)
    colors = {t[k] for k in ("line", "read", "write", "llm", "sec", "obs", "fail", "atlas", "sub")}
    markers = "".join(
        f'<marker id="a{c.lstrip("#")}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
        f'<marker id="b{c.lstrip("#")}" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
        for c in sorted(colors))
    s.add(f'<defs>{markers}<style>'
          '.ct{font-size:15px;font-weight:700}.nt{font-size:14px;font-weight:600}.ns{font-size:11.5px}'
          '.lg{font-size:12px}.el{font-size:11px;font-weight:600}.bd{font-size:10px;font-weight:700}'
          '.zt{font-size:12.5px;font-weight:700}</style></defs>')
    s.add(f'<rect width="{W}" height="{H}" fill="{t["bg"]}"/>')

    # ---------- Top band: outside the server ----------
    s.rect(10, 10, 1580, 150, fill=t["band"], dashed=True, r=10)
    s.text(24, 32, "Internet", "ct", t["text"], "start")
    s.node(40, 46, 210, 66, "Grafana Cloud", ["3 bands: business (synthetic),", "agent, Atlas platform"],
           dashed=True)
    s.node(280, 46, 230, 66, "Phone or projector", ["React screen · PT-BR / EN / ES", "QR code with access code"],
           dashed=True)
    s.node(560, 40, 400, 78, "OpenAI API  ·  LLM boundary",
           ["gpt-4o-mini: write answer · propose facts · break route ties",
            "text-embedding-3-small: 1536 dims, cosine",
            "no tool-calling: the graph calls the tools, not the LLM"], stroke=t["llm"])
    s.node(1180, 46, 390, 66, "Valter's laptop",
           ["make seed · indexes · check · smoke (user seed_admin)",
            "same docker compose = fallback if the VPS fails"])

    # ---------- VPS ----------
    s.rect(20, 180, 930, 820, fill=t["band"], r=10)
    s.text(34, 202, "Hostinger VPS · Docker Compose", "ct", t["text"], "start")
    s.text(290, 202, "today only the api container runs, on 127.0.0.1:8000", "lg", t["sub"], "start")

    s.node(36, 246, 210, 66, "proxy · HTTPS 443", ["only public entry", "/ → web   ·   /api → api"], dashed=True)
    s.node(36, 352, 210, 96, "web · React", ["chat + «Atlas I/O» panel", "dark / light / system",
                                              "never talks to Atlas", "mobile first, projector 1440"], dashed=True)
    s.node(36, 880, 210, 80, "Grafana Alloy", ["scrapes api /metrics", "and Atlas Prometheus (M10)",
                                              "remote write to Grafana"], dashed=True)

    # browser -> proxy, proxy -> web, proxy -> api
    s.line([(395, 112), (395, 132), (141, 132), (141, 246)], dashed=True)
    s.text(300, 146, "HTTPS 443", "el", t["sub"])
    s.line([(141, 312), (141, 352)], dashed=True)
    s.text(150, 336, "/", "el", t["sub"], "start")
    s.line([(246, 300), (270, 300)], dashed=True)
    # alloy -> grafana (left edge)
    s.line([(36, 920), (28, 920), (28, 128), (90, 128), (90, 112)], color=t["obs"], dashed=True)
    s.line([(270, 945), (246, 945)], color=t["obs"], dashed=True)

    # ---------- api container ----------
    s.rect(270, 236, 664, 750, fill=t["api_bg"], stroke=t["read"], r=10, sw=1.5)
    s.text(286, 258, "api · FastAPI + LangGraph", "zt", t["read"], "start")
    s.text(286, 275, "POST /api/session · POST /api/chat · GET /api/graph · GET /api/health", "lg", t["sub"],
           "start")
    # api <-> OpenAI
    s.line([(760, 236), (760, 118)], color=t["llm"], back=True)
    s.text(768, 170, "text in, text / JSON out", "el", t["llm"], "start")
    s.text(768, 184, "timeout 30 s · 1 retry", "el", t["llm"], "start")

    nw, nh = 200, 58
    L, R = 292, 612
    s.pill(L + 60, 290, 80, "START")
    s.line([(L + 100, 314), (L + 100, 326)])
    s.node(L, 326, nw, nh, "resolve_scope", ["customer from server session", "R customers (retail_ro)"])
    s.line([(L + 100, 384), (L + 100, 404)])
    s.node(L, 404, nw, nh, "load_memory", ["R checkpoints of this thread", "R facts of this customer"])
    s.line([(L + 100, 462), (L + 100, 482)])
    s.node(L, 482, nw, 76, "route", ["rules first (regex)", "LLM only breaks a tie", "conditional edge →"],
           badge=("LLM", t["llm"]))

    targets = [("retrieve", 300), ("orders", 380), ("refuse", 460), ("forget", 540)]
    s.node(R, 300, nw, nh, "retrieve", ["embed question → $vectorSearch", "keep hits with score ≥ 0.72"],
           badge=("EMB", t["llm"]))
    s.node(R, 380, nw, nh, "orders_lookup", ["filter built in code", "retail_ro · at most 5"])
    s.node(R, 460, nw, nh, "refuse", ["write request or injection", "fixed reply, no LLM"], stroke=t["sec"])
    s.node(R, 540, nw, nh, "forget", ["«forget my preferences»", "delete facts + audit"])
    s.node(R, 650, nw, nh, "answer", ["LLM writes from context only", "below floor: «not found»"],
           badge=("LLM", t["llm"]))
    s.node(R, 760, nw, nh, "memory_policy", ["LLM proposes facts", "code decides: allow-list, no PII"],
           badge=("LLM", t["llm"]))
    # conditional edges from route
    fx = 545
    s.line([(L + nw, 520), (fx, 520)], arrow=False)
    for label, y in targets:
        s.line([(fx, 520), (fx, y + 29), (R, y + 29)])
        s.text(fx + 6, y + 25, label, "el", t["sub"], "start")
    s.line([(L + 100, 558), (L + 100, 679), (R, 679)])
    s.text(L + 108, 640, "direct", "el", t["sub"], "start")
    # joins to answer, to END
    s.line([(R + nw, 336), (852, 336), (852, 670), (R + nw, 670)])
    s.line([(R + nw, 409), (852, 409)], arrow=False)
    s.pill(856, 862, 60, "END")
    s.line([(R + nw, 489), (886, 489), (886, 862)])
    s.line([(R + nw, 569), (886, 569)], arrow=False)
    s.line([(R + 100, 708), (R + 100, 760)])
    s.line([(R + 100, 818), (R + 100, 874), (856, 874)])

    # strip at the bottom of the api
    s.rect(286, 906, 632, 66, fill=t["box"], r=6)
    s.text(300, 926, "Checkpointer (MongoDBSaver) saves the state after every node: thread_id = customer:session",
           "lg", t["text"], "start")
    s.text(300, 944, "Each node logs one JSON line (ms) and adds {node, op, collection, detail} to the «Atlas I/O»",
           "lg", t["sub"], "start")
    s.text(300, 960, "trace returned with every answer · message ≤ 500 chars · session map in memory (1 process)",
           "lg", t["sub"], "start")

    # ---------- Atlas ----------
    ax, aw = 1060, 520
    s.rect(ax - 10, 180, aw + 20, 820, fill=t["atlas_bg"], stroke=t["atlas"], r=10, sw=1.5)
    s.text(ax + 4, 202, "MongoDB Atlas M10 · sa-east-1 · db retail_demo", "ct", t["text"], "start")
    s.text(ax + 4, 220, "TLS · access list: VPS fixed IP + laptop · no 0.0.0.0/0", "lg", t["sub"], "start")
    s.line([(1375, 112), (1375, 180)])
    s.text(1383, 150, "seed_admin: seed + create_indexes", "el", t["sub"], "start")

    def group(y, h, title, user, lines, color):
        s.rect(ax, y, aw, h, fill=t["box"], stroke=color)
        s.text(ax + 12, y + 20, title, "zt", color, "start")
        s.text(ax + aw - 12, y + 20, user, "el", t["sub"], "end")
        for i, ln in enumerate(lines):
            s.text(ax + 12, y + 40 + i * 16, ln, "lg", t["text"] if i == 0 else t["sub"], "start")

    group(244, 128, "Knowledge · Atlas Vector Search", "copilot_app · read",
          ["knowledge_documents: 140 chunks (70 en + 70 pt-BR) + embedding",
           "index knowledge_vector: 1536 dims, cosine",
           "pre-filter: tenantId + region ∈ [customer region, GLOBAL] + locale",
           "numCandidates 40 · limit 4 · floor 0.72 (not calibrated yet)",
           "index knowledge_text ($search): only the $rankFusion scene"], t["read"])
    group(384, 112, "Retail domain · synthetic", "retail_ro · find only",
          ["customers · orders · shipments · products · inventory",
           "orders filter: tenantId + customerId from the session",
           "index {customerId, placedAt}; another customer's order = none",
           "60 customers · 300 orders · 50 products"], t["read"])
    group(508, 112, "Short-term memory · MongoDBSaver", "copilot_app · read/write",
          ["short_term_memory (checkpoints) · checkpoint_writes",
           "one thread per customer:session",
           "TTL 7 days on created_at",
           "read by load_memory · written after every node"], t["write"])
    group(632, 160, "Long-term memory · MongoDBStore", "copilot_app · read/write",
          ["agent_memories: namespace tenant/customer/facts",
           "key = fact type → a new value supersedes the old one",
           "TTL 180 days on updated_at (not confirmed = expires)",
           "memory_audit: append-only, every create / supersede /",
           "reject / delete with reason and thread · no TTL",
           "read by load_memory · written by memory_policy, forget"], t["write"])
    s.rect(ax, 806, aw, 82, fill=t["box"])
    s.text(ax + 12, 826, "Least-privilege users (Atlas custom roles)", "zt", t["text"], "start")
    s.text(ax + 12, 845, "copilot_app: api; memory read/write, knowledge read", "lg", t["sub"], "start")
    s.text(ax + 12, 861, "retail_ro: order tool; find on the 5 retail collections", "lg", t["sub"], "start")
    s.text(ax + 12, 877, "seed_admin: laptop scripts only; never in the api container", "lg", t["sub"], "start")
    s.rect(ax, 900, aw, 86, dashed=True, fill=t["box"])
    s.text(ax + 12, 920, "Second cluster: M30 · 2 shards · Dec 22–23 only", "zt", t["text"], "start")
    s.text(ax + 12, 939, "Atlas tour (shards, metrics, explain); the agent does not use it", "lg", t["sub"],
           "start")
    s.text(ax + 12, 955, "seed writes with _id + region: region = shard key prefix candidate", "lg", t["sub"],
           "start")
    s.text(ax + 12, 971, "deleted after the demo", "lg", t["sub"], "start")

    # api <-> Atlas
    s.line([(R + nw, 316), (ax, 316)], color=t["read"])
    s.text(1000, 310, "$vectorSearch", "el", t["read"])
    s.line([(ax, 346), (R + nw, 346)], color=t["read"])
    s.text(1000, 360, "top 4 + score", "el", t["read"])
    s.line([(R + nw, 396), (ax, 396)], color=t["read"])
    s.text(1000, 390, "find (retail_ro)", "el", t["read"])
    s.line([(ax, 426), (R + nw, 426)], color=t["read"])
    s.text(1000, 440, "≤ 5 orders", "el", t["read"])
    s.line([(934, 556), (ax, 556)], color=t["write"], back=True)
    s.text(997, 550, "checkpoints", "el", t["write"])
    s.text(997, 572, "read + write", "el", t["write"])
    s.line([(R + nw, 790), (968, 790), (968, 712), (ax, 712)], color=t["write"], back=True)
    s.text(997, 706, "facts", "el", t["write"])
    s.text(997, 728, "+ audit", "el", t["write"])

    # ---------- Boundaries ----------
    y0 = 1016
    s.rect(10, y0, 1580, 264, fill=t["band"], r=10)
    cols = [
        ("Security boundary", t["sec"], [
            ("✓", "customer comes from the server session, never from the text or the LLM"),
            ("✓", "write requests and prompt injection refused by rules, before any LLM call"),
            ("✓", "three Atlas users with least privilege; the api never gets seed_admin"),
            ("✓", "no PII and no fact outside the allow-list goes to long-term memory"),
            ("✓", "secrets only in .env (SecretStr); nothing in Git or in logs"),
            ("○", "HTTPS proxy, QR access code, message and LLM spend limits"),
            ("○", "access list with the VPS IP, no 0.0.0.0/0 (Atlas setting, not verified)"),
        ]),
        ("Observability", t["obs"], [
            ("✓", "one JSON log line per graph node, with its duration"),
            ("✓", "«Atlas I/O» trace: what each node read, wrote or decided"),
            ("✓", "GET /api/health pings Atlas and reports the agent"),
            ("✓", "GET /api/graph returns the compiled graph (Mermaid)"),
            ("○", "Alloy → Grafana Cloud: business (synthetic traffic),"),
            ("", "agent (latency per node, «not found», route, tokens, memory),"),
            ("", "Atlas platform (replication lag, oplog, elections, ops)"),
        ]),
        ("Failure handling", t["fail"], [
            ("✓", "score below the floor → «not found», never a guess"),
            ("✓", "LLM call: 30 s timeout, 1 retry"),
            ("✓", "health 503 and chat 503 when Atlas or the agent is down"),
            ("✓", "TTL indexes expire memory, no cleanup job"),
            ("○", "LLM replay mode: demo runs without calling OpenAI"),
            ("○", "live primary election: the app keeps answering"),
            ("○", "same compose on the laptop · plan B video and screenshots"),
        ]),
    ]
    cw = 480
    for i, (title, color, items) in enumerate(cols):
        x = 24 + i * (cw + 14)
        s.rect(x, y0 + 12, cw, 202, fill=t["box"], stroke=color)
        s.text(x + 12, y0 + 32, title, "zt", color, "start")
        for j, (mark, txt) in enumerate(items):
            yy = y0 + 54 + j * 22
            s.text(x + 14, yy, mark, "lg", color if mark == "✓" else t["sub"], "start", "700")
            s.text(x + 30, yy, txt, "lg", t["text"] if mark == "✓" else t["sub"], "start")
    # legend
    ly = y0 + 238
    lx = 30
    s.line([(lx, ly), (lx + 34, ly)], arrow=False, sw=1.8)
    s.text(lx + 42, ly + 4, "in the code on main (Dec 16)", "lg", t["sub"], "start")
    lx += 230
    s.line([(lx, ly), (lx + 34, ly)], arrow=False, dashed=True, sw=1.8)
    s.text(lx + 42, ly + 4, "planned", "lg", t["sub"], "start")
    lx += 120
    for label, color in (("read", t["read"]), ("write", t["write"]), ("LLM / embeddings call", t["llm"]),
                         ("metrics", t["obs"])):
        s.line([(lx, ly), (lx + 34, ly)], color=color, sw=2.2)
        s.text(lx + 42, ly + 4, label, "lg", t["sub"], "start")
        lx += 64 + 7 * len(label)
    s.text(lx + 10, ly + 4, "✓ in code   ○ planned   ·   LLM / EMB badge = node that calls OpenAI", "lg", t["sub"],
           "start")

    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" role="img" '
            f'aria-labelledby="title desc" font-family="system-ui, -apple-system, \'Segoe UI\', Roboto, '
            f'\'Helvetica Neue\', Arial, sans-serif">\n<title id="title">Retail Operations Copilot: architecture'
            f'</title>\n<desc id="desc">{escape(DESC)}</desc>\n')
    return head + "\n".join(s.parts) + "\n</svg>\n"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, theme in THEMES.items():
        (OUT / f"architecture-{name}.svg").write_text(draw(theme), encoding="utf-8")
        print(f"wrote docs/assets/architecture-{name}.svg")
