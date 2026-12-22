"""Evaluation helpers. Use independently labelled evidence and complete numerical claims."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Claim:
    cik: str
    accession: str
    metric: str
    period_end: str
    unit: str
    value: Decimal

    def __post_init__(self):
        if not self.value.is_finite() or not all(
            (self.cik, self.accession, self.metric, self.period_end, self.unit)
        ):
            raise ValueError("Incomplete financial claim")


class NumericUtils:
    """Literal-only comparison for diagnostics. Production scoring uses a Claim."""

    _literal = re.compile(
        r"(?P<sign>-?)\s*(?P<currency>[$€£]?)\s*(?P<number>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)"
        r"\s*(?P<scale>%|billion|million|thousand|trillion|[kmbt])?",
        re.I,
    )
    _powers = {
        "": 0,
        "%": -2,
        "b": 9,
        "billion": 9,
        "m": 6,
        "million": 6,
        "k": 3,
        "thousand": 3,
        "t": 12,
        "trillion": 12,
    }

    @classmethod
    def _parse(cls, raw):
        s = raw.strip().casefold()
        negative = s.startswith("(") and s.endswith(")")
        match = cls._literal.fullmatch(s[1:-1].strip() if negative else s)
        if not match or (negative and match["sign"]):
            return None
        scale = match["scale"] or ""
        if scale == "%" and match["currency"]:
            return None
        digits = match["number"].replace(",", "")
        if len(digits) > 26:
            return None
        n = Decimal(digits).scaleb(cls._powers[scale])
        return (-n if negative or match["sign"] else n, match["currency"], scale == "%")

    @classmethod
    def extract(cls, raw):
        result = cls._parse(raw)
        return result[0] if result else None

    @classmethod
    def match(cls, pred, ref):
        expected = cls._parse(ref)
        return expected is not None and cls._parse(pred) == expected


class RetrievalEvaluator:
    @staticmethod
    def compute_all(retrieved, relevant_ids, k=6):
        if not relevant_ids or k < 1:
            raise ValueError(
                "Supply independent labels and a positive k. Score abstention separately."
            )
        gold = set(relevant_ids)
        ids = [hit["chunk_id"] if isinstance(hit, dict) else hit.chunk_id for hit in retrieved]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate retrieval IDs")
        positions = [i for i, ident in enumerate(ids, 1) if ident in gold]
        top = [pos for pos in positions if pos <= k]
        dcg = sum(1 / math.log2(pos + 1) for pos in top)
        ideal = sum(1 / math.log2(pos + 1) for pos in range(1, min(k, len(gold)) + 1))
        return {
            f"recall@{k}": len(top) / len(gold),
            f"precision@{k}": len(top) / k,
            "mrr": 1 / positions[0] if positions else 0.0,
            f"hit_rate@{k}": float(bool(top)),
            f"ndcg@{k}": dcg / ideal,
        }

    @classmethod
    def recall_at_k(cls, retrieved, relevant_ids, k):
        return cls.compute_all(retrieved, relevant_ids, k)[f"recall@{k}"]
