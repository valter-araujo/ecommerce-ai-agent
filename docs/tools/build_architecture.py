"""Draws docs/assets/architecture-{light,dark}.svg by hand (no layout engine).

Run from the repository root:  python3 docs/tools/build_architecture.py

Solid lines and boxes = running on main and on the VPS. Dashed = planned. The diagram is shown
to the audience: no task ids and no cluster that will not run (the demo is always one M10).
Colors and fonts come from brand/tokens.json (no color outside it): teal = read, amber = write.
The logo is the file in brand/, embedded as is.
Edit the coordinates here, never the SVG files.
"""

import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "docs" / "assets"
BRAND = REPO / "brand"
W, H = 1600, 1560
AS_OF = "Dec 17, 2026"

TOKENS = json.loads((BRAND / "tokens.json").read_text(encoding="utf-8"))
FONT = TOKENS["font"]

DESC = (
    f"Architecture of the Retail Operations Copilot for MyOnlineRetail.com on {AS_OF}. Solid = running; "
    "dashed = planned. Top band, outside the server: the visitor's phone (customer mode, opened by the QR "
    "code, with a Buy card for a live purchase), the projector (support-agent mode, with the «Atlas I/O» and "
    "«Live» tabs and the Reset demo button), WhatsApp through the Twilio Sandbox (planned), Grafana Cloud "
    "(business, agent and Atlas platform dashboards), the OpenAI API (gpt-4o-mini, text-embedding-3-small and, "
    "planned, Whisper for voice input; the LLM never calls tools and never touches the database) and Valter's "
    "laptop, which runs the seed and index scripts with the seed_admin user and the same Compose file as a "
    "fallback. Left: the Hostinger VPS running Docker Compose: Caddy is the only public entry (HTTPS 443), the "
    "web container serves the React screen and forwards /api to the api container (FastAPI + LangGraph); "
    "Grafana Alloy scrapes the api metrics and the Atlas replica set and writes to Grafana Cloud. "
    "Inside the api, the LangGraph graph: START, resolve_scope (customer from the server session), "
    "load_memory, route (rules first, the LLM only breaks ties), then a conditional edge to "
    "retrieve, orders_lookup, refuse, forget or straight to answer; retrieve and orders_lookup go to answer; "
    "answer goes to memory_policy (the LLM proposes facts, code decides); refuse, forget and memory_policy end "
    "the turn. One agent, two modes: the access code sets the role. Right: MongoDB Atlas M10 (the only "
    "cluster: sharding is explained in the pitch, not run), a three-node replica set, database retail_demo, "
    "with collections by capability: knowledge_documents with the vector index, the retail collections (read "
    "only by retail_ro; the live purchase writes one order in a transaction with checkout_app), short-term "
    "memory (checkpoints, TTL 7 days), long-term memory (agent_memories, TTL 180 days, and the append-only "
    "memory_audit), one least-privilege user per job, and the Atlas features running on the demo: change "
    "streams feed the «Live» tab, Atlas Triggers move the order status, Atlas Charts read the store and the "
    "agent_traces collection (one trace document per turn). "
    "Planned, as future scale: Online Archive and sharding by region. "
    "Bottom: the security, observability and failure-handling boundaries, each item marked as done or planned."
)


def theme(name: str) -> dict:
    c = TOKENS["color"][name]
    return dict(bg=c["bg"], band=c["surface"], box=c["bg"], chip=c["chip"], text=c["text"], sub=c["muted"],
                line=c["inputLine"], border=c["inputLine"], read=c["read"], write=c["write"],
                logo=f"myonlineretail-on-{name}.svg")


