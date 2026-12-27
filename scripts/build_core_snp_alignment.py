#!/usr/bin/env python3
"""
Build a masked M. tuberculosis core-SNP multi-FASTA alignment, invariant base
counts (fconst for IQ-TREE ascertainment-bias correction), pairwise core-SNP
distance matrix, and single-linkage transmission cluster assignments from
per-sample whole-genome core VCFs and callable-depth BEDs.

Masking strategy:
  - Always masks repetitive/low-mappability H37Rv regions (PE/PPE, IS6110,
    phage, repeats) defined in TB-Profiler's pinned who_v3/mask.bed.
  - Masks canonical WHO v3 drug-resistance loci (who_v3/genes.bed) by default
    (--mask-dr-genes true) to prevent convergent DR homoplasy from distorting
    phylogenetic branch lengths or pairwise SNP distances.

Uses only the Python 3 standard library.
Research use only — not a validated clinical diagnostic tool or outbreak proof.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from bisect import bisect_right
from pathlib import Path
from typing import Any


DISCLAIMER = (
    "Research use only — method demonstration on public or synthetic isolates; "
    "not an outbreak investigation or validated clinical diagnostic tool."
)

VALID_BASES = ("A", "C", "G", "T")


def load_fasta_single(fasta_path: Path) -> str:
    parts: list[str] = []
    with fasta_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.startswith(">"):
                parts.append(line.strip().upper())
    return "".join(parts)


def load_bed_intervals(bed_path: Path, genome_len: int) -> list[tuple[int, int]]:
    """Load 0-based half-open intervals [start, end), sorted and merged."""
    raw: list[tuple[int, int]] = []
    opener = gzip.open if bed_path.suffix == ".gz" else open
    with opener(bed_path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 3:
                continue
            s = max(0, int(parts[1]))
            e = min(genome_len, int(parts[2]))
            if e > s:
                raw.append((s, e))
    raw.sort()
    merged: list[tuple[int, int]] = []
    for s, e in raw:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def _build_mask_array(
    genome_len: int,
    mask_intervals: list[tuple[int, int]],
    dr_intervals: list[tuple[int, int]],
    mask_dr_genes: bool,
) -> tuple[bytearray, dict[str, int]]:
    """
    Create byte mask of length genome_len:
      0 = unmasked
      1 = masked by mask.bed (PE/PPE/repeats)
      2 = masked by genes.bed (DR loci, only if mask_dr_genes=True)
    """
    mask = bytearray(genome_len)
    for s, e in mask_intervals:
        mask[s:e] = b"\x01" * (e - s)
    mask_bed_bp = sum(e - s for s, e in mask_intervals)

    dr_only_bp = 0
    if mask_dr_genes:
        for s, e in dr_intervals:
            for pos in range(s, e):
                if mask[pos] == 0:
                    mask[pos] = 2
                    dr_only_bp += 1

    dr_total_bp = sum(e - s for s, e in dr_intervals)
    total_masked_bp = mask_bed_bp + dr_only_bp
    return mask, {
        "genome_length_bp": genome_len,
        "mask_bed_bp": mask_bed_bp,
        "dr_genes_bed_bp": dr_total_bp,
        "dr_genes_additional_masked_bp": dr_only_bp,
        "total_masked_bp": total_masked_bp,
        "unmasked_genome_bp": genome_len - total_masked_bp,
    }


def _pos_in_intervals(pos0: int, starts: list[int], intervals: list[tuple[int, int]]) -> bool:
    idx = bisect_right(starts, pos0) - 1
    if idx < 0:
        return False
    return intervals[idx][0] <= pos0 < intervals[idx][1]


def _parse_sample_vcf(
    vcf_path: Path,
    min_depth: int,
    min_af: float,
    mask: bytearray,
) -> tuple[dict[int, str], dict[str, int]]:
    """
    Parse haploid SNP calls from one sample's core VCF.
    Returns (calls_by_pos0, stats) where calls_by_pos0 maps 0-based position -> 'A'|'C'|'G'|'T'|'N'.
    """
    calls: dict[int, str] = {}
    stats = {
        "raw_snps": 0,
        "excluded_mask_bed": 0,
        "excluded_dr_genes": 0,
        "ambiguous_or_low_dp": 0,
        "passing_unmasked_snps": 0,
    }
    opener = gzip.open if vcf_path.suffix == ".gz" else open
    with opener(vcf_path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 10:
                continue
            pos0 = int(parts[1]) - 1
            ref = parts[3].upper()
            alts = [a.upper() for a in parts[4].split(",") if a and a != "." and a != "*"]
            if len(ref) != 1 or ref not in VALID_BASES:
                continue
            snp_alts = [a for a in alts if len(a) == 1 and a in VALID_BASES]
            if not snp_alts:
                continue

            stats["raw_snps"] += 1
            if pos0 < 0 or pos0 >= len(mask):
                continue
            mval = mask[pos0]
            if mval == 1:
                stats["excluded_mask_bed"] += 1
                continue
            if mval == 2:
                stats["excluded_dr_genes"] += 1
                continue

            fmt_keys = parts[8].split(":")
            fmt_vals = parts[9].split(":")
            fmap = dict(zip(fmt_keys, fmt_vals))

            dp = 0
            if fmap.get("DP") not in (None, "", "."):
                try:
                    dp = int(fmap["DP"])
                except ValueError:
                    dp = 0

            # Determine top allele and its fraction from AD when available
            chosen_base: str | None = None
            if fmap.get("AD") not in (None, "", "."):
                try:
                    ads = [int(x) for x in fmap["AD"].split(",")]
                    total_ad = sum(ads)
                    if dp == 0:
                        dp = total_ad
                    if dp < min_depth or total_ad == 0:
                        chosen_base = "N"
                    else:
                        all_alleles = [ref] + alts
                        best_idx = max(range(min(len(ads), len(all_alleles))), key=lambda i: ads[i])
                        best_af = ads[best_idx] / total_ad
                        if best_af >= min_af:
                            cand = all_alleles[best_idx]
                            chosen_base = cand if cand in VALID_BASES else "N"
                        else:
                            chosen_base = "N"
                except ValueError:
                    chosen_base = None

            if chosen_base is None:
                if dp < min_depth:
                    chosen_base = "N"
                else:
                    gt = fmap.get("GT", "")
                    if gt in ("1", "1/1", "1|1"):
                        chosen_base = snp_alts[0]
                    elif gt in ("0", "0/0", "0|0"):
                        chosen_base = ref
                    else:
                        chosen_base = "N"

            if chosen_base == "N":
                stats["ambiguous_or_low_dp"] += 1
                calls[pos0] = "N"
            elif chosen_base != ref:
                stats["passing_unmasked_snps"] += 1
                calls[pos0] = chosen_base
            # If chosen_base == ref, leave unset so callable BED resolves to ref

    return calls, stats


def _compute_core_callable_fconst(
    genome_seq: str,
    mask: bytearray,
    callable_by_sample: dict[str, list[tuple[int, int]]],
    min_called_samples: int,
    polymorphic_positions: set[int],
) -> tuple[dict[str, int], int]:
    """
    Sweep-line across merged callable BED intervals of all samples to compute exact
    invariant A/C/G/T base counts across unmasked core positions meeting call-rate.
    """
    events: list[tuple[int, int]] = []
    for ivs in callable_by_sample.values():
        for s, e in ivs:
            events.append((s, 1))
            events.append((e, -1))
    events.sort()

    base_counts = {"A": 0, "C": 0, "G": 0, "T": 0}
    total_core_callable = 0
    active = 0
    prev_pos = 0

    idx = 0
    n_ev = len(events)
    while idx < n_ev:
        pos = events[idx][0]
        if active >= min_called_samples and pos > prev_pos:
            # Count unmasked bases in [prev_pos, pos)
            for p in range(prev_pos, pos):
                if mask[p] == 0:
                    total_core_callable += 1
                    if p not in polymorphic_positions:
                        b = genome_seq[p]
                        if b in base_counts:
                            base_counts[b] += 1
        while idx < n_ev and events[idx][0] == pos:
            active += events[idx][1]
            idx += 1
        prev_pos = pos

    return base_counts, total_core_callable


def compute_single_linkage_clusters(
    sample_ids: list[str],
    dist_matrix: dict[str, dict[str, int]],
    threshold: int,
) -> dict[str, Any]:
    """
    Compute deterministic single-linkage clusters at pairwise SNP distance <= threshold.
    Clusters of size >= 2 receive IDs CLUST-01, CLUST-02, ... ordered by (-size, min_sample_id).
    Singletons receive cluster_id = None and cluster_size = 1.
    """
    visited: set[str] = set()
    components: list[list[str]] = []

    for sid in sample_ids:
        if sid in visited:
            continue
        stack = [sid]
        comp: list[str] = []
        visited.add(sid)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for other in sample_ids:
                if other not in visited and dist_matrix[cur][other] <= threshold:
                    visited.add(other)
                    stack.append(other)
        components.append(sorted(comp))

    multi_comps = sorted(
        [c for c in components if len(c) >= 2],
        key=lambda c: (-len(c), c[0]),
    )

    cluster_id_by_sample: dict[str, str | None] = {sid: None for sid in sample_ids}
    cluster_size_by_sample: dict[str, int] = {sid: 1 for sid in sample_ids}
    cluster_records: list[dict[str, Any]] = []

    for idx, comp in enumerate(multi_comps, start=1):
        cid = f"CLUST-{idx:02d}"
        for sid in comp:
            cluster_id_by_sample[sid] = cid
            cluster_size_by_sample[sid] = len(comp)
        max_within = max(
            dist_matrix[a][b] for a in comp for b in comp if a != b
        )
        cluster_records.append(
            {
                "cluster_id": cid,
                "size": len(comp),
                "max_internal_snp_distance": max_within,
                "members": comp,
            }
        )

    per_sample: dict[str, dict[str, Any]] = {}
    for sid in sample_ids:
        others = [o for o in sample_ids if o != sid]
        if others:
            nn_id = min(others, key=lambda o: (dist_matrix[sid][o], o))
            nn_dist: int | None = int(dist_matrix[sid][nn_id])
        else:
            nn_id = None
            nn_dist = None
        per_sample[sid] = {
            "cluster_id": cluster_id_by_sample[sid],
            "nearest_neighbour_id": nn_id,
            "nearest_neighbour_snp_distance": nn_dist,
            "snp_threshold": int(threshold),
            "cluster_size": int(cluster_size_by_sample[sid]),
            "method": "single_linkage_masked_core_snp",
        }

    return {
        "snp_threshold": int(threshold),
        "cluster_count": len(cluster_records),
        "clustered_sample_count": sum(c["size"] for c in cluster_records),
        "singleton_count": sum(1 for sid in sample_ids if cluster_id_by_sample[sid] is None),
        "clusters": cluster_records,
        "per_sample": per_sample,
    }


def build_core_snp_alignment(
    sample_inputs: list[tuple[str, Path, Path]],
    reference_fasta: Path,
    mask_bed: Path,
    genes_bed: Path | None,
    mask_dr_genes: bool = True,
    min_depth: int = 10,
    min_af: float = 0.75,
    min_call_rate: float = 0.95,
    cluster_threshold: int = 12,
    cluster_tight_threshold: int = 5,
) -> dict[str, Any]:
    """
    Build masked core-SNP alignment, invariant counts, pairwise SNP matrix,
    and single-linkage clusters across all provided samples.
    """
    sample_inputs = sorted(sample_inputs, key=lambda x: x[0])
    sample_ids = [s[0] for s in sample_inputs]
    n_samples = len(sample_ids)
    if n_samples == 0:
        raise ValueError("At least one sample is required to build a core-SNP alignment.")

    genome_seq = load_fasta_single(reference_fasta)
    genome_len = len(genome_seq)
    mask_ivs = load_bed_intervals(mask_bed, genome_len)
    dr_ivs = load_bed_intervals(genes_bed, genome_len) if (genes_bed and genes_bed.exists()) else []

    mask, mask_stats = _build_mask_array(genome_len, mask_ivs, dr_ivs, mask_dr_genes)

    calls_by_sample: dict[str, dict[int, str]] = {}
    callable_by_sample: dict[str, list[tuple[int, int]]] = {}
    starts_by_sample: dict[str, list[int]] = {}
    per_sample_vcf_stats: dict[str, dict[str, int]] = {}
    candidate_positions: set[int] = set()

    for sid, vcf_path, bed_path in sample_inputs:
        ivs = load_bed_intervals(bed_path, genome_len)
        callable_by_sample[sid] = ivs
        starts_by_sample[sid] = [iv[0] for iv in ivs]
        calls, vstats = _parse_sample_vcf(vcf_path, min_depth=min_depth, min_af=min_af, mask=mask)
        calls_by_sample[sid] = calls
        per_sample_vcf_stats[sid] = vstats
        candidate_positions.update(calls.keys())

    # Require ceil(min_call_rate * n_samples) non-N samples at each core position
    import math
    min_called_samples = max(1, math.ceil(min_call_rate * n_samples - 1e-12))

    core_positions: list[int] = []
    aln_cols_by_sample: dict[str, list[str]] = {sid: [] for sid in sample_ids}

    for pos0 in sorted(candidate_positions):
        ref_base = genome_seq[pos0]
        if ref_base not in VALID_BASES:
            continue
        col: dict[str, str] = {}
        non_n_alleles: set[str] = set()
        n_called = 0
        for sid in sample_ids:
            if pos0 in calls_by_sample[sid]:
                base = calls_by_sample[sid][pos0]
            elif _pos_in_intervals(pos0, starts_by_sample[sid], callable_by_sample[sid]):
                base = ref_base
            else:
                base = "N"
            col[sid] = base
            if base != "N":
                n_called += 1
                non_n_alleles.add(base)

        if n_called >= min_called_samples and len(non_n_alleles) >= 2:
            core_positions.append(pos0)
            for sid in sample_ids:
                aln_cols_by_sample[sid].append(col[sid])

    sequences = {sid: "".join(aln_cols_by_sample[sid]) for sid in sample_ids}
    polymorphic_set = set(core_positions)
    fconst_counts, core_callable_bp = _compute_core_callable_fconst(
        genome_seq=genome_seq,
        mask=mask,
        callable_by_sample=callable_by_sample,
        min_called_samples=min_called_samples,
        polymorphic_positions=polymorphic_set,
    )

    # Exact pairwise core-SNP distance matrix
    dist_matrix: dict[str, dict[str, int]] = {sid: {} for sid in sample_ids}
    for i, s1 in enumerate(sample_ids):
        dist_matrix[s1][s1] = 0
        seq1 = sequences[s1]
        for j in range(i + 1, n_samples):
            s2 = sample_ids[j]
            seq2 = sequences[s2]
            diff = sum(1 for a, b in zip(seq1, seq2) if a != "N" and b != "N" and a != b)
            dist_matrix[s1][s2] = diff
            dist_matrix[s2][s1] = diff

    primary_clusters = compute_single_linkage_clusters(sample_ids, dist_matrix, cluster_threshold)
    tight_clusters = compute_single_linkage_clusters(sample_ids, dist_matrix, cluster_tight_threshold)

    return {
        "disclaimer": DISCLAIMER,
        "sample_ids": sample_ids,
        "parameters": {
            "mask_dr_genes": mask_dr_genes,
            "core_min_depth": min_depth,
            "core_min_af": min_af,
            "core_min_call_rate": min_call_rate,
            "cluster_snp_threshold": cluster_threshold,
            "cluster_tight_snp_threshold": cluster_tight_threshold,
        },
        "masking_stats": {
            **mask_stats,
            "core_callable_unmasked_bp": core_callable_bp,
            "candidate_unmasked_snp_sites": len(candidate_positions),
            "core_polymorphic_snp_sites": len(core_positions),
            "fconst_invariant_counts": fconst_counts,
            "total_excluded_mask_bed_calls": sum(v["excluded_mask_bed"] for v in per_sample_vcf_stats.values()),
            "total_excluded_dr_gene_calls": sum(v["excluded_dr_genes"] for v in per_sample_vcf_stats.values()),
        },
        "per_sample_vcf_stats": per_sample_vcf_stats,
        "core_snp_positions_1based": [p + 1 for p in core_positions],
        "sequences": sequences,
        "distance_matrix": dist_matrix,
        "primary_clustering": primary_clusters,
        "tight_clustering": tight_clusters,
    }


def write_outputs(result: dict[str, Any], outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    sample_ids = result["sample_ids"]
    sequences = result["sequences"]
    fconst = result["masking_stats"]["fconst_invariant_counts"]
    dist = result["distance_matrix"]

    # 1. Core-SNP alignment FASTA
    aln_path = outdir / "core_snps.aln.fa"
    with aln_path.open("w", encoding="utf-8") as fh:
        for sid in sample_ids:
            fh.write(f">{sid}\n{sequences[sid]}\n")

    # 2. IQ-TREE -fconst invariant counts
    fconst_path = outdir / "fconst.txt"
    fconst_path.write_text(
        f"{fconst['A']},{fconst['C']},{fconst['G']},{fconst['T']}\n",
        encoding="utf-8",
    )

    # 3. Pairwise SNP-distance matrix (TSV & JSON)
    mat_tsv = outdir / "snp_distance_matrix.tsv"
    with mat_tsv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, delimiter="\t", lineterminator="\n")
        writer.writerow(["sample_id"] + sample_ids)
        for s1 in sample_ids:
            writer.writerow([s1] + [dist[s1][s2] for s2 in sample_ids])

    mat_json = outdir / "snp_distance_matrix.json"
    mat_json.write_text(
        json.dumps(
            {
                "disclaimer": DISCLAIMER,
                "sample_ids": sample_ids,
                "core_polymorphic_snp_sites": result["masking_stats"]["core_polymorphic_snp_sites"],
                "matrix": dist,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    # 4. Clusters (JSON & TSV)
    clusters_payload = {
        "disclaimer": DISCLAIMER,
        "parameters": result["parameters"],
        "masking_stats": result["masking_stats"],
        "primary_clustering": result["primary_clustering"],
        "tight_clustering": result["tight_clustering"],
    }
    (outdir / "clusters.json").write_text(json.dumps(clusters_payload, indent=2) + "\n", encoding="utf-8")

    p_per = result["primary_clustering"]["per_sample"]
    t_per = result["tight_clustering"]["per_sample"]
    p_thr = result["parameters"]["cluster_snp_threshold"]
    t_thr = result["parameters"]["cluster_tight_snp_threshold"]
    with (outdir / "clusters.tsv").open("w", encoding="utf-8", newline="") as fh:
        fieldnames = [
            "sample_id",
            f"cluster_id_{p_thr}snp",
            f"cluster_size_{p_thr}snp",
            f"cluster_id_{t_thr}snp",
            f"cluster_size_{t_thr}snp",
            "nearest_neighbour_id",
            "nearest_neighbour_snp_distance",
        ]
        writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for sid in sample_ids:
            writer.writerow(
                {
                    "sample_id": sid,
                    f"cluster_id_{p_thr}snp": p_per[sid]["cluster_id"] or "SINGLETON",
                    f"cluster_size_{p_thr}snp": p_per[sid]["cluster_size"],
                    f"cluster_id_{t_thr}snp": t_per[sid]["cluster_id"] or "SINGLETON",
                    f"cluster_size_{t_thr}snp": t_per[sid]["cluster_size"],
                    "nearest_neighbour_id": p_per[sid]["nearest_neighbour_id"] or "NA",
                    "nearest_neighbour_snp_distance": (
                        "" if p_per[sid]["nearest_neighbour_snp_distance"] is None else p_per[sid]["nearest_neighbour_snp_distance"]
                    ),
                }
            )

    # 5. Alignment stats JSON (without bulky full sequences)
    stats_out = {k: v for k, v in result.items() if k not in ("sequences", "distance_matrix")}
    (outdir / "alignment_stats.json").write_text(json.dumps(stats_out, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build masked MTB core-SNP alignment, distance matrix, and clusters.")
    parser.add_argument("--input-dir", type=Path, required=True, help="Directory with *.core.vcf.gz and *.callable.bed.gz")
    parser.add_argument("--reference-fasta", type=Path, required=True)
    parser.add_argument("--mask-bed", type=Path, required=True)
    parser.add_argument("--genes-bed", type=Path, default=None)
    parser.add_argument("--mask-dr-genes", type=str, default="true", choices=("true", "false"))
    parser.add_argument("--core-min-depth", type=int, default=10)
    parser.add_argument("--core-min-af", type=float, default=0.75)
    parser.add_argument("--core-min-call-rate", type=float, default=0.95)
    parser.add_argument("--cluster-threshold", type=int, default=12)
    parser.add_argument("--cluster-tight-threshold", type=int, default=5)
    parser.add_argument("--outdir", type=Path, required=True)
    args = parser.parse_args()

    vcfs = sorted(args.input_dir.glob("*.core.vcf.gz"))
    if not vcfs:
        raise FileNotFoundError(f"No *.core.vcf.gz files found in {args.input_dir}")

    sample_inputs: list[tuple[str, Path, Path]] = []
    for vcf in vcfs:
        sid = vcf.name.removesuffix(".core.vcf.gz")
        bed = args.input_dir / f"{sid}.callable.bed.gz"
        if not bed.exists():
            raise FileNotFoundError(f"Missing callable BED for {sid}: {bed}")
        sample_inputs.append((sid, vcf, bed))

    res = build_core_snp_alignment(
        sample_inputs=sample_inputs,
        reference_fasta=args.reference_fasta,
        mask_bed=args.mask_bed,
        genes_bed=args.genes_bed,
        mask_dr_genes=(args.mask_dr_genes.lower() == "true"),
        min_depth=args.core_min_depth,
        min_af=args.core_min_af,
        min_call_rate=args.core_min_call_rate,
        cluster_threshold=args.cluster_threshold,
        cluster_tight_threshold=args.cluster_tight_threshold,
    )
    write_outputs(res, args.outdir)
    ms = res["masking_stats"]
    pc = res["primary_clustering"]
    tc = res["tight_clustering"]
    print(
        f"CORE-SNP ALIGNMENT BUILT: n={len(res['sample_ids'])}, core_snps={ms['core_polymorphic_snp_sites']}, "
        f"callable_bp={ms['core_callable_unmasked_bp']}, clusters(<={pc['snp_threshold']} SNPs)={pc['cluster_count']}, "
        f"tight_clusters(<={tc['snp_threshold']} SNPs)={tc['cluster_count']}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
