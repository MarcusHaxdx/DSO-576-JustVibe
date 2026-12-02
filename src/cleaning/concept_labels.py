"""Build data/clean/concept_labels.csv: the plain English label each filing gives its concepts.

The dashboard shows "Net cash provided by (used in) operating activities" instead of
us-gaap:NetCashProvidedByUsedInOperatingActivities. Labels come from each filing's own label
linkbase (*_lab.xml) in herculean_data/, which is git-ignored, so this script is run locally
and its small output CSV is committed. Only concepts that appear in the clean data (the failing
concept, and the parts listed in each DQC message) are kept.

Run from the repo root:  python src/cleaning/concept_labels.py
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from analysis.describe import parts  # noqa: E402

XBRL_DIR = REPO / "herculean_data" / "auditing_env" / "XBRL"
CLEAN = REPO / "data" / "clean" / "auditing_clean.csv"
OUT = REPO / "data" / "clean" / "concept_labels.csv"

XLINK = "{http://www.w3.org/1999/xlink}"
ROLE_PREF = ["/role/label", "/role/terseLabel", "/role/verboseLabel"]


def read_labels(lab_file: Path) -> dict:
    """{local concept name: label} from one label linkbase, preferring the standard label."""
    loc_to_name, res_labels, arcs = {}, {}, []
    for _, el in ET.iterparse(lab_file):
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "loc":
            href = el.get(XLINK + "href", "")
            frag = href.rsplit("#", 1)[-1]
            loc_to_name[el.get(XLINK + "label")] = frag.split("_", 1)[-1] if "_" in frag else frag
        elif tag == "label":
            role = el.get(XLINK + "role", "")
            res_labels.setdefault(el.get(XLINK + "label"), []).append((role, (el.text or "").strip()))
        elif tag == "labelArc":
            arcs.append((el.get(XLINK + "from"), el.get(XLINK + "to")))
    out = {}
    for frm, to in arcs:
        name = loc_to_name.get(frm)
        if not name or to not in res_labels:
            continue
        cands = res_labels[to]
        for pref in ROLE_PREF:
            hit = [text for role, text in cands if role.endswith(pref) and text]
            if hit:
                out.setdefault(name, hit[0])
                break
    return out


def clean_label(text: str) -> str:
    text = re.sub(r"\s*\[(Member|Axis|Domain|Line Items|Abstract)\]\s*$", "", text).strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1].strip()
    return text


def main():
    df = pd.read_csv(CLEAN)
    wanted = {}
    for _, r in df.iterrows():
        names = wanted.setdefault(r["folder_name"], set())
        names.add(r["concept"])
        names.update(p["name"] for p in parts(r["assertion.detail"], r["assertion.type"]))

    rows, missing_files = [], 0
    for folder, names in sorted(wanted.items()):
        labs = list((XBRL_DIR / folder).glob("*_lab.xml"))
        if not labs:
            missing_files += 1
            continue
        found = read_labels(labs[0])
        for name in sorted(names):
            if name in found:
                rows.append((folder, name, clean_label(found[name])))
    out = pd.DataFrame(rows, columns=["folder_name", "name", "label"])
    out.to_csv(OUT, index=False)
    total = sum(len(v) for v in wanted.values())
    print(f"{len(out)} of {total} names labelled; {missing_files} filings have no label file -> {OUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()
