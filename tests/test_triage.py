import pytest

import io

import pandas as pd

from analysis.triage import QUEUE_COLUMNS, TriageConfig, queue_csv, rank_cases
from conftest import case_id


def test_only_sign_flip_rule(df):
    q = rank_cases(df, TriageConfig(rules_on=("sign_flip",)))
    assert len(q) == 2 and set(q["reasons"]) == {"sign flip"}


def test_default_rules_and_order(df):
    q = rank_cases(df)
    assert list(q.columns) == QUEUE_COLUMNS
    assert len(q) == 8 and q["rank"].tolist() == [1, 2, 2, 3, 3, 4, 5, 5]
    assert q["points"].is_monotonic_decreasing
    # points 2: largest gap first, then ties by newer filing date
    assert q["case_id"].iloc[0] == case_id(df, -300897000.0)
    assert q["case_id"].iloc[1] == case_id(df, 19204000.0)
    assert q["case_id"].iloc[2] == case_id(df, 707500.0)
    assert q.iloc[0]["reasons"] == "non-us-gaap prefix; large gap"


def test_threshold_changes_the_queue(df):
    q = rank_cases(df, TriageConfig(rules_on=("large_gap",), gap_threshold=3.0))
    # the 650% gap, plus the total reported as 0 (no percent, always a large gap)
    assert q["case_id"].tolist() == [case_id(df, -300897000.0), case_id(df, 0.0)]
    assert len(rank_cases(df, TriageConfig(rules_on=("large_gap",), gap_threshold=0.0))) == 6


def test_reported_zero_with_nonzero_parts_is_a_large_gap(df):
    """Fixed bug (review agent F1): reported 0 vs parts 50 has no gap %, and used to score 0 points."""
    for thr in (0.0, 0.1, 5.0):
        q = rank_cases(df, TriageConfig(rules_on=("large_gap",), gap_threshold=thr))
        assert case_id(df, 0.0) in set(q["case_id"])


def test_srt_line_item_is_not_company_specific(df):
    """Fixed bug (review agent F4): srt is the SEC's standard taxonomy, not a company's own."""
    q = rank_cases(df, TriageConfig(rules_on=("non_us_gaap_prefix",)))
    assert q["case_id"].tolist() == [case_id(df, -300897000.0)]


def test_non_usd_and_period_rules(df):
    assert len(rank_cases(df, TriageConfig(rules_on=("non_usd",)))) == 3
    assert len(rank_cases(df, TriageConfig(rules_on=("period_after_filing",)))) == 2


def test_no_rules_or_no_rows_give_empty_queue(df):
    assert rank_cases(df, TriageConfig(rules_on=())).empty
    assert rank_cases(df.iloc[0:0]).empty


def test_unknown_rule_rejected():
    with pytest.raises(ValueError):
        TriageConfig(rules_on=("nope",))


def test_ranking_is_deterministic(df):
    a, b = rank_cases(df), rank_cases(df.sample(frac=1, random_state=1))
    assert a["case_id"].tolist() == b["case_id"].tolist()


def test_equal_warning_count_and_gap_share_a_priority(df):
    """A secondary sort key must not pretend that equal cases have different urgency."""
    q = rank_cases(df, TriageConfig(rules_on=("sign_flip",)))
    assert q["rank"].tolist() == [1, 1]


def test_queue_csv_writes_gap_in_percent(df):
    """Fixed bug (AUDIT-JY-03 / review agent F2): the CSV said 2.0 under "gap %" for a 200% gap."""
    q = rank_cases(df)
    view = pd.DataFrame({"company": q["entity.name"], "gap %": q["rel_diff"]})
    out = pd.read_csv(io.StringIO(queue_csv(view, q["case_id"])))
    flip = out[out["case_id"] == case_id(df, 707500.0)]
    assert flip["gap %"].iloc[0] == 200.0
    assert list(out.columns) == ["company", "gap %", "case_id"]
