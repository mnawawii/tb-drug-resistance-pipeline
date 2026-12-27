#!/usr/bin/env python3
"""
Unit tests for Phase 3 formal QC Gate (PASS/WARN/FAIL, Kraken2 parsing,
30-isolate CRyPTIC baseline reproduction, threshold sensitivity) and
Results Manifest v1 building + in-pipeline schema validation.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
CONTRACTS_DIR = REPO_ROOT / "docs" / "contracts"
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(CONTRACTS_DIR))

import build_manifests as bm  # noqa: E402
import evaluate_qc_gate as eqg  # noqa: E402
import validate_contracts as vc  # noqa: E402


class TestKraken2Parser(unittest.TestCase):
    def test_clean_mtbc_report_estimates_zero_contamination(self) -> None:
        report = (
            " 0.20\t20\t20\tU\t0\tunclassified\n"
            "99.80\t9980\t10\tR\t1\troot\n"
            "99.70\t9970\t20\tD\t2\t  Bacteria\n"
            "99.50\t9950\t0\tG1\t77643\t    Mycobacterium tuberculosis complex\n"
            "99.50\t9950\t9950\tS\t1773\t      Mycobacterium tuberculosis\n"
        )
        res = eqg.parse_kraken2_report(report)
        self.assertEqual(res["total_reads"], 10000)
        self.assertAlmostEqual(res["mtbc_pct"], 99.5, places=2)
        self.assertAlmostEqual(res["contamination_estimate_pct"], 0.0, places=2)

    def test_contaminated_report_quantifies_non_mtbc_reads(self) -> None:
        report = (
            " 0.00\t0\t0\tU\t0\tunclassified\n"
            "100.00\t1000\t0\tR\t1\troot\n"
            "100.00\t1000\t0\tD\t2\t  Bacteria\n"
            "40.00\t400\t0\tG1\t77643\t    Mycobacterium tuberculosis complex\n"
            "40.00\t400\t400\tS\t1773\t      Mycobacterium tuberculosis\n"
            "60.00\t600\t600\tS\t562\t    Escherichia coli\n"
        )
        res = eqg.parse_kraken2_report(report)
        self.assertAlmostEqual(res["mtbc_pct"], 40.0, places=2)
        self.assertAlmostEqual(res["contamination_estimate_pct"], 60.0, places=2)


class TestCrypticBaselineQcGateAndThresholds(unittest.TestCase):
    def _load_cryptic_qc_rows(self) -> list[dict[str, str]]:
        qc_tsv = REPO_ROOT / "report" / "tables" / "qc_summary.tsv"
        with qc_tsv.open("r", encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh, delimiter="\t"))

    def _eval_cohort(self, **threshold_overrides: float) -> list[dict]:
        rows = self._load_cryptic_qc_rows()
        decisions = []
        for r in rows:
            dec = eqg.evaluate_qc_metrics(
                sample_id=r["sample_id"],
                mean_depth=float(r["genome_mean_depth"]),
                median_depth=float(r["genome_median_depth"]),
                target_median_depth=float(r["target_median_depth"]),
                breadth_10x_pct=float(r["genome_cov_10x_pct"]),
                target_cov_10x_pct=float(r["target_cov_10x_pct"]),
                pct_mapped=float(r["pct_reads_mapped"]),
                q30_rate_pct=float(r["q30_rate_after"]),
                gc_content_pct=float(r["gc_content_after"]),
                **threshold_overrides,
            )
            decisions.append(dec)
        return decisions

    def test_reproduces_cryptic_baseline_29_pass_and_err2184327_fail(self) -> None:
        decisions = self._eval_cohort()
        self.assertEqual(len(decisions), 30)

        failed = [d for d in decisions if d["status"] == "FAIL"]
        passed_or_warn = [d for d in decisions if d["status"] in ("PASS", "WARN")]
        warned = [d for d in decisions if d["status"] == "WARN"]

        self.assertEqual(len(passed_or_warn), 29)
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0]["sample_id"], "ERR2184327")
        self.assertIn("LOW_GENOME_COV_10X", failed[0]["reasons"])
        self.assertAlmostEqual(failed[0]["metrics"]["breadth_10x_pct"], 87.29, places=2)
        # Borderline isolates surface WARN without blocking interpretation
        self.assertEqual(
            sorted(d["sample_id"] for d in warned),
            ["ERR2510732", "ERR4814060", "ERR4828371"],
        )

    def test_threshold_changes_deterministically_alter_outcomes(self) -> None:
        # Tightening breadth threshold to 97.5% fails additional lower-breadth isolates
        strict_cov = self._eval_cohort(min_genome_cov_10x=97.5, warn_genome_cov_10x=98.5)
        strict_failed = sorted(d["sample_id"] for d in strict_cov if d["status"] == "FAIL")
        self.assertEqual(
            strict_failed,
            ["ERR2184327", "ERR2510732", "ERR4814060", "ERR4831944"],
        )

        # Tightening depth threshold to 40x fails ERR2510732 (34x) and ERR4828371 (39x)
        strict_depth = self._eval_cohort(min_mean_depth=40.0, warn_mean_depth=50.0)
        depth_failed = sorted(d["sample_id"] for d in strict_depth if d["status"] == "FAIL")
        self.assertEqual(depth_failed, ["ERR2184327", "ERR2510732", "ERR4828371"])

        # Relaxing breadth threshold to 85% allows ERR2184327 to pass
        relaxed = self._eval_cohort(min_genome_cov_10x=85.0, warn_genome_cov_10x=90.0)
        self.assertEqual([d for d in relaxed if d["status"] == "FAIL"], [])
        err218 = next(d for d in relaxed if d["sample_id"] == "ERR2184327")
        self.assertEqual(err218["status"], "WARN")
        self.assertIn("BORDERLINE_GENOME_COV_10X", err218["reasons"])

    def test_contamination_warn_and_fail_thresholds(self) -> None:
        warn_dec = eqg.evaluate_qc_metrics(
            sample_id="SYN-WARN-01",
            mean_depth=80.0,
            median_depth=80.0,
            target_median_depth=80.0,
            breadth_10x_pct=99.0,
            target_cov_10x_pct=100.0,
            pct_mapped=97.0,
            contamination_estimate_pct=3.1,
            contamination_method="kraken2",
        )
        self.assertEqual(warn_dec["status"], "WARN")
        self.assertEqual(warn_dec["reasons"], ["BORDERLINE_CONTAMINATION"])

        fail_dec = eqg.evaluate_qc_metrics(
            sample_id="SYN-FAIL-01",
            mean_depth=80.0,
            median_depth=80.0,
            target_median_depth=80.0,
            breadth_10x_pct=99.0,
            target_cov_10x_pct=100.0,
            pct_mapped=97.0,
            contamination_estimate_pct=12.4,
            contamination_method="kraken2",
        )
        self.assertEqual(fail_dec["status"], "FAIL")
        self.assertIn("CONTAMINATION_DETECTED", fail_dec["reasons"])


class TestBuildAndValidateManifests(unittest.TestCase):
    def test_emits_schema_valid_sample_and_batch_manifests_with_fail_gating(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            qc_dir = root / "qc_in"
            tbp_dir = root / "tbp_in"
            ver_dir = root / "versions"
            out_manifests = root / "manifests"
            qc_dir.mkdir()
            tbp_dir.mkdir()
            ver_dir.mkdir()

            pass_dec = eqg.evaluate_qc_metrics(
                sample_id="SYN-PASS-01",
                mean_depth=95.0,
                median_depth=96.0,
                target_median_depth=98.0,
                breadth_10x_pct=99.2,
                target_cov_10x_pct=100.0,
                pct_mapped=99.7,
                contamination_estimate_pct=0.1,
                contamination_method="kraken2",
                q30_rate_pct=93.5,
                gc_content_pct=65.2,
            )
            fail_dec = eqg.evaluate_qc_metrics(
                sample_id="SYN-FAIL-02",
                mean_depth=104.86,
                median_depth=110.0,
                target_median_depth=129.0,
                breadth_10x_pct=87.29,
                target_cov_10x_pct=92.98,
                pct_mapped=99.54,
                contamination_estimate_pct=0.0,
                contamination_method="kraken2",
                q30_rate_pct=89.91,
                gc_content_pct=63.05,
            )
            (qc_dir / "SYN-PASS-01.qc_decision.json").write_text(json.dumps(pass_dec), encoding="utf-8")
            (qc_dir / "SYN-FAIL-02.qc_decision.json").write_text(json.dumps(fail_dec), encoding="utf-8")

            # Only PASS sample has TB-Profiler output (FAIL sample gated off)
            tbp_pass = {
                "main_lineage": "lineage4",
                "sub_lineage": "lineage4.1.2.1;lineage4.3.3",
                "drtype": "RR-TB",
                "dr_variants": [
                    {
                        "gene_name": "rpoB",
                        "locus_tag": "Rv0667",
                        "change": "p.Ser450Leu",
                        "nucleotide_change": "c.1349C>T",
                        "type": "missense_variant",
                        "depth": 90,
                        "freq": 0.99,
                        "filter": "pass",
                        "drugs": [{"drug": "rifampicin", "confidence": "Assoc w R"}],
                    }
                ],
                "other_variants": [
                    {
                        "gene_name": "rrs",
                        "change": "n.-187C>T",
                        "nucleotide_change": "n.-187C>T",
                        "type": "non_coding_transcript_exon_variant",
                        "depth": 110,
                        "freq": 1.0,
                        "filter": "pass",
                        "drugs": [{"drug": "amikacin", "confidence": "Uncertain significance"}],
                    }
                ],
                "qc_fail_variants": [
                    {
                        "gene_name": "embB",
                        "change": "p.Gln497Arg",
                        "depth": 98,
                        "freq": 0.0918,
                        "drugs": [{"drug": "ethambutol", "confidence": "Assoc w R"}],
                    }
                ],
            }
            (tbp_dir / "SYN-PASS-01.results.json").write_text(json.dumps(tbp_pass), encoding="utf-8")

            meta_path = root / "batch_metadata.json"
            meta_path.write_text(
                json.dumps(
                    [
                        {"sample_id": "SYN-PASS-01", "batch_id": "UNIT-BATCH-01", "platform": "illumina", "assay": "wgs"},
                        {"sample_id": "SYN-FAIL-02", "batch_id": "UNIT-BATCH-01", "platform": "illumina", "assay": "wgs"},
                    ]
                ),
                encoding="utf-8",
            )
            ref_path = root / "reference_info.json"
            ref_path.write_text(
                json.dumps(
                    {
                        "reference": {
                            "name": "Mycobacterium tuberculosis H37Rv",
                            "accession": "NC_000962.3",
                            "length_bp": 4411532,
                            "sha256": None,
                        },
                        "catalogue": {
                            "name": "WHO MTB Mutation Catalogue",
                            "version": "who_v3",
                            "commit": "618cf0ff",
                            "release_date": "2026-03-11",
                        },
                    }
                ),
                encoding="utf-8",
            )
            (ver_dir / "v1_versions.yml").write_text('"FASTP":\n  fastp: 1.4.0\n', encoding="utf-8")

            rc = bm.main(
                [
                    "--qc-decisions-dir", str(qc_dir),
                    "--tbprofiler-dir", str(tbp_dir),
                    "--metadata-json", str(meta_path),
                    "--reference-info", str(ref_path),
                    "--versions-dir", str(ver_dir),
                    "--contracts-dir", str(CONTRACTS_DIR),
                    "--pipeline-version", "1.3.0",
                    "--batch-id", "UNIT-BATCH-01",
                    "--out-manifests-dir", str(out_manifests),
                    "--out-qc-tsv", str(root / "qc_summary.tsv"),
                    "--out-qc-json", str(root / "qc_summary.json"),
                ]
            )
            self.assertEqual(rc, 0)

            pass_m = json.loads((out_manifests / "samples" / "SYN-PASS-01.manifest.v1.json").read_text())
            fail_m = json.loads((out_manifests / "samples" / "SYN-FAIL-02.manifest.v1.json").read_text())
            batch_m = json.loads((out_manifests / "batch_UNIT-BATCH-01.manifest.v1.json").read_text())

            calls = {r["drug_code"]: r["call"] for r in pass_m["resistance"]}
            self.assertEqual(calls["RIF"], "R")
            self.assertEqual(calls["AMI"], "U")
            self.assertEqual(calls["EMB"], "S")
            self.assertEqual(len(pass_m["heteroresistance_flags"]), 1)
            self.assertEqual(pass_m["heteroresistance_flags"][0]["hgvs"], "p.Gln497Arg")

            self.assertEqual(fail_m["qc"]["status"], "FAIL")
            self.assertEqual(fail_m["resistance"], [])
            self.assertIsNone(fail_m["lineage"])
            self.assertEqual(fail_m["dr_type"], "Not_Evaluated")

            self.assertEqual(batch_m["summary"]["total_samples"], 2)
            self.assertEqual(batch_m["summary"]["qc_pass"], 1)
            self.assertEqual(batch_m["summary"]["qc_fail"], 1)
            self.assertEqual(batch_m["summary"]["flagged_heteroresistance_samples"], 1)

            # Re-verify directly via canonical contract validator
            self.assertEqual(vc.validate_batch_manifest(out_manifests / "batch_UNIT-BATCH-01.manifest.v1.json"), [])

    def test_in_pipeline_validator_fails_on_invalid_sample_id(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            qc_dir = root / "qc_in"
            tbp_dir = root / "tbp_in"
            qc_dir.mkdir()
            tbp_dir.mkdir()

            bad_dec = eqg.evaluate_qc_metrics(
                sample_id="Patient 01",  # violates pseudonymous ID regex!
                mean_depth=5.0,
                median_depth=5.0,
                target_median_depth=5.0,
                breadth_10x_pct=10.0,
                target_cov_10x_pct=10.0,
                pct_mapped=20.0,
            )
            (qc_dir / "Patient 01.qc_decision.json").write_text(json.dumps(bad_dec), encoding="utf-8")
            meta_path = root / "batch_metadata.json"
            meta_path.write_text(json.dumps([]), encoding="utf-8")
            ref_path = root / "reference_info.json"
            ref_path.write_text(
                json.dumps(
                    {
                        "reference": {"name": "H37Rv", "accession": "NC_000962.3", "length_bp": 4411532, "sha256": None},
                        "catalogue": {"name": "WHO", "version": "who_v3", "commit": "618cf0ff", "release_date": None},
                    }
                ),
                encoding="utf-8",
            )
            import contextlib
            import io

            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                rc = bm.main(
                    [
                        "--qc-decisions-dir", str(qc_dir),
                        "--tbprofiler-dir", str(tbp_dir),
                        "--metadata-json", str(meta_path),
                        "--reference-info", str(ref_path),
                        "--contracts-dir", str(CONTRACTS_DIR),
                        "--batch-id", "BAD-BATCH",
                        "--out-manifests-dir", str(root / "manifests"),
                        "--out-qc-tsv", str(root / "qc_summary.tsv"),
                        "--out-qc-json", str(root / "qc_summary.json"),
                    ]
                )
            self.assertEqual(rc, 1)
            self.assertIn("schema validation failed", err_buf.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
