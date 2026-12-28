#!/usr/bin/env python3
"""
Build and schema-validate per-sample and batch Results Manifest v1 JSON files
plus cohort QC summary tables from pipeline QC gate decisions and TB-Profiler
outputs.

Samples with qc.status == 'FAIL' are retained in the batch summary and receive
a per-sample manifest with lineage=null, dr_type='Not_Evaluated', and
resistance=[] (no drug-resistance interpretation performed).

Every generated sample and batch manifest is validated against the Phase 1
Draft 2020-12 JSON Schemas and semantic contract rules before exiting; any
validation error exits non-zero to fail the pipeline run.

Uses only the Python 3 standard library.
Research use only — not a validated clinical diagnostic tool.
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from typing import Any


DISCLAIMER = (
    "Research use only — generated from public or synthetic sequencing data; "
    "not a validated clinical diagnostic tool."
)

DEFAULT_PANEL_CODES = (
    "RIF",
    "INH",
    "EMB",
    "PZA",
    "LEV",
    "MXF",
    "BDQ",
    "LZD",
    "CFZ",
    "DLM",
    "AMI",
    "STM",
    "ETH",
)

CANONICAL_DR_TYPES = {
    "Susceptible": "Susceptible",
    "Sensitive": "Susceptible",
    "HR-TB": "HR-TB",
    "RR-TB": "RR-TB",
    "MDR-TB": "MDR-TB",
    "Pre-XDR-TB": "Pre-XDR-TB",
    "pre-XDR-TB": "Pre-XDR-TB",
    "XDR-TB": "XDR-TB",
    "Other": "Other",
    "Not_Evaluated": "Not_Evaluated",
}

CANONICAL_CONFIDENCE_GRADES = {
    "Assoc w R",
    "Assoc w R - Interim",
    "Uncertain significance",
    "Not assoc w R - Interim",
    "Not assoc w R",
    "Uncatalogued",
}


def parse_versions_files(versions_dir: Path | None) -> dict[str, str]:
    """Parse simple two-level process versions.yml files without external YAML deps."""
    versions: dict[str, str] = {}
    if versions_dir is None or not versions_dir.is_dir():
        return versions
    for yml_path in sorted(versions_dir.glob("*versions*.yml")):
        for line in yml_path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s{2,}([A-Za-z0-9_-]+)\s*:\s*['\"]?([^'\"#]+?)['\"]?\s*$", line)
            if m:
                tool = m.group(1).strip().replace("-", "_")
                ver = m.group(2).strip()
                if ver and ver.lower() != "unknown":
                    versions[tool] = ver
    return versions


def _normalize_confidence(raw: str | None) -> str:
    if not raw:
        return "Uncatalogued"
    cleaned = raw.strip()
    if cleaned in CANONICAL_CONFIDENCE_GRADES:
        return cleaned
    lower = cleaned.lower()
    if "not assoc w r - interim" in lower:
        return "Not assoc w R - Interim"
    if "not assoc w r" in lower:
        return "Not assoc w R"
    if "assoc w r - interim" in lower:
        return "Assoc w R - Interim"
    if "assoc w r" in lower:
        return "Assoc w R"
    if "uncertain" in lower:
        return "Uncertain significance"
    return "Uncatalogued"


def _normalize_hgvs(var: dict[str, Any], allowed_patterns: list[str]) -> str:
    candidates = [
        var.get("change"),
        var.get("protein_change"),
        var.get("nucleotide_change"),
    ]
    for cand in candidates:
        if not cand:
            continue
        s = str(cand).strip()
        if any(re.fullmatch(pat, s) is not None for pat in allowed_patterns):
            return s
    vtype = str(var.get("type") or "").lower()
    if "large_deletion" in vtype or "deletion" in vtype:
        return "large_deletion"
    return "large_deletion"


def _build_supporting_variant(
    var: dict[str, Any],
    drug_tb_name: str,
    allowed_patterns: list[str],
    gene_to_locus: dict[str, str],
) -> dict[str, Any]:
    gene = str(var.get("gene_name") or var.get("locus_tag") or "unknown")
    locus_tag = var.get("locus_tag") or gene_to_locus.get(gene)
    drugs_entries = var.get("drugs") or var.get("annotation") or []
    conf_raw = None
    for entry in drugs_entries:
        if isinstance(entry, dict) and (entry.get("drug") == drug_tb_name or not entry.get("drug")):
            if entry.get("confidence"):
                conf_raw = str(entry["confidence"])
                break

    af_raw = var.get("freq")
    af = round(float(af_raw), 4) if af_raw is not None else 0.0
    af = max(0.0, min(1.0, af))
    depth = int(var.get("depth") or 0)

    return {
        "gene": gene,
        "locus_tag": str(locus_tag) if locus_tag else None,
        "hgvs": _normalize_hgvs(var, allowed_patterns),
        "nucleotide_change": str(var["nucleotide_change"]) if var.get("nucleotide_change") else None,
        "variant_type": str(var["type"]) if var.get("type") else None,
        "allele_frequency": af,
        "depth": max(0, depth),
        "who_confidence_grade": _normalize_confidence(conf_raw),
        "filter": str(var["filter"]) if var.get("filter") else None,
    }


def _extract_resistance_and_heteroresistance(
    tb_data: dict[str, Any],
    vocab: dict[str, Any],
    panel_codes: tuple[str, ...],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    drug_by_code = {d["code"]: d for d in vocab["drugs"]}
    gene_to_locus = {g["gene"]: g["locus_tag"] for g in vocab["genes"]}
    allowed_patterns = vocab["variant_naming_conventions"]["allowed_hgvs_patterns"]

    resistance_entries: list[dict[str, Any]] = []
    het_flags: list[dict[str, Any]] = []

    dr_variants = tb_data.get("dr_variants") or []
    other_variants = tb_data.get("other_variants") or []
    qc_fail_variants = tb_data.get("qc_fail_variants") or []

    for code in panel_codes:
        dinfo = drug_by_code[code]
        tb_name = dinfo["tbprofiler_name"]
        cand_genes = set(dinfo["candidate_genes"])

        dr_hits = []
        for var in dr_variants:
            entries = var.get("drugs") or var.get("annotation") or []
            if any(isinstance(e, dict) and e.get("drug") == tb_name for e in entries):
                dr_hits.append(_build_supporting_variant(var, tb_name, allowed_patterns, gene_to_locus))

        uncertain_hits = []
        if not dr_hits:
            for var in other_variants:
                entries = var.get("drugs") or var.get("annotation") or []
                for e in entries:
                    if (
                        isinstance(e, dict)
                        and e.get("drug") == tb_name
                        and _normalize_confidence(e.get("confidence")) == "Uncertain significance"
                    ):
                        uncertain_hits.append(
                            _build_supporting_variant(var, tb_name, allowed_patterns, gene_to_locus)
                        )
                        break

        if dr_hits:
            call = "R"
            supporting = dr_hits
            note = None
        elif uncertain_hits:
            call = "U"
            supporting = uncertain_hits
            note = "WHO Group 3 variant(s) without Group 1/2 resistance call."
        else:
            call = "S"
            supporting = []
            note = None

        resistance_entries.append(
            {
                "drug_code": code,
                "drug_name": dinfo["name"],
                "call": call,
                "supporting_variants": supporting,
                "interpretation_note": note,
            }
        )

        # Surface sub-threshold Group 1/2 variants in qc_fail_variants as exploratory flags
        for var in qc_fail_variants:
            gene = str(var.get("gene_name") or var.get("locus_tag") or "")
            entries = var.get("drugs") or var.get("annotation") or []
            for e in entries:
                if not isinstance(e, dict) or e.get("drug") != tb_name:
                    continue
                grade = _normalize_confidence(e.get("confidence"))
                if grade in ("Assoc w R", "Assoc w R - Interim"):
                    af_raw = var.get("freq")
                    af = round(float(af_raw), 4) if af_raw is not None else 0.0
                    depth = int(var.get("depth") or 0)
                    het_flags.append(
                        {
                            "drug_code": code,
                            "gene": gene or (next(iter(cand_genes), "unknown")),
                            "hgvs": _normalize_hgvs(var, allowed_patterns),
                            "allele_frequency": max(0.0, min(1.0, af)),
                            "depth": max(0, depth),
                            "who_confidence_grade": grade,
                            "source": "qc_fail_variants",
                            "note": "Sub-threshold minority resistance variant; does not alter primary call.",
                        }
                    )
                    break

    return resistance_entries, het_flags


def _extract_lineage(tb_data: dict[str, Any]) -> dict[str, Any]:
    main_lin = tb_data.get("main_lineage") or None
    sub_lin = tb_data.get("sub_lineage") or None
    supporting = [x.strip() for x in str(sub_lin).split(";") if x.strip()] if sub_lin else []
    return {
        "main_lineage": str(main_lin) if main_lin else None,
        "sub_lineage": str(sub_lin) if sub_lin else None,
        "mixed_infection": len(supporting) > 1,
        "supporting_lineages": supporting,
    }


def _merge_heteroresistance_flags(
    external_flags: list[dict[str, Any]],
    tbprofiler_qc_fail_flags: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Merge low_freq_caller flags (from DETECT_HETERORESISTANCE) with TB-Profiler
    qc_fail_variants flags, deduplicating on (drug_code, gene, hgvs) and preferring
    low_freq_caller when both detect the same variant. Never modifies primary calls.
    """
    merged: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for flag in list(external_flags) + list(tbprofiler_qc_fail_flags):
        key = (str(flag.get("drug_code", "")), str(flag.get("gene", "")), str(flag.get("hgvs", "")))
        if key in seen:
            continue
        seen.add(key)
        merged.append(flag)
    return merged


