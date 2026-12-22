"""Synthetic inline-XBRL fragments with transcribed numbers. No answer-key dependency.

Amounts are from the original Item 8 tables linked in the acceptance contract.
Dates for mock requests, XML IDs, markup and context identifiers are synthetic.
"""

from conftest import SOURCES

MS_ROWS = [
    ("RevenueFromContractWithCustomerExcludingAssessedTax", "Total revenue", "245,122", "281,724"),
    ("CostOfGoodsAndServicesSold", "Total cost of revenue", "74,114", "87,831"),
    ("OperatingIncomeLoss", "Operating income", "109,433", "128,528"),
    ("NetIncomeLoss", "Net income", "88,136", "101,832"),
    ("EarningsPerShareBasic", "Basic", "11.86", "13.70"),
    ("EarningsPerShareDiluted", "Diluted", "11.80", "13.64"),
    ("Assets", "Total assets", "512,163", "619,003"),
    (
        "NetCashProvidedByUsedInOperatingActivities",
        "Net cash from operations",
        "118,548",
        "136,162",
    ),
    (
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "Additions to property and equipment",
        "44,477",
        "64,551",
    ),
]


def annual(key):
    ticker, cik, year, end, *_ = SOURCES[key]
    start = {
        "ms24": "2023-07-01",
        "ms25": "2024-07-01",
        "apple": "2023-10-01",
        "alphabet": "2024-01-01",
    }[key]
    xml = ""
    for name, period in [
        (
            "duration",
            f"<xbrli:startDate>{start}</xbrli:startDate><xbrli:endDate>{end}</xbrli:endDate>",
        ),
        ("instant", f"<xbrli:instant>{end}</xbrli:instant>"),
        (
            "prior",
            "<xbrli:startDate>2022-07-01</xbrli:startDate><xbrli:endDate>2023-06-30</xbrli:endDate>",
        ),
    ]:
        xml += f'<xbrli:context id="{name}"><xbrli:entity><xbrli:identifier>{cik}</xbrli:identifier></xbrli:entity><xbrli:period>{period}</xbrli:period></xbrli:context>'
    xml += '<xbrli:unit id="cash"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>'
    xml += '<xbrli:unit id="perShare"><xbrli:divide><xbrli:unitNumerator><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unitNumerator><xbrli:unitDenominator><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unitDenominator></xbrli:divide></xbrli:unit>'
    xml = f"<ix:header><ix:resources>{xml}</ix:resources></ix:header>"
    rows = MS_ROWS
    headings = ["Income statements", "Balance sheets", "Cash flows statements"]
    if key == "apple":
        headings[0] = "Consolidated statements of operations"
        rows = [
            (
                "RevenueFromContractWithCustomerExcludingAssessedTax",
                "Total net sales",
                "391,035",
                "",
            )
        ]
    if key == "alphabet":
        headings[0] = "Consolidated statements of income"
        rows = [("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "350,018", "")]
    for heading, group in zip(headings, [rows[:6], rows[6:7], rows[7:]], strict=True):
        if not group:
            continue
        xml += f"<h3>{heading}</h3><table><tr><th>In millions, except per share</th><th>{year}</th><th>2023</th></tr>"
        for concept, label, v1, v2 in group:
            value = v1 if year == 2024 else v2
            eps = concept.startswith("EarningsPerShare")
            unit, scale = ("perShare", 0) if eps else ("cash", 6)
            context = "instant" if concept == "Assets" else "duration"
            if label == "Basic":
                xml += "<tr><td>Earnings per share:</td></tr>"
            num = f'<ix:nonFraction id="fact-{concept}" name="us-gaap:{concept}" contextRef="{context}" unitRef="{unit}" scale="{scale}" format="ixt:num-dot-decimal">{value}</ix:nonFraction>'
            if concept.startswith("Payments"):
                num = f"({num})"
            xml += f'<tr><td>{label}</td><td>{num}</td><td><ix:nonFraction name="us-gaap:{concept}" contextRef="prior" unitRef="{unit}" scale="{scale}">7</ix:nonFraction></td></tr>'
        xml += "</table>"
    return xml
