"""Project dashboard (Streamlit): the cleaned DQC ground truth, the review queue, and the
step-level agent evaluation. Render only: counting and scoring live in src/analysis and
src/evaluation. The ground-truth tabs follow BUILD_SPEC.md and are adapted from
fresh_agent_app/app/main.py; the Project and Agent evaluation tabs are new.

Run from anywhere:  streamlit run app/main.py
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402
from plotly.subplots import make_subplots  # noqa: E402

from analysis import describe, metrics  # noqa: E402
from analysis.filters import FilterSpec, apply_filters  # noqa: E402
from analysis.loader import load_clean  # noqa: E402
from analysis.triage import RULE_LABELS, RULE_ORDER, TriageConfig, queue_csv, rank_cases  # noqa: E402
from evaluation.report import best_possible, load_design, load_results, task_summary  # noqa: E402
from evaluation.scoring import STEPS, Thresholds  # noqa: E402

CLEAN_PATH = REPO / "data" / "clean" / "auditing_clean.csv"
LABELS_PATH = REPO / "data" / "clean" / "concept_labels.csv"
REPORT_PATH = REPO / "output" / "cleaning_report.txt"
TASKS_PATH = REPO / "eval" / "tasks" / "tasks.jsonl"
KEY_PATH = REPO / "eval" / "tasks" / "answer_key.csv"
RESULTS_DIR = REPO / "eval" / "results"

TABS = ["Project", "Ground truth", "Case Explorer", "Review Queue", "Agent evaluation"]
TYPE_LABELS = describe.RULE_SHORT
HIST_MAX_PCT = 500
HIST_BINS = 50
BASE_COLOR = "#4C78A8"
HIGHLIGHT_COLOR = "#E45756"
VERDICT_COLORS = {"AI": "#CDE8C9", "AI + human review": "#F7DFAE", "human": "#F4C2C1",
                  "too few cases": "#E3E0DE", "n/a": "#F2F2F2"}   # light, so #222 text reads in dark mode too
DASH = "—"

FILTER_DEFAULTS = {"f_types": [], "f_years": [], "f_prefix": "any", "f_units": [],
                   "f_period": "any", "f_sign_flip": False, "f_after_filing": False, "f_company": ""}
QUEUE_DEFAULTS = {**{f"q_{r}": True for r in RULE_ORDER}, "q_threshold_pct": 10}

STEP_NAMES = {
    "S1 locate": "1 · Find the error",
    "S2+S3 relate and compute": "2–3 · Read and add up the numbers",
    "S4 diagnose": "4 · Name the cause",
    "S5 explain": "5 · Back it up with real numbers",
    "S6 decide": "6 · Decide if it matters (sign-off)",
}
STEP_TEXT = {
    "S1 locate": "Point to the wrong number (which line item, which period) and flag nothing that is fine.",
    "S2+S3 relate and compute": "Read the reported number correctly and add up its parts to the right total.",
    "S4 diagnose": "Say why it is wrong, e.g. a sign flip. Only sign flips are labelled in the data.",
    "S5 explain": "Every number the agent quotes must really appear in the company's report.",
    "S6 decide": "Judge whether the error matters and sign off. No right answer in the data, so always a person.",
}
PREFIX_NAMES = {"any": "Any", "us-gaap": "Standard (US GAAP or SEC)", "other": "Company-specific"}
PERIOD_NAMES = {"any": "Any", "range": "Over a period (e.g. a year)", "instant": "At one date (e.g. year end)"}


# ---------- data ----------

def _mtime(p: Path) -> float:
    return p.stat().st_mtime if p.exists() else 0.0


@st.cache_data(show_spinner=False)
def _labels(path: str, mtime: float) -> dict:
    if not Path(path).exists():
        return {}
    t = pd.read_csv(path)
    return {(f, n): lab for f, n, lab in t.itertuples(index=False)}


@st.cache_data(show_spinner=False)
def _clean(path: str, mtime: float, labels_mtime: float) -> pd.DataFrame:
    return describe.add_readable(load_clean(path), get_labels())


@st.cache_data(show_spinner=False)
def _design(mt_tasks: float, mt_key: float):
    return load_design(TASKS_PATH, KEY_PATH)


@st.cache_data(show_spinner=False)
def _results(mt_metrics: float, mt_verdicts: float):
    return load_results(RESULTS_DIR)


def get_labels() -> dict:
    return _labels(str(LABELS_PATH), _mtime(LABELS_PATH))


def get_clean() -> pd.DataFrame:
    return _clean(str(CLEAN_PATH), _mtime(CLEAN_PATH), _mtime(LABELS_PATH))


def get_design():
    return _design(_mtime(TASKS_PATH), _mtime(KEY_PATH))


def get_results():
    return _results(_mtime(RESULTS_DIR / "step_metrics.csv"), _mtime(RESULTS_DIR / "verdicts.csv"))


# ---------- state ----------

def init_state():
    for k, v in {**FILTER_DEFAULTS, **QUEUE_DEFAULTS}.items():
        st.session_state.setdefault(k, v)
    st.session_state.setdefault("active_tab", TABS[0])


def reset_filters():
    for k, v in FILTER_DEFAULTS.items():
        st.session_state[k] = v


def open_cases():
    st.session_state["active_tab"] = "Case Explorer"


def filter_spec() -> FilterSpec:
    s = st.session_state
    return FilterSpec(assertion_types=tuple(s.f_types), filing_years=tuple(s.f_years),
                      prefix=s.f_prefix, units=tuple(s.f_units), period_kind=s.f_period,
                      only_sign_flip=s.f_sign_flip, only_period_after_filing=s.f_after_filing,
                      company_query=s.f_company)


def triage_config() -> TriageConfig:
    s = st.session_state
    return TriageConfig(rules_on=tuple(r for r in RULE_ORDER if s[f"q_{r}"]),
                        gap_threshold=s.q_threshold_pct / 100)


# ---------- formatting ----------

def fmt_num(x) -> str:
    if x is None or pd.isna(x):
        return DASH
    return f"{x:,.0f}" if float(x).is_integer() else f"{x:,.6g}"


def md(text: str) -> str:
    """Escape $ so Streamlit markdown shows money instead of math formatting."""
    return str(text).replace("$", "\\$")


def fmt_pct(x) -> str:
    return DASH if x is None or pd.isna(x) else f"{x:.1%}"


def fmt_date(x) -> str:
    return DASH if x is None or pd.isna(x) else pd.Timestamp(x).strftime("%Y-%m-%d")


def flags_text(row) -> str:
    out = []
    if row["sign_flip"]:
        out.append(describe.FLAG_NAMES["sign_flip"])
    if row["period_after_filing"]:
        out.append(describe.FLAG_NAMES["period_after_filing"])
    return ", ".join(out)


def why_no_discrepancy(row) -> str:
    if row["assertion.type"] not in metrics.COMPARISON_TYPES:
        return "This rule only checks that the number is not negative, so there are no parts to add up and no gap."
    if row["unit"] != "USD":
        return "Gaps are only measured for cases in US dollars."
    if pd.isna(row["calculated_value"]) or pd.isna(row["reported_value"]):
        return "The reported number or the sum of its parts is missing."
    if row["reported_value"] == 0:
        return "The reported number is 0, so the gap cannot be shown as a percent."
    return ""


def active_filters() -> list:
    """Plain-language list of the sidebar filters that are currently narrowing the cases."""
    s = st.session_state
    out = []
    if s.f_types:
        out.append("problem type " + ", ".join(describe.RULE_NAMES.get(t, str(t)) for t in s.f_types))
    if s.f_years:
        out.append("filing year " + ", ".join(str(y) for y in s.f_years))
    if s.f_prefix != "any":
        out.append(f"line item = {PREFIX_NAMES[s.f_prefix].lower()}")
    if s.f_units:
        out.append("unit " + ", ".join(s.f_units))
    if s.f_period != "any":
        out.append(f"period = {PERIOD_NAMES[s.f_period].lower()}")
    if s.f_sign_flip:
        out.append("only sign flips")
    if s.f_after_filing:
        out.append("only periods ending after the filing date")
    if s.f_company.strip():
        out.append(f'company contains "{s.f_company.strip()}"')
    return out


def no_match(where: str):
    """Empty state for 0 filtered cases: say which filters caused it and how to get data back."""
    act = active_filters()
    st.warning(f"No cases match the current filters, so {where} has nothing to show.")
    msg = "Active filters: " + "; ".join(act) + ". " if act else ""
    if st.session_state.f_sign_flip and st.session_state.f_after_filing:
        msg += "No case is both a sign flip and dated after filing (9 and 2 cases, no overlap). "
    if st.session_state.f_company.strip():
        msg += "The company search matches part of the name, without regard to case (try a shorter word). "
    st.markdown(msg + "Remove a filter in the sidebar, or reset them all:")
    st.button("Reset filters", on_click=reset_filters, key=f"reset_{where}")


def verdict_grid(v: pd.DataFrame, ceiling: bool = False):
    """Step x rule type table of verdicts, coloured by verdict. A ceiling grid (what a perfect
    agent could earn) says "at most" in every cell, so it is never read as a result."""
    g = v.pivot(index="step", columns="rule_type", values="verdict").reindex(STEPS)
    g.index = [STEP_NAMES.get(i, i) for i in g.index]
    g.index.name = "step"
    g.columns = [TYPE_LABELS.get(c, str(c)) for c in g.columns]
    def style(x):
        return f"background-color: {VERDICT_COLORS.get(x, '#FFFFFF')}; color: #222"
    styled = g.style.map(style)
    if ceiling:
        styled = styled.format(lambda x: x if x in ("n/a", "human", "too few cases") else f"at most: {x}")
    return styled


# ---------- sidebar ----------

def render_sidebar(df: pd.DataFrame, n_filtered: int):
    sb = st.sidebar
    sb.header("Filters")
    sb.caption("Apply to Ground truth, Case Explorer and Review Queue.")
    sb.multiselect("Problem type", list(TYPE_LABELS), key="f_types",
                   format_func=lambda t: TYPE_LABELS.get(t, str(t)), placeholder="All",
                   help="\n\n".join(f"**{describe.RULE_NAMES[t]}:** {describe.RULE_HELP[t]}" for t in TYPE_LABELS))
    sb.multiselect("Filing year", sorted(df["report.filing-year"].unique().tolist()),
                   key="f_years", placeholder="All")
    sb.radio("Line item", list(PREFIX_NAMES), key="f_prefix", format_func=PREFIX_NAMES.get,
             help="Standard line items (US GAAP, or the SEC's srt taxonomy) vs. custom ones a company defined itself.")
    sb.multiselect("Unit", sorted(df["unit"].dropna().unique().tolist()), key="f_units", placeholder="All",
                   help="USD = US dollars; shares; pure = a ratio or rate; bbl = barrels.")
    sb.radio("Period", list(PERIOD_NAMES), key="f_period", format_func=PERIOD_NAMES.get)
    sb.checkbox("Only sign flips", key="f_sign_flip", help=describe.FLAG_HELP["sign_flip"])
    sb.checkbox("Only periods ending after the filing date", key="f_after_filing",
                help=describe.FLAG_HELP["period_after_filing"])
    sb.text_input("Company name contains", key="f_company")
    sb.button("Reset filters", on_click=reset_filters)
    sb.markdown(f"**{n_filtered} of {len(df)} cases**")


# ---------- tab: project ----------

def render_rules():
    """The three DQC checks in plain words, with a real example of each."""
    st.subheader("What the three checks mean")
    examples = {
        15: "ESG Inc. reported *Payments to acquire property, plant and equipment* as −$1,284. "
            "Money paid out is shown as a positive number, so this should not be negative.",
        117: "StoneX reported revenue of $255.5M, but revenue by product line (consulting fees $23.0M + "
             "commissions $119.4M) adds up to only $142.4M.",
        126: "CYTTA reported *Net cash from operating activities* of −$1,313,536, but the operating "
             "lines under it add up to −$1,212,736.",
    }
    for t, col in zip(TYPE_LABELS, st.columns(3)):
        with col.container(border=True):
            st.markdown(f"**{describe.RULE_NAMES[t]}** (DQC rule {t})")
            st.markdown(describe.RULE_HELP[t])
            st.caption(md("Example: " + examples[t]))
    with st.expander("Words used in this app"):
        st.dataframe(pd.DataFrame(describe.GLOSSARY, columns=["term", "meaning"]), hide_index=True)


def render_project(df: pd.DataFrame):
    st.markdown(
        "**Question.** Companies file their financial statements with the SEC in XBRL, where every "
        "number is tagged so software can read it. A trading-technology manager who relies on this "
        "data must decide **which steps of checking these reports an AI agent can take over**, and "
        "which must stay with a person. A second decision: **which errors a person should review first**.")
    st.caption("Scope: one agent + model, run 2–3 times. Choosing between models is out of scope.")

    k = metrics.kpis(df)
    fs = metrics.flag_summary(df)
    c = st.columns(5)
    c[0].metric("Error cases", k["cases"], help="One case = one DQC check that failed on one company report.")
    c[1].metric("Reports", k["filings"], help="10-K (annual) and 10-Q (quarterly) filings, 2022–2024.")
    c[2].metric("Companies", k["companies"])
    c[3].metric("Checks", k["rule_types"], help="See 'What the three checks mean' below.")
    c[4].metric("Sign flips", fs["sign_flip"], help=describe.FLAG_HELP["sign_flip"])

    render_rules()

    st.subheader("Project status")
    design = get_design()
    results = get_results()
    rows = [
        ("1 · Clean the data", "Turned 362 long DQC messages into numbers (reported value, what the parts "
         "add up to, line item, period). Nothing dropped.", "done", "Ground truth"),
        ("2 · Rank errors for review", "Simple point system: one point per warning sign (not AI, not validated).",
         "done", "Review Queue"),
        ("3 · Build the AI test", f"{len(design[0])} test tasks (one per report folder × check; APA and Apache share one folder), "
         f"{len(design[1])} known errors as the answer key" if design else "run `python eval/build_tasks.py`",
         "done" if design else "to do", "Agent evaluation"),
        ("4 · Run an AI agent", "One agent + model does every task 2–3 times; each step is scored.",
         "scored" if results else "not run yet", "Agent evaluation"),
    ]
    st.dataframe(pd.DataFrame(rows, columns=["stage", "what", "status", "tab"]), hide_index=True)

    st.subheader("Answer so far")
    if results:
        st.markdown("Verdicts from the scored agent runs (worst run counts):")
        st.dataframe(verdict_grid(results[1]))
    else:
        st.warning("No AI agent has been run yet, so there is no measured result. The grid below is the "
                   "**best a perfect agent could ever get** with the number of cases we have. "
                   "It shows what the test can prove, not how any agent did.")
        if design:
            v, _ = best_possible(*design, split="test")
            st.dataframe(verdict_grid(v, ceiling=True))
            st.caption("Rows: the steps of checking an error. Columns: the three kinds of check. "
                       "Green = could go to AI. Orange = AI with a person double-checking. "
                       "Red = always a person. Grey = not enough examples to tell.")
    st.markdown(
        "- **Sign-off always stays with a person:** the data has no right answer for whether an error matters.\n"
        "- **Naming the cause can't be tested yet:** only the 9 sign flips have a known cause.\n"
        "- **'Total ≠ its line items', finding the error:** even a perfect agent tops out at *AI + person "
        "double-checks*. The test set has only 72 reports with no such error, too few to prove 95%.")

    st.subheader("Data and limits")
    st.markdown(
        "- Source: Hugging Face `TheFinAI/Herculean`, `auditing_env/XBRL/mathematical_reasoning.csv`, "
        "commit `52d3ecb`, CC BY 4.0.\n"
        "- The dataset card lists 4,959 assertions; the downloaded file has 362. Filings without a "
        "case are *assumed* clean, so measured false alarms are an upper bound.\n"
        "- Every row is a DQC error (severity ERROR); clean examples come only from those filing × rule "
        "pairs with no case.\n"
        "- Flags (sign flip, period after filing) mark rows; no value is ever changed.")
    if REPORT_PATH.exists():
        with st.expander("Cleaning report (output/cleaning_report.txt)"):
            st.code(REPORT_PATH.read_text(encoding="utf-8"), language=None)


# ---------- tab: ground truth ----------

def render_overview(f: pd.DataFrame):
    if f.empty:
        no_match("the Ground truth tab")
        return
    st.caption("Which kinds of errors are most common, and how big are they?")
    k = metrics.kpis(f)
    c = st.columns(4)
    c[0].metric("Error cases", k["cases"])
    c[1].metric("Reports", k["filings"])
    c[2].metric("Companies", k["companies"])
    c[3].metric("Checks", k["rule_types"])
    st.button("Open these cases", on_click=open_cases, type="primary")

    left, right = st.columns(2)
    by_type = metrics.cases_by_type(f)
    fig = go.Figure(go.Bar(x=[describe.RULE_NAMES.get(t, str(t)) for t in by_type["assertion.type"]],
                           y=by_type["cases"], marker_color=BASE_COLOR, customdata=by_type["share"],
                           hovertemplate="%{x}<br>%{y} cases (%{customdata:.1%})<extra></extra>"))
    fig.update_layout(title="Error cases by kind of check", yaxis_title="cases", height=340,
                      margin=dict(t=40, b=10))
    left.plotly_chart(fig, width="stretch")

    by_year = metrics.cases_by_year(f)
    fig = go.Figure(go.Bar(x=by_year["report.filing-year"].astype(str), y=by_year["cases"],
                           marker_color=BASE_COLOR))
    fig.update_layout(title="Error cases by year the report was filed", yaxis_title="cases",
                      xaxis_type="category", height=340, margin=dict(t=40, b=10))
    right.plotly_chart(fig, width="stretch")

    st.subheader("Warning signs")
    fs = metrics.flag_summary(f)
    keys = ["sign_flip", "period_after_filing", "non_usd", "non_us_gaap_prefix"]
    st.dataframe(pd.DataFrame({
        "warning sign": [describe.FLAG_NAMES[k] for k in keys],
        "cases": [fs[k] for k in keys],
        "what it means": [describe.FLAG_HELP[k] for k in keys],
    }), hide_index=True, column_config={"what it means": st.column_config.TextColumn(width="large")})
    if fs["sign_flip_rate"] is not None:
        st.markdown(f"**{fs['sign_flip_rate']:.1%}** of the cases that have parts to add up are sign flips "
                    f"({fs['sign_flip']} of {fs['rows_with_calculated']}).")

    render_histogram(f)
    with st.expander("Where the errors are: by statement and line item"):
        a, b = st.columns(2)
        kinds = f["statement_kind"].replace("", "Not stated (sign checks)").value_counts().rename_axis("statement")
        a.dataframe(kinds.reset_index(name="cases"), hide_index=True)
        b.dataframe(f["item"].value_counts().head(10).rename_axis("line item").reset_index(name="cases"),
                    hide_index=True)
    with st.expander("Companies with the most errors"):
        top = metrics.top_companies(f, 10)
        st.dataframe(top.rename(columns={"entity.name": "company"})[["company", "cases"]], hide_index=True)


def render_histogram(f: pd.DataFrame):
    st.subheader("How far off are the reported numbers?")
    st.caption("For the two 'add up' checks: the gap between the reported number and what its parts add up "
               "to, as a percent of the reported number. 10% = slightly off; 100% = the error is as big as "
               "the number itself. Sign flips (red) are always exactly 200%: same amount, opposite sign.")
    d = metrics.discrepancy(f)
    summ = metrics.discrepancy_summary(f)
    c = metrics.histogram_counts(f, HIST_MAX_PCT / 100)
    drawn = d[d["rel_diff"].notna() & (d["rel_diff"] <= HIST_MAX_PCT / 100)]
    if c["with_rel"] == 0:
        if c["comparison_cases"] == 0:
            st.info("No chart: these cases have no parts to add up, so there is no gap to measure. Only the "
                    "'Total ≠ its breakdown' and 'Total ≠ its line items' checks have one. Add one of them "
                    "under Problem type in the sidebar to see the gaps.")
        else:
            st.info(f"No chart: all {c['comparison_cases']} of these cases have a reported number of 0, so the "
                    "gap cannot be shown as a percent. The gaps in dollars are below.")
    else:
        xbins = dict(start=0, end=HIST_MAX_PCT + 1e-9, size=HIST_MAX_PCT / HIST_BINS)
        fig = go.Figure()
        for flip, name, color in [(False, "other cases", BASE_COLOR), (True, "sign flip", HIGHLIGHT_COLOR)]:
            part = drawn[drawn["sign_flip"] == flip]
            fig.add_trace(go.Histogram(x=part["rel_diff"] * 100, xbins=xbins, autobinx=False,
                                       name=name, marker_color=color))
        fig.update_layout(barmode="stack", xaxis_title="gap as % of the reported number",
                          yaxis_title="cases", xaxis_range=[0, HIST_MAX_PCT], height=360,
                          margin=dict(t=20, b=10))
        st.plotly_chart(fig, width="stretch")
    if c["comparison_cases"] == 0:
        return
    st.caption(md(
        f"{c['drawn']} cases are drawn. {c['above']} are more than {HIST_MAX_PCT}% off and not drawn; "
        f"{c['without_rel']} have a reported number of 0 (no percent possible). "
        f"Typical (median) gap: {fmt_pct(summ['median_rel_diff'])}, or {describe.fmt_money(summ['median_abs_diff'])}. "
        f"Largest gap: {describe.fmt_money(summ['max_abs_diff'])}."))


# ---------- tab: case explorer ----------

def plain_reasons(text: str) -> str:
    """Triage reasons ('sign flip; non-us-gaap prefix') in the app's plain words."""
    names = {RULE_LABELS[k]: describe.FLAG_NAMES[k] for k in RULE_ORDER}
    return "; ".join(names.get(p.strip(), p.strip()) for p in str(text).split(";") if p.strip())


