"""SEC observations are a frozen review record. The service never consumes them."""

from fractions import Fraction

import pytest

from verification.check_financial_evidence import check_review, load_inputs, main, verify


def test_financial_review():
    main()


def test_recalculate_with_exact_fractions():
    rows, growth, cash = verify(*load_inputs())

    def raw(key):
        text = rows[key]["As printed"].replace(",", "")
        return -int(text[1:-1]) if text.startswith("(") else int(text)

    # Independent positive half-up rounding via integer division.
    ratio = Fraction(raw("M25_revenue"), raw("M24_revenue")) - 1
    assert int(ratio * 10000 + Fraction(1, 2)) == growth * 100
    assert raw("M25_ppe") < 0
    assert raw("M25_cfo") + raw("M25_ppe") == cash


@pytest.mark.parametrize(
    "path,bad",
    [
        ("M24.accession", "0000950170-25-100235"),
        ("M25.facts.ppe.printed", "64,551"),
        ("M24.facts.eps_basic.unit", "USD millions"),
        ("M25.facts.assets.period_type", "annual"),
        ("M25.facts.net_income.rendered", "88,136"),
        ("M24.auxiliary.investing_other", -1309),  # financing row has the same label
        ("A24.facts.revenue.printed", "383,285"),
        ("G24.primary_column", 1),
        ("G24.auxiliary.hedging", 0),
    ],
)
def test_reject_changed_observation(path, bad):
    sec, contract, responses = load_inputs()
    target = sec["documents"]
    *keys, field = path.split(".")
    for key in keys:
        target = target[key]
    target[field] = bad
    with pytest.raises(ValueError):
        verify(sec, contract, responses)


@pytest.mark.parametrize(
    "case,field,bad",
    [
        ("YOY", "evidence", ["M24_revenue", "M25_revenue"]),
        ("YOY", "value", "14.94"),
        ("FCF", "calculation", "first - second"),
        ("FCF", "value", "200713"),
    ],
)
def test_reject_matching_errors_in_key_and_response(case, field, bad):
    sec, contract, responses = load_inputs()
    for items, column in ((contract["cases"], "expected"), (responses, "actual")):
        next(item for item in items if item["id"] == case)[column][field] = bad
    with pytest.raises(ValueError, match=case):
        verify(sec, contract, responses)


def test_reject_missing_or_repeated_rows():
    rows, _, _ = verify(*load_inputs())
    review = list(rows.values())
    with pytest.raises(ValueError, match="review IDs"):
        check_review(rows, review[1:])
    with pytest.raises(ValueError, match="duplicate"):
        check_review(rows, review + review[:1])
