"""Plain-language descriptions of DQC cases for the dashboard. Pure functions: no files, no state.

Turns codes into words a reader can follow: rule types, flags, line-item names, the statement a
case sits in, the parts a total is built from, and a one-sentence summary of what went wrong.
"""
import re

import pandas as pd

RULE_NAMES = {
    15: "Should never be negative",
    117: "Total ≠ its breakdown",
    126: "Total ≠ its line items",
}
RULE_SHORT = {t: f"{name} ({t})" for t, name in RULE_NAMES.items()}
RULE_HELP = {
    15: "Some items can only be positive, like money paid for equipment, a share count or a rate. "
        "DQC rule 15 fires when one of them is reported as a negative number. There is only one number, "
        "so there is no 'parts add up to' value and no gap.",
    117: "A total split by a category (by product, segment or region) should equal the sum of its pieces. "
         "DQC rule 117 fires when, for example, total revenue is not equal to revenue by product line added up.",
    126: "A line on a financial statement should equal the lines listed under it. DQC rule 126 fires when, "
         "for example, 'Net cash from operating activities' is not equal to the operating items added up.",
}

FLAG_NAMES = {
    "sign_flip": "Sign flip",
    "period_after_filing": "Period ends after filing date",
    "non_usd": "Not in US dollars",
    "non_us_gaap_prefix": "Company-specific line item",
    "large_gap": "Large gap",
}
FLAG_HELP = {
    "sign_flip": "The reported total and what its parts add up to are the same amount with opposite signs "
                 "(e.g. reported +707,500, parts add up to −707,500). Usually one number was entered with "
                 "the wrong plus or minus sign.",
    "period_after_filing": "The period of the number ends after the date the report was filed, "
                           "which should not normally happen.",
    "non_usd": "The number is in shares, barrels, a ratio or another unit, not dollars.",
    "non_us_gaap_prefix": "The company used its own custom line item instead of a standard one (US GAAP or "
                          "the SEC's srt taxonomy), so it is harder to compare and check.",
    "large_gap": "The reported total is far from what its parts add up to: the gap is at or above the "
                 "threshold, or the total was reported as 0 while its parts are not.",
}

GLOSSARY = [
    ("Case", "One DQC rule that fired on one company report. 362 in total."),
    ("Reported value", "The number the company put in its report."),
    ("Parts add up to", "What the parts listed under that number add up to. Only the two 'add up' checks "
                        "(Total ≠ its breakdown, Total ≠ its line items) have it."),
    ("Gap", "How far the reported value is from what the parts add up to, shown as a positive amount "
            "in US dollars."),
    ("Gap %", "The gap as a share of the reported value. 100% means the error is as big as the number itself. "
              "Not possible when the reported value is 0."),
    ("Warning sign", "Something about an error that makes it worth a person's look first. There are five, below. "
                     "Each one adds one point in the Review Queue."),
    *[(FLAG_NAMES[k], FLAG_HELP[k]) for k in FLAG_NAMES],
    ("Review priority", "An error's place in the Review Queue: more warning signs first, then the bigger gap %, "
                        "then the newer filing."),
]

_P117 = re.compile(r"^\s*(\S+)\s*-->\s*([-\d,\.]+)\s*-->", re.M)
_P126 = re.compile(r"^\s*([+-])\s+(\S+)\s+([-\d,\.]+)\s*$", re.M)
_STATEMENT = re.compile(r"[Ss]tatement\s+\S+\s+-\s+[^-\n]+?\s+-\s+(.+?)(?:\s+the concept|\s+includes|\s*\n|$)")


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def parts(detail: str, rule_type: int) -> list:
    """The pieces a total is built from, as listed in the DQC message.

    Rule 117: [{"name", "value", "sign": +1}] for each member; rule 126: each child with its
    calculation weight (+1 adds, -1 subtracts). Rule 15 has none. They sum to calculated_value.
    """
    detail = str(detail)
    if rule_type == 117:
        return [{"name": n, "value": _num(v), "sign": 1} for n, v in _P117.findall(detail)]
    if rule_type == 126:
        return [{"name": n, "value": _num(v), "sign": 1 if w == "+" else -1} for w, n, v in _P126.findall(detail)]
    return []


