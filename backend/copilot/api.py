"""HTTP API consumed by the React front-end. The front-end never talks to Atlas.

Session flow: POST /api/session with an access code and a demo customer returns a
session id. The code decides the role (support agent or customer); the server keeps
role and customer, so neither the client nor the LLM can change them in a message.
POST /api/chat sends a message within the role's limits; POST /api/voice turns a short
recording into text the person edits before sending it. Only the agent role can
switch customer (audited), read the QR Code address for the phones and reset the demo.
"""

import asyncio
import hmac
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import UTC, datetime

import openai
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response, StreamingResponse
from prometheus_client import CollectorRegistry
from pydantic import BaseModel, Field
from pymongo.database import Database
from pymongo.errors import ConnectionFailure, PyMongoError

from copilot import db
from copilot.agent import Agent
from copilot.business_metrics import BusinessMetrics
from copilot.cart import MAX_LINES, CartCheckout, CartLine, CartPurchase, valid_lines
from copilot.checkout import Checkout, EventType, Shopper
from copilot.cluster import PrimaryWatch
from copilot.components import AtlasProbe, Component, ComponentBoard, atlas_reason, check_atlas, driver_detail
from copilot.config import get_settings
from copilot.demo_reset import live_purchase_count, reset_demo
from copilot.favorites import Favorites, UnknownProduct, favorite_view
from copilot.graph.nodes import UnknownCustomer
from copilot.live import LiveFeed
from copilot.memory.long_term import AuditEntry, LongTermMemory, MemoryOwner, Origin
from copilot.memory.policy import ALLOWED as PREFERENCE_TYPES
from copilot.metrics import AgentMetrics, ComponentMetrics, serve
from copilot.my_account import account_card, preference_rows, restock_alerts
from copilot.my_orders import as_json, find_my_orders, my_orders_pipeline
from copilot.regions import shopping_region
from copilot.replay import build_providers
from copilot.roles import ACCESS_CODE_SECRET, Channel, Role
from copilot.sessions import MAX_MESSAGE_CHARS, Session
from copilot.spend import PAUSED_DETAIL, DailySpend, recording_cost_usd
from copilot.store import Filters, Fusion, Mode, StoreQuery, StoreWindow
from copilot.store_feedback import (
    MAX_REPORT_CHARS,
    NoticeChannel,
    ReportReason,
    RestockRequest,
    StoreFeedback,
    UnknownVariant,
    request_view,
    valid_whatsapp,
)
from copilot.voice import MAX_AUDIO_BYTES, Recording, Transcriber, TranscriptionFailed, UnsupportedAudio
from copilot.whatsapp import WEBHOOK_PATH, GraphMessages, InboundMessage, PacedSender, WhatsAppChannel, plain_text

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("copilot.api")
# httpx logs every request URL at INFO; the Graph API URL carries the phone number id. Keep only warnings.
logging.getLogger("httpx").setLevel(logging.WARNING)

# The stage customer is always offered; the first customer of each demo country is added from Atlas.
STAGE_CUSTOMER = {"CUS-0001": "EU"}
# A store visitor who has not said who they are yet: browses the US store (English, US$, North America stock),
# signs in to buy or talk to Mira.
GUEST_ID = "GUEST"
GUEST_CARD = {"id": GUEST_ID, "region": "US", "market": "US", "name": None, "country": "US", "tier": None}
DEMO_COUNTRIES = ("BR", "MX", "ES", "US", "SG")  # screen order: Brazil first, Mexico next (LATAM together)
SCREEN_LOCALES = r"^(en|pt-BR|es)$"
VISITOR_ID = r"^[A-Za-z0-9-]{8,64}$"  # chosen by the browser, kept across reloads
CUSTOMER_CARD_FIELDS = {"_id": 1, "region": 1, "displayName": 1, "country": 1, "tier": 1}
# A turn that still fails after the driver's retry: the screen asks to send again after this.
RETRY_AFTER_SECONDS = 5
AGENT_RETRY_SECONDS = 30  # chat builds the agent again at most this often while it is missing
# Server-Sent Events: a comment line this often keeps proxies from closing a quiet stream.
LIVE_HEARTBEAT_SECONDS = 15
# Reset demo: a double click or two projectors cannot run it twice in a row.
RESET_COOLDOWN_SECONDS = 30
# One WhatsApp reply to the Graph API; a reply that takes longer is dropped and logged.
GRAPH_TIMEOUT_SECONDS = 15


MAX_PREFERRED = 5  # the five categories of the store


class SessionRequest(BaseModel):
    access_code: str = Field(min_length=1, max_length=100)
    customer_id: str
    visitor_id: str | None = Field(default=None, pattern=VISITOR_ID)


class SignInRequest(BaseModel):
    session_id: str
    customer_id: str


class SwitchCustomerRequest(BaseModel):
    session_id: str
    customer_id: str


class ResetRequest(BaseModel):
    session_id: str


class PurchaseRequest(BaseModel):
    session_id: str
    locale: str = Field(default="en", pattern=SCREEN_LOCALES)


class CartLineIn(BaseModel):
    product_id: str = Field(max_length=40)
    color: str = Field(max_length=40)
    size: str = Field(max_length=10)
    qty: int = Field(default=1, ge=1)

    def line(self) -> CartLine:
        return CartLine(self.product_id, self.color, self.size, self.qty)


class CartRequest(PurchaseRequest):
    lines: list[CartLineIn] = Field(max_length=MAX_LINES * 3)


class CartStepRequest(PurchaseRequest):
    step: str = Field(pattern=f"^({EventType.ADDED_TO_CART}|{EventType.CHECKOUT_STARTED})$")
    line: CartLineIn


