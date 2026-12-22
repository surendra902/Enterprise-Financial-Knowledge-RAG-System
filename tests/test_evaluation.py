from dataclasses import replace
from decimal import Decimal

import pytest

from utils import Claim, NumericUtils, RetrievalEvaluator


@pytest.mark.parametrize(
    "pred,ref",
    [
        ("FY2024 revenue was $1 billion", "FY2024 revenue was $245 billion"),
        ("1000", "999"),
        ("-15", "15"),
        ("($1,234)", "$1,234"),
        ("1.5", "15"),
        ("$100", "€100"),
        ("15%", "0.15"),
        ("0", ""),
        ("$245,122 million", "245122"),
    ],
)
def test_no_false_exact_match(pred, ref):
    assert not NumericUtils.match(pred, ref)


def test_literal_and_claims():
    assert NumericUtils.match("$245,122 million", "$245.122 billion")
    assert NumericUtils.extract("($3.5 billion)") == Decimal("-3500000000")
    assert NumericUtils.extract("FY2024 $3.5 billion") is None
    x = Claim(
        "0000789019",
        "0000950170-24-087843",
        "revenue",
        "2024-06-30",
        "USD millions",
        Decimal("245122"),
    )
    assert x != replace(x, metric="cost_of_revenue")
    assert x != replace(x, unit="USD/share")
    assert x != replace(x, period_end="2025-06-30")


def test_recall_denominator_is_independent():
    retrieved = [{"chunk_id": "A"}]
    assert RetrievalEvaluator.recall_at_k(retrieved, {"A", "B"}, 6) == 0.5
    with pytest.raises(ValueError):
        RetrievalEvaluator.compute_all(retrieved, set())
    with pytest.raises(ValueError):
        RetrievalEvaluator.compute_all(retrieved * 2, {"A", "B"})
