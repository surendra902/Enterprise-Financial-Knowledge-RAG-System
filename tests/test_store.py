from contextlib import closing
from datetime import date

import numpy as np
import pytest

from finrag.filings import FilingError
from finrag.search import HybridIndex
from finrag.store import Store


class TinyEncoder:
    version = "fixture-only"

    def embed(self, texts):
        return np.array([[float("alpha" in t), float("beta" in t), 0.1] for t in texts])

    def embed_query(self, query):
        return self.embed([query])[0]


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path)


def test_parity_replay_restart_delete_rollback(tmp_path, store, make_filing):
    encoder = TinyEncoder()
    a = make_filing(
        content='<table><tr id="anchor"><td>alpha</td><td>5</td></tr></table><p>obsolete</p>'
    )
    first = store.publish(*a, encoder)
    assert store.ready()
    assert first.revision == store.publish(*a, encoder).revision
    with closing(first.index()) as index:
        hits = index.retrieve("alpha", encoder.embed_query("alpha"))
        assert hits[0]["text"] == "alpha | 5" and hits[0]["url"].endswith("#anchor")
        assert index.sparse.get_scores(["alpha"]).max() > 0
    second = store.publish(*make_filing(content="<p>beta</p>"), encoder)
    assert second.revision != first.revision
    reopened = Store(tmp_path)
    snap = reopened.read("msft", [2024])[0]
    with closing(snap.index()) as index:
        index.verify()
        assert index.sparse.get_scores(["alpha", "obsolete"]).max() == 0
        assert index.sparse.get_scores(["beta"]).max() > 0
        hits = index.retrieve("beta", encoder.embed_query("beta"))
        assert hits[0]["text"] == "beta"
        assert not any("obsolete" in hit["text"] or "alpha" in hit["text"] for hit in hits)
    reopened.restore(first.revision)
    assert store.read("MSFT", [2024])[0].source == a[1]
    reopened.deactivate("MSFT", 2024)
    assert not store.ready()
    with pytest.raises(FilingError, match="missing_filing"):
        store.read("MSFT", [2024])


def test_fault_before_commit_rolls_back(store, make_filing, monkeypatch):
    first = store.publish(*make_filing(), TinyEncoder())
    original = store._activate

    def crash(db, rev):
        original(db, rev)
        raise RuntimeError("simulated interruption")

    monkeypatch.setattr(store, "_activate", crash)
    with pytest.raises(RuntimeError, match="interruption"):
        store.publish(*make_filing(content="<p>updated</p>"), TinyEncoder())
    assert store.read("MSFT", [2024])[0].revision == first.revision
    with store.transaction() as db:
        assert db.execute("select count(*) from versions").fetchone() == (1,)


def test_parity_gate_rejects_partial_write(store, make_filing, monkeypatch):
    first = store.publish(*make_filing(), TinyEncoder())
    verify = HybridIndex.verify

    def inconsistent(index):
        index.sparse.corpus_size -= 1
        verify(index)

    monkeypatch.setattr(HybridIndex, "verify", inconsistent)
    with pytest.raises(FilingError, match="index_mismatch"):
        store.publish(*make_filing(content="<p>update</p>"), TinyEncoder())
    assert store.read("MSFT", [2024])[0].revision == first.revision


def test_tampering_and_time_travel(store, make_filing):
    store.publish(*make_filing("ms25"), TinyEncoder())
    with pytest.raises(FilingError, match="unavailable"):
        store.read("MSFT", [2025], date(2025, 7, 1))
    with store.transaction(write=True) as db:
        db.execute("update versions set records='[]'")
    assert not store.ready()
    with pytest.raises(FilingError, match="invalid_snapshot"):
        store.read("MSFT", [2025])


def test_multiple_issuers_and_years(store, make_filing):
    for key in ("ms24", "ms25", "alphabet", "apple"):
        store.publish(*make_filing(key), TinyEncoder())
    assert store.ready()
    first, second = store.read("MSFT", [2024, 2025])
    assert first.filing.accession == "0000950170-24-087843"
    assert second.filing.accession == "0000950170-25-100235"
    assert store.read("AAPL", [2024])[0].filing.cik == "0000320193"
    assert store.read("GOOG", [2024])[0].filing.filed == "2025-02-05"
    with pytest.raises(FilingError, match="missing_filing"):
        store.read("GOOG", [2025])
