#!/usr/bin/env python3
"""
Detect sub-threshold and minority sub-clonal drug-resistance variants
(heteroresistance) in M. tuberculosis resistance loci from a low-frequency VCF
(e.g. FreeBayes --pooled-continuous) and/or TB-Profiler qc_fail_variants.

Emits schema-compliant `heteroresistance_flags` entries for Results Manifest v1
plus detailed candidate diagnostics (depth, alt reads, forward/reverse strand
support, AF band, and filter reasons).

IMPORTANT: These flags are strictly exploratory and NEVER alter primary S/R/U
resistance calls.

Uses only the Python 3 standard library.
Research use only — not a validated clinical diagnostic tool.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from pathlib import Path
from typing import Any

# Allow importing shared H37Rv/WHO v3 translation helpers when run directly or staged by Nextflow
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from reannotate_vcf_who import (  # noqa: E402
    DEFAULT_PANEL_CODES,
    annotate_variant_on_locus,
    load_fasta_single,
    parse_gff_loci,
    sha256_file,
)


DISCLAIMER = (
    "Research use only — exploratory heteroresistance screen; "
    "flags do not alter primary S/R/U resistance calls."
)

CONFIDENCE_RANK = {
    "Assoc w R": 1,
    "Assoc w R - Interim": 2,
    "Uncertain significance": 3,
    "Not assoc w R - Interim": 4,
    "Not assoc w R": 5,
    "Uncatalogued": 6,
}


def _normalize_confidence(raw: str | None) -> str:
    if not raw:
        return "Uncatalogued"
    text = raw.strip()
    if text in CONFIDENCE_RANK:
        return text
    low = text.lower()
    if "not assoc" in low:
        return "Not assoc w R - Interim" if "interim" in low else "Not assoc w R"
    if "assoc" in low:
        return "Assoc w R - Interim" if "interim" in low else "Assoc w R"
    if "uncertain" in low:
        return "Uncertain significance"
    return "Uncatalogued"


def _parse_lowfreq_vcf_metrics(
    info_str: str,
    fmt_str: str,
    sample_str: str,
    alt_idx: int,
) -> dict[str, Any]:
    """
    Extract total depth (DP), alt read count (AO/AD), allele frequency (AF),
    and forward/reverse alt-read strand support (SAF/SAR or DP4) for one ALT.
    """
    fmt_keys = fmt_str.split(":") if fmt_str else []
    sample_vals = sample_str.split(":") if sample_str else []
    fmt_map = dict(zip(fmt_keys, sample_vals))

    info_map: dict[str, str] = {}
    for item in info_str.split(";"):
        if "=" in item:
            k, v = item.split("=", 1)
            info_map[k] = v

    dp = 0
    for src in (fmt_map, info_map):
        raw_dp = src.get("DP", "")
        if raw_dp not in ("", "."):
            try:
                dp = int(raw_dp)
                break
            except ValueError:
                pass

    alt_reads: int | None = None
    af: float | None = None

    if "AD" in fmt_map and fmt_map["AD"] not in ("", "."):
        try:
            ads = [int(x) for x in fmt_map["AD"].split(",")]
            total_ad = sum(ads)
            if (alt_idx + 1) < len(ads):
                alt_reads = ads[alt_idx + 1]
                if dp == 0:
                    dp = total_ad
                if total_ad > 0:
                    af = alt_reads / total_ad
        except ValueError:
            pass

    if alt_reads is None and "AO" in fmt_map and fmt_map["AO"] not in ("", "."):
        try:
            aos = [int(x) for x in fmt_map["AO"].split(",")]
            if alt_idx < len(aos):
                alt_reads = aos[alt_idx]
                ro = int(fmt_map.get("RO", "0") or 0)
                total = ro + sum(aos)
                if dp == 0:
                    dp = total
                if total > 0:
                    af = alt_reads / total
        except ValueError:
            pass

    if alt_reads is None and "AO" in info_map:
        try:
            aos = [int(x) for x in info_map["AO"].split(",")]
            if alt_idx < len(aos):
                alt_reads = aos[alt_idx]
                ro = int(info_map.get("RO", "0") or 0)
                total = ro + sum(aos)
                if dp == 0:
                    dp = total
                if total > 0:
                    af = alt_reads / total
        except ValueError:
            pass

    saf: int | None = None
    sar: int | None = None
    if "SAF" in info_map and "SAR" in info_map:
        try:
            safs = [int(x) for x in info_map["SAF"].split(",")]
            sars = [int(x) for x in info_map["SAR"].split(",")]
            if alt_idx < len(safs) and alt_idx < len(sars):
                saf = safs[alt_idx]
                sar = sars[alt_idx]
        except ValueError:
            pass
    elif "DP4" in info_map:
        try:
            d4 = [int(x) for x in info_map["DP4"].split(",")]
            if len(d4) == 4:
                saf = d4[2]
                sar = d4[3]
                if alt_reads is None:
                    alt_reads = saf + sar
                if dp == 0:
                    dp = sum(d4)
                if dp > 0 and af is None:
                    af = alt_reads / dp
        except ValueError:
            pass

    if af is None:
        for src in (fmt_map, info_map):
            raw_af = src.get("AF", "")
            if raw_af not in ("", "."):
                try:
                    afs = [float(x) for x in raw_af.split(",")]
                    if alt_idx < len(afs):
                        af = afs[alt_idx]
                        break
                except ValueError:
                    pass

    if af is None:
        af = (alt_reads / dp) if (alt_reads is not None and dp > 0) else 0.0
    if alt_reads is None:
        alt_reads = round(af * dp) if dp > 0 else 0

    return {
        "depth": max(0, dp),
        "alt_reads": max(0, alt_reads),
        "allele_frequency": round(max(0.0, min(1.0, af)), 4),
        "saf": saf,
        "sar": sar,
    }


def _classify_band(af: float, primary_af_cutoff: float) -> str:
    if af < primary_af_cutoff:
        return "sub_threshold"
    return "minority_subclonal"


def _build_flag_note(
    band: str,
    primary_af_cutoff: float,
    alt_reads: int,
    depth: int,
    saf: int | None,
    sar: int | None,
    source: str,
) -> str:
    strand_str = f", strand={saf}+/{sar}-" if (saf is not None and sar is not None) else ""
    if band == "sub_threshold":
        return (
            f"Exploratory sub-threshold (<{primary_af_cutoff * 100:.0f}% AF) minority resistance variant "
            f"({alt_reads}/{depth} alt reads{strand_str}; source={source}); does not alter primary S/R/U call."
        )
    return (
        f"Exploratory minority sub-clonal ({primary_af_cutoff * 100:.0f}%–25% AF) resistance variant "
        f"({alt_reads}/{depth} alt reads{strand_str}; source={source}); does not alter primary S/R/U call."
    )


def _index_tbprofiler_variants(
    tb_data: dict[str, Any] | None,
    tb_name_to_code: dict[str, str],
) -> tuple[set[tuple[str, str, str]], list[dict[str, Any]]]:
    """
    Return:
      - dr_keys: set of (drug_code, gene, hgvs) already called in TB-Profiler dr_variants
      - qc_fail_candidates: list of Group 1/2 resistance variants found in TB-Profiler qc_fail_variants
    """
    dr_keys: set[tuple[str, str, str]] = set()
    qc_fail_candidates: list[dict[str, Any]] = []
    if not tb_data:
        return dr_keys, qc_fail_candidates

    for var in tb_data.get("dr_variants") or []:
        gene = str(var.get("gene_name") or var.get("locus_tag") or "")
        hgvs = str(var.get("change") or var.get("protein_change") or var.get("nucleotide_change") or "")
        for entry in var.get("drugs") or var.get("annotation") or []:
            if isinstance(entry, dict) and entry.get("drug") in tb_name_to_code:
                dr_keys.add((tb_name_to_code[entry["drug"]], gene, hgvs))

    for var in tb_data.get("qc_fail_variants") or []:
        gene = str(var.get("gene_name") or var.get("locus_tag") or "")
        hgvs = str(var.get("change") or var.get("protein_change") or var.get("nucleotide_change") or "")
        depth = int(var.get("depth") or 0)
        af = round(max(0.0, min(1.0, float(var.get("freq") or 0.0))), 4)
        alt_reads = round(af * depth) if depth > 0 else 0
        for entry in var.get("drugs") or var.get("annotation") or []:
            if not isinstance(entry, dict):
                continue
            drug_tb = entry.get("drug")
            if drug_tb not in tb_name_to_code:
                continue
            grade = _normalize_confidence(entry.get("confidence"))
            if grade not in ("Assoc w R", "Assoc w R - Interim"):
                continue
            qc_fail_candidates.append(
                {
                    "drug_code": tb_name_to_code[drug_tb],
                    "gene": gene or "unknown",
                    "hgvs": hgvs or "unknown",
                    "allele_frequency": af,
                    "depth": depth,
                    "alt_reads": alt_reads,
                    "saf": None,
                    "sar": None,
                    "who_confidence_grade": grade,
                    "source": "qc_fail_variants",
                    "genomic_pos": var.get("pos"),
                    "ref": var.get("ref"),
                    "alt": var.get("alt"),
                }
            )
    return dr_keys, qc_fail_candidates


def detect_heteroresistance(
    sample_id: str,
    lowfreq_vcf: Path | None,
    tbprofiler_json: Path | None,
    reference_fasta: Path | None,
    gff_path: Path | None,
    mutations_json: Path | None,
    vocabulary_json: Path,
    min_af: float = 0.03,
    max_af: float = 0.25,
    min_depth: int = 30,
    min_alt_reads: int = 3,
    min_strand_reads: int = 1,
    primary_af_cutoff: float = 0.10,
    panel_codes: tuple[str, ...] = DEFAULT_PANEL_CODES,
) -> dict[str, Any]:
    """
    Screen low-frequency VCF calls and/or TB-Profiler qc_fail_variants for
    exploratory WHO Group 1/2 heteroresistance signals.
    """
    vocab = json.loads(vocabulary_json.read_text(encoding="utf-8"))
    panel_set = set(panel_codes)
    tb_name_to_code = {
        d["tbprofiler_name"]: d["code"]
        for d in vocab["drugs"]
        if d["code"] in panel_set
    }

    tb_data = json.loads(tbprofiler_json.read_text(encoding="utf-8")) if tbprofiler_json and tbprofiler_json.exists() else None
    dr_keys, qc_fail_candidates = _index_tbprofiler_variants(tb_data, tb_name_to_code)

    catalogue_sha256: str | None = None
    raw_candidates: list[dict[str, Any]] = []

    if lowfreq_vcf and lowfreq_vcf.exists():
        if not (reference_fasta and gff_path and mutations_json):
            raise ValueError("reference_fasta, gff_path, and mutations_json are required when lowfreq_vcf is provided.")
        catalogue_sha256 = sha256_file(mutations_json)
        mutations_db: dict[str, dict[str, Any]] = json.loads(mutations_json.read_text(encoding="utf-8"))
        genome_seq = load_fasta_single(reference_fasta)
        loci = parse_gff_loci(gff_path, set(mutations_db.keys()))

        opener = gzip.open if lowfreq_vcf.suffix == ".gz" else open
        with opener(lowfreq_vcf, "rt", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip() or line.startswith("#"):
                    continue
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 8:
                    continue
                pos = int(parts[1])
                ref = parts[3].upper()
                alts = [a.upper() for a in parts[4].split(",") if a and a != "." and a != "*"]
                flt = parts[6]
                info_str = parts[7]
                fmt_str = parts[8] if len(parts) > 8 else ""
                sample_str = parts[9] if len(parts) > 9 else ""

                if flt not in (".", "PASS"):
                    continue

                for alt_idx, alt in enumerate(alts):
                    metrics = _parse_lowfreq_vcf_metrics(info_str, fmt_str, sample_str, alt_idx)

                    for locus in loci:
                        if pos < locus["start"] - 1000 or pos > locus["end"] + 1000:
                            continue
                        locus_muts = mutations_db.get(locus["locus_tag"], {})
                        if not locus_muts:
                            continue
                        cand_hgvs = annotate_variant_on_locus(pos, ref, alt, genome_seq, locus)
                        if not cand_hgvs:
                            continue

                        matched_hgvs = None
                        matched_entry = None
                        for hg in cand_hgvs:
                            if hg in locus_muts:
                                matched_hgvs = hg
                                matched_entry = locus_muts[hg]
                                break
                        if matched_entry is None:
                            continue

                        for ann in matched_entry.get("annotations") or []:
                            if not isinstance(ann, dict):
                                continue
                            drug_tb = ann.get("drug")
                            if drug_tb not in tb_name_to_code:
                                continue
                            grade = _normalize_confidence(ann.get("confidence"))
                            if grade not in ("Assoc w R", "Assoc w R - Interim"):
                                continue
                            raw_candidates.append(
                                {
                                    "drug_code": tb_name_to_code[drug_tb],
                                    "gene": locus["gene_name"],
                                    "hgvs": matched_hgvs,
                                    "allele_frequency": metrics["allele_frequency"],
                                    "depth": metrics["depth"],
                                    "alt_reads": metrics["alt_reads"],
                                    "saf": metrics["saf"],
                                    "sar": metrics["sar"],
                                    "who_confidence_grade": grade,
                                    "source": "low_freq_caller",
                                    "genomic_pos": pos,
                                    "ref": ref,
                                    "alt": alt,
                                }
                            )

    # Append qc_fail_variants candidates after low_freq_caller (prefer low_freq_caller when deduplicating)
    raw_candidates.extend(qc_fail_candidates)

    flags: list[dict[str, Any]] = []
    candidate_details: list[dict[str, Any]] = []
    seen_flagged: set[tuple[str, str, str]] = set()
    qc_fail_key_set = {(c["drug_code"], c["gene"], c["hgvs"]) for c in qc_fail_candidates}

    for cand in raw_candidates:
        key = (cand["drug_code"], cand["gene"], cand["hgvs"])
        af = float(cand["allele_frequency"])
        depth = int(cand["depth"])
        alt_reads = int(cand["alt_reads"])
        saf = cand["saf"]
        sar = cand["sar"]

        fail_reasons: list[str] = []
        if af < min_af:
            fail_reasons.append(f"AF_BELOW_MIN({af:.4f}<{min_af:.4f})")
        if af >= max_af:
            fail_reasons.append(f"AF_AT_OR_ABOVE_MAX({af:.4f}>={max_af:.4f})")
        if depth < min_depth:
            fail_reasons.append(f"DEPTH_BELOW_MIN({depth}<{min_depth})")
        if alt_reads < min_alt_reads:
            fail_reasons.append(f"ALT_READS_BELOW_MIN({alt_reads}<{min_alt_reads})")
        if min_strand_reads > 0 and saf is not None and sar is not None:
            if saf < min_strand_reads or sar < min_strand_reads:
                fail_reasons.append(f"STRAND_BIAS(SAF={saf},SAR={sar},min={min_strand_reads})")

        band = _classify_band(af, primary_af_cutoff)
        if not fail_reasons and key in seen_flagged:
            status = "DUPLICATE_MERGED"
        elif not fail_reasons:
            status = "FLAGGED"
            seen_flagged.add(key)
            flags.append(
                {
                    "drug_code": cand["drug_code"],
                    "gene": cand["gene"],
                    "hgvs": cand["hgvs"],
                    "allele_frequency": round(af, 4),
                    "depth": depth,
                    "who_confidence_grade": cand["who_confidence_grade"],
                    "source": cand["source"],
                    "note": _build_flag_note(
                        band=band,
                        primary_af_cutoff=primary_af_cutoff,
                        alt_reads=alt_reads,
                        depth=depth,
                        saf=saf,
                        sar=sar,
                        source=cand["source"],
                    ),
                }
            )
        else:
            status = "FILTERED:" + ";".join(fail_reasons)

        candidate_details.append(
            {
                **cand,
                "band": band,
                "in_tbprofiler_dr_variants": key in dr_keys,
                "in_tbprofiler_qc_fail_variants": key in qc_fail_key_set,
                "filter_status": status,
            }
        )

    return {
        "disclaimer": DISCLAIMER,
        "sample_id": sample_id,
        "catalogue_sha256": catalogue_sha256,
        "thresholds": {
            "min_af": min_af,
            "max_af": max_af,
            "min_depth": min_depth,
            "min_alt_reads": min_alt_reads,
            "min_strand_reads": min_strand_reads,
            "primary_af_cutoff": primary_af_cutoff,
        },
        "summary": {
            "total_candidates_evaluated": len(candidate_details),
            "flagged_count": len(flags),
            "sub_threshold_flagged_count": sum(
                1 for d in candidate_details if d["filter_status"] == "FLAGGED" and d["band"] == "sub_threshold"
            ),
            "minority_subclonal_flagged_count": sum(
                1 for d in candidate_details if d["filter_status"] == "FLAGGED" and d["band"] == "minority_subclonal"
            ),
        },
        "heteroresistance_flags": flags,
        "candidate_details": candidate_details,
    }


def write_tsv(result: dict[str, Any], out_tsv: Path) -> None:
    fieldnames = [
        "sample_id",
        "drug_code",
        "gene",
        "hgvs",
        "allele_frequency",
        "depth",
        "alt_reads",
        "saf",
        "sar",
        "who_confidence_grade",
        "band",
        "source",
        "in_tbprofiler_dr_variants",
        "in_tbprofiler_qc_fail_variants",
        "filter_status",
    ]
    out_tsv.parent.mkdir(parents=True, exist_ok=True)
    with out_tsv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        for row in result["candidate_details"]:
            writer.writerow(
                {
                    "sample_id": result["sample_id"],
                    **{k: ("" if row.get(k) is None else row.get(k)) for k in fieldnames if k != "sample_id"},
                }
            )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Detect exploratory sub-threshold & minority heteroresistance variants in WHO v3 loci."
    )
    parser.add_argument("--sample-id", required=True)
    parser.add_argument("--lowfreq-vcf", type=Path, default=None, help="Low-frequency VCF (.vcf or .vcf.gz)")
    parser.add_argument("--tbprofiler-json", type=Path, default=None, help="Optional TB-Profiler *.results.json")
    parser.add_argument("--reference-fasta", type=Path, default=None, help="Pinned H37Rv genome.fasta")
    parser.add_argument("--gff", type=Path, default=None, help="Pinned H37Rv genome.gff")
    parser.add_argument("--mutations-json", type=Path, default=None, help="Pinned who_v3/mutations.json")
    parser.add_argument("--vocabulary", type=Path, required=True, help="drug_variant_vocabulary.v1.json")
    parser.add_argument("--min-af", type=float, default=0.03)
    parser.add_argument("--max-af", type=float, default=0.25)
    parser.add_argument("--min-depth", type=int, default=30)
    parser.add_argument("--min-alt-reads", type=int, default=3)
    parser.add_argument("--min-strand-reads", type=int, default=1)
    parser.add_argument("--primary-af-cutoff", type=float, default=0.10)
    parser.add_argument("--out-json", type=Path, required=True)
    parser.add_argument("--out-tsv", type=Path, required=True)
    args = parser.parse_args()

    result = detect_heteroresistance(
        sample_id=args.sample_id,
        lowfreq_vcf=args.lowfreq_vcf,
        tbprofiler_json=args.tbprofiler_json,
        reference_fasta=args.reference_fasta,
        gff_path=args.gff,
        mutations_json=args.mutations_json,
        vocabulary_json=args.vocabulary,
        min_af=args.min_af,
        max_af=args.max_af,
        min_depth=args.min_depth,
        min_alt_reads=args.min_alt_reads,
        min_strand_reads=args.min_strand_reads,
        primary_af_cutoff=args.primary_af_cutoff,
    )

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    write_tsv(result, args.out_tsv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