def render_explorer(f: pd.DataFrame, queue: pd.DataFrame):
    if f.empty:
        no_match("the Case Explorer")
        return
    st.caption("Is this error a clear pattern an AI could catch, or does it need a person? "
               "Click a row to see what went wrong. Click a column header to sort.")
    f = metrics.discrepancy(f.reset_index(drop=True))
    table = pd.DataFrame({
        "company": f["entity.name"],
        "filed": f["report.filing-date"].dt.date,
        "problem": f["problem"],
        "statement": f["statement_kind"].replace("", DASH),
        "line item": f["item"],
        "period": [describe.period_text(a, b) for a, b in zip(f["period_start"], f["period_end"])],
        "reported": f["reported_value"],
        "parts add up to": f["calculated_value"],
        "gap %": f["rel_diff"],
        "unit": f["unit"],
        "warning signs": f.apply(flags_text, axis=1),
    })
    event = st.dataframe(table, hide_index=True, on_select="rerun", selection_mode="single-row",
                         key=f"explorer_table_{hash(tuple(f['case_id']))}", placeholder="", width="stretch",
                         column_config={"reported": st.column_config.NumberColumn(format="localized"),
                                        "parts add up to": st.column_config.NumberColumn(format="localized"),
                                        "gap %": st.column_config.NumberColumn(format="percent"),
                                        "line item": st.column_config.TextColumn(width="medium")})
    rows = event.selection.rows if event is not None else []
    if not rows or rows[0] >= len(f):
        st.info("Select a case to see what went wrong, the parts behind the number, and the original message.")
        return
    render_detail(f, f.iloc[rows[0]]["case_id"], queue)


