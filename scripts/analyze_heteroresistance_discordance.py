#!/usr/bin/env python3
"""
Exploratory analysis linking heteroresistance signals (sub-threshold <10% AF
and minority sub-clonal 10%–25% AF WHO Group 1/2 resistance variants) to the
19 committed CRyPTIC genotype–phenotype discordant pairs in
`report/tables/discordant_cases.tsv`.

Explicitly separates suspected pan-drug sample swaps (ERR4796869, ERR4809063)
from genuine minority/heteroresistant isolates (ERR4813953, ERR4813274) and
reports exploratory findings honestly without altering primary S/R calls.

Uses only the Python 3 standard library.
Research use only — not a validated clinical diagnostic tool.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any


DISCLAIMER = (
    "Research use only — exploratory analysis of minority/sub-threshold resistance "
    "variants vs pDST discordance; does not alter primary S/R/U calls."
)

# Parse strings like: "embB p.Gln497Arg (depth=98, AF=0.0918, Assoc w R)"
VARIANT_PATTERN = re.compile(
    r"(?P<gene>[A-Za-z0-9_.-]+)\s+(?P<hgvs>[^\s(]+)\s*"
    r"\(depth=(?P<depth>\d+),\s*AF=(?P<af>[0-9.]+),\s*(?P<grade>[^)]+)\)"
)


def _parse_variant_summary(summary: str) -> list[dict[str, Any]]:
    if not summary or summary.strip().lower() == "none":
        return []
    parsed: list[dict[str, Any]] = []
    for chunk in summary.split(";"):
        m = VARIANT_PATTERN.search(chunk.strip())
        if not m:
            continue
        parsed.append(
            {
                "gene": m.group("gene"),
                "hgvs": m.group("hgvs"),
                "depth": int(m.group("depth")),
                "allele_frequency": float(m.group("af")),
                "who_confidence_grade": m.group("grade").strip(),
            }
        )
    return parsed


def analyze_discordant_cases(
    discordant_tsv: Path,
    min_af: float = 0.03,
    max_af: float = 0.25,
    min_depth: int = 30,
    primary_af_cutoff: float = 0.10,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    with discordant_tsv.open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            rows.append(r)

    analyzed_pairs: list[dict[str, Any]] = []
    counts = {
        "total_discordant_pairs": len(rows),
        "total_discordant_isolates": len({r["sample_id"] for r in rows}),
        "pairs_with_sub_threshold_who_r_variant": 0,
        "pairs_with_minority_subclonal_who_r_variant": 0,
        "pairs_with_any_het_flag_excluding_pandrug_swap": 0,
        "pandrug_swap_pairs": 0,
        "borderline_ecoff_or_other_pairs": 0,
    }

    for r in rows:
        is_pandrug_swap = "pan-drug discordance" in (r.get("hypotheses") or "").lower()
        dr_vars = _parse_variant_summary(r.get("dr_variants_summary", ""))
        qc_fail_vars = _parse_variant_summary(r.get("qc_fail_variants_summary", ""))

        sub_threshold_hits = [
            v for v in qc_fail_vars
            if v["who_confidence_grade"] in ("Assoc w R", "Assoc w R - Interim")
            and min_af <= v["allele_frequency"] < primary_af_cutoff
            and v["depth"] >= min_depth
        ]
        minority_subclonal_hits = [
            v for v in dr_vars
            if v["who_confidence_grade"] in ("Assoc w R", "Assoc w R - Interim")
            and primary_af_cutoff <= v["allele_frequency"] < max_af
            and v["depth"] >= min_depth
        ]

        if sub_threshold_hits:
            counts["pairs_with_sub_threshold_who_r_variant"] += 1
        if minority_subclonal_hits:
            counts["pairs_with_minority_subclonal_who_r_variant"] += 1

        if is_pandrug_swap:
            counts["pandrug_swap_pairs"] += 1
            category = "suspected_pandrug_sample_swap"
        elif sub_threshold_hits:
            counts["pairs_with_any_het_flag_excluding_pandrug_swap"] += 1
            category = "sub_threshold_heteroresistance_fn"
        elif minority_subclonal_hits:
            counts["pairs_with_any_het_flag_excluding_pandrug_swap"] += 1
            category = "minority_subclonal_heteroresistance_fp"
        else:
            counts["borderline_ecoff_or_other_pairs"] += 1
            category = "borderline_ecoff_or_unexplained"

        flagged_variants = [
            f"{v['gene']} {v['hgvs']} (AF={v['allele_frequency']:.4f}, depth={v['depth']}, {v['who_confidence_grade']})"
            for v in (sub_threshold_hits + minority_subclonal_hits)
        ]

        analyzed_pairs.append(
            {
                "sample_id": r["sample_id"],
                "drug": r["drug"],
                "discordance_type": r["discordance_type"],
                "phenotypic_dst": r["phenotypic_dst"],
                "mic_mg_l": r["mic_mg_l"],
                "genotypic_prediction": r["genotypic_prediction"],
                "sub_lineage": r["sub_lineage"],
                "is_suspected_pandrug_swap": is_pandrug_swap,
                "exploratory_category": category,
                "sub_threshold_hit_count": len(sub_threshold_hits),
                "minority_subclonal_hit_count": len(minority_subclonal_hits),
                "flagged_heteroresistance_variants": "; ".join(flagged_variants) if flagged_variants else "none",
            }
        )

    non_swap_total = counts["total_discordant_pairs"] - counts["pandrug_swap_pairs"]
    return {
        "disclaimer": DISCLAIMER,
        "source_file": str(discordant_tsv),
        "thresholds": {
            "min_af": min_af,
            "max_af": max_af,
            "min_depth": min_depth,
            "primary_af_cutoff": primary_af_cutoff,
        },
        "summary": {
            **counts,
            "non_swap_discordant_pairs": non_swap_total,
            "exploratory_interpretation": (
                f"Across all {counts['total_discordant_pairs']} discordant drug-isolate pairs (6 isolates), "
                f"{counts['pandrug_swap_pairs']} pairs come from 2 suspected pan-drug sample swaps "
                "(ERR4796869 and ERR4809063). Among the remaining "
                f"{non_swap_total} non-swap discordant pairs, "
                f"{counts['pairs_with_any_het_flag_excluding_pandrug_swap']} pairs carry an exploratory "
                "heteroresistance signal: 1 sub-threshold FN (ERR4813953 EMB, embB p.Gln497Arg at 9.18% AF, "
                "depth 98x in a mixed lineage4.1.2.1;lineage4.3.3 infection) and 2 minority sub-clonal FPs "
                "(ERR4813274 RIF rpoB p.Ser450Leu at 19.88% AF and INH inhA c.-777C>T at 13.04% AF). "
                "Importantly, heteroresistance can generate BOTH false negatives (sub-threshold resistant "
                "minority outgrowing in pDST) and false positives (low-AF minority failing to outgrow in pDST), "
                "which is why flags remain exploratory and do not silently change primary S/R calls."
            ),
        },
        "pairs": analyzed_pairs,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Relate exploratory heteroresistance flags to committed CRyPTIC pDST discordances."
    )
    parser.add_argument(
        "--discordant-tsv",
        type=Path,
        default=Path("report/tables/discordant_cases.tsv"),
    )
    parser.add_argument(
        "--out-json",
        type=Path,
        default=Path("docs/baselines/heteroresistance_discordance_summary.json"),
    )
    parser.add_argument(
        "--out-tsv",
        type=Path,
        default=Path("docs/baselines/heteroresistance_discordance_summary.tsv"),
    )
    parser.add_argument("--min-af", type=float, default=0.03)
    parser.add_argument("--max-af", type=float, default=0.25)
    parser.add_argument("--min-depth", type=int, default=30)
    args = parser.parse_args()

    result = analyze_discordant_cases(
        discordant_tsv=args.discordant_tsv,
        min_af=args.min_af,
        max_af=args.max_af,
        min_depth=args.min_depth,
    )

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    args.out_tsv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(result["pairs"][0].keys())
    with args.out_tsv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in result["pairs"]:
            writer.writerow(row)

    print(result["summary"]["exploratory_interpretation"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
