#!/usr/bin/env python3
"""
Validate TB Genomics Portfolio v1 data contracts:
  - Samplesheet v1 (CSV)
  - Per-sample Results Manifest v1 (JSON)
  - Batch Results Manifest v1 (JSON)
  - Drug & Variant Vocabulary v1 (JSON)

Implements Draft 2020-12 JSON Schema validation for the keywords used in the
contract schemas plus domain semantic checks (pseudonymous sample IDs,
platform/FASTQ consistency, canonical drug codes, HGVS variant notation,
QC status/reason consistency, and batch summary reconciliation).

Uses only the Python 3 standard library (zero external dependencies).
Research use only — not a validated clinical diagnostic tool.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import sys
from typing import Any


CONTRACTS_DIR = Path(__file__).resolve().parent
DEFAULT_VOCAB_PATH = CONTRACTS_DIR / "drug_variant_vocabulary.v1.json"
DEFAULT_VOCAB_SCHEMA = CONTRACTS_DIR / "drug_variant_vocabulary.v1.schema.json"
DEFAULT_SAMPLESHEET_SCHEMA = CONTRACTS_DIR / "samplesheet.v1.schema.json"
DEFAULT_SAMPLE_MANIFEST_SCHEMA = CONTRACTS_DIR / "results_manifest.sample.v1.schema.json"
DEFAULT_BATCH_MANIFEST_SCHEMA = CONTRACTS_DIR / "results_manifest.batch.v1.schema.json"

REQUIRED_SAMPLESHEET_HEADERS = (
    "sample_id",
    "fastq_1",
    "fastq_2",
    "platform",
    "assay",
    "batch_id",
)


def _is_type(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return False


def _check_format(value: str, fmt: str) -> bool:
    if fmt == "date":
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return False
        try:
            datetime.strptime(value, "%Y-%m-%d")
            return True
        except ValueError:
            return False
    if fmt == "date-time":
        # Require explicit timezone (Z or +/-HH:MM)
        if not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})",
            value,
        ):
            return False
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
            return True
        except ValueError:
            return False
    return True


def _resolve_ref(
    ref: str,
    root_schema: dict[str, Any],
    base_dir: Path,
) -> tuple[dict[str, Any], dict[str, Any], Path]:
    if ref.startswith("#/"):
        target: Any = root_schema
        for part in ref[2:].split("/"):
            target = target[part]
        return target, root_schema, base_dir

    # External relative file ref (with optional fragment)
    file_part, _, frag = ref.partition("#")
    target_path = (base_dir / file_part).resolve()
    ext_root = json.loads(target_path.read_text(encoding="utf-8"))
    target = ext_root
    if frag.startswith("/"):
        for part in frag[1:].split("/"):
            target = target[part]
    return target, ext_root, target_path.parent


def validate_against_schema(
    instance: Any,
    schema: dict[str, Any],
    *,
    root_schema: dict[str, Any] | None = None,
    base_dir: Path = CONTRACTS_DIR,
    path: str = "$",
) -> list[str]:
    """Validate a Python JSON value against a Draft 2020-12 JSON Schema subset."""
    if root_schema is None:
        root_schema = schema

    errors: list[str] = []

    if "$ref" in schema:
        ref_schema, ref_root, ref_dir = _resolve_ref(schema["$ref"], root_schema, base_dir)
        errors.extend(
            validate_against_schema(
                instance,
                ref_schema,
                root_schema=ref_root,
                base_dir=ref_dir,
                path=path,
            )
        )
        return errors

    if "type" in schema:
        allowed = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is_type(instance, t) for t in allowed):
            errors.append(
                f"{path}: expected type {allowed}, got {type(instance).__name__} ({instance!r})"
            )
            return errors

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected constant {schema['const']!r}, got {instance!r}")

    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value {instance!r} not in allowed enum {schema['enum']}")

    if "not" in schema:
        sub_errors = validate_against_schema(
            instance, schema["not"], root_schema=root_schema, base_dir=base_dir, path=path
        )
        if not sub_errors:
            errors.append(f"{path}: value {instance!r} matched prohibited 'not' constraint")

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: string length {len(instance)} < minLength {schema['minLength']}")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(f"{path}: string length {len(instance)} > maxLength {schema['maxLength']}")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            errors.append(f"{path}: string {instance!r} does not match pattern {schema['pattern']!r}")
        if "format" in schema and not _check_format(instance, schema["format"]):
            errors.append(f"{path}: string {instance!r} is not a valid {schema['format']}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: value {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: value {instance} > maximum {schema['maximum']}")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: array length {len(instance)} < minItems {schema['minItems']}")
        if "items" in schema:
            for idx, item in enumerate(instance):
                errors.extend(
                    validate_against_schema(
                        item,
                        schema["items"],
                        root_schema=root_schema,
                        base_dir=base_dir,
                        path=f"{path}[{idx}]",
                    )
                )

    if isinstance(instance, dict):
        if "minProperties" in schema and len(instance) < schema["minProperties"]:
            errors.append(
                f"{path}: object has {len(instance)} properties < minProperties {schema['minProperties']}"
            )
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(f"{path}: missing required property '{req}'")

        props = schema.get("properties", {})
        addl = schema.get("additionalProperties", True)
        for key, val in instance.items():
            if key in props:
                errors.extend(
                    validate_against_schema(
                        val,
                        props[key],
                        root_schema=root_schema,
                        base_dir=base_dir,
                        path=f"{path}.{key}",
                    )
                )
            elif addl is False:
                errors.append(f"{path}: unexpected additional property '{key}'")
            elif isinstance(addl, dict):
                errors.extend(
                    validate_against_schema(
                        val,
                        addl,
                        root_schema=root_schema,
                        base_dir=base_dir,
                        path=f"{path}.{key}",
                    )
                )

    return errors


def load_vocabulary(vocab_path: Path = DEFAULT_VOCAB_PATH) -> dict[str, Any]:
    return json.loads(vocab_path.read_text(encoding="utf-8"))


def _is_valid_hgvs(hgvs: str, patterns: list[str]) -> bool:
    return any(re.fullmatch(pat, hgvs) is not None for pat in patterns)


def validate_vocabulary(
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    schema_path: Path = DEFAULT_VOCAB_SCHEMA,
) -> list[str]:
    vocab = json.loads(vocab_path.read_text(encoding="utf-8"))
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors = validate_against_schema(vocab, schema, base_dir=schema_path.parent)

    drug_codes = [d["code"] for d in vocab.get("drugs", [])]
    if len(drug_codes) != len(set(drug_codes)):
        errors.append("vocabulary: duplicate drug codes found in drugs[]")

    code_set = set(drug_codes)
    for idx, g in enumerate(vocab.get("genes", [])):
        for dc in g.get("associated_drugs", []):
            if dc not in code_set:
                errors.append(f"vocabulary.genes[{idx}]: unknown associated drug code {dc!r}")

    return errors


def validate_samplesheet_csv(
    csv_path: Path,
    schema_path: Path = DEFAULT_SAMPLESHEET_SCHEMA,
) -> list[str]:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors: list[str] = []

    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            return [f"{csv_path}: CSV file is empty or missing header row"]

        missing_headers = [h for h in REQUIRED_SAMPLESHEET_HEADERS if h not in reader.fieldnames]
        if missing_headers:
            errors.append(f"{csv_path}: missing required CSV header columns: {missing_headers}")

        rows: list[dict[str, Any]] = []
        for row_num, raw in enumerate(reader, start=2):
            if None in raw:
                errors.append(f"{csv_path}: row {row_num} has extra unheaded columns: {raw[None]}")
                continue
            cleaned = {k.strip(): (v.strip() if isinstance(v, str) else "") for k, v in raw.items()}
            rows.append(cleaned)

    errors.extend(validate_against_schema(rows, schema, base_dir=schema_path.parent))

    seen_ids: set[str] = set()
    for idx, row in enumerate(rows):
        row_label = f"row[{idx}] (sample_id={row.get('sample_id', '')!r})"
        sid = row.get("sample_id", "")
        if sid:
            if sid in seen_ids:
                errors.append(f"{row_label}: duplicate sample_id {sid!r}")
            seen_ids.add(sid)

        platform = row.get("platform", "")
        fq1 = row.get("fastq_1", "")
        fq2 = row.get("fastq_2", "")
        if platform == "illumina" and not fq2:
            errors.append(f"{row_label}: platform='illumina' requires non-empty fastq_2")
        if platform == "nanopore" and fq2:
            errors.append(f"{row_label}: platform='nanopore' expects empty fastq_2 (got {fq2!r})")
        if fq1 and fq2 and fq1 == fq2:
            errors.append(f"{row_label}: fastq_1 and fastq_2 must not be identical ({fq1!r})")

        # Validate calendar correctness for YYYY-MM-DD collection_date
        cdate = row.get("collection_date", "")
        if cdate and len(cdate) == 10 and not _check_format(cdate, "date"):
            errors.append(f"{row_label}: invalid calendar collection_date {cdate!r}")

    return errors


def _validate_sample_semantics(
    data: dict[str, Any],
    vocab: dict[str, Any],
    prefix: str = "$",
) -> list[str]:
    errors: list[str] = []
    valid_drugs = {d["code"]: d["name"] for d in vocab.get("drugs", [])}
    hgvs_patterns = vocab.get("variant_naming_conventions", {}).get("allowed_hgvs_patterns", [])

    disclaimer = str(data.get("disclaimer") or "").lower()
    if "not" not in disclaimer or "diagnostic" not in disclaimer:
        errors.append(
            f"{prefix}.disclaimer: must explicitly state this is not a clinical diagnostic tool"
        )

    qc = data.get("qc") or {}
    qc_status = qc.get("status")
    qc_reasons = qc.get("reasons") or []
    if qc_status in ("WARN", "FAIL") and len(qc_reasons) == 0:
        errors.append(f"{prefix}.qc.reasons: must be non-empty when qc.status is {qc_status!r}")
    if qc_status == "PASS" and len(qc_reasons) > 0:
        errors.append(f"{prefix}.qc.reasons: must be empty when qc.status is 'PASS'")
    if qc_status == "FAIL" and len(data.get("resistance") or []) > 0:
        errors.append(
            f"{prefix}.resistance: QC-FAIL samples must not emit drug-resistance interpretation calls"
        )

    seen_drugs: set[str] = set()
    for idx, entry in enumerate(data.get("resistance") or []):
        dcode = entry.get("drug_code")
        dname = entry.get("drug_name")
        epath = f"{prefix}.resistance[{idx}]"
        if dcode not in valid_drugs:
            errors.append(f"{epath}.drug_code: unknown drug code {dcode!r}")
        else:
            if dcode in seen_drugs:
                errors.append(f"{epath}.drug_code: duplicate drug code {dcode!r}")
            seen_drugs.add(dcode)
            if dname != valid_drugs[dcode]:
                errors.append(
                    f"{epath}.drug_name: expected {valid_drugs[dcode]!r} for {dcode!r}, got {dname!r}"
                )
        for vidx, var in enumerate(entry.get("supporting_variants") or []):
            hgvs = var.get("hgvs", "")
            if hgvs and not _is_valid_hgvs(hgvs, hgvs_patterns):
                errors.append(
                    f"{epath}.supporting_variants[{vidx}].hgvs: {hgvs!r} is not canonical HGVS"
                )

    for idx, flag in enumerate(data.get("heteroresistance_flags") or []):
        fpath = f"{prefix}.heteroresistance_flags[{idx}]"
        dcode = flag.get("drug_code")
        if dcode not in valid_drugs:
            errors.append(f"{fpath}.drug_code: unknown drug code {dcode!r}")
        hgvs = flag.get("hgvs", "")
        if hgvs and not _is_valid_hgvs(hgvs, hgvs_patterns):
            errors.append(f"{fpath}.hgvs: {hgvs!r} is not canonical HGVS")

    return errors


def validate_sample_manifest(
    json_path: Path,
    schema_path: Path = DEFAULT_SAMPLE_MANIFEST_SCHEMA,
    vocab_path: Path = DEFAULT_VOCAB_PATH,
) -> list[str]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    vocab = load_vocabulary(vocab_path)
    errors = validate_against_schema(data, schema, base_dir=schema_path.parent)
    if isinstance(data, dict):
        errors.extend(_validate_sample_semantics(data, vocab))
    return errors


def validate_batch_manifest(
    json_path: Path,
    schema_path: Path = DEFAULT_BATCH_MANIFEST_SCHEMA,
    vocab_path: Path = DEFAULT_VOCAB_PATH,
) -> list[str]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    vocab = load_vocabulary(vocab_path)
    valid_drugs = {d["code"] for d in vocab.get("drugs", [])}

    errors = validate_against_schema(data, schema, base_dir=schema_path.parent)
    if not isinstance(data, dict):
        return errors

    disclaimer = str(data.get("disclaimer") or "").lower()
    if "not" not in disclaimer or "diagnostic" not in disclaimer:
        errors.append("$.disclaimer: must explicitly state this is not a clinical diagnostic tool")

    batch_id = data.get("batch_id")
    samples = data.get("samples") or []
    summary = data.get("summary") or {}

    if summary.get("total_samples") != len(samples):
        errors.append(
            f"$.summary.total_samples ({summary.get('total_samples')}) != len(samples) ({len(samples)})"
        )

    qc_counts = {"PASS": 0, "WARN": 0, "FAIL": 0}
    het_flagged = 0
    seen_sample_ids: set[str] = set()
    for idx, sample in enumerate(samples):
        sprefix = f"$.samples[{idx}]"
        if not isinstance(sample, dict):
            continue
        errors.extend(_validate_sample_semantics(sample, vocab, prefix=sprefix))
        sid = sample.get("sample_id")
        if sid in seen_sample_ids:
            errors.append(f"{sprefix}.sample_id: duplicate sample_id {sid!r} in batch")
        if sid:
            seen_sample_ids.add(sid)
        if sample.get("batch_id") != batch_id:
            errors.append(
                f"{sprefix}.batch_id ({sample.get('batch_id')!r}) != batch.batch_id ({batch_id!r})"
            )
        status = (sample.get("qc") or {}).get("status")
        if status in qc_counts:
            qc_counts[status] += 1
        if len(sample.get("heteroresistance_flags") or []) > 0:
            het_flagged += 1

    if summary.get("qc_pass") != qc_counts["PASS"]:
        errors.append(f"$.summary.qc_pass ({summary.get('qc_pass')}) != observed ({qc_counts['PASS']})")
    if summary.get("qc_warn") != qc_counts["WARN"]:
        errors.append(f"$.summary.qc_warn ({summary.get('qc_warn')}) != observed ({qc_counts['WARN']})")
    if summary.get("qc_fail") != qc_counts["FAIL"]:
        errors.append(f"$.summary.qc_fail ({summary.get('qc_fail')}) != observed ({qc_counts['FAIL']})")
    if summary.get("flagged_heteroresistance_samples") != het_flagged:
        errors.append(
            f"$.summary.flagged_heteroresistance_samples ({summary.get('flagged_heteroresistance_samples')}) != observed ({het_flagged})"
        )

    for dcode in (summary.get("resistance_counts_by_drug") or {}).keys():
        if dcode not in valid_drugs:
            errors.append(f"$.summary.resistance_counts_by_drug: unknown drug code {dcode!r}")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate TB Genomics Portfolio v1 data contracts.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ss = sub.add_parser("samplesheet", help="Validate a Samplesheet v1 CSV file.")
    p_ss.add_argument("path", type=Path)

    p_sm = sub.add_parser("sample-manifest", help="Validate a per-sample Results Manifest v1 JSON file.")
    p_sm.add_argument("path", type=Path)

    p_bm = sub.add_parser("batch-manifest", help="Validate a batch Results Manifest v1 JSON file.")
    p_bm.add_argument("path", type=Path)

    p_voc = sub.add_parser("vocabulary", help="Validate the Drug & Variant Vocabulary v1 JSON file.")
    p_voc.add_argument("path", type=Path, nargs="?", default=DEFAULT_VOCAB_PATH)

    sub.add_parser("self-check", help="Validate bundled vocabulary and valid/invalid examples.")

    args = parser.parse_args(argv)

    if args.command == "self-check":
        ex_dir = CONTRACTS_DIR / "examples"
        checks = [
            ("vocabulary", validate_vocabulary(), True),
            ("valid_samplesheet.v1.csv", validate_samplesheet_csv(ex_dir / "valid_samplesheet.v1.csv"), True),
            ("invalid_samplesheet.v1.csv", validate_samplesheet_csv(ex_dir / "invalid_samplesheet.v1.csv"), False),
            ("valid_sample_manifest.v1.json", validate_sample_manifest(ex_dir / "valid_sample_manifest.v1.json"), True),
            ("invalid_sample_manifest.v1.json", validate_sample_manifest(ex_dir / "invalid_sample_manifest.v1.json"), False),
            ("valid_batch_manifest.v1.json", validate_batch_manifest(ex_dir / "valid_batch_manifest.v1.json"), True),
            ("invalid_batch_manifest.v1.json", validate_batch_manifest(ex_dir / "invalid_batch_manifest.v1.json"), False),
        ]
        failed = False
        for label, errs, expect_valid in checks:
            is_valid = len(errs) == 0
            ok = is_valid == expect_valid
            status = "PASS" if ok else "FAIL"
            print(f"[{status}] {label} (expected_valid={expect_valid}, errors={len(errs)})")
            if not ok:
                failed = True
                for e in errs:
                    print(f"    {e}")
        return 1 if failed else 0

    if args.command == "samplesheet":
        errs = validate_samplesheet_csv(args.path)
    elif args.command == "sample-manifest":
        errs = validate_sample_manifest(args.path)
    elif args.command == "batch-manifest":
        errs = validate_batch_manifest(args.path)
    else:
        errs = validate_vocabulary(args.path)

    if errs:
        print(f"INVALID ({len(errs)} error(s)):", file=sys.stderr)
        for e in errs:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print(f"VALID: {args.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
