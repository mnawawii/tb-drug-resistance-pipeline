#!/usr/bin/env python3
"""
Evaluate per-sample WGS/tNGS QC metrics against configurable PASS / WARN / FAIL
thresholds and produce machine-readable QC gate decisions.

Parses:
  - H37Rv alignment coverage metrics JSON (<sample_id>.qc_metrics.json)
  - fastp QC summary JSON (<sample_id>.fastp.json)
  - Optional Kraken2 taxonomic report (<sample_id>.kraken2.report.txt)

Also exposes pure functions (`parse_kraken2_report`, `evaluate_qc_metrics`)
reused by automated baseline regression and threshold-sensitivity tests.

Uses only the Python 3 standard library.
Research use only — not a validated clinical diagnostic tool.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


# TaxIDs considered on-target Mycobacterium tuberculosis complex (MTBC) or
# non-contaminating ancestor nodes (root=1, cellular organisms=131567, Bacteria=2,
# Terrabacteria=1783272, Actinomycetota=201174, Actinomycetes=1760,
# Mycobacteriales=85007, Mycobacteriaceae=1762, Mycobacterium=1763, MTBC=77643, MTB=1773)
MTBC_TAXIDS = {77643, 1773, 1765, 1768, 1769, 33894, 78331, 1806}
ANCESTOR_TAXIDS = {1, 131567, 2, 1783272, 201174, 1760, 85007, 1762, 1763}


def parse_kraken2_report(report_text: str) -> dict[str, Any]:
    """
    Parse a standard 6-column Kraken2 report and estimate non-MTBC contamination %.

    Strategy:
      - `total_reads` = unclassified (taxid 0) clade reads + root (taxid 1) clade reads.
      - `mtbc_clade_reads` = clade reads at MTBC (77643) if present, else MTB (1773).
      - `direct_ancestor_reads` = reads assigned directly (column 3) to root/Bacteria/
        Mycobacterium ancestor nodes above MTBC (ambiguous conserved k-mers, not proven
        contaminants).
      - `non_mtbc_classified_reads` = max(0, root_clade - mtbc_clade - direct_ancestor).
      - `contamination_estimate_pct` = 100 * non_mtbc_classified_reads / total_reads.
    """
    unclassified = 0
    root_clade = 0
    mtbc_77643 = 0
    mtb_1773 = 0
    ancestor_direct = 0

    for raw in report_text.splitlines():
        if not raw.strip():
            continue
        parts = raw.split("\t")
        if len(parts) < 6:
            continue
        try:
            clade_reads = int(parts[1].strip())
            direct_reads = int(parts[2].strip())
            taxid = int(parts[4].strip())
        except ValueError:
            continue

        if taxid == 0:
            unclassified = clade_reads
        elif taxid == 1:
            root_clade = clade_reads
            ancestor_direct += direct_reads
        elif taxid == 77643:
            mtbc_77643 = clade_reads
        elif taxid == 1773:
            mtb_1773 = clade_reads
        elif taxid in ANCESTOR_TAXIDS:
            ancestor_direct += direct_reads

    total_reads = unclassified + root_clade
    mtbc_reads = mtbc_77643 if mtbc_77643 > 0 else mtb_1773
    non_mtbc = max(0, root_clade - mtbc_reads - ancestor_direct)

    if total_reads <= 0:
        return {
            "total_reads": 0,
            "mtbc_pct": 0.0,
            "unclassified_pct": 0.0,
            "contamination_estimate_pct": 0.0,
            "contamination_method": "kraken2",
        }

    return {
        "total_reads": total_reads,
        "mtbc_pct": round(100.0 * mtbc_reads / total_reads, 2),
        "unclassified_pct": round(100.0 * unclassified / total_reads, 2),
        "contamination_estimate_pct": round(100.0 * non_mtbc / total_reads, 2),
        "contamination_method": "kraken2",
    }


def extract_fastp_metrics(fastp_path: Path | None) -> dict[str, Any]:
    if fastp_path is None or not fastp_path.is_file():
        return {
            "raw_reads": None,
            "trimmed_reads": None,
            "trimmed_bases": None,
            "q30_rate_pct": None,
            "gc_content_pct": None,
        }
    fp = json.loads(fastp_path.read_text(encoding="utf-8"))
    before = fp.get("summary", {}).get("before_filtering", {})
    after = fp.get("summary", {}).get("after_filtering", {})
    return {
        "raw_reads": before.get("total_reads"),
        "trimmed_reads": after.get("total_reads"),
        "trimmed_bases": after.get("total_bases"),
        "q30_rate_pct": (
            round(float(after["q30_rate"]) * 100.0, 2)
            if after.get("q30_rate") is not None
            else None
        ),
        "gc_content_pct": (
            round(float(after["gc_content"]) * 100.0, 2)
            if after.get("gc_content") is not None
            else None
        ),
    }


def evaluate_qc_metrics(
    *,
    sample_id: str,
    mean_depth: float | None,
    median_depth: float | None,
    target_median_depth: float | None,
    breadth_10x_pct: float | None,
    target_cov_10x_pct: float | None,
    pct_mapped: float | None,
    contamination_estimate_pct: float | None = None,
    contamination_method: str | None = None,
    q30_rate_pct: float | None = None,
    gc_content_pct: float | None = None,
    depth_metric: str = "genome",
    min_mean_depth: float = 30.0,
    min_pct_mapped: float = 90.0,
    min_genome_cov_10x: float = 95.0,
    max_contamination_pct: float = 5.0,
    warn_mean_depth: float = 40.0,
    warn_pct_mapped: float = 95.0,
    warn_genome_cov_10x: float = 97.0,
    warn_contamination_pct: float = 2.0,
    warn_q30_rate_pct: float = 80.0,
    require_contamination_check: bool = False,
) -> dict[str, Any]:
    """Evaluate per-sample metrics into explicit PASS / WARN / FAIL with reason codes."""
    if depth_metric == "target":
        effective_depth = target_median_depth if target_median_depth is not None else median_depth
    else:
        effective_depth = median_depth if median_depth is not None else mean_depth

    fail_reasons: list[str] = []
    warn_reasons: list[str] = []

    # Blocking FAIL checks
    if effective_depth is None or effective_depth < min_mean_depth:
        fail_reasons.append("LOW_MEAN_DEPTH")
    if pct_mapped is None or pct_mapped < min_pct_mapped:
        fail_reasons.append("LOW_PCT_MAPPED")
    if min_genome_cov_10x > 0:
        if breadth_10x_pct is None or breadth_10x_pct < min_genome_cov_10x:
            fail_reasons.append("LOW_GENOME_COV_10X")
    if contamination_estimate_pct is not None:
        if contamination_estimate_pct > max_contamination_pct:
            fail_reasons.append("CONTAMINATION_DETECTED")
    elif require_contamination_check:
        fail_reasons.append("MISSING_CONTAMINATION_CHECK")

    # Non-blocking WARN checks (only for metrics not already failing)
    if (
        "LOW_MEAN_DEPTH" not in fail_reasons
        and warn_mean_depth > min_mean_depth
        and effective_depth is not None
        and effective_depth < warn_mean_depth
    ):
        warn_reasons.append("BORDERLINE_DEPTH")

    if (
        "LOW_PCT_MAPPED" not in fail_reasons
        and warn_pct_mapped > min_pct_mapped
        and pct_mapped is not None
        and pct_mapped < warn_pct_mapped
    ):
        warn_reasons.append("BORDERLINE_PCT_MAPPED")

    if (
        "LOW_GENOME_COV_10X" not in fail_reasons
        and min_genome_cov_10x > 0
        and warn_genome_cov_10x > min_genome_cov_10x
        and breadth_10x_pct is not None
        and breadth_10x_pct < warn_genome_cov_10x
    ):
        warn_reasons.append("BORDERLINE_GENOME_COV_10X")

    if (
        "CONTAMINATION_DETECTED" not in fail_reasons
        and contamination_estimate_pct is not None
        and warn_contamination_pct < max_contamination_pct
        and contamination_estimate_pct > warn_contamination_pct
    ):
        warn_reasons.append("BORDERLINE_CONTAMINATION")

    if warn_q30_rate_pct > 0 and q30_rate_pct is not None and q30_rate_pct < warn_q30_rate_pct:
        warn_reasons.append("LOW_Q30_RATE")

    if fail_reasons:
        status = "FAIL"
        reasons = fail_reasons + warn_reasons
    elif warn_reasons:
        status = "WARN"
        reasons = warn_reasons
    else:
        status = "PASS"
        reasons = []

    return {
        "sample_id": sample_id,
        "status": status,
        "reasons": reasons,
        "effective_depth": effective_depth,
        "metrics": {
            "mean_depth": mean_depth,
            "median_depth": median_depth,
            "breadth_10x_pct": breadth_10x_pct,
            "pct_mapped": pct_mapped,
            "contamination_estimate_pct": contamination_estimate_pct,
            "contamination_method": contamination_method,
            "q30_rate_pct": q30_rate_pct,
            "gc_content_pct": gc_content_pct,
        },
        "auxiliary_metrics": {
            "target_median_depth": target_median_depth,
            "target_cov_10x_pct": target_cov_10x_pct,
        },
        "thresholds": {
            "depth_metric": depth_metric,
            "min_mean_depth": min_mean_depth,
            "min_pct_mapped": min_pct_mapped,
            "min_genome_cov_10x": min_genome_cov_10x,
            "max_contamination_pct": max_contamination_pct,
            "warn_mean_depth": warn_mean_depth,
            "warn_pct_mapped": warn_pct_mapped,
            "warn_genome_cov_10x": warn_genome_cov_10x,
            "warn_contamination_pct": warn_contamination_pct,
            "warn_q30_rate_pct": warn_q30_rate_pct,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate per-sample QC gate decision (PASS/WARN/FAIL).")
    parser.add_argument("--sample-id", required=True)
    parser.add_argument("--metrics-json", type=Path, required=True)
    parser.add_argument("--fastp-json", type=Path, default=None)
    parser.add_argument("--kraken2-report", type=Path, default=None)
    parser.add_argument("--depth-metric", choices=("genome", "target"), default="genome")
    parser.add_argument("--min-mean-depth", type=float, default=30.0)
    parser.add_argument("--min-pct-mapped", type=float, default=90.0)
    parser.add_argument("--min-genome-cov-10x", type=float, default=95.0)
    parser.add_argument("--max-contamination-pct", type=float, default=5.0)
    parser.add_argument("--warn-mean-depth", type=float, default=40.0)
    parser.add_argument("--warn-pct-mapped", type=float, default=95.0)
    parser.add_argument("--warn-genome-cov-10x", type=float, default=97.0)
    parser.add_argument("--warn-contamination-pct", type=float, default=2.0)
    parser.add_argument("--warn-q30-rate-pct", type=float, default=80.0)
    parser.add_argument("--require-contamination-check", action="store_true")
    parser.add_argument("--out-json", type=Path, required=True)
    args = parser.parse_args(argv)

    align_metrics = json.loads(args.metrics_json.read_text(encoding="utf-8"))
    fp_metrics = extract_fastp_metrics(args.fastp_json)

    contam_pct: float | None = None
    contam_method: str | None = None
    kraken_details: dict[str, Any] | None = None
    if args.kraken2_report is not None and args.kraken2_report.is_file() and args.kraken2_report.stat().st_size > 0:
        kraken_details = parse_kraken2_report(args.kraken2_report.read_text(encoding="utf-8"))
        contam_pct = kraken_details["contamination_estimate_pct"]
        contam_method = kraken_details["contamination_method"]

    decision = evaluate_qc_metrics(
        sample_id=args.sample_id,
        mean_depth=align_metrics.get("genome_mean_depth"),
        median_depth=align_metrics.get("genome_median_depth"),
        target_median_depth=align_metrics.get("target_median_depth"),
        breadth_10x_pct=align_metrics.get("genome_cov_10x_pct"),
        target_cov_10x_pct=align_metrics.get("target_cov_10x_pct"),
        pct_mapped=align_metrics.get("pct_reads_mapped"),
        contamination_estimate_pct=contam_pct,
        contamination_method=contam_method,
        q30_rate_pct=fp_metrics.get("q30_rate_pct"),
        gc_content_pct=fp_metrics.get("gc_content_pct"),
        depth_metric=args.depth_metric,
        min_mean_depth=args.min_mean_depth,
        min_pct_mapped=args.min_pct_mapped,
        min_genome_cov_10x=args.min_genome_cov_10x,
        max_contamination_pct=args.max_contamination_pct,
        warn_mean_depth=args.warn_mean_depth,
        warn_pct_mapped=args.warn_pct_mapped,
        warn_genome_cov_10x=args.warn_genome_cov_10x,
        warn_contamination_pct=args.warn_contamination_pct,
        warn_q30_rate_pct=args.warn_q30_rate_pct,
        require_contamination_check=args.require_contamination_check,
    )
    decision["fastp"] = fp_metrics
    decision["alignment"] = align_metrics
    if kraken_details is not None:
        decision["kraken2"] = kraken_details

    args.out_json.write_text(json.dumps(decision, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
