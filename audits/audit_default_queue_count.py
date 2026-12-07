"""Independently reproduce the default Review Queue count from the clean CSV.

This check deliberately uses pandas only: it does not import code from src/analysis.
Run from the repository root with: python audits/audit_default_queue_count.py
"""
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
df = pd.read_csv(ROOT / "data" / "clean" / "auditing_clean.csv")

# A gap is only defined for the calculation checks and USD rows with both values.
comparison = (
    df["assertion.type"].isin([126, 117])
    & df["unit"].eq("USD")
    & df["reported_value"].notna()
    & df["calculated_value"].notna()
)
abs_diff = (df["reported_value"] - df["calculated_value"]).abs().where(comparison)
rel_diff = (abs_diff / df["reported_value"].abs().where(df["reported_value"].ne(0))).where(comparison)

sign_flip = df["sign_flip"].astype(bool)
period_after_filing = df["period_after_filing"].astype(bool)
non_usd = df["unit"].ne("USD")
company_prefix = ~df["concept_prefix"].isin(["us-gaap", "srt"])
old_large_gap = rel_diff.ge(0.10)
zero_with_nonzero_parts = df["reported_value"].eq(0) & abs_diff.gt(0)

new_queue = sign_flip | period_after_filing | non_usd | company_prefix | old_large_gap | zero_with_nonzero_parts

# The prior display treated every non-us-gaap prefix as custom, including srt.
legacy_queue = (
    sign_flip | period_after_filing | non_usd
    | ~df["concept_prefix"].eq("us-gaap") | old_large_gap
)
srt_removed = legacy_queue & df["concept_prefix"].eq("srt") & ~new_queue

added_zero = zero_with_nonzero_parts & ~legacy_queue

print(f"Original queue (with srt treated as custom): {int(legacy_queue.sum())}")
print(f"Added: reported value 0, parts non-zero:  {int(added_zero.sum())}")
print(f"Removed: srt-only custom-prefix cases:     {int(srt_removed.sum())}")
print(f"Default Review Queue total:                 {int(new_queue.sum())}")

assert int(legacy_queue.sum()) == 229
assert int(added_zero.sum()) == 15
assert int(srt_removed.sum()) == 3
assert int(new_queue.sum()) == 241