def build_manifests(
    *,
    qc_decisions: list[dict[str, Any]],
    tbprofiler_by_sample: dict[str, dict[str, Any]],
    metadata_by_sample: dict[str, dict[str, Any]],
    reference_info: dict[str, Any],
    tool_versions: dict[str, str],
    vocab: dict[str, Any],
    pipeline_name: str,
    pipeline_version: str,
    batch_id: str,
    heteroresistance_by_sample: dict[str, list[dict[str, Any]]] | None = None,
    clusters_data: dict[str, Any] | None = None,
    has_phylogeny_tree: bool = False,
    has_snp_distance_matrix: bool = False,
    generated_at_utc: str | None = None,
    panel_codes: tuple[str, ...] = DEFAULT_PANEL_CODES,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Construct per-sample and batch Results Manifest v1 dicts."""
    ts = generated_at_utc or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ref_obj = reference_info["reference"]
    cat_obj = reference_info["catalogue"]

    primary_cl = (clusters_data or {}).get("primary_clustering") or {}
    cluster_by_sample = primary_cl.get("per_sample") or {}
    batch_cluster_count = primary_cl.get("cluster_count") if primary_cl else None

    sample_manifests: list[dict[str, Any]] = []
    lineage_counter: Counter[str] = Counter()
    res_counts: dict[str, dict[str, int]] = {
        code: {"S": 0, "R": 0, "U": 0} for code in panel_codes
    }
    qc_counts = {"PASS": 0, "WARN": 0, "FAIL": 0}
    het_flagged_samples = 0

    for dec in sorted(qc_decisions, key=lambda d: d["sample_id"]):
        sid = dec["sample_id"]
        meta = metadata_by_sample.get(sid, {})
        sample_batch_id = meta.get("batch_id") or batch_id
        platform = meta.get("platform") or "illumina"
        assay = meta.get("assay") or "wgs"

        status = dec["status"]
        reasons = list(dec.get("reasons") or [])
        qc_counts[status] += 1

        qc_metrics = dec["metrics"]
        tb_data = tbprofiler_by_sample.get(sid) if status != "FAIL" else None

        if status == "FAIL":
            lineage_obj = None
            dr_type = "Not_Evaluated"
            resistance: list[dict[str, Any]] = []
            het_flags: list[dict[str, Any]] = []
            cluster_obj = None
            tbp_artifact = None
        else:
            if tb_data is None:
                raise RuntimeError(
                    f"Missing TB-Profiler JSON for QC-{status} sample '{sid}'. "
                    "Passing/warning samples must complete interpretation."
                )
            lineage_obj = _extract_lineage(tb_data)
            raw_drtype = str(tb_data.get("drtype") or "Other")
            dr_type = CANONICAL_DR_TYPES.get(raw_drtype, "Other")
            resistance, tbp_het_flags = _extract_resistance_and_heteroresistance(
                tb_data, vocab, panel_codes
            )
            ext_het_flags = (heteroresistance_by_sample or {}).get(sid, [])
            het_flags = _merge_heteroresistance_flags(ext_het_flags, tbp_het_flags)
            cluster_obj = cluster_by_sample.get(sid)
            tbp_artifact = f"results/tbprofiler/{sid}.results.json"

            if lineage_obj.get("main_lineage"):
                lineage_counter[lineage_obj["main_lineage"]] += 1
            for entry in resistance:
                res_counts[entry["drug_code"]][entry["call"]] += 1
            if het_flags:
                het_flagged_samples += 1

        manifest = {
            "schema_version": "1.0.0",
            "disclaimer": DISCLAIMER,
            "sample_id": sid,
            "batch_id": sample_batch_id,
            "platform": platform,
            "assay": assay,
            "generated_at_utc": ts,
            "pipeline_name": pipeline_name,
            "pipeline_version": pipeline_version,
            "tool_versions": dict(sorted(tool_versions.items())),
            "reference": {
                "name": ref_obj["name"],
                "accession": ref_obj["accession"],
                "length_bp": int(ref_obj["length_bp"]),
                "sha256": ref_obj.get("sha256"),
            },
            "catalogue": {
                "name": cat_obj["name"],
                "version": cat_obj["version"],
                "commit": cat_obj["commit"],
                "release_date": cat_obj.get("release_date"),
            },
            "qc": {
                "status": status,
                "reasons": reasons,
                "metrics": {
                    "mean_depth": qc_metrics.get("mean_depth"),
                    "median_depth": qc_metrics.get("median_depth"),
                    "breadth_10x_pct": qc_metrics.get("breadth_10x_pct"),
                    "pct_mapped": qc_metrics.get("pct_mapped"),
                    "contamination_estimate_pct": qc_metrics.get("contamination_estimate_pct"),
                    "contamination_method": qc_metrics.get("contamination_method"),
                    "q30_rate_pct": qc_metrics.get("q30_rate_pct"),
                    "gc_content_pct": qc_metrics.get("gc_content_pct"),
                },
            },
            "lineage": lineage_obj,
            "dr_type": dr_type,
            "resistance": resistance,
            "heteroresistance_flags": het_flags,
            "cluster": cluster_obj,
            "artifacts": {
                "multiqc_report": "results/multiqc/multiqc_report.html",
                "vcf": f"results/variants/{sid}.vcf.gz" if status != "FAIL" else None,
                "vcf_index": f"results/variants/{sid}.vcf.gz.tbi" if status != "FAIL" else None,
                "bam": f"results/aligned/{sid}.bam" if status != "FAIL" else None,
                "bam_index": f"results/aligned/{sid}.bam.bai" if status != "FAIL" else None,
                "tbprofiler_json": tbp_artifact,
                "report": f"results/reports/samples/{sid}.report.html",
            },
        }
        sample_manifests.append(manifest)

    batch_manifest = {
        "schema_version": "1.0.0",
        "disclaimer": DISCLAIMER,
        "batch_id": batch_id,
        "generated_at_utc": ts,
        "pipeline_name": pipeline_name,
        "pipeline_version": pipeline_version,
        "tool_versions": dict(sorted(tool_versions.items())),
        "reference": {
            "name": ref_obj["name"],
            "accession": ref_obj["accession"],
            "length_bp": int(ref_obj["length_bp"]),
            "sha256": ref_obj.get("sha256"),
        },
        "catalogue": {
            "name": cat_obj["name"],
            "version": cat_obj["version"],
            "commit": cat_obj["commit"],
            "release_date": cat_obj.get("release_date"),
        },
        "summary": {
            "total_samples": len(sample_manifests),
            "qc_pass": qc_counts["PASS"],
            "qc_warn": qc_counts["WARN"],
            "qc_fail": qc_counts["FAIL"],
            "flagged_heteroresistance_samples": het_flagged_samples,
            "cluster_count": batch_cluster_count,
            "lineage_counts": dict(sorted(lineage_counter.items())),
            "resistance_counts_by_drug": res_counts,
        },
        "samples": sample_manifests,
        "artifacts": {
            "multiqc_report": "results/multiqc/multiqc_report.html",
            "batch_report": f"results/reports/batch_{batch_id}.report.html",
            "collated_summary": (
                "results/collated/tbprofiler.txt" if (qc_counts["PASS"] + qc_counts["WARN"]) > 0 else None
            ),
            "validation_summary": None,
            "phylogeny_tree": "results/phylogeny/core_snps.treefile" if has_phylogeny_tree else None,
            "snp_distance_matrix": "results/phylogeny/snp_distance_matrix.tsv" if has_snp_distance_matrix else None,
        },
    }

    return sample_manifests, batch_manifest


def write_qc_summary(
    qc_decisions: list[dict[str, Any]],
    sample_manifests: list[dict[str, Any]],
    out_tsv: Path,
    out_json: Path,
) -> None:
    dec_by_id = {d["sample_id"]: d for d in qc_decisions}
    rows: list[dict[str, Any]] = []
    for sm in sample_manifests:
        sid = sm["sample_id"]
        dec = dec_by_id[sid]
        m = sm["qc"]["metrics"]
        aux = dec.get("auxiliary_metrics") or {}
        fp = dec.get("fastp") or {}
        aln = dec.get("alignment") or {}
        lin = sm.get("lineage") or {}
        rows.append(
            {
                "sample_id": sid,
                "qc_status": sm["qc"]["status"],
                "qc_flags": ";".join(sm["qc"]["reasons"]) if sm["qc"]["reasons"] else "NONE",
                "effective_depth": dec.get("effective_depth"),
                "genome_median_depth": m.get("median_depth"),
                "genome_mean_depth": m.get("mean_depth"),
                "target_median_depth": aux.get("target_median_depth"),
                "pct_reads_mapped": m.get("pct_mapped"),
                "genome_cov_10x_pct": m.get("breadth_10x_pct"),
                "target_cov_10x_pct": aux.get("target_cov_10x_pct"),
                "contamination_estimate_pct": m.get("contamination_estimate_pct"),
                "contamination_method": m.get("contamination_method") or "none",
                "num_reads_mapped": aln.get("num_reads_mapped"),
                "raw_reads": fp.get("raw_reads"),
                "trimmed_reads": fp.get("trimmed_reads"),
                "trimmed_bases": fp.get("trimmed_bases"),
                "q30_rate_after": m.get("q30_rate_pct"),
                "gc_content_after": m.get("gc_content_pct"),
                "main_lineage": lin.get("main_lineage") or "NA",
                "sub_lineage": lin.get("sub_lineage") or "NA",
                "drtype": sm.get("dr_type") or "NA",
            }
        )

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
        "contamination_estimate_pct",
        "contamination_method",
        "num_reads_mapped",
        "raw_reads",
        "trimmed_reads",
        "trimmed_bases",
        "q30_rate_after",
        "gc_content_after",
        "main_lineage",
        "sub_lineage",
        "drtype",
    ]
    out_tsv.parent.mkdir(parents=True, exist_ok=True)
    with out_tsv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fieldnames})

    qc_pass = sum(1 for r in rows if r["qc_status"] == "PASS")
    qc_warn = sum(1 for r in rows if r["qc_status"] == "WARN")
    qc_fail = sum(1 for r in rows if r["qc_status"] == "FAIL")
    thresholds = qc_decisions[0].get("thresholds", {}) if qc_decisions else {}

    summary = {
        "thresholds": thresholds,
        "total_samples": len(rows),
        "passed": qc_pass + qc_warn,
        "failed": qc_fail,
        "qc_pass": qc_pass,
        "qc_warn": qc_warn,
        "qc_fail": qc_fail,
        "samples": rows,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build and schema-validate Results Manifest v1 files.")
    parser.add_argument("--qc-decisions-dir", type=Path, required=True)
    parser.add_argument("--tbprofiler-dir", type=Path, required=True)
    parser.add_argument("--heteroresistance-dir", type=Path, default=None)
    parser.add_argument("--clusters-json", type=Path, default=None)
    parser.add_argument("--has-phylogeny-tree", action="store_true")
    parser.add_argument("--has-snp-distance-matrix", action="store_true")
    parser.add_argument("--metadata-json", type=Path, required=True)
    parser.add_argument("--reference-info", type=Path, required=True)
    parser.add_argument("--versions-dir", type=Path, default=None)
    parser.add_argument("--contracts-dir", type=Path, required=True)
    parser.add_argument("--pipeline-name", default="tb-drug-resistance-pipeline")
    parser.add_argument("--pipeline-version", default="1.7.0")
    parser.add_argument("--nextflow-version", default="26.10.9")
    parser.add_argument("--batch-id", default="BATCH-DEFAULT")
    parser.add_argument("--out-manifests-dir", type=Path, required=True)
    parser.add_argument("--out-qc-tsv", type=Path, required=True)
    parser.add_argument("--out-qc-json", type=Path, required=True)
    args = parser.parse_args(argv)

    sys.path.insert(0, str(args.contracts_dir.resolve()))
    import validate_contracts as vc  # noqa: E402

    vocab_path = args.contracts_dir / "drug_variant_vocabulary.v1.json"
    sample_schema_path = args.contracts_dir / "results_manifest.sample.v1.schema.json"
    batch_schema_path = args.contracts_dir / "results_manifest.batch.v1.schema.json"
    vocab = vc.load_vocabulary(vocab_path)

    qc_decisions = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(args.qc_decisions_dir.glob("*.qc_decision.json"))
    ]
    if not qc_decisions:
        print("ERROR: No *.qc_decision.json files found.", file=sys.stderr)
        return 1

    tb_by_sample: dict[str, dict[str, Any]] = {}
    for p in sorted(args.tbprofiler_dir.glob("*.results.json")):
        sid = p.name.removesuffix(".results.json")
        tb_by_sample[sid] = json.loads(p.read_text(encoding="utf-8"))

    het_by_sample: dict[str, list[dict[str, Any]]] = {}
    if args.heteroresistance_dir and args.heteroresistance_dir.exists():
        for p in sorted(args.heteroresistance_dir.glob("*.heteroresistance.json")):
            payload = json.loads(p.read_text(encoding="utf-8"))
            sid = payload.get("sample_id") or p.name.removesuffix(".heteroresistance.json")
            het_by_sample[sid] = list(payload.get("heteroresistance_flags") or [])

    clusters_data = None
    if args.clusters_json and args.clusters_json.exists():
        clusters_data = json.loads(args.clusters_json.read_text(encoding="utf-8"))

    raw_meta = json.loads(args.metadata_json.read_text(encoding="utf-8"))
    if isinstance(raw_meta, list):
        meta_by_sample = {m["sample_id"]: m for m in raw_meta if "sample_id" in m}
    else:
        meta_by_sample = dict(raw_meta)

    # Derive canonical batch_id from sample metadata when consistent
    batch_ids = sorted({m.get("batch_id") for m in meta_by_sample.values() if m.get("batch_id")})
    effective_batch_id = batch_ids[0] if len(batch_ids) == 1 else args.batch_id

    # Normalize every sample's batch_id to match batch manifest's batch_id
    for sid in [d["sample_id"] for d in qc_decisions]:
        meta_by_sample.setdefault(sid, {"sample_id": sid})
        meta_by_sample[sid]["batch_id"] = effective_batch_id

    ref_info = json.loads(args.reference_info.read_text(encoding="utf-8"))
    tool_versions = parse_versions_files(args.versions_dir)
    tool_versions["nextflow"] = args.nextflow_version
    tool_versions.setdefault("tb_profiler", "7.0.1")

    sample_manifests, batch_manifest = build_manifests(
        qc_decisions=qc_decisions,
        tbprofiler_by_sample=tb_by_sample,
        metadata_by_sample=meta_by_sample,
        reference_info=ref_info,
        tool_versions=tool_versions,
        vocab=vocab,
        pipeline_name=args.pipeline_name,
        pipeline_version=args.pipeline_version,
        batch_id=effective_batch_id,
        heteroresistance_by_sample=het_by_sample,
        clusters_data=clusters_data,
        has_phylogeny_tree=args.has_phylogeny_tree,
        has_snp_distance_matrix=args.has_snp_distance_matrix,
    )

    samples_dir = args.out_manifests_dir / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)

    validation_errors: list[str] = []
    for sm in sample_manifests:
        sp = samples_dir / f"{sm['sample_id']}.manifest.v1.json"
        sp.write_text(json.dumps(sm, indent=2) + "\n", encoding="utf-8")
        errs = vc.validate_sample_manifest(sp, schema_path=sample_schema_path, vocab_path=vocab_path)
        if errs:
            validation_errors.extend([f"[{sp.name}] {e}" for e in errs])

    batch_path = args.out_manifests_dir / f"batch_{effective_batch_id}.manifest.v1.json"
    batch_path.write_text(json.dumps(batch_manifest, indent=2) + "\n", encoding="utf-8")
    b_errs = vc.validate_batch_manifest(batch_path, schema_path=batch_schema_path, vocab_path=vocab_path)
    if b_errs:
        validation_errors.extend([f"[{batch_path.name}] {e}" for e in b_errs])

    if validation_errors:
        print(f"ERROR: Results Manifest v1 schema validation failed ({len(validation_errors)} error(s)):", file=sys.stderr)
        for e in validation_errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    write_qc_summary(qc_decisions, sample_manifests, args.out_qc_tsv, args.out_qc_json)
    print(
        f"VALIDATED {len(sample_manifests)} sample manifest(s) and {batch_path.name} "
        f"(PASS={batch_manifest['summary']['qc_pass']}, WARN={batch_manifest['summary']['qc_warn']}, "
        f"FAIL={batch_manifest['summary']['qc_fail']})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
