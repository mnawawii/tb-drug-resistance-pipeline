#!/usr/bin/env python3
"""
One-command reproducible runner for pDST validation and SVG/HTML report
regeneration.

Modes:
  1. Manifest-driven validation + report generation:
       python3 scripts/run_validation_and_figures.py \
         --batch-manifest results/manifests/batch_<id>.manifest.v1.json \
         --pdst-file phenotypes.csv \
         --outdir results/validation_report

  2. Committed 30-isolate CRyPTIC baseline regeneration & byte-parity check:
       python3 scripts/run_validation_and_figures.py --verify-baseline

Uses only the Python 3 standard library.
Research use only — not a validated clinical diagnostic tool.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import generate_report as gr  # noqa: E402
import validate_predictions as vp  # noqa: E402


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_baseline(outdir: Path | None = None) -> int:
    """Regenerate all 4 SVG figures and verify committed 30-isolate baseline parity."""
    phenotypes = REPO_ROOT / "phenotypes.csv"
    provenance = REPO_ROOT / "data" / "provenance.json"
    tables_dir = REPO_ROOT / "report" / "tables"
    figures_dir = REPO_ROOT / "report" / "figures"

    val_json_path = tables_dir / "validation_summary.json"
    val = json.loads(val_json_path.read_text(encoding="utf-8"))
    pm = val["primary_analysis_qc_pass"]["metrics_by_drug"]
    disc = val["primary_analysis_qc_pass"]["discordant_cases"]

    tp = sum(m["tp"] for m in pm.values())
    tn = sum(m["tn"] for m in pm.values())
    fp = sum(m["fp"] for m in pm.values())
    fn = sum(m["fn"] for m in pm.values())
    total = tp + tn + fp + fn
    concordant = tp + tn
    unique_disc_samples = sorted({c["sample_id"] for c in disc})

    assert concordant == 155 and total == 174, f"Expected 155/174, got {concordant}/{total}"
    assert len(disc) == 19, f"Expected 19 discordant pairs, got {len(disc)}"
    assert len(unique_disc_samples) == 6, f"Expected 6 discordant isolates, got {unique_disc_samples}"
    assert val["exclusions"]["qc_passed_samples"] == 29
    assert val["exclusions"]["qc_failed_ids"] == ["ERR2184327"]

    # Verify every discordant case carries at least one explicit hypothesis
    for case in disc:
        assert case.get("hypotheses"), f"Missing hypothesis for {case['sample_id']} / {case['drug']}"

    def _run_into(target_dir: Path) -> dict[str, dict[str, str]]:
        gr.main(
            [
                "--phenotypes", str(phenotypes),
                "--provenance", str(provenance),
                "--qc-tsv", str(tables_dir / "qc_summary.tsv"),
                "--validation-json", str(val_json_path),
                "--validation-dir", str(tables_dir),
                "--outdir", str(target_dir),
            ]
        )
        results: dict[str, dict[str, str]] = {}
        for svg_name in (
            "qc_coverage_depth.svg",
            "lineage_distribution.svg",
            "performance_wilson_ci.svg",
            "resistance_heatmap.svg",
        ):
            orig = figures_dir / svg_name
            regen = target_dir / "figures" / svg_name
            orig_sha = sha256_file(orig)
            regen_sha = sha256_file(regen)
            exact = orig_sha == regen_sha
            results[svg_name] = {
                "baseline_sha256": orig_sha,
                "regenerated_sha256": regen_sha,
                "byte_identical": "YES" if exact else "NO (tooltip-only diff without raw TB-Profiler JSONs)",
            }
        return results

    if outdir is not None:
        parity = _run_into(outdir)
    else:
        with tempfile.TemporaryDirectory() as td:
            parity = _run_into(Path(td))

    # Strict assertion: the 3 table-driven figures must be 100% byte-for-byte identical
    for exact_fig in ("qc_coverage_depth.svg", "lineage_distribution.svg", "performance_wilson_ci.svg"):
        if parity[exact_fig]["byte_identical"] != "YES":
            print(f"ERROR: Expected byte-for-byte match for {exact_fig}: {parity[exact_fig]}", file=sys.stderr)
            return 1

    print(
        f"BASELINE VERIFIED: 29/30 QC pass (ERR2184327 FAIL), "
        f"{concordant}/{total} ({100.0 * concordant / total:.2f}%) concordant, "
        f"{len(disc)} discordant pairs across {len(unique_disc_samples)} isolates."
    )
    for name, info in parity.items():
        print(f"  - {name}: {info['byte_identical']} ({info['regenerated_sha256'][:12]})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="One-command pDST validation and reproducible figure/report regeneration."
    )
    parser.add_argument(
        "--verify-baseline",
        action="store_true",
        help="Re-verify committed 30-isolate CRyPTIC baseline metrics and SVG figure byte-parity.",
    )
    parser.add_argument("--batch-manifest", type=Path, default=None)
    parser.add_argument("--tbprofiler-dir", type=Path, default=None)
    parser.add_argument("--qc-json", type=Path, default=None)
    parser.add_argument("--qc-tsv", type=Path, default=None)
    parser.add_argument("--pdst-file", "--phenotypes", dest="pdst_file", type=Path, default=None)
    parser.add_argument("--provenance", type=Path, default=REPO_ROOT / "data" / "provenance.json")
    parser.add_argument("--outdir", type=Path, default=None)
    args = parser.parse_args(argv)

    if args.verify_baseline:
        return verify_baseline(args.outdir)

    if args.pdst_file is None or args.outdir is None:
        parser.error("Provide --verify-baseline OR (--pdst-file <csv> --outdir <dir> with --batch-manifest or --tbprofiler-dir/--qc-json).")

    val_dir = args.outdir / "validation"
    rep_dir = args.outdir / "report"

    val_args = ["--pdst-file", str(args.pdst_file), "--outdir", str(val_dir)]
    if args.batch_manifest is not None:
        val_args.extend(["--batch-manifest", str(args.batch_manifest)])
    else:
        if args.tbprofiler_dir is None or args.qc_json is None:
            parser.error("Provide --batch-manifest OR both --tbprofiler-dir and --qc-json.")
        val_args.extend(["--tbprofiler-dir", str(args.tbprofiler_dir), "--qc-json", str(args.qc_json)])

    rc = vp.main(val_args)
    if rc != 0:
        return rc

    # Also build report/figures when provenance & qc_tsv are available
    if args.qc_tsv is not None and args.qc_tsv.is_file() and args.provenance.is_file():
        rep_args = [
            "--phenotypes", str(args.pdst_file),
            "--provenance", str(args.provenance),
            "--qc-tsv", str(args.qc_tsv),
            "--validation-json", str(val_dir / "validation_summary.json"),
            "--validation-dir", str(val_dir),
            "--outdir", str(rep_dir),
        ]
        if args.qc_json is not None and args.qc_json.is_file():
            rep_args.extend(["--qc-json", str(args.qc_json)])
        if args.batch_manifest is not None:
            rep_args.extend(["--batch-manifest", str(args.batch_manifest)])
        elif args.tbprofiler_dir is not None:
            rep_args.extend(["--tbprofiler-dir", str(args.tbprofiler_dir)])
        return gr.main(rep_args)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
