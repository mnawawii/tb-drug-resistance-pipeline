#!/usr/bin/env python3
"""Unit tests verifying pinned shared module lockfile integrity and Samplesheet v1 cohort sheet."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "docs" / "contracts"))

import sync_shared_modules as ssm  # noqa: E402
import validate_contracts as vc  # noqa: E402


class TestSharedModuleLockAndSamplesheetV1(unittest.TestCase):
    def test_vendored_shared_modules_match_lockfile(self) -> None:
        self.assertEqual(ssm.check_modules(), 0)

    def test_no_duplicated_legacy_top_level_modules(self) -> None:
        for name in ("fastqc.nf", "fastp.nf", "multiqc.nf"):
            self.assertFalse(
                (REPO_ROOT / "modules" / name).exists(),
                f"Legacy duplicated module should not exist: modules/{name}",
            )

    def test_cryptic_samplesheet_v1_validates_against_schema(self) -> None:
        errors = vc.validate_samplesheet_csv(REPO_ROOT / "samplesheet.v1.csv")
        self.assertEqual(errors, [], f"samplesheet.v1.csv errors: {errors}")


if __name__ == "__main__":
    unittest.main()
