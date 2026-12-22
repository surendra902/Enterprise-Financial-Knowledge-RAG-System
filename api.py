"""Private pilot API. Only completed, validated results may leave the server."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator

from finrag.answers import answer as derive_answer
from finrag.filings import FilingError
from pipeline import FinRAG

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app):
    app.state.service = FinRAG()
    try:
        yield
    finally:
        app.state.service = None


app = FastAPI(title="FinRAG • original annual filings", version="4.0.0", lifespan=lifespan)


@app.exception_handler(FilingError)
async def refusal(request, exc):
    code = (
        404
        if str(exc) in {"missing_filing", "filing_unavailable_as_of", "unresolved_issuer"}
        else 409
    )
    if str(exc) in {
        "edgar_identity_required",
        "local_embedding_model_required",
        "reranker_unavailable",
    }:
        code = 503
    return JSONResponse(status_code=code, content={"reason": str(exc)})


@app.exception_handler(httpx.HTTPError)
async def sec_unavailable(request, exc):
    return JSONResponse(status_code=502, content={"reason": "source_unavailable"})


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


app.state.service = None
Ticker = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9.-]{0,9}$")]
Year = Annotated[int, Field(ge=2000, le=2100, strict=True)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    as_of: date | None = None


class IngestRequest(Input):
    ticker: Ticker
    year: Year = Field(validation_alias=AliasChoices("year", "fiscal_year"))


class QueryRequest(Input):
    query: str = Field(min_length=3, max_length=1500)
    ticker: Ticker | None = None
    year: Year | None = Field(None, validation_alias=AliasChoices("year", "fiscal_year"))
    fiscal_years: list[Year] | None = Field(None, min_length=2, max_length=2)

    @model_validator(mode="after")
    def single_or_pair(self):
        if self.year is not None and self.fiscal_years is not None:
            raise ValueError("Supply a year or a pair of fiscal years")
        return self


def require_reader(authorization: str = Header(default="")):
    return authorize(authorization, "FINRAG_READER_KEY")


def require_admin(authorization: str = Header(default="")):
    return authorize(authorization, "FINRAG_ADMIN_KEY")


def authorize(header: str, role: str):
    key = os.environ.get(role, "")
    if len(key) < 32 or os.environ.get("FINRAG_ADMIN_KEY") == os.environ.get("FINRAG_READER_KEY"):
        raise HTTPException(503, "Configure distinct keys of at least 32 characters")
    if not hmac.compare_digest(header.encode(), f"Bearer {key}".encode()):
        raise HTTPException(401, "Access denied", headers={"WWW-Authenticate": "Bearer"})


def service(request: Request):
    instance = request.app.state.service
    if instance is None:
        raise HTTPException(503, "Service is not ready")
    return instance


@app.get("/health")
def health():
    return {"status": "alive"}


@app.get("/ready")
def ready(request: Request):
    if not service(request).ready():
        raise HTTPException(503, "No validated snapshot")
    return {"status": "ready"}


@app.post("/ingest", dependencies=[Depends(require_admin)])
def ingest(req: IngestRequest, request: Request):
    return service(request).ingest(req.ticker.upper(), req.year, as_of=req.as_of)


class SearchRequest(IngestRequest):
    query: str = Field(min_length=3, max_length=1500)
    top_k: int = Field(6, ge=1, le=20)
    use_reranker: bool = False


@app.post("/search", dependencies=[Depends(require_reader)])
def search(req: SearchRequest, request: Request):
    return service(request).search(**req.model_dump())


def evaluate(req: QueryRequest, instance):
    result = instance.answer(req)
    if result.get("status") == "verified" and result.get("evidence"):
        # Resolve each claim against the active snapshot again immediately before release.
        # A stale version or altered amount, citation, formula or free-text answer fails closed.
        if result != derive_answer(req, instance.store):
            raise ValueError("Source verification failed")
        return result
    if result.get("status") in {"abstain", "clarify", "needs_review"}:
        return {
            "status": result["status"],
            "reason": result["reason"],
            "value": None,
            "unit": None,
            "evidence": [],
            "calculation": None,
        }
    raise ValueError("Invalid result contract")


@app.post("/query", dependencies=[Depends(require_reader)])
def query_sync(req: QueryRequest, request: Request):
    instance = service(request)
    try:
        return evaluate(req, instance)
    except Exception:
        log.exception("Query failed")
        raise HTTPException(503, "Verification unavailable") from None


@app.post("/query/stream", dependencies=[Depends(require_reader)])
def query_stream(req: QueryRequest, request: Request):
    instance = service(request)

    async def events():
        yield 'data: {"type":"progress"}\n\n'
        try:
            result = await asyncio.to_thread(evaluate, req, instance)
            yield (
                "data: "
                + json.dumps({"type": "result", "result": result}, allow_nan=False)
                + "\n\n"
            )
        except Exception:
            log.exception("Verification failed")
            yield 'data: {"type":"error","reason":"verification_unavailable"}\n\n'
        yield 'data: {"type":"done"}\n\n'

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
    )
