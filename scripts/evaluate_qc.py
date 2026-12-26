#!/usr/bin/env python3
"""
Parse TB-Profiler JSON, samtools whole-genome coverage JSON, and fastp JSON
outputs for all samples, apply configurable QC thresholds, and flag failing
samples.

Uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


def _find_numeric(d: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    for k in keys:
        val = d.get(k)
        if val is not None and val != "":
            try:
                return float(val)
            except (TypeError, ValueError):
                continue
    return None


def extract_tbprofiler_qc(data: dict[str, Any]) -> dict[str, Any]:
    """Extract QC, lineage, and resistance-type metrics from TB-Profiler JSON."""
    qc = data.get("qc", {}) or {}
    target_qc = qc.get("target_qc", []) or []

    pct_mapped = _find_numeric(qc, ("percent_reads_mapped", "pct_reads_mapped"))
    genome_median_depth = _find_numeric(qc, ("genome_median_depth", "median_depth"))
    target_median_depth = _find_numeric(qc, ("target_median_depth",))
    num_reads_mapped = _find_numeric(qc, ("num_reads_mapped",))

    target_cov_10x = None
    if isinstance(target_qc, list) and target_qc:
        vals = []
        for item in target_qc:
            if not isinstance(item, dict):
                continue
            v = _find_numeric(item, ("percent_depth_pass", "pct_above_10x"))
            if v is not None:
                vals.append(v * 100.0 if v <= 1.0 else v)
        if vals:
            target_cov_10x = sum(vals) / len(vals)

    main_lineage = data.get("main_lineage") or "NA"
    sub_lineage = data.get("sub_lineage") or "NA"
    drtype = data.get("drtype") or "NA"
    dr_variants = data.get("dr_variants", []) or []
    other_variants = data.get("other_variants", []) or []
    qc_fail_variants = data.get("qc_fail_variants", []) or []

    return {
        "pct_reads_mapped": round(pct_mapped, 2) if pct_mapped is not None else None,
        "genome_median_depth": round(genome_median_depth, 2) if genome_median_depth is not None else None,
        "target_median_depth": round(target_median_depth, 2) if target_median_depth is not None else None,
        "target_cov_10x_pct": round(target_cov_10x, 2) if target_cov_10x is not None else None,
        "num_reads_mapped": int(num_reads_mapped) if num_reads_mapped is not None else None,
        "main_lineage": str(main_lineage),
        "sub_lineage": str(sub_lineage),
        "drtype": str(drtype),
        "n_dr_variants": len(dr_variants),
        "n_other_variants": len(other_variants),
        "n_qc_fail_variants": len(qc_fail_variants),
    }


def extract_genome_cov(cov_path: Path) -> dict[str, Any]:
    if not cov_path.is_file():
        return {"genome_mean_depth": None, "genome_cov_10x_pct": None}
    with cov_path.open("r", encoding="utf-8") as fh:
        cov = json.load(fh)
    return {
        "genome_mean_depth": cov.get("genome_mean_depth"),
        "genome_cov_10x_pct": cov.get("genome_cov_10x_pct"),
    }


def extract_fastp_qc(fastp_path: Path) -> dict[str, Any]:
    if not fastp_path.is_file():
        return {}
    with fastp_path.open("r", encoding="utf-8") as fh:
        fp = json.load(fh)
    before = fp.get("summary", {}).get("before_filtering", {})
    after = fp.get("summary", {}).get("after_filtering", {})
    return {
        "raw_reads": before.get("total_reads"),
        "trimmed_reads": after.get("total_reads"),
        "trimmed_bases": after.get("total_bases"),
        "q30_rate_after": (
            round(float(after["q30_rate"]) * 100.0, 2)
            if after.get("q30_rate") is not None
            else None
        ),
        "gc_content_after": (
            round(float(after["gc_content"]) * 100.0, 2)
            if after.get("gc_content") is not None
            else None
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate per-sample WGS QC metrics.")
    parser.add_argument("--tbprofiler-dir", type=Path, required=True)
    parser.add_argument("--fastp-dir", type=Path, required=True)
    parser.add_argument(
        "--depth-metric",
        choices=("genome", "target"),
        default="genome",
        help="Depth metric used for threshold evaluation (genome for WGS, target for targeted CI test).",
    )
    parser.add_argument("--min-depth", type=float, default=30.0)
    parser.add_argument("--min-pct-mapped", type=float, default=90.0)
    parser.add_argument("--min-genome-cov-10x", type=float, default=95.0)
    parser.add_argument("--out-tsv", type=Path, required=True)
    parser.add_argument("--out-json", type=Path, required=True)
    args = parser.parse_args()

    json_paths = sorted(args.tbprofiler_dir.glob("*.results.json"))
    records: list[dict[str, Any]] = []

    for jp in json_paths:
        sample_id = jp.name.removesuffix(".results.json")
        with jp.open("r", encoding="utf-8") as fh:
            tb_data = json.load(fh)

        tb_qc = extract_tbprofiler_qc(tb_data)
        gcov = extract_genome_cov(args.tbprofiler_dir / f"{sample_id}.genome_cov.json")
        fp_qc = extract_fastp_qc(args.fastp_dir / f"{sample_id}.fastp.json")

        effective_depth = (
            tb_qc["target_median_depth"]
            if args.depth_metric == "target"
            else tb_qc["genome_median_depth"]
        )
        cov_10x = gcov["genome_cov_10x_pct"]

        flags: list[str] = []
        if effective_depth is None or effective_depth < args.min_depth:
            flags.append(f"LOW_DEPTH(<{args.min_depth}x)")
        if tb_qc["pct_reads_mapped"] is None or tb_qc["pct_reads_mapped"] < args.min_pct_mapped:
            flags.append(f"LOW_PCT_MAPPED(<{args.min_pct_mapped}%)")
        if args.min_genome_cov_10x > 0:
            if cov_10x is None or cov_10x < args.min_genome_cov_10x:
                flags.append(f"LOW_GENOME_COV_10X(<{args.min_genome_cov_10x}%)")

        rec = {
            "sample_id": sample_id,
            "qc_status": "PASS" if not flags else "FAIL",
            "qc_flags": ";".join(flags) if flags else "NONE",
            "effective_depth": effective_depth,
            "genome_mean_depth": gcov["genome_mean_depth"],
            "genome_cov_10x_pct": cov_10x,
            **tb_qc,
            **fp_qc,
        }
        records.append(rec)

    fieldnames = [
        "sample_id",
        "qc_status",
        "qc_flags",
        "effective_depth",
        "genome_median_depth",
        "genome_mean_depth",
        "target_median_depth",
        "pct_reads_mapped",
        "genome_cov_10x_pct",
        "target_cov_10x_pct",
        "num_reads_mapped",
        "raw_reads",
        "trimmed_reads",
        "trimmed_bases",
        "q30_rate_after",
        "gc_content_after",
        "main_lineage",
        "sub_lineage",
        "drtype",
        "n_dr_variants",
        "n_other_variants",
        "n_qc_fail_variants",
    ]

    with args.out_tsv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for rec in records:
            writer.writerow({k: ("" if rec.get(k) is None else rec.get(k)) for k in fieldnames})

    summary = {
        "thresholds": {
            "depth_metric": args.depth_metric,
            "min_depth": args.min_depth,
            "min_pct_mapped": args.min_pct_mapped,
            "min_genome_cov_10x": args.min_genome_cov_10x,
        },
        "total_samples": len(records),
        "passed": sum(1 for r in records if r["qc_status"] == "PASS"),
        "failed": sum(1 for r in records if r["qc_status"] == "FAIL"),
        "samples": records,
    }
    with args.out_json.open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
        fh.write("\n")


if __name__ == "__main__":
    main()
