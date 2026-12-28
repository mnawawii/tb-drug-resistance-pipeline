#!/usr/bin/env python3
"""
Privacy & private-data leak scanner for public TB genomics repositories.

Scans tracked files for accidental inclusion of:
  - Patient identifiers / PII (emails, phone numbers, 16-digit Indonesian NIK/KTP,
    MRN/RM clinical record headers, patient-name columns)
  - Private laboratory sample prefixes / proprietary Deeplex Myc-TB raw exports
  - Unapproved sequencing binary files (*.fastq, *.fastq.gz, *.fq.gz, *.bam, *.cram)

Excludes clearly documented negative test fixtures (e.g. invalid_samplesheet.v1.csv
and test_contracts.py) that intentionally test PII rejection rules.

Uses only the Python 3 standard library.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


# Intentional negative-test files that contain synthetic PII strings to assert validator rejection
ALLOWLISTED_NEGATIVE_TESTS = {
    "docs/contracts/examples/invalid_samplesheet.v1.csv",
    "docs/contracts/examples/invalid_sample_manifest.v1.json",
    "docs/contracts/examples/invalid_batch_manifest.v1.json",
    "tests/test_contracts.py",
    "tests/test_qc_gate_and_manifest.py",
    "tests/test_reports_and_privacy.py",
    "scripts/scan_private_data.py",
}

DISALLOWED_BINARY_SUFFIXES = (
    ".fastq",
    ".fastq.gz",
    ".fq",
    ".fq.gz",
    ".bam",
    ".bai",
    ".cram",
    ".crai",
    ".xlsx",
    ".xls",
)

TEXT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL_PII", re.compile(r"\b[A-Za-z0-9._%+-]+@(?!example\.com\b|users\.noreply\.github\.com\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("INDONESIAN_NIK_16DIGIT", re.compile(r"(?i)\b(?:nik|ktp|no_ktp)\b[^\n]{0,20}\b\d{16}\b")),
    ("MRN_PATIENT_ID", re.compile(r"(?i)\b(?:mrn|no_rm|medical_record|patient_name|nama_pasien|tanggal_lahir|dob)\b\s*[:=,]\s*['\"]?[A-Za-z0-9]")),
    ("PRIVATE_CLINICAL_ID", re.compile(r"\b(?:RSHS|RSUP|UNPAD-CLIN|RC3ID-PT|PAT-REAL)[-_]?\d{3,}\b")),
    ("PROPRIETARY_DEEPLEX_EXPORT", re.compile(r"(?i)\bdeeplex\s+web\s+application\s+report\b|genoScreen\s+confidential|AMPLICON_TARGET_COVERAGE_RAW")),
    ("PHONE_NUMBER_ID", re.compile(r"(?<!\d)(?:\+62|08)\d{9,12}\b")),
]

TEXT_EXTENSIONS = {
    ".py", ".nf", ".config", ".json", ".csv", ".tsv", ".md", ".txt", ".yml", ".yaml",
    ".html", ".svg", ".rmd", ".r", ".sh", ".test", ".cff", ".xml", ".js", ".ts", ".astro", ".css",
}


def list_tracked_files(repo_root: Path) -> list[Path]:
    proc = subprocess.run(
        ["git", "ls-files"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=True,
    )
    return [repo_root / line.strip() for line in proc.stdout.splitlines() if line.strip()]


def scan_repository(repo_root: Path, include_untracked: bool = False) -> dict[str, Any]:
    files = list_tracked_files(repo_root)
    if include_untracked:
        proc = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        )
        files.extend(repo_root / line.strip() for line in proc.stdout.splitlines() if line.strip())

    # Deduplicate preserving order
    seen: set[Path] = set()
    unique_files: list[Path] = []
    for f in files:
        if f not in seen and f.is_file():
            seen.add(f)
            unique_files.append(f)

    findings: list[dict[str, Any]] = []
    scanned_text_files = 0

    for fpath in unique_files:
        rel = fpath.relative_to(repo_root).as_posix()
        if rel in ALLOWLISTED_NEGATIVE_TESTS:
            continue

        # 1. Check disallowed binary/spreadsheet file suffixes
        low_name = fpath.name.lower()
        for suf in DISALLOWED_BINARY_SUFFIXES:
            if low_name.endswith(suf):
                findings.append(
                    {
                        "file": rel,
                        "line": 0,
                        "rule": "DISALLOWED_PRIVATE_OR_RAW_FILE",
                        "match": fpath.name,
                    }
                )
                break

        # 2. Scan text content
        if fpath.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        try:
            content = fpath.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        scanned_text_files += 1

        for lineno, line in enumerate(content.splitlines(), start=1):
            for rule_name, pat in TEXT_PATTERNS:
                m = pat.search(line)
                if m:
                    findings.append(
                        {
                            "file": rel,
                            "line": lineno,
                            "rule": rule_name,
                            "match": m.group(0)[:60],
                        }
                    )

    return {
        "repository": str(repo_root),
        "total_files_checked": len(unique_files),
        "text_files_scanned": scanned_text_files,
        "allowlisted_negative_tests": sorted(ALLOWLISTED_NEGATIVE_TESTS),
        "findings_count": len(findings),
        "passed": len(findings) == 0,
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan repository for accidental PII, private IDs, or proprietary raw files.")
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory",
    )
    parser.add_argument("--include-untracked", action="store_true", help="Also scan non-ignored untracked files")
    parser.add_argument("--out-json", type=Path, default=None, help="Optional JSON report path")
    args = parser.parse_args(argv)

    res = scan_repository(args.repo.resolve(), include_untracked=args.include_untracked)
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")

    status = "PASS" if res["passed"] else "FAIL"
    print(
        f"[{status}] Privacy scan of {res['repository']}: "
        f"{res['total_files_checked']} files checked ({res['text_files_scanned']} text scanned), "
        f"{res['findings_count']} finding(s)."
    )
    for item in res["findings"]:
        print(f"  - [{item['rule']}] {item['file']}:{item['line']} -> {item['match']}", file=sys.stderr)
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