class RestockIn(PurchaseRequest):
    product_id: str = Field(max_length=40)
    color: str = Field(max_length=40)
    size: str = Field(max_length=10)
    channel: NoticeChannel = NoticeChannel.MIRA
    whatsapp: str | None = Field(default=None, max_length=30)


class ReportIn(PurchaseRequest):
    product_id: str = Field(max_length=40)
    reason: ReportReason
    text: str = Field(min_length=1, max_length=MAX_REPORT_CHARS)


class ChatRequest(BaseModel):
    session_id: str
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    locale: str = Field(default="en", pattern=SCREEN_LOCALES)  # language chosen on the screen
    channel: str = Field(default=Channel.WEB, pattern=Channel.FROM_SCREEN)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.primary_watch = PrimaryWatch()
    app.state.mongo = db.connect(settings, settings.app_user, listeners=[app.state.primary_watch])
    app.state.settings = settings
    app.state.started_at = datetime.now(UTC)  # the deploy restarts the API: this is when the version went live
    app.state.sessions = {}  # session_id -> Session (one process; enough for the demo)
    app.state.metrics, app.state.business, app.state.components = open_metrics(settings)
    # One ping first: with Atlas down, each start-up read would wait 15 s and the API would not answer for a minute.
    check_atlas(app.state.mongo, app.state.components)
    atlas_up = app.state.components.status(Component.ATLAS).up
    app.state.demo_customers = load_demo_customers(settings) if atlas_up else stage_customers()
    app.state.atlas_probe = AtlasProbe(app.state.mongo, app.state.components)
    app.state.atlas_probe.start()
    app.state.checkout = open_checkout(settings, app.state.business)
    # Restock requests and product reports share the checkout_app connection.
    app.state.feedback = StoreFeedback(app.state.checkout.database) if app.state.checkout else None
    app.state.favorites = Favorites(app.state.checkout.database) if app.state.checkout else None
    app.state.live = open_live_feed(settings)
    app.state.demo_reset = open_demo_reset(settings)
    app.state.store = open_store(settings)
    app.state.last_reset = None  # monotonic time of the last reset
    app.state.agent = (
        build_agent(settings, app.state.mongo, app.state.metrics, app.state.components) if atlas_up else None
    )
    if not atlas_up:
        app.state.components.mark_down(Component.AGENT, f"waits for {Component.ATLAS.value}")
    app.state.agent_tried_at = time.monotonic()
    mark_providers(settings, app.state.components)
    app.state.transcriber = Transcriber.from_settings(settings)
    app.state.spend = open_daily_spend(settings, app.state.mongo, atlas_up)
    state = app.state
    state.whatsapp = open_whatsapp(settings, state.agent, state.spend, state.sessions, state.demo_customers)
    yield
    app.state.atlas_probe.stop()
    app.state.mongo.close()
    if app.state.checkout is not None:
        app.state.checkout.close()
    if app.state.demo_reset is not None:
        app.state.demo_reset.client.close()
    if app.state.store is not None:
        app.state.store.close()
    if app.state.live is not None:
        app.state.live.stop()
        app.state.live.database.client.close()


def open_metrics(settings) -> tuple[AgentMetrics, BusinessMetrics, ComponentBoard]:
    """The agent's, the live purchase's and the components' Prometheus series (DIF-02), on one internal port.
    A port that cannot be opened is logged; the API goes on."""
    registry = CollectorRegistry()
    agent = AgentMetrics(registry)
    agent.set_version(settings.app_version)
    business = BusinessMetrics(registry)
    gauge = ComponentMetrics(registry)
    board = ComponentBoard(on_change=lambda component, up: gauge.record(component.value, up))
    serve(registry, settings.metrics_port)
    return agent, business, board


def build_agent(settings, client, metrics: AgentMetrics, board: ComponentBoard) -> Agent | None:
    """The agent, or None with the component to blame in the log. Chat retries it (agent_or_503)."""
    try:
        agent = Agent.from_settings(settings, app_client=client, metrics=metrics)
    except PyMongoError as error:  # Atlas paused or unreachable at start-up
        board.mark_down(Component.AGENT, f"waits for {Component.ATLAS.value}: {atlas_reason(error)}")
        return None
    except Exception as error:  # e.g. missing OPENAI_API_KEY: health still answers, chat returns 503
        board.mark_down(Component.AGENT, f"cannot be built: {type(error).__name__}")
        return None
    board.mark_up(Component.AGENT)
    return agent


def mark_providers(settings, board: ComponentBoard) -> None:
    """The LLM is up until a call fails; Voyage is off without its key. Neither is called just to check."""
    if settings.llm_mode == "replay":
        board.mark_off(Component.LLM, "replay mode: answers come from the recording")
    else:
        board.mark_up(Component.LLM)
    if settings.voyage_api_key is None:
        board.mark_off(Component.VOYAGE, "no voyage_api_key: memory search by listing only")
    else:
        board.mark_up(Component.VOYAGE)


def open_checkout(settings, business: BusinessMetrics) -> Checkout | None:
    """The live purchase runs as checkout_app; without its password the rest of the demo still works."""
    try:
        client = db.connect(settings, settings.checkout_user)
    except RuntimeError as error:
        log.warning("live purchase off: %s", error)
        return None
    return Checkout(client[settings.mongodb_db], on_event=business.record_checkout_event)


def open_demo_reset(settings) -> Database | None:
    """The Reset demo button runs as demo_reset; without its password the button answers 503."""
    try:
        client = db.connect(settings, settings.demo_reset_user)
    except RuntimeError as error:
        log.warning("reset demo off: %s", error)
        return None
    return client[settings.mongodb_db]


