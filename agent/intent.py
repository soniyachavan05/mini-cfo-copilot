import re
from dateutil import parser as dtparser

_MONTH_RE = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"

# Accepts "June 2025" or YYYY-MM
_MONTH_YEAR_PATTERNS = [
    rf"(?P<name>{_MONTH_RE})\s+(?P<year>20\d\d)",
    r"(?P<year>20\d\d)[-/](?P<month>0?[1-9]|1[0-2])",
]

_MONTH_NAME_TO_NUM = {m.lower(): i for i, m in enumerate([
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"
], start=1)}


def _norm_month(text: str) -> str | None:
    t = text.strip()
    # Try natural language date parsing first
    try:
        d = dtparser.parse(t, default=dtparser.parse("2000-01-01"))
        return f"{d.year:04d}-{d.month:02d}"
    except Exception:
        pass
    # Fallback regex
    for p in _MONTH_YEAR_PATTERNS:
        m = re.search(p, t, flags=re.I)
        if not m:
            continue
        if "name" in m.groupdict():
            month_num = _MONTH_NAME_TO_NUM[m.group("name").lower()]
            year = int(m.group("year"))
            return f"{year:04d}-{month_num:02d}"
        else:
            year = int(m.group("year"))
            month = int(m.group("month"))
            return f"{year:04d}-{month:02d}"
    return None


def parse_intent(q: str) -> dict:
    """Very small rule‑based intent parser.

    Returns a dict like {"name": "revenue_vs_budget", "args": {"month": "2025-06"}}
    """
    text = q.strip().lower()

    # Revenue vs Budget
    if "revenue" in text and ("budget" in text or "vs" in text):
        month = _norm_month(q)  # accept “June 2025”, “2025-06”, etc.
        return {"name": "revenue_vs_budget", "args": {"month": month}}

    # Gross Margin Trend
    if "gross margin" in text and ("trend" in text or "last" in text):
        # default to last 3 months; allow numbers in phrasing
        n = 3
        m = re.search(r"last\s+(\d+)", text)
        if m:
            n = int(m.group(1))
        return {"name": "gross_margin_trend", "args": {"n_months": n}}

    # Opex Breakdown
    if ("opex" in text or "operating expense" in text) and ("break" in text or "by" in text or "category" in text):
        month = _norm_month(q)
        return {"name": "opex_breakdown", "args": {"month": month}}

    # EBITDA
    if "ebitda" in text:
        month = _norm_month(q)
        return {"name": "ebitda", "args": {"month": month}}

    # Cash runway
    if "cash" in text and ("runway" in text or "burn" in text):
        return {"name": "cash_runway", "args": {}}

    return {"name": "unknown", "args": {}}