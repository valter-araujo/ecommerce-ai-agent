"""HTTP API consumed by the React front-end. The front-end never talks to Atlas.

Session flow: POST /api/session picks a demo customer and returns a session id.
POST /api/chat sends a message; the server, not the client or the LLM, maps the
session to the customer. Access code and rate limits come with the QR Code step.
"""

import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from copilot import db
from copilot.agent import Agent
from copilot.config import get_settings
from copilot.graph.nodes import UnknownCustomer

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("copilot.api")

# The stage customer is always offered; the first customer of each region is added from Atlas.
STAGE_CUSTOMER = {"CUS-0001": "EU"}
DEMO_REGIONS = ("US", "EU", "LATAM", "APAC")
MAX_MESSAGE_CHARS = 500


class SessionRequest(BaseModel):
    customer_id: str


class ChatRequest(BaseModel):
    session_id: str
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    locale: str = Field(default="en", pattern=r"^(en|pt-BR|es)$")  # language chosen on the screen


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.mongo = db.connect(settings, settings.app_user)
    app.state.sessions = {}  # session_id -> customer_id (one process; enough for the demo)
    app.state.demo_customers = load_demo_customers(settings)
    try:
        app.state.agent = Agent.from_settings(settings)
    except Exception as exc:  # e.g. missing OPENAI_API_KEY: health still answers, chat returns 503
        log.error("agent not available: %s", type(exc).__name__)
        app.state.agent = None
    yield
    app.state.mongo.close()


def load_demo_customers(settings) -> dict[str, str]:
    """Customers a visitor can pick: {customer_id: region}. Falls back to the stage customer."""
    try:
        with db.connect(settings, settings.retail_user) as client:
            return first_customer_per_region(client[settings.mongodb_db][db.CUSTOMERS], settings.tenant_id)
    except Exception as error:  # Atlas unreachable or user missing: the API still starts
        log.warning("demo customers: only the stage customer (%s)", type(error).__name__)
        return dict(STAGE_CUSTOMER)


def first_customer_per_region(customers, tenant_id: str) -> dict[str, str]:
    picked = dict(STAGE_CUSTOMER)
    for region in DEMO_REGIONS:
        if region in picked.values():
            continue
        customer = customers.find_one({"tenantId": tenant_id, "region": region}, {"_id": 1}, sort=[("_id", 1)])
        if customer:
            picked[customer["_id"]] = region
    return picked


app = FastAPI(title="Retail Operations Copilot API", lifespan=lifespan)


@app.exception_handler(UnknownCustomer)
def unknown_customer(request, error: UnknownCustomer) -> JSONResponse:
    return JSONResponse({"detail": f"customer {error} is not in the demo data; run make seed"}, status_code=404)


@app.get("/api/health")
def health() -> JSONResponse:
    try:
        app.state.mongo.admin.command("ping")
        status = {"status": "ok", "mongodb": "ok", "agent": app.state.agent is not None}
        return JSONResponse(status, status_code=200 if status["agent"] else 503)
    except Exception as exc:
        return JSONResponse({"status": "degraded", "mongodb": type(exc).__name__}, status_code=503)


@app.get("/api/customers")
def customers() -> dict:
    return {"customers": [{"id": cid, "region": region} for cid, region in app.state.demo_customers.items()]}


@app.post("/api/session")
def new_session(body: SessionRequest) -> dict:
    if body.customer_id not in app.state.demo_customers:
        raise HTTPException(404, "unknown demo customer")
    session_id = uuid.uuid4().hex
    app.state.sessions[session_id] = body.customer_id
    return {"session_id": session_id, "customer_id": body.customer_id}


@app.post("/api/chat")
def chat(body: ChatRequest) -> dict:
    customer_id = app.state.sessions.get(body.session_id)
    if customer_id is None:
        raise HTTPException(401, "unknown session")
    if app.state.agent is None:
        raise HTTPException(503, "agent not available; run make check")
    return app.state.agent.ask(customer_id, body.session_id, body.message, body.locale)


@app.get("/api/graph")
def graph() -> dict:
    if app.state.agent is None:
        raise HTTPException(503, "agent not available")
    return {"mermaid": app.state.agent.mermaid()}
