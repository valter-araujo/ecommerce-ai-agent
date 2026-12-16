# API image: FastAPI + (next step) the LangGraph agent.
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt requirements.lock ./
RUN pip install --no-cache-dir -r requirements.txt -c requirements.lock

COPY copilot ./copilot
COPY data ./data

# Run as a non-root user with a fixed id: the secret files on the host must be
# readable by uid 1000 (Compose mounts them as they are, mode 600).
RUN useradd --create-home --uid 1000 appuser
USER appuser

EXPOSE 8000
CMD ["uvicorn", "copilot.api:app", "--host", "0.0.0.0", "--port", "8000"]
