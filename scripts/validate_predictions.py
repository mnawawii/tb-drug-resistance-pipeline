#!/usr/bin/env python3
"""
Validate TB-Profiler genotypic drug-resistance predictions against CRyPTIC
phenotypic drug susceptibility testing (pDST).

Computes per-drug TP, TN, FP, FN, sensitivity, specificity, PPV, and NPV with
95% Wilson score confidence intervals, applies pre-specified exclusion rules
(QC failures, missing/non-HIGH phenotypes), and extracts detailed variant,
depth, allele-frequency, and hypothesis annotations for every discordant case.

Research use only — not a clinical diagnostic tool.
Uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any


Z_95 = 1.959963984540054  # Standard normal 97.5th percentile

PRIMARY_DRUGS = (
    "rifampicin",
    "isoniazid",
    "ethambutol",
    "levofloxacin",
    "moxifloxacin",
    "amikacin",
)

# Candidate genes per drug used to surface uncatalogued / Group 3 / qc_fail variants
DRUG_CANDIDATE_GENES: dict[str, set[str]] = {
    "rifampicin": {"rpoB", "rpoC", "rpoA"},
    "isoniazid": {"katG", "fabG1", "inhA", "ahpC", "kasA", "ndh", "furA", "mshA"},
    "ethambutol": {"embB", "embA", "embC", "embR", "ubiA", "aftA"},
    "levofloxacin": {"gyrA", "gyrB"},
    "moxifloxacin": {"gyrA", "gyrB"},
    "amikacin": {"rrs", "eis", "tlyA", "whiB7", "aftB"},
    "bedaquiline": {"Rv0678", "mmpR5", "atpE", "pepQ", "Rv1979c"},
    "linezolid": {"rplC", "rrl"},
}

ECOFF_MG_L: dict[str, float] = {
    "rifampicin": 0.5,
    "isoniazid": 0.1,
    "ethambutol": 4.0,
    "levofloxacin": 1.0,
    "moxifloxacin": 1.0,
    "amikacin": 1.0,
}

# Pre-specified evaluation rules documented in outputs
EXCLUSION_POLICY = {
    "qc_failures": (
        "Samples flagged FAIL in qc_summary.tsv (genome_median_depth < 30x, "
        "pct_reads_mapped < 90%, or genome_cov_10x_pct < 95%) are excluded from "
        "the primary per-drug validation metrics and reported separately."
    ),
    "missing_or_low_quality_phenotypes": (
        "For each drug independently, isolates with missing (NA), intermediate (I), "
        "or non-HIGH quality CRyPTIC phenotypes are excluded from that drug's "
        "confusion matrix and counted under n_excluded_phenotype."
    ),
    "uncertain_variants": (
        "Following the WHO mutation catalogue binary interpretation rule, only "
        "TB-Profiler dr_variants (WHO Group 1 'Assoc w R' and Group 2 'Assoc w R - Interim') "
        "predict phenotypic resistance (R). Variants in other_variants (including WHO "
        "Group 3 'Uncertain significance' and uncatalogued variants) do not trigger a "
        "resistance call (predicted S), but are logged for every discordant case."
    ),
}


def wilson_ci(successes: int, total: int, z: float = Z_95) -> tuple[float | None, float | None, float | None]:
    """
    Compute point estimate and 95% Wilson score confidence interval for a binomial proportion.

    Returns (proportion, ci_low, ci_high) in [0.0, 1.0], or (None, None, None) if total == 0.
    """
    if total < 0 or successes < 0 or successes > total:
        raise ValueError(f"Invalid binomial counts: successes={successes}, total={total}")
    if total == 0:
        return (None, None, None)

    p = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    margin = (z * math.sqrt((p * (1.0 - p) / total) + (z2 / (4.0 * total * total)))) / denom
    low = max(0.0, center - margin)
    high = min(1.0, center + margin)
    return (p, low, high)


def compute_binary_metrics(tp: int, tn: int, fp: int, fn: int) -> dict[str, Any]:
    """Compute sensitivity, specificity, PPV, NPV, and accuracy with 95% Wilson CIs."""
    sens, sens_lo, sens_hi = wilson_ci(tp, tp + fn)
    spec, spec_lo, spec_hi = wilson_ci(tn, tn + fp)
    ppv, ppv_lo, ppv_hi = wilson_ci(tp, tp + fp)
    npv, npv_lo, npv_hi = wilson_ci(tn, tn + fn)
    acc, acc_lo, acc_hi = wilson_ci(tp + tn, tp + tn + fp + fn)

    def _fmt(val: float | None) -> float | None:
        return round(val * 100.0, 2) if val is not None else None

    return {
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "n_evaluated": tp + tn + fp + fn,
        "n_pheno_r": tp + fn,
        "n_pheno_s": tn + fp,
        "sensitivity_pct": _fmt(sens),
        "sensitivity_ci_low_pct": _fmt(sens_lo),
        "sensitivity_ci_high_pct": _fmt(sens_hi),
        "specificity_pct": _fmt(spec),
        "specificity_ci_low_pct": _fmt(spec_lo),
        "specificity_ci_high_pct": _fmt(spec_hi),
        "ppv_pct": _fmt(ppv),
        "ppv_ci_low_pct": _fmt(ppv_lo),
        "ppv_ci_high_pct": _fmt(ppv_hi),
        "npv_pct": _fmt(npv),
        "npv_ci_low_pct": _fmt(npv_lo),
        "npv_ci_high_pct": _fmt(npv_hi),
        "accuracy_pct": _fmt(acc),
        "accuracy_ci_low_pct": _fmt(acc_lo),
        "accuracy_ci_high_pct": _fmt(acc_hi),
    }


def _variant_record(var: dict[str, Any], drug: str, category: str) -> dict[str, Any]:
    drugs_list = var.get("drugs") or var.get("annotation") or []
    confidences = []
    comments = []
    for entry in drugs_list:
        if isinstance(entry, dict) and (entry.get("drug") == drug or not entry.get("drug")):
            if entry.get("confidence"):
                confidences.append(str(entry["confidence"]))
            if entry.get("comment"):
                comments.append(str(entry["comment"]))
    return {
        "category": category,
        "gene": var.get("gene_name") or var.get("locus_tag") or "unknown",
        "change": var.get("change") or var.get("protein_change") or var.get("nucleotide_change") or "NA",
        "nucleotide_change": var.get("nucleotide_change") or "NA",
        "type": var.get("type") or "NA",
        "depth": var.get("depth"),
        "freq": round(float(var["freq"]), 4) if var.get("freq") is not None else None,
        "filter": var.get("filter") or "NA",
        "confidence": "; ".join(dict.fromkeys(confidences)) if confidences else "Uncatalogued",
        "comment": "; ".join(dict.fromkeys(comments)) if comments else "",
    }


def extract_drug_variants(tb_data: dict[str, Any], drug: str) -> dict[str, list[dict[str, Any]]]:
    """Extract dr_variants, candidate-gene other_variants, and qc_fail_variants for a drug."""
    cand_genes = DRUG_CANDIDATE_GENES.get(drug, set())
    dr_hits: list[dict[str, Any]] = []
    other_hits: list[dict[str, Any]] = []
    qc_fail_hits: list[dict[str, Any]] = []

    for var in tb_data.get("dr_variants", []) or []:
        drugs_entries = var.get("drugs") or var.get("annotation") or []
        matched = any(isinstance(e, dict) and e.get("drug") == drug for e in drugs_entries)
        if matched:
            dr_hits.append(_variant_record(var, drug, "dr_variant"))

    for var in tb_data.get("other_variants", []) or []:
        gene = var.get("gene_name") or var.get("locus_tag") or ""
        assoc_drugs = set(var.get("gene_associated_drugs") or [])
        drugs_entries = var.get("drugs") or var.get("annotation") or []
        drug_annotated = any(isinstance(e, dict) and e.get("drug") == drug for e in drugs_entries)
        if drug_annotated or drug in assoc_drugs or gene in cand_genes:
            # Skip purely synonymous variants unless explicitly annotated for the drug
            if var.get("type") == "synonymous_variant" and not drug_annotated:
                continue
            other_hits.append(_variant_record(var, drug, "other_variant"))

    for var in tb_data.get("qc_fail_variants", []) or []:
        gene = var.get("gene_name") or var.get("locus_tag") or ""
        assoc_drugs = set(var.get("gene_associated_drugs") or [])
        drugs_entries = var.get("drugs") or var.get("annotation") or []
        drug_annotated = any(isinstance(e, dict) and e.get("drug") == drug for e in drugs_entries)
        if drug_annotated or drug in assoc_drugs or gene in cand_genes:
            qc_fail_hits.append(_variant_record(var, drug, "qc_fail_variant"))

    return {
        "dr_variants": dr_hits,
        "other_variants": other_hits,
        "qc_fail_variants": qc_fail_hits,
    }


def _parse_mic_numeric(mic_str: str) -> float | None:
    cleaned = (mic_str or "").strip().lstrip("<>=").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def generate_hypotheses(
    drug: str,
    discordance_type: str,
    mic: str,
    sub_lineage: str,
    dr_vars: list[dict[str, Any]],
    other_vars: list[dict[str, Any]],
    qc_fail_vars: list[dict[str, Any]],
    qc_row: dict[str, Any],
) -> list[str]:
    """Generate biologically plausible, evidence-grounded explanations explicitly labelled as hypotheses."""
    hyps: list[str] = []
    mic_str = (mic or "").strip()
    mic_val = _parse_mic_numeric(mic_str)
    ecoff = ECOFF_MG_L.get(drug)
    is_mixed_lineage = ";" in (sub_lineage or "")

    if is_mixed_lineage:
        hyps.append(
            f"Hypothesis: Mixed/polyclonal M. tuberculosis infection ({sub_lineage}) — "
            "competing subpopulations can cause discrepant bulk pDST vs WGS allele frequencies."
        )

    if discordance_type == "FP":
        # Genotypic R, phenotypic S
        if mic_val is not None and ecoff is not None and not mic_str.startswith("<") and mic_val >= ecoff * 0.5:
            hyps.append(
                f"Hypothesis: Borderline MIC ({mic_str} mg/L vs CRyPTIC ECOFF {ecoff} mg/L) — "
                "resistance-associated mutations (especially low-level embB/rpoB/gyrA/inhA variants) "
                "frequently produce MICs straddling the ECOFF/critical concentration."
            )
        if any((v.get("freq") or 1.0) < 0.8 for v in dr_vars):
            hyps.append(
                "Hypothesis: Sub-clonal heteroresistance or minor cross-contamination (allele frequency < 0.80) — "
                "minority resistant subpopulation detected by deep WGS may not outgrow the susceptible majority "
                "during broth microdilution."
            )
        if any("Interim" in (v.get("confidence") or "") for v in dr_vars):
            hyps.append(
                "Hypothesis: WHO Group 2 ('Assoc w R - Interim') variant with incomplete penetrance "
                "or modest MIC elevation."
            )
        if drug == "ethambutol" and any(v.get("gene") == "embB" for v in dr_vars):
            hyps.append(
                "Hypothesis: Known phenotypic variability of ethambutol pDST near the ECOFF for canonical embB mutations."
            )
        if drug in {"levofloxacin", "moxifloxacin"} and any(
            v.get("gene") in {"gyrA", "gyrB"} for v in dr_vars
        ):
            hyps.append(
                "Hypothesis: Low-level fluoroquinolone resistance mutation (e.g., gyrA A90V/D94H) "
                "producing an MIC at or just below the 1.0 mg/L broth microdilution ECOFF."
            )
        if not hyps:
            hyps.append(
                "Hypothesis: Incomplete penetrance of the called resistance mutation, epistatic "
                "effects, or pDST MIC near the binary ECOFF threshold."
            )
    else:
        # FN: Genotypic S, phenotypic R
        if qc_fail_vars:
            hyps.append(
                "Hypothesis: Candidate resistance variant present in qc_fail_variants (sub-threshold "
                "allele frequency <10% or low depth filtered out by default TB-Profiler calling cutoffs)."
            )
        if other_vars:
            hyps.append(
                "Hypothesis: Uncatalogued or WHO Group 3 ('Uncertain significance') mutation in a "
                "candidate resistance gene not graded as Group 1/2 in WHO v3."
            )
        if (
            mic_val is not None
            and ecoff is not None
            and not mic_str.startswith(">")
            and mic_val <= ecoff * 2.0
        ):
            hyps.append(
                f"Hypothesis: Low-level phenotypic resistance near the ECOFF ({mic_str} mg/L vs ECOFF {ecoff} mg/L), "
                "which can arise from minor/uncatalogued variants, efflux upregulation, or assay variability."
            )
        if not hyps:
            hyps.append(
                "Hypothesis: Non-canonical resistance mechanism outside targeted catalogue genes "
                "(e.g., efflux pumps, regulatory/promoter variants, large structural deletion) or pDST "
                "plate-reading/labeling variability."
            )

    if qc_row.get("qc_status") == "FAIL":
        hyps.append(
            f"Hypothesis (QC-flagged sample): Sample failed WGS QC ({qc_row.get('qc_flags')}), "
            "increasing risk of locus dropout and false-negative variant calls."
        )

    return hyps


def evaluate_cohort(
    phenotypes: list[dict[str, str]],
    tb_jsons: dict[str, dict[str, Any]],
    qc_map: dict[str, dict[str, Any]],
    drugs: tuple[str, ...],
    exclude_qc_fail: bool = True,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Run full validation across drugs and return (metrics_by_drug, discordant_cases, exclusion_summary)."""
    qc_failed_ids = sorted(
        sid for sid, row in qc_map.items() if row.get("qc_status") == "FAIL"
    )
    qc_passed_ids = sorted(
        sid for sid, row in qc_map.items() if row.get("qc_status") == "PASS"
    )

    metrics_by_drug: dict[str, dict[str, Any]] = {}
    discordant_cases: list[dict[str, Any]] = []

    for drug in drugs:
        tp = tn = fp = fn = 0
        n_excl_qc = 0
        n_excl_pheno = 0
        n_missing_tb = 0
        n_samples_with_other_vars = 0

        for row in phenotypes:
            sid = row["sample_id"]
            qc_row = qc_map.get(sid, {"qc_status": "UNKNOWN", "qc_flags": "MISSING_QC"})
            if exclude_qc_fail and qc_row.get("qc_status") == "FAIL":
                n_excl_qc += 1
                continue

            tb_data = tb_jsons.get(sid)
            if tb_data is None:
                n_missing_tb += 1
                continue

            pheno = (row.get(drug) or "").strip()
            qual = (row.get(f"{drug}_quality") or "").strip()
            mic = (row.get(f"{drug}_mic") or "NA").strip()

            if pheno not in ("R", "S") or qual != "HIGH":
                n_excl_pheno += 1
                continue

            var_info = extract_drug_variants(tb_data, drug)
            dr_vars = var_info["dr_variants"]
            other_vars = var_info["other_variants"]
            qc_fail_vars = var_info["qc_fail_variants"]

            if other_vars:
                n_samples_with_other_vars += 1

            geno = "R" if len(dr_vars) > 0 else "S"

            if pheno == "R" and geno == "R":
                tp += 1
            elif pheno == "S" and geno == "S":
                tn += 1
            elif pheno == "S" and geno == "R":
                fp += 1
                discordant_cases.append(
                    {
                        "sample_id": sid,
                        "ena_sample": row.get("ena_sample", ""),
                        "site": row.get("site", ""),
                        "resistance_class": row.get("resistance_class", ""),
                        "main_lineage": tb_data.get("main_lineage") or "NA",
                        "sub_lineage": tb_data.get("sub_lineage") or "NA",
                        "qc_status": qc_row.get("qc_status", "UNKNOWN"),
                        "qc_flags": qc_row.get("qc_flags", ""),
                        "genome_median_depth": qc_row.get("genome_median_depth"),
                        "target_median_depth": qc_row.get("target_median_depth"),
                        "pct_reads_mapped": qc_row.get("pct_reads_mapped"),
                        "genome_cov_10x_pct": qc_row.get("genome_cov_10x_pct"),
                        "drug": drug,
                        "phenotypic_dst": pheno,
                        "mic_mg_l": mic,
                        "phenotype_quality": qual,
                        "genotypic_prediction": geno,
                        "discordance_type": "FP",
                        "dr_variants": dr_vars,
                        "other_variants": other_vars,
                        "qc_fail_variants": qc_fail_vars,
                        "hypotheses": generate_hypotheses(
                            drug,
                            "FP",
                            mic,
                            tb_data.get("sub_lineage") or "",
                            dr_vars,
                            other_vars,
                            qc_fail_vars,
                            qc_row,
                        ),
                    }
                )
            elif pheno == "R" and geno == "S":
                fn += 1
                discordant_cases.append(
                    {
                        "sample_id": sid,
                        "ena_sample": row.get("ena_sample", ""),
                        "site": row.get("site", ""),
                        "resistance_class": row.get("resistance_class", ""),
                        "main_lineage": tb_data.get("main_lineage") or "NA",
                        "sub_lineage": tb_data.get("sub_lineage") or "NA",
                        "qc_status": qc_row.get("qc_status", "UNKNOWN"),
                        "qc_flags": qc_row.get("qc_flags", ""),
                        "genome_median_depth": qc_row.get("genome_median_depth"),
                        "target_median_depth": qc_row.get("target_median_depth"),
                        "pct_reads_mapped": qc_row.get("pct_reads_mapped"),
                        "genome_cov_10x_pct": qc_row.get("genome_cov_10x_pct"),
                        "drug": drug,
                        "phenotypic_dst": pheno,
                        "mic_mg_l": mic,
                        "phenotype_quality": qual,
                        "genotypic_prediction": geno,
                        "discordance_type": "FN",
                        "dr_variants": dr_vars,
                        "other_variants": other_vars,
                        "qc_fail_variants": qc_fail_vars,
                        "hypotheses": generate_hypotheses(
                            drug,
                            "FN",
                            mic,
                            tb_data.get("sub_lineage") or "",
                            dr_vars,
                            other_vars,
                            qc_fail_vars,
                            qc_row,
                        ),
                    }
                )

        m = compute_binary_metrics(tp, tn, fp, fn)
        m["drug"] = drug
        m["n_excluded_qc"] = n_excl_qc
        m["n_excluded_phenotype"] = n_excl_pheno
        m["n_missing_tbprofiler"] = n_missing_tb
        m["n_samples_with_other_candidate_variants"] = n_samples_with_other_vars
        metrics_by_drug[drug] = m

    # Annotate pan-drug sample-swap / label-mismatch hypotheses (>=4 drugs discordant in same direction)
    sample_dir_counts: dict[tuple[str, str], int] = {}
    for case in discordant_cases:
        key = (case["sample_id"], case["discordance_type"])
        sample_dir_counts[key] = sample_dir_counts.get(key, 0) + 1
    for case in discordant_cases:
        key = (case["sample_id"], case["discordance_type"])
        n_same = sample_dir_counts[key]
        if n_same >= 4:
            direction = (
                "phenotypically pan-susceptible yet genotypically multi-drug resistant across independent loci"
                if case["discordance_type"] == "FP"
                else "phenotypically pan-resistant (high MICs) yet genotypically completely wild-type"
            )
            case["hypotheses"].insert(
                0,
                f"Hypothesis (Primary — pan-drug discordance across {n_same}/{len(drugs)} drugs): "
                f"Possible sample swap or metadata/tube mislabeling between pDST culture and WGS DNA library ({direction}).",
            )

    exclusion_summary = {
        "total_cohort_samples": len(phenotypes),
        "qc_passed_samples": len(qc_passed_ids),
        "qc_failed_samples": len(qc_failed_ids),
        "qc_failed_ids": qc_failed_ids,
        "qc_failed_details": [
            {
                "sample_id": sid,
                "qc_flags": qc_map[sid].get("qc_flags"),
                "genome_median_depth": qc_map[sid].get("genome_median_depth"),
                "pct_reads_mapped": qc_map[sid].get("pct_reads_mapped"),
                "genome_cov_10x_pct": qc_map[sid].get("genome_cov_10x_pct"),
            }
            for sid in qc_failed_ids
        ],
    }

    return metrics_by_drug, discordant_cases, exclusion_summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate TB-Profiler predictions against CRyPTIC pDST."
    )
    parser.add_argument("--phenotypes", type=Path, required=True)
    parser.add_argument("--tbprofiler-dir", type=Path, required=True)
    parser.add_argument("--qc-json", type=Path, required=True)
    parser.add_argument("--outdir", type=Path, required=True)
    args = parser.parse_args()

    args.outdir.mkdir(parents=True, exist_ok=True)

    with args.phenotypes.open("r", encoding="utf-8", newline="") as fh:
        phenotypes = list(csv.DictReader(fh))

    with args.qc_json.open("r", encoding="utf-8") as fh:
        qc_summary = json.load(fh)
    qc_map = {s["sample_id"]: s for s in qc_summary.get("samples", [])}

    tb_jsons: dict[str, dict[str, Any]] = {}
    for jp in sorted(args.tbprofiler_dir.glob("*.results.json")):
        sid = jp.name.removesuffix(".results.json")
        with jp.open("r", encoding="utf-8") as fh:
            tb_jsons[sid] = json.load(fh)

    primary_metrics, primary_discordant, excl_summary = evaluate_cohort(
        phenotypes, tb_jsons, qc_map, PRIMARY_DRUGS, exclude_qc_fail=True
    )
    all_metrics, all_discordant, _ = evaluate_cohort(
        phenotypes, tb_jsons, qc_map, PRIMARY_DRUGS, exclude_qc_fail=False
    )

    # Write per-drug metrics TSV (primary QC-passing cohort)
    metrics_tsv = args.outdir / "validation_metrics.tsv"
    metric_cols = [
        "drug",
        "n_evaluated",
        "n_excluded_qc",
        "n_excluded_phenotype",
        "n_pheno_r",
        "n_pheno_s",
        "tp",
        "tn",
        "fp",
        "fn",
        "sensitivity_pct",
        "sensitivity_ci_low_pct",
        "sensitivity_ci_high_pct",
        "specificity_pct",
        "specificity_ci_low_pct",
        "specificity_ci_high_pct",
        "ppv_pct",
        "ppv_ci_low_pct",
        "ppv_ci_high_pct",
        "npv_pct",
        "npv_ci_low_pct",
        "npv_ci_high_pct",
        "accuracy_pct",
        "n_samples_with_other_candidate_variants",
    ]
    with metrics_tsv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=metric_cols, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for drug in PRIMARY_DRUGS:
            row = primary_metrics[drug]
            writer.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in metric_cols})

    # Write discordant cases TSV
    disc_tsv = args.outdir / "discordant_cases.tsv"
    disc_cols = [
        "sample_id",
        "resistance_class",
        "sub_lineage",
        "drug",
        "discordance_type",
        "phenotypic_dst",
        "mic_mg_l",
        "genotypic_prediction",
        "genome_median_depth",
        "target_median_depth",
        "dr_variants_summary",
        "other_variants_summary",
        "qc_fail_variants_summary",
        "hypotheses",
    ]

    def _fmt_vars(vlist: list[dict[str, Any]]) -> str:
        if not vlist:
            return "none"
        return "; ".join(
            f"{v['gene']} {v['change']} (depth={v['depth']}, AF={v['freq']}, {v['confidence']})"
            for v in vlist
        )

    with disc_tsv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=disc_cols, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for case in primary_discordant:
            writer.writerow(
                {
                    "sample_id": case["sample_id"],
                    "resistance_class": case["resistance_class"],
                    "sub_lineage": case["sub_lineage"],
                    "drug": case["drug"],
                    "discordance_type": case["discordance_type"],
                    "phenotypic_dst": case["phenotypic_dst"],
                    "mic_mg_l": case["mic_mg_l"],
                    "genotypic_prediction": case["genotypic_prediction"],
                    "genome_median_depth": case["genome_median_depth"],
                    "target_median_depth": case["target_median_depth"],
                    "dr_variants_summary": _fmt_vars(case["dr_variants"]),
                    "other_variants_summary": _fmt_vars(case["other_variants"]),
                    "qc_fail_variants_summary": _fmt_vars(case["qc_fail_variants"]),
                    "hypotheses": " | ".join(case["hypotheses"]),
                }
            )

    # Full structured JSON summary (used by Phase 4 HTML report generator)
    out_json = args.outdir / "validation_summary.json"
    payload = {
        "disclaimer": "Research project only — not a clinical diagnostic tool.",
        "exclusion_policy": EXCLUSION_POLICY,
        "qc_thresholds": qc_summary.get("thresholds", {}),
        "exclusions": excl_summary,
        "primary_analysis_qc_pass": {
            "metrics_by_drug": primary_metrics,
            "discordant_cases": primary_discordant,
        },
        "sensitivity_analysis_all_samples": {
            "metrics_by_drug": all_metrics,
            "discordant_cases": all_discordant,
        },
        "limitations": [
            (
                "Small, resistance-enriched sample set (n=30; 22 RIF-R, 8 RIF-S): "
                "PPV and NPV depend strongly on disease/resistance prevalence and therefore "
                "do NOT reflect real-world clinical settings where drug resistance prevalence is much lower. "
                "95% Wilson intervals are correspondingly wide."
            ),
            (
                "Catalogue training overlap (data leakage risk): Public CRyPTIC Consortium "
                "isolates contributed substantially to building the WHO Mycobacterium tuberculosis "
                "mutation catalogue (v1/v2/v3) used inside TB-Profiler (who_v3). Consequently, "
                "observed sensitivity and specificity may be optimistic compared to wholly independent "
                "prospective clinical cohorts."
            ),
            (
                "Phenotypic reference uncertainty: CRyPTIC broth microdilution ECOFFs classify "
                "quantitative MICs into binary S/R calls; mutations with MICs near the ECOFF "
                "(notably in embB, disputed rpoB, and gyrA/gyrB) inherently generate borderline discordance."
            ),
        ],
    }
    with out_json.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")

    print(f"Validation complete. QC passed: {excl_summary['qc_passed_samples']}/{excl_summary['total_cohort_samples']}")
    print(f"Primary discordant (sample, drug) pairs: {len(primary_discordant)}")
    print(f"Outputs written to: {args.outdir}")


if __name__ == "__main__":
    main()