def open_store(settings) -> StoreWindow | None:
    """The store window reads the catalog as retail_ro; the words and meaning searches need the embedder."""
    try:
        client = db.connect(settings, settings.retail_user)
    except RuntimeError as error:
        log.warning("store off: %s", error)
        return None
    try:
        _, embed_query = build_providers(settings)
    except RuntimeError as error:  # no OpenAI key: the words search still works
        log.warning("store: meaning search off, words only: %s", error)
        embed_query = None
    return StoreWindow(client[settings.mongodb_db], embed_query)


def open_live_feed(settings) -> LiveFeed | None:
    """Change streams on orders and inventory, read as retail_ro. Off without its password."""
    try:
        client = db.connect(settings, settings.retail_user)
    except RuntimeError as error:
        log.warning("live feed off: %s", error)
        return None
    feed = LiveFeed(client[settings.mongodb_db])
    feed.start()
    return feed


def open_daily_spend(settings, client, atlas_up: bool) -> DailySpend:
    """Today's spend so far, from Atlas; from zero when Atlas is down at start-up."""
    spend = DailySpend(settings.public_daily_budget_usd)
    if atlas_up:
        spend.load_today(client[settings.mongodb_db][db.AGENT_TRACES])
    return spend


def open_whatsapp(settings, agent, spend: DailySpend, sessions: dict, customers: dict) -> WhatsAppChannel | None:
    """The WhatsApp channel (Meta Cloud API). Off until the phone number id and the three Meta secrets exist."""
    missing = settings.missing_whatsapp_settings()
    if missing:
        log.info("whatsapp off, missing: %s (see docs/whatsapp.md)", ", ".join(missing))
        return None
    import httpx  # imported only when the channel is on

    messages = GraphMessages(
        httpx.Client(timeout=GRAPH_TIMEOUT_SECONDS),
        settings.meta_phone_number_id,
        settings.meta_whatsapp_token.get_secret_value(),
        settings.meta_graph_version,
    )
    return WhatsAppChannel(
        agent,
        spend,
        PacedSender(messages, settings.whatsapp_reply_budget),
        settings.meta_app_secret.get_secret_value(),
        settings.meta_webhook_verify_token.get_secret_value(),
        sessions,
        customers,
        fallback=next(iter(STAGE_CUSTOMER)),
    )


def load_demo_customers(settings) -> dict[str, dict]:
    """Customers a visitor can pick: {customer_id: card}. Falls back to the stage customer."""
    try:
        with db.connect(settings, settings.retail_user) as client:
            return first_customer_per_country(client[settings.mongodb_db][db.CUSTOMERS], settings.tenant_id)
    except Exception as error:  # Atlas unreachable or user missing: the API still starts
        log.warning("demo customers: only the stage customer (%s)", type(error).__name__)
        return stage_customers()


def stage_customers() -> dict[str, dict]:
    return {cid: {"id": cid, "region": region} for cid, region in STAGE_CUSTOMER.items()}


def first_customer_per_country(customers, tenant_id: str) -> dict[str, dict]:
    """The stage customer plus the first customer of each other demo country, as cards in DEMO_COUNTRIES order."""
    picked = {}
    for customer_id, region in STAGE_CUSTOMER.items():
        picked[customer_id] = customer_card(customers.find_one({"_id": customer_id}, CUSTOMER_CARD_FIELDS), region)
    for country in DEMO_COUNTRIES:
        if country in {card["country"] for card in picked.values()}:
            continue
        query = {"tenantId": tenant_id, "country": country}
        customer = customers.find_one(query, CUSTOMER_CARD_FIELDS, sort=[("_id", 1)])
        if customer:
            picked[customer["_id"]] = customer_card(customer, shopping_region(customer))
    position = {country: index for index, country in enumerate(DEMO_COUNTRIES)}
    ordered = sorted(picked.values(), key=lambda card: position.get(card["country"], len(position)))
    return {card["id"]: card for card in ordered}


def customer_card(customer: dict | None, region: str) -> dict:
    customer = customer or {}
    return {
        "id": customer.get("_id"),
        "region": region,  # where they shop from: prices, stock, policies
        "market": customer.get("region", region),  # the customer's own region, shown on their chip
        "name": customer.get("displayName"),
        "country": customer.get("country"),
        "tier": customer.get("tier"),
    }


def role_for(access_code: str, settings) -> str | None:
    """The role whose access code matches, compared in constant time. No code configured = role closed."""
    for role, secret_name in ACCESS_CODE_SECRET.items():
        expected = getattr(settings, secret_name)
        if expected and hmac.compare_digest(access_code.encode(), expected.get_secret_value().encode()):
            return role
    return None


def session_or_401(session_id: str) -> Session:
    session = app.state.sessions.get(session_id)
    if session is None:
        raise HTTPException(401, "unknown session")
    return session


app = FastAPI(title="Retail Operations Copilot API", lifespan=lifespan)


@app.exception_handler(UnknownCustomer)
def unknown_customer(request, error: UnknownCustomer) -> JSONResponse:
    return JSONResponse({"detail": f"customer {error} is not in the demo data; run make seed"}, status_code=404)


@app.exception_handler(ConnectionFailure)
def atlas_unavailable(request, error: ConnectionFailure) -> JSONResponse:
    """Atlas did not answer within the driver's retry: a slow election, or a cluster paused or unreachable.
    The body names the component, so the screen can say which part is down."""
    reason = atlas_reason(error)
    app.state.components.mark_down(Component.ATLAS, reason, driver_detail(error))
    log.warning("request %s failed: MongoDB Atlas did not answer (%s)", request.url.path, type(error).__name__)
    return JSONResponse(
        {"detail": f"the database (MongoDB Atlas) did not answer: {reason}", "component": Component.ATLAS.value},
        status_code=503,
        headers={"Retry-After": str(RETRY_AFTER_SECONDS)},
    )


