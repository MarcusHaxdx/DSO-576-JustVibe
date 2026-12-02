"""Plain-language helpers: parts parsing, labels, and one-sentence summaries."""
from pathlib import Path

import pandas as pd
import pytest

from analysis import describe
from analysis.loader import load_clean

CLEAN = Path(__file__).resolve().parents[1] / "data" / "clean" / "auditing_clean.csv"


@pytest.fixture(scope="module")
def real():
    if not CLEAN.exists():
        pytest.skip("clean data not present")
    return load_clean(CLEAN)


def test_parts_add_up_to_calculated_value_for_every_case(real):
    for _, r in real[real["assertion.type"].isin([117, 126])].iterrows():
        ps = describe.parts(r["assertion.detail"], r["assertion.type"])
        assert ps, r["case_id"]
        assert sum(p["sign"] * p["value"] for p in ps) == pytest.approx(r["calculated_value"], abs=1)


def test_sign_checks_have_no_parts(real):
    r = real[real["assertion.type"] == 15].iloc[0]
    assert describe.parts(r["assertion.detail"], 15) == []


def test_humanize():
    assert describe.humanize("NetCashProvidedByUsedInOperatingActivities") == \
        "Net cash provided by (used in) operating activities"
    assert describe.humanize("RetailMember") == "Retail"


def test_label_prefers_filing_label_then_falls_back():
    labels = {("f1", "Revenues"): "Total revenues"}
    assert describe.label_for("Revenues", "f1", labels) == "Total revenues"
    assert describe.label_for("Revenues", "other", labels) == "Revenues"


def test_summaries_are_plain_sentences(real):
    df = describe.add_readable(real, {})
    flip = df[df["sign_flip"]].iloc[0]
    assert "opposite sign" in flip["summary"]
    neg = df[df["assertion.type"] == 15].iloc[0]
    assert "should never be negative" in neg["summary"]
    assert not df["summary"].str.contains("DQC.US|us-gaap:", regex=True).any()


def test_statement_kind():
    assert describe.statement_kind("CONSOLIDATED STATEMENTS OF CASH FLOWS") == "Cash flow statement"
    assert describe.statement_kind("Consolidated Balance Sheets (Unaudited)") == "Balance sheet"
    assert describe.statement_kind("Statements of Operations") == "Income statement"


def test_fmt_money():
    assert describe.fmt_money(-1313536) == "−$1.3M"
    assert describe.fmt_money(707500) == "$707,500"
    assert describe.fmt_money(15, "shares") == "15 shares"
    assert describe.fmt_money(float("nan")) == "—"
