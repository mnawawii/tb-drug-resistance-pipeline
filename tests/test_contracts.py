#!/usr/bin/env python3
"""Unit tests for Phase 1 shared data contracts, schemas, vocabulary, and validator."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
CONTRACTS_DIR = REPO_ROOT / "docs" / "contracts"
EXAMPLES_DIR = CONTRACTS_DIR / "examples"
sys.path.insert(0, str(CONTRACTS_DIR))

import validate_contracts as vc  # noqa: E402


class TestSchemaAndVocabularyIntegrity(unittest.TestCase):
    def test_all_schema_files_parse_and_declare_draft_2020_12(self) -> None:
        schema_files = [
            "samplesheet.v1.schema.json",
            "results_manifest.sample.v1.schema.json",
            "results_manifest.batch.v1.schema.json",
            "drug_variant_vocabulary.v1.schema.json",
        ]
        for fname in schema_files:
            data = json.loads((CONTRACTS_DIR / fname).read_text(encoding="utf-8"))
            self.assertEqual(data.get("$schema"), "https://json-schema.org/draft/2020-12/schema")
            self.assertTrue(data.get("title"), f"{fname} missing title")

    def test_vocabulary_validates_and_contains_core_drugs(self) -> None:
        errors = vc.validate_vocabulary()
        self.assertEqual(errors, [], f"Vocabulary errors: {errors}")

        vocab = vc.load_vocabulary()
        codes = {d["code"] for d in vocab["drugs"]}
        for required in ("RIF", "INH", "EMB", "PZA", "LEV", "MXF", "BDQ", "LZD", "AMI"):
            self.assertIn(required, codes)


class TestBundledExamples(unittest.TestCase):
    def test_valid_samplesheet_passes(self) -> None:
        errors = vc.validate_samplesheet_csv(EXAMPLES_DIR / "valid_samplesheet.v1.csv")
        self.assertEqual(errors, [])

    def test_invalid_samplesheet_fails(self) -> None:
        errors = vc.validate_samplesheet_csv(EXAMPLES_DIR / "invalid_samplesheet.v1.csv")
        self.assertGreaterEqual(len(errors), 5)
        joined = "\n".join(errors)
        self.assertIn("fastq_2", joined)
        self.assertIn("pattern", joined)

    def test_valid_sample_manifest_passes(self) -> None:
        errors = vc.validate_sample_manifest(EXAMPLES_DIR / "valid_sample_manifest.v1.json")
        self.assertEqual(errors, [])

    def test_invalid_sample_manifest_fails(self) -> None:
        errors = vc.validate_sample_manifest(EXAMPLES_DIR / "invalid_sample_manifest.v1.json")
        self.assertGreaterEqual(len(errors), 6)
        joined = "\n".join(errors)
        self.assertIn("schema_version", joined)
        self.assertIn("AMK", joined)
        self.assertIn("S450L", joined)

    def test_valid_batch_manifest_passes(self) -> None:
        errors = vc.validate_batch_manifest(EXAMPLES_DIR / "valid_batch_manifest.v1.json")
        self.assertEqual(errors, [])

    def test_invalid_batch_manifest_fails(self) -> None:
        errors = vc.validate_batch_manifest(EXAMPLES_DIR / "invalid_batch_manifest.v1.json")
        self.assertGreaterEqual(len(errors), 4)
        joined = "\n".join(errors)
        self.assertIn("total_samples", joined)
        self.assertIn("batch_id", joined)
        self.assertIn("AMK", joined)

    def test_cli_self_check_succeeds(self) -> None:
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = vc.main(["self-check"])
        self.assertEqual(code, 0)
        self.assertIn("[PASS] valid_batch_manifest.v1.json", buf.getvalue())


class TestPseudonymousSampleIdAndEdgeCases(unittest.TestCase):
    def _validate_single_row_csv(self, row_line: str) -> list[str]:
        header = "sample_id,fastq_1,fastq_2,platform,assay,batch_id,collection_date,pdst_file\n"
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "test.csv"
            p.write_text(header + row_line + "\n", encoding="utf-8")
            return vc.validate_samplesheet_csv(p)

    def test_accepts_pseudonymous_ids(self) -> None:
        valid_ids = [
            "ERR2184327",
            "S-26-0001",
            "S-26-0001-A1",
            "SYN-TB-0001",
            "synthetic_h37rv_rpoB_S450L",
            "sample1",
        ]
        for sid in valid_ids:
            errs = self._validate_single_row_csv(
                f"{sid},r1.fastq.gz,r2.fastq.gz,illumina,wgs,BATCH01,2026-03-15,"
            )
            self.assertEqual(errs, [], f"Expected {sid} to be valid, got: {errs}")

    def test_rejects_pii_or_unsafe_ids(self) -> None:
        bad_ids = [
            "John Doe",
            "1234567890123456",
            "PT_19900115_01",
            "patient@lab.org",
            "../etc/passwd",
            "A1",
        ]
        for sid in bad_ids:
            errs = self._validate_single_row_csv(
                f"{sid},r1.fastq.gz,r2.fastq.gz,illumina,wgs,BATCH01,2026-03-15,"
            )
            self.assertTrue(errs, f"Expected {sid} to be rejected")

    def test_rejects_duplicate_sample_ids_and_identical_fastqs(self) -> None:
        csv_text = (
            "sample_id,fastq_1,fastq_2,platform,assay,batch_id,collection_date,pdst_file\n"
            "SYN-001,a_R1.fastq.gz,a_R1.fastq.gz,illumina,wgs,B1,,\n"
            "SYN-001,b_R1.fastq.gz,b_R2.fastq.gz,illumina,wgs,B1,,\n"
        )
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "dup.csv"
            p.write_text(csv_text, encoding="utf-8")
            errs = vc.validate_samplesheet_csv(p)
        joined = "\n".join(errs)
        self.assertIn("duplicate sample_id", joined)
        self.assertIn("must not be identical", joined)

    def test_qc_fail_sample_with_resistance_calls_is_rejected(self) -> None:
        sample = json.loads((EXAMPLES_DIR / "valid_sample_manifest.v1.json").read_text(encoding="utf-8"))
        broken = copy.deepcopy(sample)
        broken["qc"]["status"] = "FAIL"
        broken["qc"]["reasons"] = ["LOW_GENOME_COV_10X"]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "fail_with_res.json"
            p.write_text(json.dumps(broken), encoding="utf-8")
            errs = vc.validate_sample_manifest(p)
        self.assertTrue(any("must not emit drug-resistance" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