def render_detail(f: pd.DataFrame, cid: str, queue: pd.DataFrame):
    row = f[f["case_id"] == cid].iloc[0]
    unit = row["unit"]
    st.divider()
    st.subheader(row["entity.name"])
    st.markdown(f"**{row['problem']}** · {row['statement'] or row['statement_kind'] or 'statement not named'} · "
                f"{describe.period_text(row['period_start'], row['period_end'])} · filed "
                f"{fmt_date(row['report.filing-date'])}")
    st.info(md(row["summary"]))

    if row["assertion.type"] == 15:
        st.markdown(describe.RULE_HELP[15])
    else:
        m = st.columns(3)
        m[0].metric("Reported", describe.fmt_money(row["reported_value"], unit))
        m[1].metric("Parts add up to", describe.fmt_money(row["calculated_value"], unit))
        gap = row["reported_value"] - row["calculated_value"] if pd.notna(row["calculated_value"]) else None
        gap_label = "Gap" if pd.isna(row["rel_diff"]) else f"Gap ({row['rel_diff']:.0%} of reported)"
        m[2].metric(gap_label, describe.fmt_money(abs(gap), unit) if gap is not None else DASH)
        pt = describe.parts_table(row, get_labels())
        if not pt.empty:
            st.markdown("**The parts behind the number**" + (" (by category)" if row["assertion.type"] == 117 else
                                                              " (lines listed under it)"))
            total = pd.DataFrame({"part": ["= Parts add up to", "Reported total"],
                                  "counts as": ["", ""],
                                  "value": [row["calculated_value"], row["reported_value"]]})
            st.dataframe(pd.concat([pt, total], ignore_index=True), hide_index=True,
                         column_config={"value": st.column_config.NumberColumn(format="localized")})
        note = why_no_discrepancy(row) if pd.isna(row["rel_diff"]) else ""
        if note:
            st.caption(note)

    flags = flags_text(row)
    if flags:
        st.markdown("**Warning signs:** " + flags + ". " + " ".join(
            describe.FLAG_HELP[k] for k in ("sign_flip", "period_after_filing") if row[k]))
    q = queue[queue["case_id"] == cid]
    if q.empty:
        st.markdown("**Review priority:** not in the review list with the current settings.")
    else:
        qr = q.iloc[0]
        st.markdown(f"**Review priority:** #{qr['rank']} of {len(queue)} "
                    f"({qr['points']} warning sign{'s' if qr['points'] != 1 else ''}: {plain_reasons(qr['reasons'])}).")
    url = row["report.sec-url"]
    if isinstance(url, str) and url.strip():
        st.link_button("Open the report on the SEC website", url.strip())

    with st.expander("Original DQC message and technical details"):
        st.text_area("Original DQC message", row["assertion.detail"], height=220, disabled=True)
        st.dataframe(pd.DataFrame([
            ("DQC rule code", row["assertion.code"]),
            ("XBRL line item (concept)", f"{row['concept_prefix']}:{row['concept']}"),
            ("Report type", row["report.document-type"]),
            ("Case id (internal)", row["case_id"]),
        ], columns=["field", "value"]), hide_index=True)


