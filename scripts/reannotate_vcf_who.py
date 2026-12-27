#!/usr/bin/env python3
"""
Independently re-annotate a sample VCF against the pinned H37Rv reference
FASTA, GFF3 gene models, and WHO MTB Mutation Catalogue (mutations.json),
then compare the resulting per-drug S/R/U calls side-by-side against
TB-Profiler's own JSON output.

This decouples drug-resistance interpretation from variant calling and
verifies concordance without relying on TB-Profiler's internal BCSQ/CSQ
annotations.

Uses only the Python 3 standard library.
Research use only — not a validated clinical diagnostic tool.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any


COMP = str.maketrans("ACGTNacgtn", "TGCANtgcan")

CODON_TO_AA3: dict[str, str] = {
    "TTT": "Phe", "TTC": "Phe", "TTA": "Leu", "TTG": "Leu",
    "CTT": "Leu", "CTC": "Leu", "CTA": "Leu", "CTG": "Leu",
    "ATT": "Ile", "ATC": "Ile", "ATA": "Ile", "ATG": "Met",
    "GTT": "Val", "GTC": "Val", "GTA": "Val", "GTG": "Val",
    "TCT": "Ser", "TCC": "Ser", "TCA": "Ser", "TCG": "Ser",
    "CCT": "Pro", "CCC": "Pro", "CCA": "Pro", "CCG": "Pro",
    "ACT": "Thr", "ACC": "Thr", "ACA": "Thr", "ACG": "Thr",
    "GCT": "Ala", "GCC": "Ala", "GCA": "Ala", "GCG": "Ala",
    "TAT": "Tyr", "TAC": "Tyr", "TAA": "*",   "TAG": "*",
    "CAT": "His", "CAC": "His", "CAA": "Gln", "CAG": "Gln",
    "AAT": "Asn", "AAC": "Asn", "AAA": "Lys", "AAG": "Lys",
    "GAT": "Asp", "GAC": "Asp", "GAA": "Glu", "GAG": "Glu",
    "TGT": "Cys", "TGC": "Cys", "TGA": "*",   "TGG": "Trp",
    "CGT": "Arg", "CGC": "Arg", "CGA": "Arg", "CGG": "Arg",
    "AGT": "Ser", "AGC": "Ser", "AGA": "Arg", "AGG": "Arg",
    "GGT": "Gly", "GGC": "Gly", "GGA": "Gly", "GGG": "Gly",
}

DEFAULT_PANEL_CODES = (
    "RIF", "INH", "EMB", "PZA", "LEV", "MXF", "BDQ", "LZD", "CFZ", "DLM", "AMI", "STM", "ETH",
)

PROMOTER_WINDOW_BP = 1000


def revcomp(seq: str) -> str:
    return seq.translate(COMP)[::-1]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def load_fasta_single(fasta_path: Path) -> str:
    parts: list[str] = []
    with fasta_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.startswith(">"):
                parts.append(line.strip().upper())
    return "".join(parts)


def parse_gff_loci(gff_path: Path, target_loci: set[str]) -> list[dict[str, Any]]:
    """Extract 1-based inclusive coordinates, strand, gene symbol, and biotype for catalogue loci."""
    loci: list[dict[str, Any]] = []
    seen: set[str] = set()
    with gff_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 9:
                continue
            ftype = parts[2]
            if ftype not in ("gene", "rRNA_gene", "ncRNA_gene", "rRNA", "ncRNA"):
                continue
            attrs: dict[str, str] = {}
            for kv in parts[8].split(";"):
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    attrs[k.strip()] = v.strip()
            raw_id = attrs.get("ID", "")
            locus_tag = raw_id.split(":", 1)[1] if ":" in raw_id else raw_id
            if locus_tag not in target_loci or locus_tag in seen:
                continue
            seen.add(locus_tag)
            gene_name = attrs.get("Name") or locus_tag
            biotype = attrs.get("biotype") or ("rRNA" if "RNA" in ftype else "protein_coding")
            loci.append(
                {
                    "locus_tag": locus_tag,
                    "gene_name": gene_name,
                    "start": int(parts[3]),
                    "end": int(parts[4]),
                    "strand": parts[6],
                    "biotype": biotype,
                }
            )
    return loci


def _parse_vcf_af_depth(info_str: str, fmt_str: str, sample_str: str, alt_idx: int) -> tuple[int, float]:
    """Extract total read depth and allele frequency for a specific ALT allele (0-based alt_idx)."""
    fmt_keys = fmt_str.split(":") if fmt_str else []
    sample_vals = sample_str.split(":") if sample_str else []
    fmt_map = dict(zip(fmt_keys, sample_vals))

    info_map: dict[str, str] = {}
    for item in info_str.split(";"):
        if "=" in item:
            k, v = item.split("=", 1)
            info_map[k] = v

    dp = 0
    if "DP" in fmt_map and fmt_map["DP"] not in (".", ""):
        try:
            dp = int(fmt_map["DP"])
        except ValueError:
            dp = 0
    if dp == 0 and "DP" in info_map:
        try:
            dp = int(info_map["DP"])
        except ValueError:
            dp = 0

    af: float | None = None
    if "AD" in fmt_map and fmt_map["AD"] not in (".", ""):
        try:
            ads = [int(x) for x in fmt_map["AD"].split(",")]
            total_ad = sum(ads)
            if total_ad > 0 and (alt_idx + 1) < len(ads):
                af = ads[alt_idx + 1] / total_ad
                if dp == 0:
                    dp = total_ad
        except ValueError:
            pass

    if af is None and "AO" in fmt_map and "RO" in fmt_map:
        try:
            ro = int(fmt_map["RO"])
            aos = [int(x) for x in fmt_map["AO"].split(",")]
            if alt_idx < len(aos) and (ro + sum(aos)) > 0:
                af = aos[alt_idx] / (ro + sum(aos))
                if dp == 0:
                    dp = ro + sum(aos)
        except ValueError:
            pass

    if af is None and "DP4" in info_map:
        try:
            d4 = [int(x) for x in info_map["DP4"].split(",")]
            if len(d4) == 4 and sum(d4) > 0:
                af = (d4[2] + d4[3]) / sum(d4)
                if dp == 0:
                    dp = sum(d4)
        except ValueError:
            pass

    if af is None and "AF" in fmt_map and fmt_map["AF"] not in (".", ""):
        try:
            afs = [float(x) for x in fmt_map["AF"].split(",")]
            if alt_idx < len(afs):
                af = afs[alt_idx]
        except ValueError:
            pass

    if af is None and "AF" in info_map:
        try:
            afs = [float(x) for x in info_map["AF"].split(",")]
            if alt_idx < len(afs):
                af = afs[alt_idx]
        except ValueError:
            pass

    if af is None:
        # Fallback to genotype call when AD/AF tags absent
        gt = fmt_map.get("GT", "")
        if gt in ("1/1", "1|1", "1"):
            af = 1.0
        elif "1" in gt:
            af = 0.5
        else:
            af = 0.0

    return dp, round(max(0.0, min(1.0, af)), 4)


def annotate_variant_on_locus(
    pos: int,
    ref: str,
    alt: str,
    genome_seq: str,
    locus: dict[str, Any],
) -> list[str]:
    """
    Compute candidate canonical HGVS strings (protein and/or nucleotide) for a
    genomic variant relative to one H37Rv locus.
    """
    start = locus["start"]
    end = locus["end"]
    strand = locus["strand"]
    is_coding = locus["biotype"] == "protein_coding"
    prefix = "c" if is_coding else "n"

    var_end = pos + len(ref) - 1
    candidates: list[str] = []

    # Check if variant lies inside gene body
    if start <= pos and var_end <= end:
        if len(ref) == 1 and len(alt) == 1:
            if strand == "+":
                tx_pos = pos - start + 1
                tx_ref = ref
                tx_alt = alt
            else:
                tx_pos = end - pos + 1
                tx_ref = revcomp(ref)
                tx_alt = revcomp(alt)

            nuc_hgvs = f"{prefix}.{tx_pos}{tx_ref}>{tx_alt}"

            if is_coding:
                codon_idx = (tx_pos - 1) // 3
                pos_in_codon = (tx_pos - 1) % 3
                gene_len = end - start + 1
                if (codon_idx + 1) * 3 <= gene_len:
                    if strand == "+":
                        g0 = start - 1 + codon_idx * 3
                        ref_codon = genome_seq[g0 : g0 + 3]
                    else:
                        g0 = end - (codon_idx + 1) * 3
                        ref_codon = revcomp(genome_seq[g0 : g0 + 3])
                    mut_codon = (
                        ref_codon[:pos_in_codon] + tx_alt + ref_codon[pos_in_codon + 1 :]
                    )
                    aa_ref = CODON_TO_AA3.get(ref_codon)
                    aa_alt = CODON_TO_AA3.get(mut_codon)
                    if aa_ref and aa_alt and aa_ref != aa_alt:
                        candidates.append(f"p.{aa_ref}{codon_idx + 1}{aa_alt}")
            candidates.append(nuc_hgvs)
            return candidates

        # Simple deletion or insertion inside gene body
        if len(ref) > len(alt) and ref.startswith(alt):
            del_seq = ref[len(alt) :]
            del_g_start = pos + len(alt)
            del_g_end = del_g_start + len(del_seq) - 1
            if strand == "+":
                t1 = del_g_start - start + 1
                t2 = del_g_end - start + 1
                d_tx = del_seq
            else:
                t1 = end - del_g_end + 1
                t2 = end - del_g_start + 1
                d_tx = revcomp(del_seq)
            if t1 == t2:
                candidates.append(f"{prefix}.{t1}del{d_tx}")
                candidates.append(f"{prefix}.{t1}del")
            else:
                candidates.append(f"{prefix}.{t1}_{t2}del{d_tx}")
                candidates.append(f"{prefix}.{t1}_{t2}del")
            return candidates

        if len(alt) > len(ref) and alt.startswith(ref):
            ins_seq = alt[len(ref) :]
            ins_g_left = pos + len(ref) - 1
            ins_g_right = ins_g_left + 1
            if strand == "+":
                t1 = ins_g_left - start + 1
                t2 = ins_g_right - start + 1
                i_tx = ins_seq
            else:
                t1 = end - ins_g_right + 1
                t2 = end - ins_g_left + 1
                i_tx = revcomp(ins_seq)
            candidates.append(f"{prefix}.{t1}_{t2}ins{i_tx}")
            if len(i_tx) == 1:
                candidates.append(f"{prefix}.{t1}dup{i_tx}")
            return candidates

    # Check upstream promoter window (1..PROMOTER_WINDOW_BP upstream of TSS)
    if len(ref) == 1 and len(alt) == 1:
        if strand == "+" and (start - PROMOTER_WINDOW_BP) <= pos < start:
            dist = start - pos
            candidates.append(f"{prefix}.-{dist}{ref}>{alt}")
        elif strand == "-" and end < pos <= (end + PROMOTER_WINDOW_BP):
            dist = pos - end
            candidates.append(f"{prefix}.-{dist}{revcomp(ref)}>{revcomp(alt)}")

    return candidates


def _open_text_maybe_gz(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open("r", encoding="utf-8")


def reannotate_vcf(
    *,
    sample_id: str,
    vcf_path: Path,
    genome_seq: str,
    loci: list[dict[str, Any]],
    mutations_db: dict[str, dict[str, Any]],
    vocab: dict[str, Any],
    min_af: float = 0.10,
    min_depth: int = 10,
    panel_codes: tuple[str, ...] = DEFAULT_PANEL_CODES,
) -> dict[str, Any]:
    """Independently annotate a VCF against H37Rv FASTA/GFF and pinned WHO v3 mutations.json."""
    tb_name_to_code = {d["tbprofiler_name"]: d["code"] for d in vocab["drugs"]}
    drug_by_code = {d["code"]: d for d in vocab["drugs"]}

    passing_hits_by_drug: dict[str, list[dict[str, Any]]] = {c: [] for c in panel_codes}
    uncertain_hits_by_drug: dict[str, list[dict[str, Any]]] = {c: [] for c in panel_codes}
    sub_threshold_hits: list[dict[str, Any]] = []
    n_vcf_records = 0

    with _open_text_maybe_gz(vcf_path) as fh:
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            fields = line.rstrip("\n").split("\t")
            if len(fields) < 8:
                continue
            n_vcf_records += 1
            pos = int(fields[1])
            ref = fields[3].upper()
            alts = fields[4].upper().split(",")
            filt = fields[6]
            info_str = fields[7]
            fmt_str = fields[8] if len(fields) > 8 else ""
            sample_str = fields[9] if len(fields) > 9 else ""

            # Skip explicitly hard-failed VCF records except PASS / .
            if filt not in ("PASS", "."):
                continue

            for alt_idx, alt in enumerate(alts):
                if alt in (".", "*", ""):
                    continue
                dp, af = _parse_vcf_af_depth(info_str, fmt_str, sample_str, alt_idx)

                for locus in loci:
                    # Quick bounding-box pre-filter
                    if pos < (locus["start"] - PROMOTER_WINDOW_BP) or pos > (locus["end"] + PROMOTER_WINDOW_BP):
                        continue
                    hgvs_cands = annotate_variant_on_locus(pos, ref, alt, genome_seq, locus)
                    if not hgvs_cands:
                        continue
                    gene_muts = mutations_db.get(locus["locus_tag"], {})
                    matched_hgvs = next((h for h in hgvs_cands if h in gene_muts), None)
                    if matched_hgvs is None:
                        continue

                    entry = gene_muts[matched_hgvs]
                    for ann in entry.get("annotations") or []:
                        tb_drug = ann.get("drug")
                        code = tb_name_to_code.get(tb_drug)
                        if code not in passing_hits_by_drug:
                            continue
                        conf = str(ann.get("confidence") or "Uncatalogued")
                        hit = {
                            "drug_code": code,
                            "gene": locus["gene_name"],
                            "locus_tag": locus["locus_tag"],
                            "hgvs": matched_hgvs,
                            "genomic_pos": pos,
                            "ref": ref,
                            "alt": alt,
                            "depth": dp,
                            "allele_frequency": af,
                            "who_confidence_grade": conf,
                            "comment": str(ann.get("comment") or ""),
                        }
                        if dp < min_depth or af < min_af:
                            if conf in ("Assoc w R", "Assoc w R - Interim"):
                                sub_threshold_hits.append(hit)
                            continue
                        if conf in ("Assoc w R", "Assoc w R - Interim"):
                            passing_hits_by_drug[code].append(hit)
                        elif conf == "Uncertain significance":
                            uncertain_hits_by_drug[code].append(hit)

    resistance: list[dict[str, Any]] = []
    for code in panel_codes:
        dinfo = drug_by_code[code]
        if passing_hits_by_drug[code]:
            call = "R"
            variants = passing_hits_by_drug[code]
        elif uncertain_hits_by_drug[code]:
            call = "U"
            variants = uncertain_hits_by_drug[code]
        else:
            call = "S"
            variants = []
        resistance.append(
            {
                "drug_code": code,
                "drug_name": dinfo["name"],
                "call": call,
                "supporting_variants": variants,
            }
        )

    return {
        "sample_id": sample_id,
        "vcf_records_scanned": n_vcf_records,
        "thresholds": {"min_af": min_af, "min_depth": min_depth},
        "resistance": resistance,
        "sub_threshold_resistance_hits": sub_threshold_hits,
    }


def _tbprofiler_drug_calls(
    tb_data: dict[str, Any],
    vocab: dict[str, Any],
    panel_codes: tuple[str, ...],
) -> dict[str, dict[str, Any]]:
    drug_by_code = {d["code"]: d for d in vocab["drugs"]}
    out: dict[str, dict[str, Any]] = {}
    for code in panel_codes:
        tb_name = drug_by_code[code]["tbprofiler_name"]
        dr_hits = []
        for v in tb_data.get("dr_variants") or []:
            if any(isinstance(e, dict) and e.get("drug") == tb_name for e in (v.get("drugs") or v.get("annotation") or [])):
                dr_hits.append(f"{v.get('gene_name') or v.get('locus_tag')} {v.get('change')}")
        u_hits = []
        if not dr_hits:
            for v in tb_data.get("other_variants") or []:
                for e in (v.get("drugs") or v.get("annotation") or []):
                    if isinstance(e, dict) and e.get("drug") == tb_name and "uncertain" in str(e.get("confidence") or "").lower():
                        u_hits.append(f"{v.get('gene_name') or v.get('locus_tag')} {v.get('change')}")
                        break
        if dr_hits:
            out[code] = {"call": "R", "variants": dr_hits}
        elif u_hits:
            out[code] = {"call": "U", "variants": u_hits}
        else:
            out[code] = {"call": "S", "variants": []}
    return out


def compare_interpretations(
    sample_id: str,
    independent_result: dict[str, Any],
    tb_data: dict[str, Any],
    vocab: dict[str, Any],
    panel_codes: tuple[str, ...] = DEFAULT_PANEL_CODES,
) -> dict[str, Any]:
    """Compare TB-Profiler calls against independent VCF re-annotation per drug."""
    tbp_calls = _tbprofiler_drug_calls(tb_data, vocab, panel_codes)
    ind_by_code = {r["drug_code"]: r for r in independent_result["resistance"]}

    rows: list[dict[str, Any]] = []
    exact_matches = 0
    binary_matches = 0
    for code in panel_codes:
        tbp_call = tbp_calls[code]["call"]
        tbp_vars = tbp_calls[code]["variants"]
        ind_entry = ind_by_code[code]
        ind_call = ind_entry["call"]
        ind_vars = [f"{v['gene']} {v['hgvs']}" for v in ind_entry["supporting_variants"]]

        if tbp_call == ind_call:
            status = "EXACT_MATCH"
            exact_matches += 1
            binary_matches += 1
            note = ""
        elif {tbp_call, ind_call} == {"S", "U"}:
            status = "U_VS_S_DIFFERENCE"
            binary_matches += 1
            note = "Binary R/S call agrees; difference limited to WHO Group 3 (U) annotation scope."
        else:
            status = "CALL_DISCORDANCE"
            note = "Review VCF filter/AF/indel representation between TB-Profiler and independent annotator."

        rows.append(
            {
                "sample_id": sample_id,
                "drug_code": code,
                "drug_name": ind_entry["drug_name"],
                "tbprofiler_call": tbp_call,
                "independent_call": ind_call,
                "agreement": status,
                "tbprofiler_variants": "; ".join(tbp_vars) if tbp_vars else "none",
                "independent_variants": "; ".join(ind_vars) if ind_vars else "none",
                "note": note,
            }
        )

    return {
        "sample_id": sample_id,
        "total_drugs_compared": len(panel_codes),
        "exact_matches": exact_matches,
        "binary_rs_matches": binary_matches,
        "call_discordances": len(panel_codes) - binary_matches,
        "comparisons": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Independent VCF WHO v3 re-annotation and TB-Profiler comparison.")
    parser.add_argument("--sample-id", required=True)
    parser.add_argument("--vcf", type=Path, required=True)
    parser.add_argument("--tbprofiler-json", type=Path, required=True)
    parser.add_argument("--reference-fasta", type=Path, required=True)
    parser.add_argument("--gff", type=Path, required=True)
    parser.add_argument("--mutations-json", type=Path, required=True)
    parser.add_argument("--vocabulary", type=Path, required=True)
    parser.add_argument("--min-af", type=float, default=0.10)
    parser.add_argument("--min-depth", type=int, default=10)
    parser.add_argument("--out-json", type=Path, required=True)
    parser.add_argument("--out-comparison-tsv", type=Path, required=True)
    parser.add_argument("--out-comparison-json", type=Path, required=True)
    args = parser.parse_args(argv)

    vocab = json.loads(args.vocabulary.read_text(encoding="utf-8"))
    mutations_db = json.loads(args.mutations_json.read_text(encoding="utf-8"))
    muts_sha = sha256_file(args.mutations_json)
    genome_seq = load_fasta_single(args.reference_fasta)
    loci = parse_gff_loci(args.gff, set(mutations_db.keys()))
    tb_data = json.loads(args.tbprofiler_json.read_text(encoding="utf-8"))

    ind_res = reannotate_vcf(
        sample_id=args.sample_id,
        vcf_path=args.vcf,
        genome_seq=genome_seq,
        loci=loci,
        mutations_db=mutations_db,
        vocab=vocab,
        min_af=args.min_af,
        min_depth=args.min_depth,
    )
    ind_res["catalogue_sha256"] = muts_sha
    ind_res["loci_indexed"] = len(loci)
    ind_res["disclaimer"] = "Research use only — independent VCF re-annotation, not a clinical diagnostic tool."

    comparison = compare_interpretations(args.sample_id, ind_res, tb_data, vocab)
    comparison["catalogue_sha256"] = muts_sha

    args.out_json.write_text(json.dumps(ind_res, indent=2) + "\n", encoding="utf-8")
    args.out_comparison_json.write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")

    cols = [
        "sample_id",
        "drug_code",
        "drug_name",
        "tbprofiler_call",
        "independent_call",
        "agreement",
        "tbprofiler_variants",
        "independent_variants",
        "note",
    ]
    with args.out_comparison_tsv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=cols, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in comparison["comparisons"]:
            writer.writerow(row)

    print(
        f"[{args.sample_id}] Independent WHO v3 re-annotation complete: "
        f"{comparison['exact_matches']}/{comparison['total_drugs_compared']} exact match, "
        f"{comparison['binary_rs_matches']}/{comparison['total_drugs_compared']} binary R/S match."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
