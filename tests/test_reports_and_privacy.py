#!/usr/bin/env python3
"""
Golden-file tests, accessibility/print checks, manifest-only contract tests,
and privacy/PII leak scan tests for Phase 7 manifest-only report generation.

Uses only the Python 3 standard library.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
CONTRACTS_DIR = REPO_ROOT / "docs" / "contracts"
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(CONTRACTS_DIR))

import check_report_accessibility as cra  # noqa: E402
import generate_manifest_reports as gmr  # noqa: E402
import scan_private_data as spd  # noqa: E402
import validate_contracts as vc  # noqa: E402


class TestGoldenReportsAndManifestOnlyGeneration(unittest.TestCase):
    def _assert_dir_matches_golden(self, manifest_path: Path, golden_dir: Path) -> None:
        with tempfile.TemporaryDirectory() as tmp_str:
            out_dir = Path(tmp_str)
            gmr.generate_from_batch_manifest(manifest_path, CONTRACTS_DIR, out_dir)

            golden_files = sorted(golden_dir.rglob("*.html"))
            self.assertGreater(len(golden_files), 0, f"No golden HTML files found in {golden_dir}")

            generated_files = sorted(out_dir.rglob("*.html"))
            self.assertEqual(
                [p.relative_to(out_dir).as_posix() for p in generated_files],
                [p.relative_to(golden_dir).as_posix() for p in golden_files],
            )

            for gf in golden_files:
                rel = gf.relative_to(golden_dir)
                gen_path = out_dir / rel
                self.assertEqual(
                    gen_path.read_text(encoding="utf-8"),
                    gf.read_text(encoding="utf-8"),
                    f"Golden report mismatch for {rel}",
                )
                # Every generated report must also pass WCAG 2.1 AA accessibility & print CSS checks
                audit = cra.audit_html_report(gen_path)
                self.assertTrue(audit["passed"], f"Accessibility audit failed for {rel}: {audit['errors']}")
                self.assertGreaterEqual(audit["min_contrast_ratio"], 4.5)

    def test_wgs_batch_and_sample_reports_match_golden_files(self) -> None:
        manifest = CONTRACTS_DIR / "examples" / "valid_batch_manifest.v1.json"
        golden = REPO_ROOT / "tests" / "golden" / "wgs_batch"
        self._assert_dir_matches_golden(manifest, golden)

    def test_phylo_demo_batch_and_sample_reports_match_golden_files(self) -> None:
        manifest = REPO_ROOT / "docs" / "baselines" / "phylo_demo" / "batch_SYNTHETIC-PHYLO-01.manifest.v1.json"
        golden = REPO_ROOT / "tests" / "golden" / "phylo_batch"
        self._assert_dir_matches_golden(manifest, golden)

    def test_synthetic_tngs_manifest_validates_and_matches_golden_reports(self) -> None:
        tngs_manifest = REPO_ROOT / "examples" / "tngs" / "batch_SYNTHETIC-TNGS-01.manifest.v1.json"
        self.assertEqual(vc.validate_batch_manifest(tngs_manifest), [])
        golden = REPO_ROOT / "examples" / "tngs" / "reports"
        self._assert_dir_matches_golden(tngs_manifest, golden)

        # Verify key tNGS edge cases rendered visibly
        s2_html = (golden / "samples" / "SYNTH-TNGS-02.report.html").read_text(encoding="utf-8")
        self.assertIn("tNGS Amplicon", s2_html)
        self.assertIn("gyrA", s2_html)
        self.assertIn("p.Asp94Gly", s2_html)
        self.assertIn("amplicon_minority_call", s2_html)

        s3_html = (golden / "samples" / "SYNTH-TNGS-03.report.html").read_text(encoding="utf-8")
        self.assertIn("U (Uncertain)", s3_html)
        self.assertIn("Rv0678", s3_html)

        s4_html = (golden / "samples" / "SYNTH-TNGS-04.report.html").read_text(encoding="utf-8")
        self.assertIn("Downstream Interpretation Gated Off", s4_html)

    def test_invalid_manifest_is_rejected_by_report_generator(self) -> None:
        bad_manifest = CONTRACTS_DIR / "examples" / "invalid_batch_manifest.v1.json"
        with tempfile.TemporaryDirectory() as tmp_str:
            with self.assertRaises(ValueError):
                gmr.generate_from_batch_manifest(bad_manifest, CONTRACTS_DIR, Path(tmp_str))


class TestPrivacyAndPrivateDataScan(unittest.TestCase):
    def test_repository_contains_no_private_data_or_pii(self) -> None:
        res = spd.scan_repository(REPO_ROOT, include_untracked=True)
        self.assertTrue(
            res["passed"],
            f"Privacy scan flagged {res['findings_count']} finding(s): {res['findings']}",
        )
        self.assertGreater(res["text_files_scanned"], 20)

    def test_scanner_catches_synthetic_leak_patterns(self) -> None:
        # Directly verify scanner regex patterns catch PII & private lab IDs
        samples = [
            ("EMAIL_PII", "contact: clinician@hospital-real.id"),
            ("INDONESIAN_NIK_16DIGIT", "NIK: 3273011204900001"),
            ("MRN_PATIENT_ID", "patient_name: Budi Santoso"),
            ("PRIVATE_CLINICAL_ID", "sample_id=RSHS-202601"),
            ("PROPRIETARY_DEEPLEX_EXPORT", "Deeplex Web Application Report v3"),
        ]
        pat_map = dict(spd.TEXT_PATTERNS)
        for rule_name, text in samples:
            self.assertIsNotNone(pat_map[rule_name].search(text), f"Rule {rule_name} failed to catch: {text}")


if __name__ == "__main__":
    unittest.main()