# ---------- tab: review queue ----------

def render_queue(queue: pd.DataFrame, f: pd.DataFrame):
    n_filtered = len(f)
    st.caption("Which errors should a person review first?")
    st.info("A simple point system, not AI and not validated: each error gets **one point for every "
            "warning sign** it shows. More points = higher on the list. Switch signs on or off below.")
    for c, r in zip(st.columns(len(RULE_ORDER)), RULE_ORDER):
        c.toggle(describe.FLAG_NAMES[r], key=f"q_{r}", help=describe.FLAG_HELP[r])
    st.slider("Large gap = reported number is at least this far off (% of the reported number)",
              0, HIST_MAX_PCT, step=1, key="q_threshold_pct", disabled=not st.session_state["q_large_gap"],
              help="Raise it to review only the biggest mismatches; lower it to catch smaller ones. A total reported as 0 while its parts are not always counts as a large gap.")
    if queue.empty:
        if not any(st.session_state[f"q_{r}"] for r in RULE_ORDER):
            st.info("The list is empty because every warning sign is switched off. Turn at least one on above.")
        elif n_filtered == 0:
            no_match("the Review Queue")
        else:
            st.info(f"None of the {n_filtered} filtered cases shows a warning sign that is on. Turn on more "
                    "signs, lower the large-gap threshold, or widen the sidebar filters.")
        return
    q = queue.merge(f[["case_id", "problem", "item"]], on="case_id", how="left")
    tied_ranks = q["rank"].duplicated(keep=False)
    priority = q["rank"].astype(str)
    priority.loc[tied_ranks] = priority.loc[tied_ranks] + " (tied)"
    view = pd.DataFrame({
        "priority": priority, "warning signs": q["points"], "why": q["reasons"].map(plain_reasons),
        "company": q["entity.name"], "problem": q["problem"], "line item": q["item"],
        "reported": q["reported_value"], "parts add up to": q["calculated_value"], "gap %": q["rel_diff"],
        "unit": q["unit"], "filed": q["report.filing-date"],
    })
    st.markdown(f"**{len(view)} errors to review**")
    st.dataframe(view, hide_index=True, placeholder="", column_config={
        "filed": st.column_config.DateColumn(format="YYYY-MM-DD"),
        "reported": st.column_config.NumberColumn(format="localized"),
        "parts add up to": st.column_config.NumberColumn(format="localized"),
        "gap %": st.column_config.NumberColumn(format="percent")})
    if tied_ranks.any():
        st.caption("Tied priorities have the same number of warning signs and the same gap. Their order is only for readability.")
    st.download_button("Download the review list (CSV)",
                       queue_csv(view, q["case_id"]).encode("utf-8"),
                       file_name="review_queue.csv", mime="text/csv")


