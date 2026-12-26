#!/usr/bin/env python3
"""Unit tests for Phase 3 metric calculations, Wilson score CIs, and exclusion rules."""

from __future__ import annotations

import math
from pathlib import Path
import sys
import unittest

# Allow importing scripts/validate_predictions.py without installing as a package
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from validate_predictions import (  # noqa: E402
    compute_binary_metrics,
    evaluate_cohort,
    wilson_ci,
)


class TestWilsonCI(unittest.TestCase):
    def test_zero_total_returns_none(self) -> None:
        self.assertEqual(wilson_ci(0, 0), (None, None, None))

    def test_invalid_inputs_raise(self) -> None:
        with self.assertRaises(ValueError):
            wilson_ci(-1, 5)
        with self.assertRaises(ValueError):
            wilson_ci(6, 5)

    def test_perfect_proportion_has_non_degenerate_lower_bound(self) -> None:
        p, lo, hi = wilson_ci(10, 10)
        self.assertEqual(p, 1.0)
        self.assertIsNotNone(lo)
        self.assertIsNotNone(hi)
        # Standard 95% Wilson CI for 10/10 is [0.7225, 1.0000]
        self.assertAlmostEqual(lo, 0.72246, places=4)
        self.assertAlmostEqual(hi, 1.0, places=6)

    def test_zero_proportion_has_non_degenerate_upper_bound(self) -> None:
        p, lo, hi = wilson_ci(0, 10)
        self.assertEqual(p, 0.0)
        self.assertAlmostEqual(lo, 0.0, places=6)
        self.assertAlmostEqual(hi, 0.27754, places=4)

    def test_balanced_proportion(self) -> None:
        p, lo, hi = wilson_ci(15, 20)
        self.assertAlmostEqual(p, 0.75, places=6)
        # Standard 95% Wilson CI for 15/20 is [0.5313, 0.8881]
        self.assertAlmostEqual(lo, 0.53130, places=4)
        self.assertAlmostEqual(hi, 0.88814, places=4)


class TestBinaryMetrics(unittest.TestCase):
    def test_confusion_matrix_metrics(self) -> None:
        m = compute_binary_metrics(tp=18, tn=8, fp=2, fn=2)
        self.assertEqual(m["n_evaluated"], 30)
        self.assertEqual(m["n_pheno_r"], 20)
        self.assertEqual(m["n_pheno_s"], 10)
        self.assertAlmostEqual(m["sensitivity_pct"], 90.0, places=2)
        self.assertAlmostEqual(m["specificity_pct"], 80.0, places=2)
        self.assertAlmostEqual(m["ppv_pct"], 90.0, places=2)
        self.assertAlmostEqual(m["npv_pct"], 80.0, places=2)
        self.assertTrue(
            m["sensitivity_ci_low_pct"] < m["sensitivity_pct"] < m["sensitivity_ci_high_pct"]
        )

    def test_all_susceptible_cohort_handles_zero_positives(self) -> None:
        m = compute_binary_metrics(tp=0, tn=10, fp=0, fn=0)
        self.assertIsNone(m["sensitivity_pct"])
        self.assertIsNone(m["ppv_pct"])
        self.assertAlmostEqual(m["specificity_pct"], 100.0, places=2)
        self.assertAlmostEqual(m["npv_pct"], 100.0, places=2)


