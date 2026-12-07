# Phase 5 action list

Every feedback item on our Phase 3/4 app, what we do about it, who owns it, and where to check it.
Live app: https://dso-576-justvibe-ld8a8lxfww5t8ipaowvfpf.streamlit.app/

Status: **done** = live and checked on the live app (2026-12-06) · **open** = still to do · **no change** = deliberate, reason given.

## Instructor feedback (2026-12-01)

> "it's so hard to understand your metrics. What is sum vs child companies? What is sign flip (sign of what metric is flipping), what is sign check? I listen to your video too, and didn't find a good explanations. in Case explorere I see ids, and nothing really meaningful. Think of what to put so a user can read it."

| ID | Item | Required? | What we do | Owner | Status | Where to verify |
|---|---|---|---|---|---|---|
| I-1 | Metrics are hard to understand | Required | Every number, column and control uses plain words and has hover help: "Error cases", "Reported", "Parts add up to", "Gap %". The Project tab has a glossary, "Words used in this app". | Jinyang Yuan | done | Project tab → KPI tiles and glossary; hover the ⓘ icons in the sidebar |
| I-2 | "Sum vs child" rule names unclear | Required | Rules renamed **Total ≠ its breakdown** (DQC 117) and **Total ≠ its line items** (DQC 126). Each has a box with a real example. | Jinyang Yuan | done | Project tab → "What the three checks mean"; README rule table |
| I-3 | "Sign flip": the sign of what? | Required | Defined everywhere it appears: the reported total and what its parts add up to are the same amount with opposite signs (e.g. +707,500 vs −707,500). | Jinyang Yuan | done | Review Queue → hover "Sign flip"; Project glossary; `src/analysis/describe.py` `FLAG_HELP` |
| I-4 | "Sign check" unclear | Required | Renamed **Should never be negative** (DQC 15). Explains why it has no "parts add up to" value or gap. | Jinyang Yuan | done | Project tab → first rule box; sidebar "Problem type" help |
| I-5 | Case Explorer shows only ids | Required | The list shows company, statement, line-item name (from each filing's own label file), period, reported vs. parts add up to, gap and warning signs. The detail panel gives a one-sentence summary, the parts table, review priority and an SEC link. Ids are moved into "technical details". | Jinyang Yuan | done | Case Explorer → click any row, e.g. Kenilworth "Operating Expenses" |
| I-6 | Video did not explain the metrics | Required | New 5–8 min video: what the app is for, the data, the three checks in plain words, then a real decision walked through on the live app. | Ling Zhong | open | Demo video on Gradescope |

## Submission

| ID | Item | Required? | What we do | Owner | Status | Where to verify |
|---|---|---|---|---|---|---|
| S-1 | Demo video (5–8 min) | Required | Live app used for a real decision: purpose, data, the three checks, one walk-through from Review Queue to a case. | Ling Zhong | open | Demo video on Gradescope |
| S-2 | Independent re-check of the F1 fix | Required (Result correctness) | `audits/audit_default_queue_count.py` recomputes the default Review Queue with pandas only (no app code): 229 + 15 reported-0 cases − 3 `srt` cases = 241. Output saved in `audits/audit_default_queue_count_output.txt`. Commit `65db9c7` (reapplied as `87822de`). | Ling Zhong | done | Run `python audits/audit_default_queue_count.py`; live Review Queue reads "241 errors to review" |
| S-3 | Response letter (`response-letter.pdf`) | Required | Three links; every feedback item in order with where to verify; the review agent (location, PORTS, accepted vs. changed advice); one verifiable contribution per teammate. Uploaded to Brightspace. | Jinyang Yuan | open | Brightspace Hand In Work |

## Peer audit requests (`change-requests.md`)

| ID | Item | Required? | What we do | Owner | Status | Where to verify |
|---|---|---|---|---|---|---|
| AUDIT-JY-01 | Tied ranks look like a real ranking | Optional | Cases with the same warning signs and the same gap now share one priority, shown as "1 (tied)", with a note under the table. Test: `test_equal_warning_count_and_gap_share_a_priority`. Commit `65db9c7` (reapplied as `87822de`). | Ling Zhong | done | Review Queue, only "Sign flip" on: 9 rows, all "1 (tied)" |
| AUDIT-JY-02 | "Sign flip" not explained | Required | Same fix as I-3. | Jinyang Yuan | done | Review Queue → hover "Sign flip" |
| AUDIT-JY-03 | Gap shown as 200% on screen but 2.0 in the CSV | Optional | CSV now writes the gap in percent (200% → 200.0), same as the screen. Test: `test_queue_csv_writes_gap_in_percent`. | Jinyang Yuan | done | Download the review list; compare the "gap %" column with the screen |
| AUDIT-JY-04 | Queue doesn't show why a line item counts as non-standard | Optional | The warning sign is renamed "Company-specific line item" with help text, and it no longer fires on the SEC's standard `srt` items (see F4). The prefix stays visible in each case's "technical details". | Jinyang Yuan | done | Review Queue, only "Company-specific line item" on |
| AUDIT-JY-05 | Column header "why (reasons)" differs from spec | Optional | Header is now "why". | Jinyang Yuan | done | Review Queue table header |

## Found by our review agent (Step 2)

Agent: `agents/live-app-reviewer.md` (PORTS instructions). Run 1 on 2026-12-06: it used the live app and recomputed every disputed number with its own pandas code. It reported 8 findings and a list of checks that passed: KPIs, Ground truth counts, the 229-case queue order, and the parts adding up for all 246 cases. We re-checked F1, F4 and F7 ourselves against `data/clean/auditing_clean.csv` before deciding.

| ID | Finding | Decision | What we do | Owner | Status | Where to verify |
|---|---|---|---|---|---|---|
| F1 | 15 "Total ≠ its breakdown" errors with a reported value of $0 never enter the Review Queue: no gap % is possible, so "Large gap" can't fire (e.g. Procyon $0 vs $126,660) | **Accepted** | Large gap also fires when the reported value is 0 and the parts are not (`src/analysis/triage.py`). Slider and glossary text say so. Tests: `test_reported_zero_with_nonzero_parts_is_a_large_gap`, `test_8_default_queue_includes_zero_reported_totals`. Agent predicted 244; with F4 also fixed the real count is **241** (229 + 15 − 3). | Jinyang Yuan | done | Sidebar company `Procyon` → Review Queue shows 2 errors; default queue 229 → 241 |
| F2 | CSV column "gap %" holds fractions (Newmark 6.50 = 650%) | **Accepted** (same as AUDIT-JY-03) | CSV gap written in percent, 1 decimal (`triage.queue_csv`). Test: `test_queue_csv_writes_gap_in_percent`. | Jinyang Yuan | done | Download the review list; Newmark row shows 650.1, sign flips 200.0 |
| F3 | Case Explorer keeps the ticked row number after a filter change, so the detail panel shows a case nobody clicked | **Accepted** | The table key now depends on the filtered list, so a new list starts with nothing ticked (`app/main.py` `render_explorer`). Checked in the browser. | Jinyang Yuan | done | Tick row 2 for `Kenilworth`, change company to `Kingfish` → no row ticked |
| F4 | "Company-specific line item" also flags 3 `srt:` items (Barnwell), and `srt` is a standard SEC taxonomy | **Accepted** (finishes AUDIT-JY-04) | One list of standard prefixes, `metrics.STANDARD_PREFIXES = (us-gaap, srt)`, used by the triage rule, the flag count and the sidebar filter. Tests: `test_srt_line_item_is_not_company_specific`, real-data count 12 → 9. | Jinyang Yuan | done | Ground truth → "Company-specific line item" = 9 |
| F5 | "Answer so far" grids barely readable in dark mode | **Accepted** | Solid light colours (`VERDICT_COLORS`), no transparency. The ceiling grid is still marked by "at most" in every cell. Checked in dark mode. | Jinyang Yuan | done | Project tab in dark mode |
| F6 | Glossary still says "Should be (sum of parts)", "Gap" is defined with a sign but shown without one, warning-sign names are missing | **Accepted** | Glossary has "Parts add up to", Gap as a positive amount, "Warning sign", all 5 warning signs and "Review priority". Rule-15 help no longer says "should be" (`src/analysis/describe.py`). | Jinyang Yuan | done | Project → "Words used in this app" |
| F7 | "471 tasks (one per report × check)" but 158 reports: APA and Apache share one filing folder | **Changed** | Agent proposed rebuilding tasks by accession number (474 tasks). We keep the task design: tasks are built from filing folders, the agent reads one folder, and the answer key already lists both companies' errors. Changing it now would change the frozen test set. Instead we state it: "157 report folders (APA and Apache share one)" in the Project status row, the Test tasks caption, `README.md` and `eval/README.md`. | Jinyang Yuan | done | Project status and Agent evaluation captions |
| F8 | With only "Should never be negative", Ground truth shows a caption full of "0" and "—" under the explanation | **Accepted** | That caption is hidden when no case has a gap (`render_histogram`). Checked headless. | Jinyang Yuan | done | Problem type = Should never be negative → Ground truth |
