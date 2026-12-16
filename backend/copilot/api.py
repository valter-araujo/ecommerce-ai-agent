"""HTTP API consumed by the React front-end. The front-end never talks to Atlas.

This step only exposes the health check; the chat endpoint comes with the graph.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from copilot import db
from copilot.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    # One client per process; the API always uses the least-privileged app user.
    app.state.mongo = db.connect(settings.mongodb_uri, "app")
    yield
    app.state.mongo.close()


app = FastAPI(title="Retail Operations Copilot API", lifespan=lifespan)


@app.get("/api/health")
def health() -> JSONResponse:
    try:
        app.state.mongo.admin.command("ping")
        return JSONResponse({"status": "ok", "mongodb": "ok"})
    except Exception as exc:
        return JSONResponse({"status": "degraded", "mongodb": type(exc).__name__}, status_code=503)