@app.exception_handler(openai.APIError)
def llm_unavailable(request, error: openai.APIError) -> JSONResponse:
    """The OpenAI call failed (no network, key revoked, quota, outage): the agent cannot write an answer."""
    reason = f"OpenAI call failed: {type(error).__name__}"
    app.state.components.mark_down(Component.LLM, reason)
    return JSONResponse(
        {"detail": f"the language model did not answer: {reason}", "component": Component.LLM.value}, 503
    )


@app.get("/api/version")
def version() -> dict:
    """The release on screen (short commit) and when it started: the store's footer shows both."""
    return {"version": app.state.settings.app_version, "started_at": app.state.started_at.isoformat()}


@app.get("/api/health")
def health() -> JSONResponse:
    """Each component's last known state, at once: Atlas is probed in the background (copilot/components.py).
    503 while Atlas or the agent is down, as before; the body says which one and why."""
    components = app.state.components.snapshot()
    essential_up = all(components[name]["state"] == "up" for name in (Component.ATLAS, Component.AGENT))
    status = {
        "status": "ok" if essential_up else "degraded",
        "components": {"api": {"state": "up", "reason": ""}, **components},
        "mongodb": components[Component.ATLAS]["state"],  # kept for make vps-status and older readers
        "agent": app.state.agent is not None,
        "llm_mode": app.state.settings.llm_mode,
        "voice": app.state.transcriber is not None,
    }
    return JSONResponse(status, status_code=200 if essential_up else 503)


@app.get("/api/customers")
def customers() -> dict:
    return {"customers": list(app.state.demo_customers.values())}


@app.post("/api/session")
def new_session(body: SessionRequest) -> dict:
    role = role_for(body.access_code, app.state.settings)
    if role is None:
        raise HTTPException(403, "invalid access code")
    guest = body.customer_id == GUEST_ID and role == Role.CUSTOMER
    if body.customer_id not in app.state.demo_customers and not guest:
        raise HTTPException(404, "unknown demo customer")
    session_id = uuid.uuid4().hex
    session = Session(role=role, customer_id=body.customer_id, visitor_id=memory_visitor(role, body, session_id))
    app.state.sessions[session_id] = session
    return session_view(session_id, session)


def memory_visitor(role: str, body: SessionRequest, session_id: str) -> str | None:
    """Each phone keeps long-term facts of its own; the projector keeps the customer's own facts."""
    if role == Role.AGENT:
        return None
    return body.visitor_id or session_id


@app.post("/api/session/sign-in")
def sign_in(body: SignInRequest) -> dict:
    """A store visitor says who they are: the same session (and its cart) goes on as that customer."""
    session = session_or_401(body.session_id)
    if session.customer_id != GUEST_ID:
        raise HTTPException(409, "already signed in; start a new session to change customer")
    if body.customer_id not in app.state.demo_customers:
        raise HTTPException(404, "unknown demo customer")
    session.customer_id = body.customer_id
    return session_view(body.session_id, session)


@app.post("/api/session/customer")
def switch_customer(body: SwitchCustomerRequest) -> dict:
    """Support agent only: serve another customer. A new conversation thread starts; the switch is audited."""
    session = session_or_401(body.session_id)
    if session.role != Role.AGENT:
        raise HTTPException(403, "only the support agent can switch customer")
    if body.customer_id not in app.state.demo_customers:
        raise HTTPException(404, "unknown demo customer")
    entry = AuditEntry(
        op="switch_customer",
        namespace=(app.state.settings.tenant_id, body.customer_id, "session"),
        key="customer",
        before=session.customer_id,
        after=body.customer_id,
        reason="support agent switched customer",
        origin=Origin(body.session_id, Channel.WEB),
    )
    app.state.mongo[app.state.settings.mongodb_db][db.MEMORY_AUDIT].insert_one(entry.document())
    session.customer_id = body.customer_id
    session.viewed_offer = False  # another customer, maybe another region: a new look at the offer
    return session_view(body.session_id, session)


@app.get("/api/qr")
def qr_address(session_id: str) -> dict:
    """Address the projector turns into the QR Code: the phone opens the customer mode with its code."""
    if session_or_401(session_id).role != Role.AGENT:
        raise HTTPException(403, "only the support agent can show the QR Code")
    code = app.state.settings.access_code_customer
    if code is None:
        raise HTTPException(503, "customer access code not set; run make access-codes")
    return {"url": f"{app.state.settings.public_url}/?code={code.get_secret_value()}"}


@app.post("/api/chat")
def chat(body: ChatRequest) -> dict:
    session = session_or_401(body.session_id)
    agent = agent_or_503()
    refuse_if_paused(session)
    require_signed_in(session)
    turn = agent.ask(
        session.customer_id,
        body.session_id,
        body.message,
        body.locale,
        session.role,
        visitor_id=session.visitor_id,
        channel=body.channel,
    )
    app.state.spend.add(session.role, turn.pop("cost_usd"))
    if app.state.settings.llm_mode != "replay":
        app.state.components.mark_up(Component.LLM)  # an answer came back: the LLM is up again
    if body.channel == Channel.WHATSAPP_SIM:
        turn["reply"] = plain_text(turn["reply"])  # the same text the real channel would send
    return turn


def agent_or_503() -> Agent:
    """The agent; built again if Atlas was down at start-up and the last try is AGENT_RETRY_SECONDS old."""
    state = app.state
    if state.agent is None and time.monotonic() - state.agent_tried_at >= AGENT_RETRY_SECONDS:
        state.agent_tried_at = time.monotonic()
        state.agent = build_agent(state.settings, state.mongo, state.metrics, state.components)
    if state.agent is None:
        reason = state.components.status(Component.AGENT).reason
        raise HTTPException(503, f"agent not available: {reason}")
    return state.agent