# ---------- tab: agent evaluation ----------

def render_evaluation():
    st.caption("How we will grade an AI agent. The sidebar filters don't apply here: the test covers every report.")
    th = Thresholds()
    st.markdown(
        f"**Passing rule, fixed before any test.** For each step we take a cautious score: the low end of "
        f"the 95% confidence range of how often the agent is right. "
        f"At least **{th.ai:.0%}** → the step can go to **AI**. At least **{th.review:.0%}** → "
        f"**AI + a person double-checks**. Lower → a **person** does it. Fewer than {th.min_n} examples → "
        f"**too few cases** to tell. If the same agent is run several times, its worst run counts.")
    st.markdown("**The five steps of checking an error**")
    st.dataframe(pd.DataFrame({"step": [STEP_NAMES[k] for k in STEP_TEXT],
                               "what the agent must do": list(STEP_TEXT.values())}), hide_index=True)

    design = get_design()
    if not design:
        st.info("Tasks not built yet. Run `python eval/build_tasks.py` from the repo root.")
        return
    tasks, key = design
    st.subheader("Test tasks")
    st.caption("One task = one report folder × one kind of check: 157 folders, because APA Corp. and "
               "Apache Corp. filed in the same folder (158 reports). Some tasks have known errors; the others "
               "have none and should come back empty, which tests for false alarms. 'Practice' reports are "
               "for tuning the agent's instructions; 'test' reports give the reported scores.")
    ts = task_summary(tasks)
    st.dataframe(pd.DataFrame({
        "set": ts["split"].map({"dev": "practice", "test": "test"}),
        "kind of check": ts["rule_type"].map(describe.RULE_NAMES),
        "tasks": ts["tasks"], "with a known error": ts["positive"],
        "with no known error": ts["assumed_clean"], "known errors": ts["cases"]}), hide_index=True)

    results = get_results()
    st.subheader("Measured results")
    if not results:
        st.info("No AI agent has been graded yet, so this part is empty on purpose: we don't show made-up "
                "results. Once an agent is run on the test tasks, its scores appear here.")
    else:
        m, v = results
        st.markdown(f"Runs scored: {', '.join(sorted(m['run'].unique()))}")
        st.dataframe(verdict_grid(v))
        with st.expander("Why each cell got its verdict"):
            st.dataframe(v, hide_index=True)
        render_metric_chart(m, th)
        with st.expander("All step metrics"):
            st.dataframe(m, hide_index=True, column_config={
                c: st.column_config.NumberColumn(format="percent") for c in ("rate", "ci_low", "ci_high")})

    st.subheader("Best a perfect agent could get")
    split = st.radio("Reports used", ["test", "all"], horizontal=True, key="power_split",
                     format_func={"test": "Test only", "all": "Test + practice"}.get,
                     help="Adding the practice reports gives more examples, but those were used for tuning.")
    v, m = best_possible(tasks, key, split=split)
    st.caption("Even an agent that is right every time can only prove as much as the number of examples allows. "
               "This is a limit of the test, not a result.")
    st.dataframe(verdict_grid(v, ceiling=True))
    with st.expander("How many examples each score is based on"):
        g = m[m["gate"]]
        st.dataframe(pd.DataFrame({
            "kind of check": g["rule_type"].map(describe.RULE_NAMES), "step": g["step"].map(STEP_NAMES),
            "what is measured": g["metric"], "examples": g["n"], "best cautious score": g["ci_low"]}),
            hide_index=True, column_config={"best cautious score": st.column_config.NumberColumn(format="percent")})


