"""Two read-only search views of the same verified filing. No model downloads."""

from __future__ import annotations

import re
import uuid
from collections import Counter
from dataclasses import asdict, dataclass
from functools import cached_property
from pathlib import Path
from urllib.parse import quote

import numpy as np
from qdrant_client import QdrantClient, models
from rank_bm25 import BM25Okapi

from .filings import Filing, FilingError, digest, hidden, locator, text, tree


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    text: str
    section: str
    locator: str
    url: str
    is_table: bool
    link_scope: str


def chunks(filing: Filing, body: bytes):
    root = tree(body)
    # Preserve the original DOM so every XPath resolves against the actual response.
    counts = Counter(n.get("id") for n in root.iter() if n.get("id"))

    def anchor_id(node):
        ident = node.get("id")
        if ident and counts[ident] == 1 and not hidden(node):
            return ident
        return None

    section_anchor = None
    section = "Cover"
    parts = []
    for el in root.iter("h1", "h2", "h3", "h4", "p", "div", "tr", "li"):
        if hidden(el):
            continue
        own = anchor_id(el)
        if (
            own
            and el.tag in {"p", "div", "h1", "h2", "h3", "h4"}
            and next(el.iterancestors("tr"), None) is None
        ):
            section_anchor = own
        row = el.tag == "tr"
        if not row and any(a.tag in ("tr", "p", "li") for a in el.iterancestors()):
            continue
        if el.tag == "div" and el.find(".//div") is not None:
            continue
        if (
            el.tag == "div"
            and next(el.iterdescendants("p", "table", "h1", "h2", "h3", "h4", "li"), None)
            is not None
        ):
            continue
        if row:
            cells = [text(c) for c in el.iterchildren("td", "th")]
            value = " | ".join(c for c in cells if c)
        else:
            value = text(el)
        if not tokens(value):
            continue
        if not row and len(value) < 150 and re.match(r"^item\s+\d+[a-z]?\b", value, re.I):
            section = value
        path = locator(el)
        anchor = own or next((ident for n in el.iterdescendants() if (ident := anchor_id(n))), None)
        scope = "block"
        if not anchor:
            anchor = next((ident for a in el.iterancestors() if (ident := anchor_id(a))), None)
            scope = "container"
        if not anchor:
            anchor = section_anchor
            scope = "section" if anchor else "document"
        link = filing.url + ("#" + quote(anchor, safe="") if anchor else "")
        # Keep rows intact. Only split long narrative blocks.
        words = value.split()
        starts = [0] if row else range(0, len(words), 192)
        for start in starts:
            chunk_text = value if row else " ".join(words[start : start + 224])
            location = f"{path}@{start}"
            chunk_id = digest(
                f"{filing.accession}/{filing.sha256}/{location}/{chunk_text}".encode()
            )
            parts.append(Chunk(chunk_id, chunk_text, section, location, link, row, scope))
            if row or start + 224 >= len(words):
                break
    if not parts:
        raise FilingError("no_searchable_content")
    return parts


class EmbeddingEngine:
    def __init__(self, path: str):
        self.path = Path(path) if path else None

    @cached_property
    def version(self):
        if not self.path or not (self.path / "model.safetensors").is_file():
            raise FilingError("local_embedding_model_required")
        files = sorted(
            p for p in self.path.rglob("*") if p.suffix in {".json", ".safetensors", ".txt"}
        )
        return digest(
            "".join(str(p.relative_to(self.path)) + digest(p.read_bytes()) for p in files).encode()
        )

    @cached_property
    def model(self):
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(str(self.path), device="cpu", local_files_only=True)

    def embed(self, texts):
        return self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)

    def embed_query(self, question):
        return self.embed(["Represent this sentence for searching relevant passages: " + question])[
            0
        ]


class Reranker:
    def __init__(self, path):
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(path, device="cpu", max_length=512, local_files_only=True)

    def rank(self, query, candidates):
        pairs = [(query, c.text) for c in candidates]
        scores = self.model.predict(pairs, batch_size=16, show_progress_bar=False)
        return sorted(zip(candidates, map(float, scores), strict=True), key=lambda pair: -pair[1])


def tokens(value):
    return re.findall(r"\w+", value.lower())


class HybridIndex:
    """Qdrant and BM25 live only for the lifetime of one immutable snapshot."""

    def __init__(self, records, vectors):
        self.records = records
        if len(records) != len(vectors) or not records or vectors.ndim != 2 or not vectors.shape[1]:
            raise FilingError("inconsistent_record_count")
        if not np.isfinite(vectors).all() or np.any(np.linalg.norm(vectors, axis=1) == 0):
            raise FilingError("invalid_embedding")
        self.sparse = BM25Okapi([tokens(c.text) for c in records])
        self.client = QdrantClient(":memory:")
        try:
            self.client.create_collection(
                "chunks",
                vectors_config=models.VectorParams(
                    size=vectors.shape[1], distance=models.Distance.COSINE
                ),
            )
            for i in range(0, len(records), 256):
                points = [
                    models.PointStruct(
                        id=str(uuid.UUID(c.chunk_id[:32])), vector=v.tolist(), payload=asdict(c)
                    )
                    for c, v in zip(records[i : i + 256], vectors[i : i + 256], strict=True)
                ]
                self.client.upsert("chunks", points=points)
            self.verify()
        except Exception:
            self.close()
            raise

    def close(self):
        self.client.close()

    def verify(self):
        expected = {c.chunk_id: asdict(c) for c in self.records}
        if len(expected) != len(self.records) or self.sparse.corpus_size != len(expected):
            raise FilingError("index_mismatch")
        if any(
            Counter(tokens(c.text)) != self.sparse.doc_freqs[i] for i, c in enumerate(self.records)
        ):
            raise FilingError("index_mismatch")
        found = {}
        offset = None
        while True:
            points, offset = self.client.scroll(
                "chunks", limit=256, offset=offset, with_payload=True
            )
            found.update({p.payload["chunk_id"]: p.payload for p in points})
            if offset is None:
                break
        if expected != found:
            raise FilingError("index_mismatch")

    def retrieve(self, query, vector, limit=6, reranker=None):
        count = max(18, limit * 3)
        dense = self.client.query_points(
            "chunks", query=np.asarray(vector).tolist(), limit=count
        ).points
        scores = self.sparse.get_scores(tokens(query))
        sparse = [
            self.records[i].chunk_id
            for i in np.argsort(-scores, kind="stable")[:count]
            if scores[i] > 0
        ]
        rrf = {}
        for ranking in ([p.payload["chunk_id"] for p in dense], sparse):
            for pos, ident in enumerate(ranking, 1):
                rrf[ident] = rrf.get(ident, 0) + 1 / (60 + pos)
        lookup = {c.chunk_id: c for c in self.records}
        ranked = [(lookup[k], rrf[k]) for k in sorted(rrf, key=rrf.get, reverse=True)[:count]]
        if reranker and ranked:
            ranked = reranker.rank(query, [c for c, _ in ranked])
        return [{**asdict(c), "score": s} for c, s in ranked[:limit]]