class TestExclusionAndDiscordanceLogic(unittest.TestCase):
    def test_excludes_qc_fail_and_non_high_phenotypes(self) -> None:
        phenotypes = [
            {
                "sample_id": "S1",
                "ena_sample": "ERS1",
                "site": "site.01",
                "resistance_class": "RR-TB",
                "rifampicin": "R",
                "rifampicin_mic": ">4",
                "rifampicin_quality": "HIGH",
            },
            {
                "sample_id": "S2_QCFAIL",
                "ena_sample": "ERS2",
                "site": "site.01",
                "resistance_class": "Susceptible",
                "rifampicin": "S",
                "rifampicin_mic": "0.12",
                "rifampicin_quality": "HIGH",
            },
            {
                "sample_id": "S3_LOWQUAL",
                "ena_sample": "ERS3",
                "site": "site.01",
                "resistance_class": "Susceptible",
                "rifampicin": "S",
                "rifampicin_mic": "0.25",
                "rifampicin_quality": "LOW",
            },
            {
                "sample_id": "S4_FN",
                "ena_sample": "ERS4",
                "site": "site.01",
                "resistance_class": "RR-TB",
                "rifampicin": "R",
                "rifampicin_mic": "1.0",
                "rifampicin_quality": "HIGH",
            },
        ]
        qc_map = {
            "S1": {"qc_status": "PASS", "qc_flags": "NONE", "genome_median_depth": 80.0},
            "S2_QCFAIL": {"qc_status": "FAIL", "qc_flags": "LOW_DEPTH(<30.0x)", "genome_median_depth": 12.0},
            "S3_LOWQUAL": {"qc_status": "PASS", "qc_flags": "NONE", "genome_median_depth": 75.0},
            "S4_FN": {"qc_status": "PASS", "qc_flags": "NONE", "genome_median_depth": 90.0},
        }
        tb_jsons = {
            "S1": {
                "main_lineage": "lineage2",
                "sub_lineage": "lineage2.2.1",
                "dr_variants": [
                    {
                        "gene_name": "rpoB",
                        "change": "p.Ser450Leu",
                        "depth": 65,
                        "freq": 1.0,
                        "drugs": [{"drug": "rifampicin", "confidence": "Assoc w R"}],
                    }
                ],
                "other_variants": [],
                "qc_fail_variants": [],
            },
            "S2_QCFAIL": {"dr_variants": [], "other_variants": [], "qc_fail_variants": []},
            "S3_LOWQUAL": {"dr_variants": [], "other_variants": [], "qc_fail_variants": []},
            "S4_FN": {
                "main_lineage": "lineage4",
                "sub_lineage": "lineage4.3",
                "dr_variants": [],
                "other_variants": [
                    {
                        "gene_name": "rpoB",
                        "change": "p.Val170Phe",
                        "type": "missense_variant",
                        "depth": 88,
                        "freq": 0.99,
                        "gene_associated_drugs": ["rifampicin"],
                        "drugs": [{"drug": "rifampicin", "confidence": "Uncertain significance"}],
                    }
                ],
                "qc_fail_variants": [],
            },
        }

        metrics, discordant, excl = evaluate_cohort(
            phenotypes, tb_jsons, qc_map, ("rifampicin",), exclude_qc_fail=True
        )
        rif = metrics["rifampicin"]
        self.assertEqual(excl["qc_failed_samples"], 1)
        self.assertEqual(rif["n_excluded_qc"], 1)
        self.assertEqual(rif["n_excluded_phenotype"], 1)
        self.assertEqual(rif["tp"], 1)
        self.assertEqual(rif["fn"], 1)
        self.assertEqual(rif["fp"], 0)
        self.assertEqual(rif["tn"], 0)
        self.assertEqual(len(discordant), 1)
        self.assertEqual(discordant[0]["sample_id"], "S4_FN")
        self.assertEqual(discordant[0]["discordance_type"], "FN")
        self.assertEqual(len(discordant[0]["other_variants"]), 1)
        self.assertTrue(
            any("Hypothesis:" in h for h in discordant[0]["hypotheses"]),
            "Discordant explanations must be explicitly labelled as hypotheses",
        )

    def test_pandrug_swap_mixed_lineage_and_high_mic_hypotheses(self) -> None:
        drugs = ("rifampicin", "isoniazid", "ethambutol", "levofloxacin")
        pheno_row = {
            "sample_id": "S_SWAP",
            "ena_sample": "ERS99",
            "site": "site.10",
            "resistance_class": "pre-XDR-TB",
        }
        for d in drugs:
            pheno_row[d] = "R"
            pheno_row[f"{d}_mic"] = ">8"
            pheno_row[f"{d}_quality"] = "HIGH"

        qc_map = {
            "S_SWAP": {"qc_status": "PASS", "qc_flags": "NONE", "genome_median_depth": 95.0}
        }
        tb_jsons = {
            "S_SWAP": {
                "main_lineage": "lineage4",
                "sub_lineage": "lineage4.1.2.1;lineage4.3.3",
                "dr_variants": [],
                "other_variants": [],
                "qc_fail_variants": [],
            }
        }

        _metrics, discordant, _excl = evaluate_cohort(
            [pheno_row], tb_jsons, qc_map, drugs, exclude_qc_fail=True
        )
        self.assertEqual(len(discordant), 4)
        for case in discordant:
            self.assertIn("sample swap", case["hypotheses"][0].lower())
            self.assertTrue(
                any("Mixed/polyclonal" in h for h in case["hypotheses"]),
                "Expected mixed-lineage hypothesis for semicolon-delimited sub_lineage",
            )
            self.assertFalse(
                any("near the ECOFF" in h for h in case["hypotheses"]),
                "High MIC '>8' must not be labelled as near-ECOFF resistance",
            )


if __name__ == "__main__":
    unittest.main()