def render_metric_chart(m: pd.DataFrame, th: Thresholds):
    """Rate with its 95% interval for every gate metric, one panel per rule type."""
    g = m[m["gate"] & (m["n"] > 0)].copy()
    g["label"] = g["step"].map(STEP_NAMES) + " · " + g["metric"]
    types = sorted(g["rule_type"].unique())
    fig = make_subplots(rows=1, cols=len(types), shared_yaxes=True,
                        subplot_titles=[TYPE_LABELS.get(t, str(t)) for t in types])
    palette = [BASE_COLOR, HIGHLIGHT_COLOR, "#54A24B", "#ECA82C", "#B279A2", "#9D755D"]
    for i, t in enumerate(types, 1):
        for j, (run, part) in enumerate(g[g["rule_type"] == t].groupby("run")):
            fig.add_trace(go.Scatter(
                x=part["rate"], y=part["label"], mode="markers", name=run, legendgroup=run,
                showlegend=i == 1, marker=dict(color=palette[j % len(palette)], size=9),
                error_x=dict(type="data", symmetric=False, array=part["ci_high"] - part["rate"],
                             arrayminus=part["rate"] - part["ci_low"]),
                customdata=part[["k", "n"]],
                hovertemplate="%{y}<br>%{x:.1%} (%{customdata[0]} / %{customdata[1]})<extra>" + run + "</extra>"),
                row=1, col=i)
        for x, dash in ((th.ai, "solid"), (th.review, "dot")):
            fig.add_vline(x=x, line_dash=dash, line_color="#888", row=1, col=i)
    fig.update_xaxes(range=[0, 1.02], tickformat=".0%")
    fig.update_layout(height=120 + 40 * g["label"].nunique(), margin=dict(t=40, b=10),
                      legend_title_text="run")
    st.plotly_chart(fig, width="stretch")
    st.caption(f"Dots are rates; bars are 95% Wilson intervals. Solid line: AI bar ({th.ai:.0%}); "
               f"dotted: review bar ({th.review:.0%}). A step passes on its interval's left end.")


# ---------- main ----------

def main():
    st.set_page_config(page_title="DQC Audit: what can AI take over?", layout="wide")
    init_state()
    df = get_clean()
    f = apply_filters(df, filter_spec())
    render_sidebar(df, len(f))
    queue = rank_cases(f, triage_config())

    st.title("DQC audit: which steps can AI take over?")
    tabs = st.tabs(TABS, key="active_tab", on_change="rerun")
    # State-tracked tabs rerun the app when a tab is chosen.  Render only the
    # selected panel so the rerun keeps the user's tab selection intact.
    if tabs[0].open:
        with tabs[0]:
            render_project(df)
    if tabs[1].open:
        with tabs[1]:
            render_overview(f)
    if tabs[2].open:
        with tabs[2]:
            render_explorer(f, queue)
    if tabs[3].open:
        with tabs[3]:
            render_queue(queue, f)
    if tabs[4].open:
        with tabs[4]:
            render_evaluation()


main()
