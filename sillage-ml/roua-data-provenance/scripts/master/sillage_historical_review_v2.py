#!/usr/bin/env python3
"""SILLAGE: conservative reclassification of historical V1 candidates.
Does not modify V1, legacy snapshots, raw data, or Git.
Python 3.12 stdlib only.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
from uuid import uuid4

CORE_COLS = [
    "source_family", "source_row", "observation_id", "topic_id", "country_iso2",
    "wiki_project", "period_start", "period_end", "value", "unit", "metric",
    "frequency", "source", "normalization_scope_id", "source_url", "page_url",
    "query_original", "raw_file", "is_synthetic", "quality_flags",
    "dataset_partition", "license", "qa_status", "qa_reasons",
]
EXTRA = ["review_v2_status", "review_v2_explanation", "value_exact_for_analysis", "censored_upper_bound", "market_attribution_verified"]
INPUTS = {
    "gt_candidates": "google_trends_normalized_candidates.csv",
    "gt_review": "google_trends_review_or_quarantine.csv",
    "wiki_candidates": "wikimedia_normalized_candidates.csv",
    "wiki_review": "wikimedia_review_or_quarantine.csv",
}
OUTPUTS = {
    "gt_structural": "google_trends_structural_candidates.csv",
    "gt_censored": "google_trends_censored_lt1_review.csv",
    "gt_other": "google_trends_other_review.csv",
    "wiki_language": "wikimedia_language_only_candidates.csv",
    "wiki_mapping": "wikimedia_mapping_review.csv",
    "wiki_out_scope": "wikimedia_out_of_scope.csv",
    "wiki_other": "wikimedia_other_review.csv",
}

def digest(path: Path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for buf in iter(lambda: f.read(1024 * 1024), b""):
            h.update(buf)
    return h.hexdigest()

def flags_of(s: str) -> set[str]:
    try:
        flags = json.loads(s or "[]")
    except (json.JSONDecodeError, TypeError):
        return {"__INVALID_FLAG_JSON__"}
    if not isinstance(flags, list):
        return {"__INVALID_FLAG_LIST__"}
    return set(str(x) for x in flags)

def pick_v1(base: Path, supplied: str | None) -> Path:
    if supplied:
        p = Path(supplied)
        if not p.is_absolute():
            p = base / p
        return p.resolve()
    folder = base / "03_clean" / "historical_signals"
    runs = sorted(p for p in folder.glob("run_*") if p.is_dir() and all((p / v).is_file() for v in INPUTS.values()))
    if not runs:
        raise SystemExit("Aucun dossier V1 complet. Utilise --v1-run CHEMIN")
    return runs[-1]

def main():
    parser = argparse.ArgumentParser(description="Audit de classification V2 (non destructif)")
    parser.add_argument("--v1-run", default=None, help="Dossier run V1; auto-détection sinon")
    parser.add_argument("--base", default=None, help="Dossier SILLAGE_DATA_MASTER_V1 si script déplacé")
    args = parser.parse_args()
    base = Path(args.base).resolve() if args.base else Path(__file__).resolve().parents[1]
    v1 = pick_v1(base, args.v1_run)
    inputs = {k: v1 / v for k, v in INPUTS.items()}
    for key, path in inputs.items():
        if not path.is_file():
            raise SystemExit(f"Fichier V1 manquant: {key} — {path}")
    baseout = base / "03_clean" / "historical_signals"
    baseout.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = baseout / f"review_v2_{stamp}_{uuid4().hex[:6]}"
    output.mkdir(mode=0o755, exist_ok=False)

    writers, handles = {}, []
    counts = Counter()
    inputs_count = Counter()
    input_hashes = {key: digest(path) for key, path in inputs.items()}
    try:
        for key, name in OUTPUTS.items():
            f = (output / name).open("x", encoding="utf-8", newline="")
            handles.append(f)
            writer = csv.DictWriter(f, fieldnames=CORE_COLS + EXTRA, extrasaction="ignore")
            writer.writeheader()
            writers[key] = writer

        for source_key, path in inputs.items():
            with path.open("r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                missing = set(CORE_COLS) - set(reader.fieldnames or [])
                if missing:
                    raise RuntimeError(f"Colonnes manquantes dans {path.name}: {sorted(missing)}")
                for row in reader:
                    inputs_count[source_key] += 1
                    fl = flags_of(row.get("quality_flags", ""))
                    is_synthetic = row.get("is_synthetic", "").strip().lower() in ("true", "1", "yes")
                    source = "wiki" if source_key.startswith("wiki_") else "gt"
                    value = row.get("value", "")
                    # The exact signal retains raw value. The additional field below
                    # is blank for censored and uncertain observations.
                    row.update({
                        "value_exact_for_analysis": "",
                        "censored_upper_bound": "",
                        "market_attribution_verified": "false" if source == "wiki" else "not_assessed",
                    })
                    if source == "gt":
                        if fl == {"inferieur_a_1"} and not is_synthetic:
                            key, status, reason = "gt_censored", "CENSORED_LT1_REVIEW", "value raw is proxy 0.5; NOT a measured value; original is <1"
                            row["censored_upper_bound"] = "1"
                        elif not fl and not is_synthetic:
                            key, status, reason = "gt_structural", "STRUCTURAL_CANDIDATE", "Google Trends scopes not directly comparable; provenance/rights pending"
                            row["value_exact_for_analysis"] = value
                        else:
                            key, status, reason = "gt_other", "OTHER_REVIEW", "Flags or synthetic marker require expert review"
                    else:
                        # Never interpret a Wikimedia language as a consumer country.
                        if "hors_perimetre" in fl:
                            key, status, reason = "wiki_out_scope", "OUT_OF_SCOPE_HOLD", "outside food remit; retained, excluded from eligible food candidates"
                        elif "mapping_a_verifier" in fl:
                            key, status, reason = "wiki_mapping", "CONCEPT_PAGE_MAPPING_REVIEW", "Wikipedia concept-to-page mapping requires manual check"
                        elif fl == {"langue_non_pays"} and not is_synthetic:
                            key, status, reason = "wiki_language", "LANGUAGE_ONLY_CANDIDATE", "valid as language-project pageview reference only, NOT country demand"
                            row["value_exact_for_analysis"] = value
                        else:
                            key, status, reason = "wiki_other", "OTHER_REVIEW", "Unrecognized flag(s), missing flag, or synthetic marker"
                    row["review_v2_status"] = status
                    row["review_v2_explanation"] = reason
                    writers[key].writerow(row)
                    counts[key] += 1
    finally:
        for f in handles:
            f.close()

    expected_gt = inputs_count["gt_candidates"] + inputs_count["gt_review"]
    expected_wiki = inputs_count["wiki_candidates"] + inputs_count["wiki_review"]
    gt_sum = sum(counts[k] for k in OUTPUTS if k.startswith("gt_"))
    wiki_sum = sum(counts[k] for k in OUTPUTS if k.startswith("wiki_"))
    if expected_gt != gt_sum or expected_wiki != wiki_sum:
        raise RuntimeError(f"Conservation échouée: GT {expected_gt}/{gt_sum}, wiki {expected_wiki}/{wiki_sum}")

    report = {
        "version": "sillage_historical_review_v2",
        "date_utc": datetime.now(timezone.utc).isoformat(),
        "v1_run": str(v1),
        "output": str(output),
        "input_files_sha256": {str(inputs[k]):v for k,v in input_hashes.items()},
        "rows_per_input": dict(inputs_count),
        "rows_per_output": dict(counts),
        "conservation_check": {"gt_input": expected_gt, "gt_output": gt_sum,
                               "wiki_input": expected_wiki, "wiki_output": wiki_sum,
                               "passed": True},
        "notes": [
            "Original V1 and raw data are not edited or deleted.",
            "Language-based Wikipedia pageviews are not assigned to countries.",
            "GT inferieur_a_1 remains censored (<1); original proxy 0.5 retained, not an exact value.",
            "Out-of-scope records retained in separate file, not counted as food candidates.",
            "Structural candidacy is not training approval nor rights certification.",
            "Wikimedia 12,690 observation legacy version still unreconciled.",
            "No data imputation, no Git, no model training.",
        ]
    }
    with (output / "qa_review_v2.json").open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("=== SILLAGE HISTORICAL REVIEW V2 ===")
    print("V1 conservée :", v1)
    print("V2 :", output)
    print("Google Trends : valid_structural={}, censored_lt1={}, other_review={}".format(counts['gt_structural'],counts['gt_censored'],counts['gt_other']))
    print("Wikimedia : language_only={}, mapping_review={}, out_of_scope={}, other_review={}".format(counts['wiki_language'],counts['wiki_mapping'],counts['wiki_out_scope'],counts['wiki_other']))
    print("Conservation GT",expected_gt,"/",gt_sum,"| Wiki",expected_wiki,"/",wiki_sum)
    print("Rapport :", output / "qa_review_v2.json")
    print("AUCUN RAW MODIFIE — AUCUN GIT — AUCUN ENTRAINEMENT")

if __name__ == "__main__":
    main()
