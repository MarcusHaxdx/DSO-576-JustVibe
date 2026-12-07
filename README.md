# DQC Audit Dashboard: which XBRL audit steps can AI take over? (DSO 576)

- **Live app:** https://dso-576-justvibe-ld8a8lxfww5t8ipaowvfpf.streamlit.app/ (opens without sign-in)
- **Repository:** https://github.com/MarcusHaxdx/DSO-576-JustVibe
- **Team:** Ling Zhong · Man To Ho · Bella Xue · Jinyang Yuan · Lingxiao He

## Intended user and decision

**User:** a trading-technology manager at an asset manager who is deciding how far to trust AI agents with XBRL filing checks.

**Decision:** which kinds of DQC (Data Quality Committee) error cases can be handed to an agent and which must stay with a human reviewer. The manager also decides which cases a human reviews first.

**Scope:** the evaluation uses one agent + model, run 2–3 times; the worst run counts. Choosing between models (accuracy against cost) is out of scope.

**Why not just read the raw file:** each case is a ~2 KB free-text message with the reported and calculated values buried in a sentence. The app turns them into comparable numbers, groups cases by kind of check, explains each one in plain words, flags warning signs, ranks cases for review, and shows what an agent evaluation on these cases can and cannot prove.

## What the app does

The sidebar filters (problem type, filing year, standard or company-specific line item, unit, period, warning signs, company) apply to Ground truth, Case Explorer and Review Queue.

| Tab | Question it answers |
|---|---|
| **Project** | What is the question, what do the three checks mean (with a real example each), where is each stage of the project, and what is the answer so far? Includes a short glossary. |
| **Ground truth** | Which kinds of errors and which years have the most cases? Which warning signs appear, and what do they mean? How far off are reported numbers from what their parts add up to (gap in % and in USD)? |
| **Case Explorer** | A readable list of errors (company, statement, line item, reported vs. parts add up to, gap). Click one for a one-sentence summary of what went wrong, the parts the number is built from, its review priority and a link to the SEC filing. The original DQC message and codes are under "technical details". Is this a clear pattern or does it need a person? |
| **Review Queue** | Which errors should a person review first? One point per warning sign; switch signs on or off and set how big a gap counts as large. Download the list as CSV. |
| **Agent evaluation** | The steps of checking an error (find it, add up the numbers, name the cause, cite real numbers, sign off), the passing rule (AI / AI + a person double-checks / a person, based on a cautious 95% score), the 471 test tasks (157 report folders × 3 checks; APA and Apache share one folder), and the best a perfect agent could get with these case counts. |

Every empty selection explains itself. For example, 0 matching cases names the filters that caused it and offers a reset button, and choosing only "Should never be negative" explains why there is no gap chart.

## Run locally

Python 3.12 (numpy 1.26.4 has no wheels for 3.13).

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app/main.py
```

Tests: `.venv/bin/python -m pytest -q`

**Deploy (Streamlit Community Cloud):** New app → this repo, branch, main file `app/main.py`, Advanced settings → Python 3.12. Everything the app reads is in the repo: `data/clean/auditing_clean.csv`, `eval/tasks/`, `output/cleaning_report.txt`.

## Data scope (disclosure)

| Item | Details |
|---|---|
| Source | Hugging Face `TheFinAI/Herculean`, `auditing_env/XBRL/mathematical_reasoning.csv`, dataset commit `52d3ecb`, downloaded 2026-09-30, CC BY 4.0 |
| Used in the app | **all 362 rows** of that file after cleaning (`data/clean/auditing_clean.csv`, 34 columns): 158 filings, 125 companies, three kinds of check (116 / 136 / 110 rows, see below), 0 rows dropped |
| Subset note | The dataset card lists 4,959 assertions; the downloaded file has 362. The app covers only these 362. Filings without a case are *assumed* clean. |
| Not used in the app | `output/sample_50.csv` (a 50-row review sample from Module 6) and the raw XBRL filings in `herculean_data/` (git-ignored, needed only to run agents) |

**The three kinds of check** (one row of the data = one DQC check that failed on one company report):

| Check | What it catches | Example from the data | Cases | Has a "parts add up to" value? |
|---|---|---|---|---|
| **Should never be negative** (DQC rule 15) | An item that can only be positive (money paid out, a share count, a rate) is reported as a negative number | ESG Inc. reports *Payments to acquire property, plant and equipment* as −1,284 | 116 (USD 84, shares 15, pure 12, bbl 4, USD/bbl 1) | No, so no gap |
| **Total ≠ its breakdown** (DQC rule 117) | A total split by a category (product, segment, region) does not equal its pieces added up | StoneX Group: revenue $255.5M, but revenue by product line adds up to $142.4M | 136 (all USD) | Yes |
| **Total ≠ its line items** (DQC rule 126) | A line on a financial statement does not equal the lines listed under it | CYTTA Corp.: net cash from operating activities −$1,313,536, but the lines under it add up to −$1,212,736 | 110 (all USD) | Yes |

Only the two "add up" checks have a *parts add up to* value, so the 246 gaps and the sign flips come from them. A **sign flip** (9 cases) means the reported total and what its parts add up to are the same amount with opposite signs (e.g. reported +707,500, parts add up to −707,500): usually one number entered with the wrong plus or minus sign. Line-item names shown in the app come from each filing's own label file (`data/clean/concept_labels.csv`, built by `src/cleaning/concept_labels.py`).

Cleaning: `src/cleaning/clean_auditing.py` (and `clean_auditing.py` / `cleaning_auditing.ipynb` from Module 6) parses each DQC message into concept, period, unit, reported value and calculated value. It flags 9 sign flips and 2 periods ending after the filing date, and never edits a value. The counts are in `output/cleaning_report.txt`. Agent evaluation design: `eval/README.md`. Dashboard spec: `BUILD_SPEC.md`.

## Current limitations

- **No agent has been run yet.** The measured verdict grid is empty by design, so no numbers are made up. The "what the design can prove" grid is the most a *perfect* agent could earn. It is a ceiling, not a result.
- Every row is a DQC error (severity ERROR). There are no labelled clean cases, so false alarms are measured on assumed-clean filing × rule pairs. That makes the measured false-alarm rate an upper bound.
- The review queue is rule-based (one point per warning sign). It is not a model and has not been validated against reviewer decisions. A total reported as 0 while its parts are not has no gap % and counts as a large gap. "Company-specific line item" means a prefix other than US GAAP or the SEC's `srt` taxonomy (9 cases).
- Naming the cause (step 4) has only 9 labelled causes (sign flips), too few to test. Sign-off (step 6) has no right answer in the data and stays with a person.
- "Should never be negative" cases have only one number, so they have no gap.
- Only one agent + model is evaluated, so the verdicts apply to that model. They do not say whether a cheaper model would do as well.

## AI assistance

AI tools (Claude and Codex) helped us plan the project and draft the cleaning code, the dashboard and this README. We ran all code on the real data, checked the cleaned values against the original DQC messages, and fixed the errors we found. Codex's separate cleaning script (`clean_codex.py`) was used only to double-check our own cleaning.