def refuse_if_paused(session: Session) -> None:
    """Visitors past today's spend cap wait for tomorrow; the support agent is never paused."""
    if app.state.spend.paused(session.role):
        raise HTTPException(429, PAUSED_DETAIL)


@app.get(WEBHOOK_PATH)
def whatsapp_subscription(
    mode: str | None = Query(default=None, alias="hub.mode"),
    token: str | None = Query(default=None, alias="hub.verify_token"),
    challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> Response:
    """Meta checks the webhook address once: our verify token in, its challenge back as plain text."""
    channel = whatsapp_or_503()
    answer = channel.challenge_answer(mode, token, challenge)
    if answer is None:
        raise HTTPException(403, "verify token does not match")
    return Response(answer, media_type="text/plain")


@app.post(WEBHOOK_PATH)
async def whatsapp_webhook(request: Request, background: BackgroundTasks) -> Response:
    """Meta calls this for each WhatsApp event. Answers at once; the agent replies in the background."""
    channel = whatsapp_or_503()
    body = await request.body()  # the signature covers the raw bytes, so parse only after checking it
    if not channel.is_signed(body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(403, "invalid Meta signature")
    try:
        payload = json.loads(body)
    except ValueError as error:
        raise HTTPException(400, "body is not JSON") from error
    for message in InboundMessage.all_in(payload):
        if channel.first_time(message):
            background.add_task(channel.answer, message)
    return Response(status_code=200)


def whatsapp_or_503() -> WhatsAppChannel:
    channel: WhatsAppChannel | None = app.state.whatsapp
    if channel is None:
        raise HTTPException(503, "WhatsApp channel is off")
    return channel


@app.post("/api/voice")
async def voice(request: Request, session_id: str, locale: str = Query(default="en", pattern=SCREEN_LOCALES)) -> dict:
    """Body = the recorded audio (Content-Type audio/webm or audio/mp4). Returns the text, never sends it."""
    session = session_or_401(session_id)
    if app.state.transcriber is None:
        raise HTTPException(503, "voice input is off (replay mode or no OpenAI key); type the question")
    refuse_if_paused(session)
    try:
        recording = Recording(await audio_body(request), request.headers.get("content-type", ""), locale)
    except UnsupportedAudio as error:
        raise HTTPException(415, f"unsupported audio format: {error}") from error
    # Counted once sent: OpenAI charges for failed tries too.
    app.state.spend.add(session.role, recording_cost_usd(app.state.settings.transcription_usd_per_minute))
    try:
        text = await run_in_threadpool(app.state.transcriber.transcribe, recording)
    except TranscriptionFailed as error:
        raise HTTPException(502, "transcription failed; try again or type the question") from error
    return {"text": text}


async def audio_body(request: Request) -> bytes:
    """The request body, refused as soon as it passes MAX_AUDIO_BYTES (never held whole in memory)."""
    audio = bytearray()
    async for chunk in request.stream():
        audio.extend(chunk)
        if len(audio) > MAX_AUDIO_BYTES:
            raise HTTPException(413, "recording too long; the limit is 30 seconds")
    if not audio:
        raise HTTPException(422, "empty recording")
    return bytes(audio)


def demo_reset_for_agent(session_id: str) -> Database:
    if session_or_401(session_id).role != Role.AGENT:
        raise HTTPException(403, "only the support agent can reset the demo")
    if app.state.demo_reset is None:
        raise HTTPException(503, "reset demo is off: create user demo_reset and run make secret")
    return app.state.demo_reset


@app.get("/api/reset")
def reset_preview(session_id: str) -> dict:
    """What the confirmation dialog announces before the reset."""
    return {"live_purchases": live_purchase_count(demo_reset_for_agent(session_id))}


@app.post("/api/reset")
def reset(body: ResetRequest) -> dict:
    """Removes the live purchases, puts the stock back to the seed and ORD-199001 back at placed."""
    database = demo_reset_for_agent(body.session_id)
    now = time.monotonic()
    if app.state.last_reset is not None and now - app.state.last_reset < RESET_COOLDOWN_SECONDS:
        raise HTTPException(429, "the demo was just reset; wait a moment")
    app.state.last_reset = now
    result = reset_demo(database)
    log.info("demo reset: %s", result.view())
    return result.view()


def checkout_or_503() -> Checkout:
    if app.state.checkout is None:
        raise HTTPException(503, "live purchase is off: create user checkout_app and run make secret")
    return app.state.checkout


def customer_of(session: Session) -> dict:
    """The card of the session's customer; a store visitor who has not signed in is the guest."""
    if session.customer_id == GUEST_ID:
        return GUEST_CARD
    return app.state.demo_customers[session.customer_id]


def require_signed_in(session: Session) -> None:
    if session.customer_id == GUEST_ID:
        raise HTTPException(409, "sign in as a customer first")


def shopper_for(session_id: str, session: Session, locale: str) -> Shopper:
    customer = customer_of(session)
    return Shopper(
        app.state.settings.tenant_id,
        session_id,
        session.customer_id,
        customer["region"],
        locale,
        location=customer.get("country", ""),
    )


@app.get("/api/offer")
def offer(session_id: str, locale: str = "en") -> dict:
    """The product on offer for the session's customer, with its stock now. The first look is a funnel step."""
    session = session_or_401(session_id)
    checkout = checkout_or_503()
    shopper = shopper_for(session_id, session, locale)
    current = checkout.offer(shopper.region)
    if current is None:
        raise HTTPException(404, "no product on offer in this region; run make seed")
    if not session.viewed_offer:
        checkout.record_view(shopper, current)
        session.viewed_offer = True
    return {"offer": current.view(locale), "purchases_left": session.purchases_left()}


@app.post("/api/purchase")
def purchase(body: PurchaseRequest) -> dict:
    """Buy one unit in one transaction. Sold out is an answer (200), not an error: nothing was written."""
    session = session_or_401(body.session_id)
    checkout = checkout_or_503()
    if session.purchases_left() <= 0:
        raise HTTPException(429, "purchase limit of this session reached")
    shopper = shopper_for(body.session_id, session, body.locale)
    current = checkout.offer(shopper.region)
    if current is None:
        raise HTTPException(404, "no product on offer in this region; run make seed")
    result = checkout.buy(shopper, current)
    if result.order is not None:
        session.purchases += 1
    return {
        "status": "placed" if result.order else "sold_out",
        "order_id": result.order_id,
        "total": result.order["totals"] if result.order else None,
        "offer": result.offer.view(body.locale),
        "purchases_left": session.purchases_left(),
    }


def with_customer_name(event: dict) -> dict:
    card = app.state.demo_customers.get(event.get("customer_id"), {})
    return {**event, "customer_name": card.get("name"), "country": card.get("country")}


def server_sent(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, default=str)}\n\n"


@app.get("/api/live")
async def live(session_id: str, request: Request) -> StreamingResponse:
    """Support agent only: orders and stock as they change in Atlas (change streams), as Server-Sent Events."""
    if session_or_401(session_id).role != Role.AGENT:
        raise HTTPException(403, "only the support agent sees the live feed")
    feed = app.state.live
    if feed is None:
        raise HTTPException(503, "live feed is off: retail_ro password missing")
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[dict] = asyncio.Queue()

    def listener(event: dict) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, event)

    recent = feed.subscribe(listener)

    async def stream():
        try:
            yield server_sent("snapshot", {"status": feed.status(), "events": [with_customer_name(e) for e in recent]})
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=LIVE_HEARTBEAT_SECONDS)
                except TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                yield server_sent("change", with_customer_name(event))
        finally:
            feed.unsubscribe(listener)

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(stream(), media_type="text/event-stream", headers=headers)


