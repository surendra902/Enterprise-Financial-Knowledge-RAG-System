"""Ingest the four reviewed originals via the authenticated application. Requires EDGAR_IDENTITY."""

import asyncio
import json
import os
import secrets
from pathlib import Path

import httpx

from api import app

HERE = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def setup():
    os.environ.setdefault("FINRAG_DATA_DIR", ".finrag/originals")
    headers = {}
    for role in ["ADMIN", "READER"]:
        key = secrets.token_urlsafe(32)
        os.environ["FINRAG_" + role + "_KEY"] = key
        headers[role] = {"Authorization": "Bearer " + key}
    return headers


async def ingest():
    headers = setup()
    sources = json.loads((HERE / "sec_evidence.json").read_text(encoding="utf8"))["documents"]
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ) as client,
    ):
        for key, source in sources.items():
            print(f"{key} fetching and indexing", flush=True)
            request = {"ticker": source["issuer"], "year": source["fy"]}
            result = await client.post("/ingest", json=request, headers=headers["ADMIN"])
            if result.status_code != 200:
                raise RuntimeError(f"{key} failed: {result.status_code} {result.text[:150]}")
            data = result.json()
            filing = data["filing"]
            for field, original in {
                "accession": "accession",
                "report_end": "period_end",
                "cik": "cik",
                "filed": "filed",
                "url": "url",
                "ticker": "issuer",
                "fiscal_year": "fy",
            }.items():
                require(filing[field] == source[original], f"{key} {field}")
            require(filing["form"] == "10-K", f"{key} form")
            print(key, data["chunks_indexed"], "chunks", filing["sha256"], flush=True)
        require((await client.get("/ready")).status_code == 200, "readiness failed")


if __name__ == "__main__":
    asyncio.run(ingest())