def logo(file_name: str, x: float, y: float, height: float) -> str:
    """The brand file nested as is: same paths and colors, only placed and scaled."""
    source = (BRAND / file_name).read_text(encoding="utf-8")
    view_box = re.search(r'viewBox="([^"]+)"', source).group(1)
    width = height * float(view_box.split()[2]) / float(view_box.split()[3])
    inner = re.sub(r"<title>.*?</title>", "", source.split(">", 1)[1].rsplit("</svg>", 1)[0], flags=re.S)
    return (f'<svg x="{x}" y="{y}" width="{width:.1f}" height="{height}" viewBox="{view_box}" '
            f'aria-hidden="true">{inner}</svg>')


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

    def line(self, pts, color=None, dashed=False, dotted=False, arrow=True, sw=1.6, back=False):
        d = " ".join(f"{'M' if i == 0 else 'L'}{x},{y}" for i, (x, y) in enumerate(pts))
        color = color or self.t["line"]
        dash = ' stroke-dasharray="6 4"' if dashed else ' stroke-dasharray="2 3"' if dotted else ""
        key = color.lstrip("#")
        end = f' marker-end="url(#a{key})"' if arrow else ""
        start = f' marker-start="url(#b{key})"' if back else ""
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{dash}{end}{start}/>')

    def badge(self, x, y, label):
        bw = 10 + 7 * len(label)
        self.add(f'<rect x="{x - bw}" y="{y}" width="{bw}" height="16" rx="8" fill="{self.t["chip"]}" '
                 f'stroke="{self.t["text"]}" stroke-width="0.8"/>')
        self.text(x - bw / 2, y + 12, label, "bd", self.t["text"])

    def node(self, x, y, w, h, title, subs, dashed=False, badge=None, stroke=None, fill=None, sw=1.2):
        """A box with a bold title and grey sub-lines, centered; badge = chip in the top-right corner."""
        self.rect(x, y, w, h, fill=fill, stroke=stroke, dashed=dashed, sw=sw)
        cx = x + w / 2
        self.text(cx, y + 20, title, "nt", self.t["text"])
        for i, s in enumerate(subs):
            self.text(cx, y + 37 + i * 15, s)
        if badge:
            self.badge(x + w - 6, y + 6, badge)

    def pill(self, x, y, w, label):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="24" rx="12" fill="{self.t["band"]}" '
                 f'stroke="{self.t["line"]}" stroke-width="1.2"/>')
        self.text(x + w / 2, y + 16, label, "nt", self.t["text"])


def styles() -> str:
    head, body, mono = FONT["heading"], FONT["body"], FONT["mono"]
    return ("<style>"
            f"text{{font-family:{body}}}"
            f".hd{{font-family:{head};font-size:24px;font-weight:700}}"
            f".ct{{font-family:{head};font-size:15px;font-weight:700}}"
            f".zt{{font-family:{head};font-size:13px;font-weight:700}}"
            ".nt{font-size:14px;font-weight:600}.ns{font-size:11.5px}"
            ".lg{font-size:12px}.el{font-size:11px;font-weight:600}.bd{font-size:9.5px;font-weight:700}"
            f".mo{{font-family:{mono};font-size:11.5px}}"
            "</style>")


