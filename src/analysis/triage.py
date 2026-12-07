"""M5: rule-based review ranking. Not a model and not validated."""
from dataclasses import dataclass

import pandas as pd

from .metrics import discrepancy, is_company_specific

RULE_LABELS = {
    "sign_flip": "sign flip",
    "period_after_filing": "period after filing date",
    "non_usd": "non-USD unit",
    "non_us_gaap_prefix": "non-us-gaap prefix",
    "large_gap": "large gap",
}
RULE_ORDER = tuple(RULE_LABELS)

QUEUE_COLUMNS = ["rank", "case_id", "points", "reasons", "entity.name", "report.filing-date",
                 "assertion.type", "assertion.code", "concept", "period", "unit",
                 "reported_value", "calculated_value", "rel_diff"]


@dataclass(frozen=True)
class TriageConfig:
    rules_on: tuple = RULE_ORDER
    gap_threshold: float = 0.10     # large_gap fires when rel_diff >= this, or reported is 0 but parts are not

    def __post_init__(self):
        unknown = [r for r in self.rules_on if r not in RULE_LABELS]
        if unknown:
            raise ValueError(f"Unknown triage rules: {unknown}")


def rank_cases(df: pd.DataFrame, cfg: TriageConfig = TriageConfig()) -> pd.DataFrame:
    """Rank the cases that trigger at least one active rule (one point per rule).

    Order: points, then rel_diff, then filing date (all descending, empty last), then case_id.
    Returns QUEUE_COLUMNS; `reasons` lists the rules triggered. `df` needs a `case_id` column.
    """
    d = discrepancy(df)
    hits = {
        "sign_flip": d["sign_flip"].astype(bool),
        "period_after_filing": d["period_after_filing"].astype(bool),
        "non_usd": d["unit"] != "USD",
        "non_us_gaap_prefix": is_company_specific(d["concept_prefix"]),
        # reported 0 vs non-zero parts has no percent (rel_diff NaN) but is always a large gap
        "large_gap": (d["rel_diff"] >= cfg.gap_threshold) | (d["reported_value"].eq(0) & d["abs_diff"].gt(0)),
    }
    active = [r for r in RULE_ORDER if r in cfg.rules_on]
    if not active or d.empty:
        return pd.DataFrame(columns=QUEUE_COLUMNS)

    d["points"] = sum(hits[r].astype(int) for r in active)
    labels = pd.concat([hits[r].map({True: RULE_LABELS[r], False: ""}) for r in active], axis=1)
    d["reasons"] = labels.apply(lambda row: "; ".join(x for x in row if x), axis=1)

    d = d[d["points"] > 0]
    d = d.sort_values(["points", "rel_diff", "report.filing-date", "case_id"],
                      ascending=[False, False, False, True], na_position="last", kind="stable")
    d = d.reset_index(drop=True)
    # Filing date and case_id only make the table reproducible.  They do not make one
    # case more urgent than another with the same warnings and discrepancy size.
    d["rank"] = d.groupby(["points", "rel_diff"], dropna=False, sort=False).ngroup() + 1
    return d[QUEUE_COLUMNS]


def queue_csv(view: pd.DataFrame, case_ids: pd.Series) -> str:
    """The on-screen review list as CSV, plus case_id. Its "gap %" column (a fraction on screen,
    shown with a percent format) is written in percent, so 200% is 200.0, not 2.0."""
    out = view.assign(case_id=case_ids.values)
    if "gap %" in out:
        out["gap %"] = (out["gap %"] * 100).round(1)
    return out.to_csv(index=False)
