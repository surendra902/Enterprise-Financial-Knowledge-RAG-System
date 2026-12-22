"""Offline full replay against a second live source capture and the checked-in contract."""

import asyncio
import json
from dataclasses import asdict
from datetime import datetime, timezone

import httpx

from api import app

from .check_financial_evidence import load_inputs, verify
from .fetch_sources import DATA
from .ingest_originals import require, setup
from .inspect_sources import Original


async def replay():
    headers = setup()["READER"]
    sec, contract, _ = load_inputs()
    docs = sec["documents"]
    originals = {}
    results = []
    report = {
        "checked_utc": datetime.now(timezone.utc).isoformat(),
        "documents": {},
        "facts": {},
        "calculations": {},
    }
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost", headers=headers
        ) as client,
    ):
        require((await client.get("/ready")).status_code == 200, "not ready after restart")
        for key, doc in docs.items():
            ticker, year = doc["issuer"], doc["fy"]
            (snap,) = app.state.service.store.read(ticker, [year])
            require(
                snap.filing.url == doc["url"] and snap.filing.filed == doc["filed"],
                "source identity",
            )
            originals[key] = Original(doc, snap)
            recs = {r.chunk_id: r for r in snap.records}
            require(len(recs) == len(snap.records) > 0, "unique search records")
            for rerank in (False, True):
                response = await client.post(
                    "/search",
                    json={
                        "query": "Total revenue and net sales",
                        "year": year,
                        "ticker": ticker,
                        "use_reranker": rerank,
                        "top_k": 3,
                    },
                )
                response.raise_for_status()
                data = response.json()
                require(
                    data["revision"] == snap.revision and len(data["chunks"]) == 3, "search result"
                )
                for hit in data["chunks"]:
                    hit.pop("score")
                    require(hit == asdict(recs[hit["chunk_id"]]), "search citation")
            report["documents"][key] = {
                "url": snap.filing.url,
                "accepted_utc": snap.filing.accepted,
                "sha256": snap.filing.sha256,
                "revision": snap.revision,
                "chunks": len(snap.records),
                "bytes": len(snap.source),
                "document_ids": len(originals[key].xml_ids),
                "source_pages": 3 + len(doc["reports"]),
                **originals[key].search,
            }
            print(key, "Original, search, reranker and all locators passed", flush=True)
        uses = 0
        for case in contract["cases"]:
            key = case["id"]
            response = await client.post("/query", json=case["input"])
            response.raise_for_status()
            answer = response.json()
            stream = await client.post("/query/stream", json=case["input"])
            stream.raise_for_status()
            events = [
                json.loads(line[6:])
                for line in stream.text.splitlines()
                if line.startswith("data: ")
            ]
            require(
                events
                == [{"type": "progress"}, {"type": "result", "result": answer}, {"type": "done"}],
                key + " SSE",
            )
            expected = case["expected"]
            items = answer.pop("evidence")
            refs = expected["evidence"]
            require(len(items) == len(refs), key + " evidence count")
            for pos, (fid, item) in enumerate(zip(refs, items, strict=True), 1):
                fact = contract["facts"][fid]
                metric = fid.split("_", 1)[1]
                observed = originals[fact["document"]].check(item, fact, metric)
                require(report["facts"].setdefault(fid, observed) == observed, "operand drift")
                require(f"[{pos}]" in answer["answer"], "missing reference")
                uses += 1
            if refs:
                require(answer["value"] in answer.pop("answer"), "missing amount")
                answer.pop("metric")
            answer["evidence"] = refs
            require(answer == expected, f"{key} answer mismatch")
            if key in {"FCF", "YOY"}:
                report["calculations"][key] = answer
            results.append({"id": key, "actual": answer})
            print(key, answer["status"], flush=True)
    verify(sec, contract, results)
    require(len(report["facts"]) == 20 and uses == 24 and len(results) == 28, "coverage")
    report.update(cases=len(results), citation_occurrences=uses)
    (DATA / "original-responses.json").write_text(json.dumps(results, indent=2), encoding="utf8")
    (DATA / "audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print("All original-document checks passed", flush=True)


if __name__ == "__main__":
    asyncio.run(replay())