def draw(t) -> str:
    s = Svg(t)
    colors = {t[k] for k in ("line", "read", "write", "sub", "text")}
    markers = "".join(
        f'<marker id="a{c.lstrip("#")}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
        f'<marker id="b{c.lstrip("#")}" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
        for c in sorted(colors))
    s.add(f"<defs>{markers}{styles()}</defs>")
    s.add(f'<rect width="{W}" height="{H}" fill="{t["bg"]}"/>')

    # ---------- Header ----------
    s.add(logo(t["logo"], 24, 18, 30))
    s.text(260, 42, "Retail Operations Copilot · architecture", "hd", t["text"], "start")
    s.text(1576, 36, f"as of {AS_OF} · main 76ca50b", "lg", t["sub"], "end")
    s.text(1576, 54, "solid = running · dashed = planned", "lg", t["sub"], "end")

    # ---------- Top band: outside the server ----------
    top = 74
    s.rect(10, top, 1580, 150, fill=t["band"], dashed=True, r=10)
    s.text(24, top + 22, "Internet", "ct", t["text"], "start")
    by = top + 34
    s.node(24, by, 190, 80, "Phone · customer", ["QR code with the customer code", "mobile first · PT-BR / EN / ES",
                                                   "Buy card → live purchase"])
    s.node(226, by, 190, 80, "Projector · support agent", ["agent access code", "chat · «Atlas I/O» · «Live»",
                                                           "Reset demo button"])
    s.node(428, by, 170, 80, "WhatsApp · planned", ["Twilio Sandbox webhook", "same agent, customer mode"],
           dashed=True)
    s.node(610, by, 170, 80, "Grafana Cloud", ["business (synthetic traffic)", "agent · Atlas platform",
                                               "dashboard as code"])
    s.node(800, by - 4, 400, 88, "OpenAI API  ·  LLM boundary",
           ["gpt-4o-mini: write answer · propose facts · break route ties",
            "text-embedding-3-small: 1536 dims, cosine",
            "no tool-calling: the graph calls the tools, not the LLM",
            "whisper: voice input, text stays editable (planned)"], stroke=t["text"], sw=1.6)
    s.node(1220, by, 356, 80, "Valter's laptop",
           ["make seed · indexes · check · smoke (user seed_admin)",
            "make vps-deploy · images tagged with the commit",
            "same Compose file = fallback if the VPS fails"])

    # ---------- VPS ----------
    vy = 244
    s.rect(20, vy, 930, 1010, fill=t["band"], r=10)
    s.text(34, vy + 22, "Hostinger VPS · Docker Compose", "ct", t["text"], "start")
    s.text(296, vy + 22, "retail-demo.logusconsultoria.com.br · ufw 22 / 80 / 443", "lg", t["sub"], "start")

    s.node(36, 310, 210, 80, "proxy · Caddy", ["only public entry: HTTPS 443", "Let's Encrypt certificate",
                                                "HSTS · nosniff · no-referrer"])
    s.node(36, 430, 210, 96, "web · React + nginx", ["serves the screen", "forwards /api → api",
                                                      "never talks to Atlas", "127.0.0.1:8080 only"])
    s.node(36, 580, 210, 96, "Secrets", ["one file per secret, mode 400", "mounted at /run/secrets",
                                          "api gets *_FILE paths only", "seed_admin never mounted"])
    s.node(36, 720, 210, 80, "Rollback", ["containers retail-copilot-*", "label = deployed commit",
                                           "previous image kept"])
    s.node(36, 1050, 210, 100, "Grafana Alloy", ["scrapes api /metrics (internal)", "mongodb exporter (metrics_ro)",
                                                 "remote write to Grafana Cloud", "synthetic traffic, labeled"])

    # visitors -> proxy (bus under the top band)
    bus = 236
    s.line([(119, by + 80), (119, bus)], arrow=False)
    s.line([(321, by + 80), (321, bus), (119, bus)], arrow=False)
    s.line([(513, by + 80), (513, bus), (321, bus)], dashed=True, arrow=False)
    s.line([(119, bus), (119, 310)])
    s.text(128, 292, "HTTPS 443", "el", t["sub"], "start")
    s.line([(141, 390), (141, 430)])
    s.text(150, 414, "/", "el", t["sub"], "start")
    s.line([(246, 478), (270, 478)])
    # alloy -> grafana (left edge), api -> alloy
    s.line([(36, 1100), (16, 1100), (16, 66), (695, 66), (695, by)], color=t["sub"])
    s.line([(270, 1110), (246, 1110)], color=t["sub"])

    # ---------- api container ----------
    s.rect(270, 300, 664, 870, fill=t["box"], stroke=t["border"], r=10, sw=1.5)
    s.text(286, 322, "api · FastAPI + LangGraph", "zt", t["text"], "start")
    s.text(286, 340, "/api/session · /api/chat · /api/purchase · /api/live · /api/reset · /api/qr · /api/health",
           "mo", t["sub"], "start")
    # api <-> OpenAI (dotted = LLM / embeddings call)
    s.line([(900, 300), (900, by + 84)], color=t["text"], dotted=True, back=True)
    s.text(892, 268, "text in, text / JSON out", "el", t["text"], "end")
    s.text(892, 282, "timeout 30 s · 1 retry", "el", t["text"], "end")

    nw, nh = 200, 58
    L, R = 292, 612
    s.pill(L + 60, 354, 80, "START")
    s.line([(L + 100, 378), (L + 100, 390)])
    s.node(L, 390, nw, nh, "resolve_scope", ["customer from server session", "R customers (retail_ro)"])
    s.line([(L + 100, 448), (L + 100, 468)])
    s.node(L, 468, nw, nh, "load_memory", ["R checkpoints of this thread", "R facts of this customer"])
    s.line([(L + 100, 526), (L + 100, 546)])
    s.node(L, 546, nw, 76, "route", ["rules first (regex)", "LLM only breaks a tie", "conditional edge →"],
           badge="LLM")

    targets = [("retrieve", 380), ("orders", 470), ("refuse", 560), ("forget", 640)]
    s.node(R, 380, nw, nh, "retrieve", ["embed question → $vectorSearch", "keep hits with score ≥ 0.72"],
           badge="EMB")
    s.node(R, 470, nw, nh, "orders_lookup", ["filter built in code", "retail_ro · at most 5"])
    s.node(R, 560, nw, nh, "refuse", ["write request or injection", "fixed reply, no LLM"], stroke=t["text"],
           sw=2)
    s.node(R, 640, nw, nh, "forget", ["«forget my preferences»", "delete facts + audit"])
    s.node(R, 760, nw, nh, "answer", ["LLM writes from context only", "below floor: «not found»"], badge="LLM")
    s.node(R, 870, nw, nh, "memory_policy", ["LLM proposes facts", "code decides: allow-list, no PII"],
           badge="LLM")
    # conditional edges from route
    fx = 545
    s.line([(L + nw, 584), (fx, 584)], arrow=False)
    for label, y in targets:
        s.line([(fx, 584), (fx, y + 29), (R, y + 29)])
        s.text(fx + 6, y + 25, label, "el", t["sub"], "start")
    s.line([(L + 100, 622), (L + 100, 789), (R, 789)])
    s.text(L + 108, 720, "direct", "el", t["sub"], "start")
    # joins to answer, to END
    s.line([(R + nw, 416), (852, 416), (852, 780), (R + nw, 780)])
    s.line([(R + nw, 499), (852, 499)], arrow=False)
    s.pill(856, 980, 60, "END")
    s.line([(R + nw, 589), (886, 589), (886, 980)])
    s.line([(R + nw, 669), (886, 669)], arrow=False)
    s.line([(R + 100, 818), (R + 100, 870)])
    s.line([(R + 100, 928), (R + 100, 992), (856, 992)])

    # strips at the bottom of the api
    s.rect(286, 1026, 632, 66, fill=t["band"], r=6)
    s.text(300, 1046, "Checkpointer (MongoDBSaver) saves the state after every node: thread_id = customer:session",
           "lg", t["text"], "start")
    s.text(300, 1064, "Each node logs one JSON line (ms) and adds {node, op, collection, detail} to the «Atlas I/O»",
           "lg", t["sub"], "start")
    s.text(300, 1080, "trace returned with every answer · message ≤ 500 chars · session map in memory (1 process)",
           "lg", t["sub"], "start")
    s.rect(286, 1100, 632, 56, fill=t["band"], r=6)
    s.text(300, 1120, "One agent, two modes: the access code sets the role (support agent or customer)", "lg",
           t["text"], "start")
    s.text(300, 1138, "limits per session and per minute · answers in the language picked on the screen", "lg",
           t["sub"], "start")

    # ---------- Atlas ----------
    ax, aw = 1060, 520
    s.rect(ax - 10, vy, aw + 20, 1010, fill=t["band"], stroke=t["border"], r=10, sw=1.5)
    s.text(ax + 4, vy + 22, "MongoDB Atlas M10 · sa-east-1 · db retail_demo", "ct", t["text"], "start")
    s.text(ax + 4, vy + 40, "TLS · access list: VPS IP + laptop IP · no 0.0.0.0/0 · auto-scaling off", "lg",
           t["sub"], "start")
    s.line([(1398, by + 80), (1398, vy)])
    s.text(1390, 236, "seed_admin: seed + create_indexes", "el", t["sub"], "end")

    def group(y, h, title, user, lines, color, dashed=False):
        s.rect(ax, y, aw, h, fill=t["box"], stroke=color, dashed=dashed)
        s.text(ax + 12, y + 20, title, "zt", color if color != t["border"] else t["text"], "start")
        s.text(ax + aw - 12, y + 20, user, "el", t["sub"], "end")
        for i, ln in enumerate(lines):
            s.text(ax + 12, y + 40 + i * 16, ln, "lg", t["text"] if i == 0 else t["sub"], "start")

    # replica set: three members, one primary
    s.rect(ax, 296, aw, 58, fill=t["box"])
    s.text(ax + 12, 316, "Replica set · 3 members", "zt", t["text"], "start")
    s.text(ax + 12, 334, "writes go to the primary; the driver follows an election", "lg", t["sub"], "start")
    s.text(ax + 12, 348, "live election on stage, watched by make failover-watch (planned)", "lg", t["sub"],
           "start")
    for i, label in enumerate(("P", "S", "S")):
        cx = ax + 400 + i * 40
        fill = t["text"] if label == "P" else t["box"]
        s.add(f'<circle cx="{cx}" cy="325" r="13" fill="{fill}" stroke="{t["text"]}" stroke-width="1.2"/>')
        s.text(cx, 329, label, "el", t["bg"] if label == "P" else t["text"])

    group(366, 104, "Knowledge · Atlas Vector Search", "copilot_app · read",
          ["knowledge_documents: 140 chunks (70 en + 70 pt-BR) + embedding",
           "knowledge_vector: 1536 dims, cosine · numCandidates 40 · limit 4",
           "pre-filter: tenantId + region ∈ [customer region, GLOBAL] + locale",
           "knowledge_text ($search): only the $rankFusion scene"], t["read"])
    group(480, 112, "Retail domain · synthetic", "retail_ro · find only",
          ["customers · orders · shipments · inventory · checkout_events",
           "orders filter: tenantId + customerId from the session",
           "index {customerId, placedAt}; another customer's order = none",
           "live purchase: checkout_app, one transaction (stock − 1, order)"], t["read"])
    group(602, 96, "Short-term memory · MongoDBSaver", "copilot_app · read/write",
          ["short_term_memory (checkpoints) · checkpoint_writes",
           "one thread per customer:session · TTL 7 days",
           "read by load_memory · written after every node"], t["write"])
    group(708, 128, "Long-term memory · MongoDBStore", "copilot_app · read/write",
          ["agent_memories: namespace tenant/customer/facts",
           "key = fact type → a new value supersedes the old one",
           "TTL 180 days on updated_at (not confirmed = expires)",
           "memory_audit: append-only, every create / supersede / delete",
           "read by load_memory · written by memory_policy, forget"], t["write"])
    group(846, 118, "Least-privilege users (Atlas custom roles)", "",
          ["copilot_app: api; memory read/write, knowledge read, traces insert",
           "retail_ro: order tool and change streams; find only",
           "checkout_app: live purchase; demo_reset: the Reset demo button",
           "metrics_ro: Alloy only; replica set status and oplog",
           "seed_admin: laptop scripts only; never in the api container"], t["border"])
    group(974, 104, "Atlas features on the live demo", "M10",
          ["change streams: a purchase on a phone shows up on the projector",
           "Atlas Triggers: order status moves placed → processing → shipped",
           "Atlas Charts: store and agent dashboards on the same data",
           "the agent's «where is my order» reads the real status"], t["border"])
    group(1088, 70, "Agent traces", "copilot_app · insert",
          ["agent_traces: one document per turn {node, op, collection, ms}",
           "TTL 30 days · read by Atlas Charts · no Langfuse, no LangSmith"], t["write"])
    group(1168, 76, "Future scale · planned", "",
          ["Online Archive: orders older than 30 days to cheap storage",
           "sharding by region: explained in the pitch, not on this cluster"], t["border"], dashed=True)

    # api <-> Atlas
    s.line([(R + nw, 400), (ax, 400)], color=t["read"])
    s.text(1000, 394, "$vectorSearch", "el", t["read"])
    s.line([(ax, 430), (R + nw, 430)], color=t["read"])
    s.text(1000, 444, "top 4 + score", "el", t["read"])
    s.line([(R + nw, 492), (ax, 492)], color=t["read"])
    s.text(1000, 486, "find (retail_ro)", "el", t["read"])
    s.line([(ax, 516), (R + nw, 516)], color=t["read"])
    s.text(1000, 530, "≤ 5 orders", "el", t["read"])
    s.line([(934, 572), (ax, 572)], color=t["write"])
    s.text(997, 566, "purchase", "el", t["write"])
    s.line([(934, 648), (ax, 648)], color=t["write"], back=True)
    s.text(997, 642, "checkpoints", "el", t["write"])
    s.text(997, 664, "read + write", "el", t["write"])
    s.line([(R + nw, 899), (968, 899), (968, 772), (ax, 772)], color=t["write"], back=True)
    s.text(997, 766, "facts", "el", t["write"])
    s.text(997, 788, "+ audit", "el", t["write"])
    # change stream -> api
    s.line([(ax, 1014), (934, 1014)], color=t["read"])
    s.text(997, 1008, "change stream", "el", t["read"])
    # api -> agent_traces
    s.line([(934, 1123), (ax, 1123)], color=t["write"])
    s.text(997, 1117, "trace per turn", "el", t["write"])

    # ---------- Boundaries ----------

    y0 = 1268
    s.rect(10, y0, 1580, 280, fill=t["band"], r=10)
    cols = [
        ("Security boundary", [
            ("✓", "customer comes from the server session, never from the text or the LLM"),
            ("✓", "write requests and prompt injection refused by rules, before any LLM call"),
            ("✓", "one Atlas user per job, least privilege; the api never gets seed_admin"),
            ("✓", "no PII and no fact outside the allow-list goes to long-term memory"),
            ("✓", "HTTPS only through Caddy; api and web bound to 127.0.0.1"),
            ("✓", "access code per mode; limits per session and per minute"),
            ("✓", "secrets in files (mode 400), nothing in Git, .env or logs"),
            ("○", "OpenAI key spending limit (not verified)"),
        ]),
        ("Observability", [
            ("✓", "one JSON log line per graph node, with its duration"),
            ("✓", "«Atlas I/O» trace: what each node read, wrote or decided"),
            ("✓", "GET /api/health pings Atlas and reports the agent"),
            ("✓", "GET /api/graph returns the compiled graph (Mermaid)"),
            ("✓", "Alloy → Grafana Cloud: business (synthetic traffic),"),
            ("", "agent (latency per node, «not found», route, tokens, memory),"),
            ("", "Atlas platform (replication lag, oplog, elections, ops)"),
            ("✓", "agent_traces in Atlas, charted in Atlas Charts"),
        ]),
        ("Failure handling", [
            ("✓", "score below the floor → «not found», never a guess"),
            ("✓", "LLM call: 30 s timeout, 1 retry"),
            ("✓", "health 503 and chat 503 when Atlas or the agent is down"),
            ("✓", "TTL indexes expire memory, no cleanup job"),
            ("✓", "same Compose file on the laptop; rollback to the previous image"),
            ("✓", "LLM replay mode: rehearsed answers, no OpenAI call"),
            ("○", "live primary election: the app keeps answering"),
            ("○", "plan B video and screenshots"),
        ]),
    ]
    cw = 506
    for i, (title, items) in enumerate(cols):
        x = 24 + i * (cw + 14)
        s.rect(x, y0 + 12, cw, 224, fill=t["box"])
        s.text(x + 12, y0 + 32, title, "zt", t["text"], "start")
        for j, (mark, txt) in enumerate(items):
            yy = y0 + 54 + j * 22
            s.text(x + 14, yy, mark, "lg", t["read"] if mark == "✓" else t["sub"], "start", "700")
            s.text(x + 30, yy, txt, "lg", t["text"] if mark == "✓" else t["sub"], "start")
    # legend
    ly = y0 + 258
    lx = 30
    s.line([(lx, ly), (lx + 34, ly)], arrow=False, sw=1.8)
    s.text(lx + 42, ly + 4, "running", "lg", t["sub"], "start")
    lx += 120
    s.line([(lx, ly), (lx + 34, ly)], arrow=False, dashed=True, sw=1.8)
    s.text(lx + 42, ly + 4, "planned", "lg", t["sub"], "start")
    lx += 110
    for label, color, dotted in (("read", t["read"], False), ("write", t["write"], False),
                                 ("LLM / embeddings call", t["text"], True)):
        s.line([(lx, ly), (lx + 34, ly)], color=color, dotted=dotted, sw=2.2)
        s.text(lx + 42, ly + 4, label, "lg", t["sub"], "start")
        lx += 64 + 7 * len(label)
    s.text(lx + 10, ly + 4, "✓ done   ○ planned   ·   LLM / EMB chip = node that calls OpenAI   ·   "
           "teal = read, amber = write (brand/tokens.json)", "lg", t["sub"], "start")

    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" role="img" '
            f'aria-labelledby="title desc">\n<title id="title">Retail Operations Copilot: architecture'
            f'</title>\n<desc id="desc">{escape(DESC)}</desc>\n')
    return head + "\n".join(s.parts) + "\n</svg>\n"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("light", "dark"):
        (OUT / f"architecture-{name}.svg").write_text(draw(theme(name)), encoding="utf-8")
        print(f"wrote docs/assets/architecture-{name}.svg")