def session_view(session_id: str, session: Session) -> dict:
    return {
        "session_id": session_id,
        "role": session.role,
        "customer": customer_of(session),
        "purchases_left": session.purchases_left(),
        "voice": app.state.transcriber is not None,  # the screen shows the microphone only when true
    }


@app.get("/api/cluster")
def cluster(session_id: str) -> dict:
    """Support agent only: the replica set's primary now and its last changes (live failover scene)."""
    if session_or_401(session_id).role != Role.AGENT:
        raise HTTPException(403, "only the support agent can see the cluster")
    return app.state.primary_watch.snapshot()


@app.get("/api/graph")
def graph() -> dict:
    if app.state.agent is None:
        raise HTTPException(503, "agent not available")
    return {
        "mermaid": app.state.agent.mermaid(),
        **app.state.agent.structure(),
        "retention_days": memory_retention_days(app.state.settings),
    }


def memory_retention_days(settings) -> dict[str, int]:
    """How long each memory collection keeps a document: the same days its TTL index is built with."""
    return {db.CHECKPOINTS: settings.short_term_ttl_days, db.MEMORIES: settings.long_term_ttl_days}


def store_or_503() -> StoreWindow:
    if app.state.store is None:
        raise HTTPException(503, "store off: no retail_ro password")
    return app.state.store


def session_region(session_id: str) -> str:
    session = session_or_401(session_id)
    return customer_of(session)["region"]


def listed(values: list[str] | None) -> tuple[str, ...]:
    return tuple(value for value in values or [] if value)


@app.get("/api/store/search")
def store_search(
    session_id: str,
    q: str = Query("", max_length=MAX_MESSAGE_CHARS),
    mode: Mode = Mode.COMBINED,
    fusion: Fusion = Fusion.RANK,
    locale: str = "en",
    category: list[str] | None = Query(None),
    color: list[str] | None = Query(None),
    size: list[str] | None = Query(None),
    material: list[str] | None = Query(None),
    waterproof: bool | None = None,
    max_price: float | None = None,
    in_stock: bool = False,
    prefer: list[str] | None = Query(None),
) -> dict:
    """The store window: products of the shopper's region by words, meaning or both, with stock and facets."""
    filters = Filters(
        categories=listed(category),
        colors=listed(color),
        sizes=listed(size),
        materials=listed(material),
        waterproof=waterproof,
        max_price=max_price,
        in_stock=in_stock,
    )
    query = StoreQuery(
        app.state.settings.tenant_id,
        session_region(session_id),
        q.strip(),
        mode,
        locale,
        filters,
        prefer=listed(prefer)[:MAX_PREFERRED],
        fusion=fusion,
    )
    started = time.perf_counter()
    answer = store_or_503().search(query)
    return {
        "products": [card.view() for card in answer.cards],
        "facets": answer.facets,
        "atlas": {
            "mode": answer.mode,
            "fusion": answer.fusion,
            "fused_by": query.fusion if answer.mode == Mode.COMBINED else None,
            "pipeline": answer.pipeline,
            "ms": round((time.perf_counter() - started) * 1000),
        },
    }


@app.get("/api/store/products/{product_id}")
def store_product(product_id: str, session_id: str, locale: str = "en") -> dict:
    """One product with its stock in the shopper's region and in the other regions."""
    page = store_or_503().page(product_id, session_region(session_id), locale)
    if page is None:
        raise HTTPException(404, "no such product")
    return {"product": page.card.view(), "stock_by_region": page.stock_by_region}


