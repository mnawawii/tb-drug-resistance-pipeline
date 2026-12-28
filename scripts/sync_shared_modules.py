#!/usr/bin/env python3
"""
Synchronize and verify vendored Nextflow DSL2 shared modules from a pinned
release of nf-variant-calling into modules/nf-variant-calling/.

Modes:
  --sync --source <path> --ref <tag_or_sha>
      Export tracked shared modules/subworkflows at the pinned git ref and
      write modules/nf-variant-calling/MODULES_LOCK.json with SHA-256 digests.
  --check [--source <path>]
      Verify every vendored file matches MODULES_LOCK.json byte-for-byte,
      ensure no untracked .nf files exist under modules/nf-variant-calling/,
      and optionally confirm parity against the upstream git ref if --source
      is provided.

Uses only the Python 3 standard library.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
VENDOR_DIR = REPO_ROOT / "modules" / "nf-variant-calling"
LOCK_FILE = VENDOR_DIR / "MODULES_LOCK.json"

TRACKED_PATHS = (
    "modules/local/fastqc/main.nf",
    "modules/local/fastp/main.nf",
    "modules/local/bwa_align/main.nf",
    "modules/local/bcftools_call/main.nf",
    "modules/local/multiqc/main.nf",
    "subworkflows/local/validate_samplesheet/main.nf",
    "subworkflows/local/preprocess_qc/main.nf",
    "subworkflows/local/align_and_call/main.nf",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_read_bytes(source_repo: Path, ref: str, rel_path: str) -> bytes:
    proc = subprocess.run(
        ["git", "-C", str(source_repo), "show", f"{ref}:{rel_path}"],
        capture_output=True,
        check=True,
    )
    return proc.stdout


def git_resolve_commit(source_repo: Path, ref: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(source_repo), "rev-parse", f"{ref}^{{commit}}"],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def sync_modules(source_repo: Path, ref: str) -> int:
    commit = git_resolve_commit(source_repo, ref)
    files_manifest: dict[str, str] = {}

    for rel_path in TRACKED_PATHS:
        content = git_read_bytes(source_repo, commit, rel_path)
        dest = VENDOR_DIR / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
        files_manifest[rel_path] = sha256_bytes(content)

    lock_payload = {
        "upstream_repo": "https://github.com/mnawawii/nf-variant-calling",
        "pinned_ref": ref,
        "pinned_commit": commit,
        "files": files_manifest,
    }
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOCK_FILE.write_text(json.dumps(lock_payload, indent=2) + "\n", encoding="utf-8")
    print(f"Synced {len(files_manifest)} shared module files from {ref} ({commit[:12]})")
    return 0


def check_modules(source_repo: Path | None = None) -> int:
    if not LOCK_FILE.is_file():
        print(f"ERROR: Missing lockfile {LOCK_FILE}", file=sys.stderr)
        return 1

    lock = json.loads(LOCK_FILE.read_text(encoding="utf-8"))
    expected_files: dict[str, str] = lock.get("files", {})
    errors: list[str] = []

    if set(expected_files.keys()) != set(TRACKED_PATHS):
        errors.append(
            f"Lockfile file list mismatch: expected {sorted(TRACKED_PATHS)}, got {sorted(expected_files.keys())}"
        )

    for rel_path, expected_hash in expected_files.items():
        local_file = VENDOR_DIR / rel_path
        if not local_file.is_file():
            errors.append(f"Missing vendored file: {rel_path}")
            continue
        actual_hash = sha256_bytes(local_file.read_bytes())
        if actual_hash != expected_hash:
            errors.append(
                f"SHA-256 mismatch for {rel_path}: lock={expected_hash[:12]}, local={actual_hash[:12]}"
            )
        if source_repo is not None:
            upstream_bytes = git_read_bytes(source_repo, lock["pinned_commit"], rel_path)
            upstream_hash = sha256_bytes(upstream_bytes)
            if upstream_hash != expected_hash:
                errors.append(
                    f"Upstream mismatch for {rel_path} at {lock['pinned_commit'][:12]}: lock={expected_hash[:12]}, upstream={upstream_hash[:12]}"
                )

    # Ensure no stray .nf files outside the lockfile
    actual_nf_files = {
        p.relative_to(VENDOR_DIR).as_posix()
        for p in VENDOR_DIR.rglob("*.nf")
    }
    stray = actual_nf_files - set(expected_files.keys())
    if stray:
        errors.append(f"Unexpected unpinned .nf files in {VENDOR_DIR}: {sorted(stray)}")

    # Ensure duplicated legacy top-level modules do not reappear
    for forbidden in ("fastqc.nf", "fastp.nf", "multiqc.nf"):
        if (REPO_ROOT / "modules" / forbidden).exists():
            errors.append(f"Forbidden duplicated legacy module present: modules/{forbidden}")

    if errors:
        print("SHARED MODULE LOCK CHECK FAILED:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print(
        f"OK: {len(expected_files)} vendored shared modules match {lock['pinned_ref']} "
        f"({lock['pinned_commit'][:12]}) byte-for-byte."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sync or verify pinned shared modules from nf-variant-calling.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--sync", action="store_true", help="Export shared modules from upstream repo at --ref.")
    group.add_argument("--check", action="store_true", help="Verify vendored modules against MODULES_LOCK.json.")
    parser.add_argument("--source", type=Path, default=None, help="Path to local nf-variant-calling git clone.")
    parser.add_argument("--ref", type=str, default="v2.0.0", help="Pinned git tag or commit SHA (for --sync).")
    args = parser.parse_args(argv)

    if args.sync:
        if args.source is None:
            parser.error("--sync requires --source <path-to-nf-variant-calling>")
        return sync_modules(args.source, args.ref)
    return check_modules(args.source)


if __name__ == "__main__":
    raise SystemExit(main())
