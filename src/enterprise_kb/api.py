import json
import logging
import sqlite3
import time
import uuid
from functools import lru_cache

from fastapi import FastAPI, HTTPException, Request

from enterprise_kb.llm import OllamaProvider, ProviderError
from enterprise_kb.models import QueryRequest, QueryResponse
from enterprise_kb.workflow import build_workflow

app = FastAPI(title="Enterprise Knowledge Engine", version="0.1.0")
logger = logging.getLogger("enterprise_kb")


@lru_cache
def get_workflow():
    from enterprise_kb.retrieval import RetrievalService

    return build_workflow(RetrievalService(), OllamaProvider())


@app.middleware("http")
async def request_context(request: Request, call_next):
    request.state.request_id = str(uuid.uuid4())
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    logger.info(json.dumps({"request_id": request.state.request_id, "path": request.url.path, "status": response.status_code, "latency_ms": round((time.perf_counter() - started) * 1000, 2)}))
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/query", response_model=QueryResponse)
def query(payload: QueryRequest, request: Request):
    try:
        state = get_workflow().invoke({"query": payload.query, "request_id": request.state.request_id, "trace": []})
        return state["response"]
    except ProviderError as exc:
        logger.warning("provider_error request_id=%s", request.state.request_id)
        raise HTTPException(status_code=503, detail="Model service unavailable or invalid response") from exc
    except sqlite3.Error as exc:
        logger.warning("ticket_store_error request_id=%s", request.state.request_id)
        raise HTTPException(status_code=503, detail="Ticket store unavailable") from exc
    except Exception as exc:
        logger.error("workflow_error request_id=%s error_type=%s", request.state.request_id, type(exc).__name__)
        raise HTTPException(status_code=503, detail="Retrieval or workflow unavailable") from exc