@app.get("/api/store/products/{product_id}/similar")
def store_similar(product_id: str, session_id: str, locale: str = "en", size: str | None = None) -> dict:
    """Products near this one in meaning ($vectorSearch), sold and in stock in the shopper's region."""
    cards = store_or_503().similar(product_id, session_region(session_id), locale, size)
    return {"products": [card.view() for card in cards]}


@app.post("/api/store/cart/step")
def store_cart_step(body: CartStepRequest) -> dict:
    """A funnel step of the cart (added, checkout started) for Atlas Charts and Grafana."""
    session = session_or_401(body.session_id)
    shopper = shopper_for(body.session_id, session, body.locale)
    CartCheckout(checkout_or_503()).record_step(body.step, shopper, body.line.line())
    return {"recorded": body.step}


@app.post("/api/store/checkout")
def store_checkout(body: CartRequest) -> dict:
    """The whole cart in one transaction. Sold out is an answer (200) that names the lines; nothing was written."""
    session = session_or_401(body.session_id)
    require_signed_in(session)
    if session.purchases_left() <= 0:
        raise HTTPException(429, "purchase limit of this session reached")
    try:
        lines = valid_lines([line.line() for line in body.lines])
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    shopper = shopper_for(body.session_id, session, body.locale)
    started = time.perf_counter()
    result = CartCheckout(checkout_or_503()).buy(shopper, lines)
    if result.order is not None:
        session.purchases += 1
    return cart_answer(result, lines, round((time.perf_counter() - started) * 1000), session.purchases_left())


def cart_answer(result: CartPurchase, lines: list[CartLine], ms: int, purchases_left: int) -> dict:
    """What the store shows after Finish: the order or the sold-out lines, and the transaction that ran."""
    return {
        "status": "placed" if result.order else "sold_out",
        "order_id": result.order_id,
        "totals": result.order["totals"] if result.order else None,
        "sold_out": [asdict(line) for line in result.sold_out],
        "stock": [line.view() for line in result.lines],
        "purchases_left": purchases_left,
        "atlas": {
            "ms": ms,
            "transaction": [f"inventory.findOneAndUpdate × {len(lines)}", "orders.insertOne", "commitTransaction"]
            if result.order
            else ["abortTransaction: nothing written"],
        },
    }


def feedback_or_503() -> StoreFeedback:
    if app.state.feedback is None:
        raise HTTPException(503, "store feedback is off: create user checkout_app and run make secret")
    return app.state.feedback


@app.get("/api/store/products/{product_id}/restock")
def store_restock_requests(product_id: str, session_id: str, locale: str = "en") -> dict:
    """The shopper's «Avise-me» requests for this product in their region (none for a visitor)."""
    session = session_or_401(session_id)
    if session.customer_id == GUEST_ID:
        return {"requests": []}
    shopper = shopper_for(session_id, session, locale)
    return {"requests": [request_view(doc) for doc in feedback_or_503().waiting(shopper, product_id)]}


@app.post("/api/store/restock")
def store_ask_restock(body: RestockIn) -> dict:
    """«Avise-me quando chegar»: one request per sold-out variant; asking again changes the channel."""
    session = session_or_401(body.session_id)
    require_signed_in(session)
    feedback = feedback_or_503()
    try:
        variant = feedback.variant(body.product_id, body.color, body.size)
        phone = valid_whatsapp(body.whatsapp) if body.channel is NoticeChannel.WHATSAPP else None
    except UnknownVariant as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    shopper = shopper_for(body.session_id, session, body.locale)
    started = time.perf_counter()
    document = feedback.ask_restock(shopper, RestockRequest(variant, body.channel, phone))
    ms = round((time.perf_counter() - started) * 1000)
    return {"request": request_view(document), "atlas": {"ms": ms, "write": "restock_requests.replaceOne (upsert)"}}


@app.delete("/api/store/restock/{sku}")
def store_cancel_restock(sku: str, session_id: str, locale: str = "en") -> dict:
    session = session_or_401(session_id)
    require_signed_in(session)
    return {"cancelled": feedback_or_503().cancel_restock(shopper_for(session_id, session, locale), sku)}


@app.post("/api/store/report")
def store_report(body: ReportIn) -> dict:
    """«Relatar um problema com este produto»: a visitor can report too (the session identifies it)."""
    session = session_or_401(body.session_id)
    shopper = shopper_for(body.session_id, session, body.locale)
    started = time.perf_counter()
    try:
        feedback_or_503().report(shopper, body.product_id, body.reason, body.text)
    except UnknownVariant as error:
        raise HTTPException(404, str(error)) from error
    ms = round((time.perf_counter() - started) * 1000)
    return {"recorded": body.reason.value, "atlas": {"ms": ms, "write": "product_reports.insertOne"}}


def favorites_or_503() -> Favorites:
    if app.state.favorites is None:
        raise HTTPException(503, "favorites are off: create user checkout_app and run make secret")
    return app.state.favorites


@app.get("/api/store/favorites")
def store_favorites(session_id: str, locale: str = "en") -> dict:
    """The heart on each product and «Minha conta» › «Favoritos»: newest first (none for a visitor)."""
    session = session_or_401(session_id)
    if session.customer_id == GUEST_ID:
        return {"favorites": [], "atlas": {"ms": 0, "sources": []}}
    started = time.perf_counter()
    documents = favorites_or_503().listed(shopper_for(session_id, session, locale))
    ms = round((time.perf_counter() - started) * 1000)
    return {
        "favorites": [favorite_view(doc, locale) for doc in documents],
        "atlas": {"ms": ms, "sources": [db.FAVORITES]},
    }