def statement_name(detail: str) -> str:
    """The statement title the DQC message names, e.g. 'Consolidated Statements of Cash Flows'."""
    m = _STATEMENT.search(str(detail))
    return m.group(1).strip().rstrip(".") if m else ""


def statement_kind(title: str) -> str:
    t = title.lower()
    if "cash flow" in t:
        return "Cash flow statement"
    if "balance sheet" in t or "financial condition" in t or "financial position" in t:
        return "Balance sheet"
    if any(k in t for k in ("income", "operations", "earnings", "loss", "profit")):
        return "Income statement"
    if "equity" in t:
        return "Equity statement"
    return "Other" if t else ""


def humanize(name: str) -> str:
    """Fallback label from a CamelCase concept name: 'NetCashProvidedByUsedInOperatingActivities'
    -> 'Net cash provided by (used in) operating activities'."""
    s = re.sub(r"Member$", "", str(name))
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", s)
    s = s.replace("Provided By Used In", "Provided By (Used In)").replace("Increase Decrease", "Increase (Decrease)")
    words = s.split()
    return " ".join([words[0]] + [w if w.isupper() and len(w) > 1 else w.lower() for w in words[1:]]) if words else ""


def label_for(name: str, folder: str, labels: dict) -> str:
    """The filing's own label for a concept if known, else a readable version of its name."""
    return labels.get((folder, name)) or humanize(name)


def fmt_money(x, unit: str = "USD") -> str:
    if x is None or pd.isna(x):
        return "—"
    sign = "−" if x < 0 else ""
    v = abs(x)
    if unit != "USD":
        return f"{sign}{v:,.0f} {unit}" if float(v).is_integer() else f"{sign}{v:,.4g} {unit}"
    for div, suf in ((1e9, "B"), (1e6, "M")):
        if v >= div:
            return f"{sign}${v / div:,.1f}{suf}"
    return f"{sign}${v:,.0f}"


def summary(row, item: str) -> str:
    """One sentence on what went wrong, in plain words."""
    t, unit = row["assertion.type"], row["unit"]
    rep, calc = row["reported_value"], row["calculated_value"]
    if t == 15:
        return (f"{item} was reported as {fmt_money(rep, unit)}, but this item should never be negative.")
    what = "its breakdown adds up" if t == 117 else "the lines under it add up"
    s = f"{item} was reported as {fmt_money(rep, unit)}, but {what} to {fmt_money(calc, unit)}"
    if bool(row.get("sign_flip")):
        return s + ": the same amount with the opposite sign (a sign flip)."
    if pd.notna(rep) and pd.notna(calc):
        return s + f", a gap of {fmt_money(abs(rep - calc), unit)}."
    return s + "."


def add_readable(df: pd.DataFrame, labels: dict) -> pd.DataFrame:
    """Copy of df with plain-language columns: problem, item, statement, statement_kind, summary."""
    out = df.copy()
    out["problem"] = out["assertion.type"].map(RULE_NAMES)
    out["item"] = [label_for(c, f, labels) for c, f in zip(out["concept"], out["folder_name"])]
    out["statement"] = out["assertion.detail"].map(statement_name)
    out["statement_kind"] = out["statement"].map(statement_kind)
    out["summary"] = [summary(r, item) for (_, r), item in zip(out.iterrows(), out["item"])]
    return out


def parts_table(row, labels: dict) -> pd.DataFrame:
    """The parts of one case with readable names, plus their total, for the detail panel."""
    ps = parts(row["assertion.detail"], row["assertion.type"])
    if not ps:
        return pd.DataFrame()
    t = pd.DataFrame({
        "part": [label_for(p["name"], row["folder_name"], labels) for p in ps],
        "counts as": ["added" if p["sign"] > 0 else "subtracted" for p in ps],
        "value": [p["value"] for p in ps],
    })
    return t


def period_text(start, end) -> str:
    """'Oct 2020 – Sep 2021' for a span, 'at 31 Dec 2021' for a single date."""
    e = pd.Timestamp(end) if pd.notna(end) else None
    if e is None:
        return "—"
    if start is None or pd.isna(start):
        return f"at {e:%d %b %Y}"
    return f"{pd.Timestamp(start):%b %Y} – {e:%b %Y}"
