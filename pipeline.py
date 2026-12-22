"""Private FinRAG pilot. Source search is separate from verified answers."""

from __future__ import annotations

import os
from contextlib import closing
from functools import cached_property

from finrag.answers import answer
from finrag.filings import FilingError, SECIngester
from finrag.search import EmbeddingEngine, Reranker
from finrag.store import Store


class FinRAG:
    def __init__(self, directory=None, *, ingester=None, encoder=None):
        self.store = Store(directory or os.getenv("FINRAG_DATA_DIR", ".finrag"))
        self.ingester = ingester or SECIngester()
        self.encoder = encoder or EmbeddingEngine(os.getenv("FINRAG_BGE_PATH", ""))

    @cached_property
    def reranker(self):
        path = os.getenv("FINRAG_RERANKER_PATH")
        return Reranker(path) if path else None

    def ready(self):
        return self.store.ready()

    def ingest(self, ticker, year, as_of=None):
        filing, body = self.ingester.download(ticker.upper(), year, as_of=as_of)
        if (filing.ticker, filing.fiscal_year) != (ticker.upper(), year):
            raise FilingError("selection_mismatch")
        if not filing.available(as_of):
            raise FilingError("filing_unavailable_as_of")
        snap = self.store.publish(filing, body, self.encoder)
        return {
            "status": "ok",
            "filing": filing.metadata(),
            "revision": snap.revision,
            "chunks_indexed": len(snap.records),
        }

    def search(self, query, ticker, year, *, as_of=None, top_k=6, use_reranker=False):
        (snap,) = self.store.read(ticker, [year], as_of)
        if snap.model != self.encoder.version:
            raise FilingError("reindex_required")
        reranker = self.reranker if use_reranker else None
        if use_reranker and reranker is None:
            raise FilingError("reranker_unavailable")
        with closing(snap.index()) as index:
            hits = index.retrieve(query, self.encoder.embed_query(query), top_k, reranker)
        return {
            "status": "search_results",
            "filing": snap.filing.metadata(),
            "revision": snap.revision,
            "chunks": hits,
        }

    def answer(self, request):
        return answer(request, self.store)
