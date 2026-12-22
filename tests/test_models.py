"""Optional offline smoke test using the actual model directories."""

import os
from contextlib import closing

import pytest

from finrag.search import EmbeddingEngine, Reranker
from finrag.store import Store


@pytest.mark.skipif(
    not all(os.getenv(x) for x in ("FINRAG_BGE_PATH", "FINRAG_RERANKER_PATH")),
    reason="local models not configured",
)
def test_local_models(tmp_path, make_filing):
    encoder = EmbeddingEngine(os.environ["FINRAG_BGE_PATH"])
    reranker = Reranker(os.environ["FINRAG_RERANKER_PATH"])
    question = "What was the total revenue?"
    content = '<table><tr id="sales"><td>Total revenue</td><td>245,122</td></tr></table><p>Other topics</p>'
    s = Store(tmp_path)
    before = s.publish(*make_filing(content=content), encoder)
    after = Store(tmp_path).read("MSFT", [2024])[0]
    assert after.revision == before.revision and after.vectors.shape[1] == 384
    with closing(after.index()) as index:
        output = index.retrieve(question, encoder.embed_query(question), reranker=reranker)
        assert output[0]["url"].endswith("#sales")
        assert output[0]["text"] == "Total revenue | 245,122"