@app.put("/api/store/favorites/{product_id}")
def store_save_favorite(product_id: str, session_id: str, locale: str = "en") -> dict:
    """The heart: saving twice keeps the first save (insert only)."""
    session = session_or_401(session_id)
    require_signed_in(session)
    favorites = favorites_or_503()
    started = time.perf_counter()
    try:
        document = favorites.save(shopper_for(session_id, session, locale), product_id)
    except UnknownProduct as error:
        raise HTTPException(404, f"no product {error}") from error
    ms = round((time.perf_counter() - started) * 1000)
    return {"favorite": favorite_view(document, locale), "atlas": {"ms": ms, "write": f"{db.FAVORITES}.insertOne"}}


@app.delete("/api/store/favorites/{product_id}")
def store_remove_favorite(product_id: str, session_id: str, locale: str = "en") -> dict:
    session = session_or_401(session_id)
    require_signed_in(session)
    started = time.perf_counter()
    removed = favorites_or_503().remove(shopper_for(session_id, session, locale), product_id)
    ms = round((time.perf_counter() - started) * 1000)
    return {"removed": removed, "atlas": {"ms": ms, "write": f"{db.FAVORITES}.deleteOne"}}


@app.get("/api/store/orders")
def store_orders(session_id: str, locale: str = "en") -> dict:
    """«My orders»: the session's customer's orders with shipment and products, read as retail_ro."""
    session = session_or_401(session_id)
    tenant = app.state.settings.tenant_id
    pipeline = my_orders_pipeline(tenant, session.customer_id)
    if session.customer_id == GUEST_ID:  # a visitor has no orders: the screen asks them to sign in
        return {"guest": True, "orders": [], "atlas": {"ms": 0, "pipeline": []}}
    started = time.perf_counter()
    orders = find_my_orders(store_or_503().database, tenant, session.customer_id, locale)
    ms = round((time.perf_counter() - started) * 1000)
    return {"guest": False, "orders": as_json(orders), "atlas": {"ms": ms, "pipeline": pipeline}}


@app.get("/api/store/profile")
def store_profile(session_id: str) -> dict:
    """What the store knows of the shopper: sizes from Mira's memory, categories from their orders."""
    session = session_or_401(session_id)
    if session.customer_id == GUEST_ID:
        return {"sizes": {"clothing": None, "shoe": None}, "categories": [], "atlas": {"ms": 0, "sources": []}}
    tenant = app.state.settings.tenant_id
    started = time.perf_counter()
    facts = shopper_facts(MemoryOwner(tenant, session.customer_id, session.visitor_id))
    categories = store_or_503().bought_categories(tenant, session.customer_id)
    return {
        "sizes": {"clothing": (facts.get("clothing_size") or "").upper() or None, "shoe": facts.get("shoe_size")},
        "categories": categories,
        "atlas": {"ms": round((time.perf_counter() - started) * 1000), "sources": ["agent_memories", "orders"]},
    }


@app.get("/api/store/account")
def store_account(session_id: str) -> dict:
    """«Minha conta»: the customer's card, the preferences Mira keeps and the restock alerts."""
    session = session_or_401(session_id)
    if session.customer_id == GUEST_ID:
        return {"guest": True}
    tenant = app.state.settings.tenant_id
    started = time.perf_counter()
    database = store_or_503().database
    customer = account_card(database, tenant, session.customer_id)
    alerts = restock_alerts(database, tenant, session.customer_id, session_region(session_id))
    preferences = preference_rows(dated_facts(MemoryOwner(tenant, session.customer_id, session.visitor_id)))
    return {
        "guest": False,
        "customer": customer,
        "preferences": preferences,
        "alerts": alerts,
        "atlas": {
            "ms": round((time.perf_counter() - started) * 1000),
            "sources": [db.CUSTOMERS, db.MEMORIES, db.RESTOCK_REQUESTS],
        },
    }


@app.delete("/api/store/account/preferences/{fact_type}")
def store_forget_preference(fact_type: str, session_id: str) -> dict:
    """Deletes one preference Mira keeps, audited in memory_audit as the customer's request."""
    session = session_or_401(session_id)
    if session.customer_id == GUEST_ID:
        raise HTTPException(403, "sign in as a customer first")
    if fact_type not in PREFERENCE_TYPES:
        raise HTTPException(404, "no such preference")
    if app.state.mongo is None:
        raise HTTPException(503, "memory off")
    owner = MemoryOwner(app.state.settings.tenant_id, session.customer_id, session.visitor_id)
    memory = LongTermMemory(app.state.mongo[app.state.settings.mongodb_db])
    started = time.perf_counter()
    deleted = memory.forget(owner, fact_type, Origin(f"{session.customer_id}:account", Channel.WEB))
    ms = round((time.perf_counter() - started) * 1000)
    return {"deleted": deleted, "atlas": {"ms": ms, "write": f"{db.MEMORIES}.deleteOne + {db.MEMORY_AUDIT}.insertOne"}}


def dated_facts(owner: MemoryOwner) -> list:
    """The shopper's facts with dates (copilot_app); none when the memory is unreachable."""
    if app.state.mongo is None:
        return []
    try:
        return LongTermMemory(app.state.mongo[app.state.settings.mongodb_db]).dated(owner)
    except PyMongoError as error:
        log.warning("account without memory: %s", type(error).__name__)
        return []


def shopper_facts(owner: MemoryOwner) -> dict[str, str]:
    """The shopper's facts in long-term memory (copilot_app); none when the memory is unreachable."""
    if app.state.mongo is None:
        return {}
    memory = LongTermMemory(app.state.mongo[app.state.settings.mongodb_db])
    try:
        return memory.load(owner)
    except PyMongoError as error:
        log.warning("store profile without memory: %s", type(error).__name__)
        return {}
