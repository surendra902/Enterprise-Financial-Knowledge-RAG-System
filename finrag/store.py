"""Atomic per-filing publication. Original documents and vectors stay immutable."""

from __future__ import annotations

import io
import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from .filings import Filing, FilingError, digest, validate
from .search import Chunk, HybridIndex, chunks

PARSER = "sec-inline-v2"


@dataclass(frozen=True)
class Snapshot:
    revision: str
    filing: Filing
    source: bytes
    model: str
    records: list[Chunk]
    vectors: np.ndarray

    def index(self):
        return HybridIndex(self.records, self.vectors)


def version(meta, records, vectors):
    return digest((digest(meta.encode()) + digest(records.encode()) + digest(vectors)).encode())


def unpack(row):
    if not row:
        raise FilingError("missing_filing")
    revision, meta, body, records, blob = row
    info = json.loads(meta)
    filing = Filing(**info["filing"])
    validate(filing, body)
    if info["parser"] != PARSER or version(meta, records, blob) != revision:
        raise FilingError("invalid_snapshot")
    items = [Chunk(**r) for r in json.loads(records)]
    vectors = np.load(io.BytesIO(blob), allow_pickle=False)
    if not items or len(items) != len(vectors):
        raise FilingError("invalid_snapshot")
    return Snapshot(revision, filing, body, info["model"], items, vectors)


class Store:
    def __init__(self, directory):
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "filings.sqlite3"
        with self.transaction(write=True) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS versions (revision TEXT PRIMARY KEY, meta TEXT NOT NULL, source BLOB NOT NULL, records TEXT NOT NULL, vectors BLOB NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS active (ticker TEXT, year INTEGER,revision TEXT NOT NULL REFERENCES versions(revision), PRIMARY KEY(ticker,year))"
            )

    @contextmanager
    def transaction(self, write=False):
        with closing(sqlite3.connect(self.path, timeout=20)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def publish(self, filing, body, encoder):
        validate(filing, body)
        meta = json.dumps(
            {"parser": PARSER, "model": encoder.version, "filing": asdict(filing)}, sort_keys=True
        )
        with self.transaction() as db:
            current = self.current(db, filing.ticker, filing.fiscal_year)
            if current and current[1] == meta:
                result = unpack(current)
                with closing(result.index()):
                    return result
        items = chunks(filing, body)
        records = json.dumps([asdict(c) for c in items], sort_keys=True)
        buffer = io.BytesIO()
        np.save(
            buffer,
            np.asarray(encoder.embed([c.text for c in items]), dtype=np.float32),
            allow_pickle=False,
        )
        blob = buffer.getvalue()
        revision = version(meta, records, blob)
        prepared = unpack((revision, meta, body, records, blob))
        with closing(prepared.index()):
            pass
        with self.transaction(write=True) as db:
            old = self.current(db, filing.ticker, filing.fiscal_year)
            if old and old[0] == revision:
                return unpack(old)
            if (old and old[0]) != (current and current[0]):
                raise FilingError("concurrent_ingestion")
            if old:
                previous = json.loads(old[1])["filing"]
                if (previous["cik"], previous["accession"]) != (filing.cik, filing.accession):
                    raise FilingError("conflicting_originals")
            db.execute(
                "INSERT OR IGNORE INTO versions VALUES (?,?,?,?,?)",
                (revision, meta, body, records, blob),
            )
            return self._activate(db, revision)

    @staticmethod
    def current(db, ticker, year):
        return db.execute(
            "SELECT v.* FROM active a JOIN versions v USING(revision) WHERE a.ticker=? AND a.year=?",
            (ticker, year),
        ).fetchone()

    @staticmethod
    def _activate(db, revision):
        snap = unpack(db.execute("SELECT * FROM versions WHERE revision=?", (revision,)).fetchone())
        f = snap.filing
        db.execute(
            "INSERT OR REPLACE INTO active VALUES (?,?,?)", (f.ticker, f.fiscal_year, revision)
        )
        return snap

    def restore(self, revision):
        with self.transaction(write=True) as db:
            snap = self._activate(db, revision)
            with closing(snap.index()):
                return snap

    def deactivate(self, ticker, year):
        with self.transaction(write=True) as db:
            db.execute("DELETE FROM active WHERE ticker=? AND year=?", (ticker.upper(), year))

    def read(self, ticker, years, as_of=None):
        # A multi-period calculation uses a single read transaction.
        with self.transaction() as db:
            results = []
            for year in years:
                snap = unpack(self.current(db, ticker.upper(), year))
                if (snap.filing.ticker, snap.filing.fiscal_year) != (ticker.upper(), year):
                    raise FilingError("manifest_mismatch")
                if not snap.filing.available(as_of):
                    raise FilingError("filing_unavailable_as_of")
                results.append(snap)
            if len({s.filing.cik for s in results}) != 1:
                raise FilingError("issuer_mismatch")
            return results

    def ready(self):
        try:
            with self.transaction() as db:
                keys = db.execute("SELECT ticker,year FROM active").fetchall()
                for ticker, year in keys:
                    f = unpack(self.current(db, ticker, year)).filing
                    if (f.ticker, f.fiscal_year) != (ticker, year):
                        return False
                return bool(keys)
        except (ValueError, sqlite3.Error, KeyError, TypeError):
            return False
