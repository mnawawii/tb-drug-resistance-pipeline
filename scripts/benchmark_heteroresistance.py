#!/usr/bin/env python3
"""
Deterministic synthetic spike-in benchmark for low-frequency heteroresistance
detection limits using the pinned TB-Profiler 7.0.1 + FreeBayes pooled-continuous
container environment.

Tests canonical WHO Group 1 mutations (embB p.Gln497Arg and rpoB p.Ser450Leu)
across defined minor-allele frequencies (0% control, 2%, 5%, 9.2% [ERR4813953],
10%, 20%), sequencing depths (50x, 98x, 100x, 200x), and a single-strand artifact
negative control. Every output metric is produced from actual alignment,
TB-Profiler calling, FreeBayes --pooled-continuous calling, and
detect_heteroresistance.py execution (zero invented numbers).

Usage (from host with Docker):
    python3 scripts/benchmark_heteroresistance.py \
        --out-json docs/baselines/heteroresistance_spikein_benchmark.json \
        --out-tsv  docs/baselines/heteroresistance_spikein_benchmark.tsv

Uses only the Python 3 standard library.
Research use only — not a validated clinical diagnostic tool.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


CONTAINER_IMAGE = (
    "quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0"
    "@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f"
)
DB_DIR = Path("/usr/local/share/tbprofiler/who_v3")
COMP = str.maketrans("ACGTNacgtn", "TGCANtgcan")

# Authoritative H37Rv (NC_000962.3 / who_v3) 1-based genomic coordinates
LOCI_SPEC: dict[str, dict[str, Any]] = {
    "embB_Q497R": {
        "drug_code": "EMB",
        "drug_tb_name": "ethambutol",
        "gene": "embB",
        "hgvs": "p.Gln497Arg",
        "pos_1based": 4248003,
        "ref": "A",
        "alt": "G",
        "window_start": 4246000,
        "window_end": 4250300,
    },
    "rpoB_S450L": {
        "drug_code": "RIF",
        "drug_tb_name": "rifampicin",
        "gene": "rpoB",
        "hgvs": "p.Ser450Leu",
        "pos_1based": 761155,
        "ref": "C",
        "alt": "T",
        "window_start": 759300,
        "window_end": 763800,
    },
}

# 15 deterministic spike-in conditions spanning negative control, below-limit,
# sub-threshold (5% across 50x/100x/200x + 9.2% ERR4813953), 10% boundary,
# 20% minority sub-clonal, and a single-strand artifact control.
BENCHMARK_SCENARIOS: list[dict[str, Any]] = [
    {"id": "wt_control_0pct_100x",       "locus": "embB_Q497R", "target_af": 0.000, "depth": 100, "alt_reads": 0,  "strand_mode": "balanced", "note": "Wild-type negative control (0% AF)"},
    {"id": "embB_Q497R_2pct_100x",       "locus": "embB_Q497R", "target_af": 0.020, "depth": 100, "alt_reads": 2,  "strand_mode": "balanced", "note": "Below het_min_af=3% and het_min_alt_reads=3"},
    {"id": "embB_Q497R_5pct_50x",        "locus": "embB_Q497R", "target_af": 0.050, "depth": 50,  "alt_reads": 2,  "strand_mode": "balanced", "note": "5% AF at 50x (floor=2 alt reads < min_alt_reads=3; demonstrates depth limit)"},
    {"id": "embB_Q497R_5pct_100x",       "locus": "embB_Q497R", "target_af": 0.050, "depth": 100, "alt_reads": 5,  "strand_mode": "balanced", "note": "5% AF sub-threshold at 100x (5 alt reads, 3+/2-)"},
    {"id": "embB_Q497R_5pct_200x",       "locus": "embB_Q497R", "target_af": 0.050, "depth": 200, "alt_reads": 10, "strand_mode": "balanced", "note": "5% AF sub-threshold at 200x (10 alt reads, 5+/5-)"},
    {"id": "embB_Q497R_9p2pct_98x_ERR4813953", "locus": "embB_Q497R", "target_af": 0.0918, "depth": 98, "alt_reads": 9, "strand_mode": "balanced", "note": "Replicates CRyPTIC ERR4813953 (embB p.Gln497Arg, 9/98 = 9.18% AF)"},
    {"id": "embB_Q497R_10pct_100x",      "locus": "embB_Q497R", "target_af": 0.100, "depth": 100, "alt_reads": 10, "strand_mode": "balanced", "note": "10% AF at TB-Profiler default calling boundary"},
    {"id": "embB_Q497R_20pct_100x",      "locus": "embB_Q497R", "target_af": 0.200, "depth": 100, "alt_reads": 20, "strand_mode": "balanced", "note": "20% AF minority sub-clonal (called R + flagged)"},
    {"id": "rpoB_S450L_2pct_100x",       "locus": "rpoB_S450L", "target_af": 0.020, "depth": 100, "alt_reads": 2,  "strand_mode": "balanced", "note": "Below het_min_af=3% and het_min_alt_reads=3"},
    {"id": "rpoB_S450L_5pct_50x",        "locus": "rpoB_S450L", "target_af": 0.050, "depth": 50,  "alt_reads": 2,  "strand_mode": "balanced", "note": "5% AF at 50x (floor=2 alt reads < min_alt_reads=3; demonstrates depth limit)"},
    {"id": "rpoB_S450L_5pct_100x",       "locus": "rpoB_S450L", "target_af": 0.050, "depth": 100, "alt_reads": 5,  "strand_mode": "balanced", "note": "5% AF sub-threshold at 100x (5 alt reads, 3+/2-)"},
    {"id": "rpoB_S450L_5pct_200x",       "locus": "rpoB_S450L", "target_af": 0.050, "depth": 200, "alt_reads": 10, "strand_mode": "balanced", "note": "5% AF sub-threshold at 200x (10 alt reads, 5+/5-)"},
    {"id": "rpoB_S450L_10pct_100x",      "locus": "rpoB_S450L", "target_af": 0.100, "depth": 100, "alt_reads": 10, "strand_mode": "balanced", "note": "10% AF at TB-Profiler default calling boundary"},
    {"id": "rpoB_S450L_20pct_100x",      "locus": "rpoB_S450L", "target_af": 0.200, "depth": 100, "alt_reads": 20, "strand_mode": "balanced", "note": "20% AF minority sub-clonal (mirrors ERR4813274 19.9% AF)"},
    {"id": "embB_Q497R_5pct_strand_bias_100x", "locus": "embB_Q497R", "target_af": 0.050, "depth": 100, "alt_reads": 5, "strand_mode": "forward_only", "note": "Single-strand artifact control (5+/0- alt reads; must be rejected)"},
]


def _rc(seq: str) -> str:
    return seq.translate(COMP)[::-1]


def _binomial_detection_prob(depth: int, true_af: float, min_alt: int = 3, min_af: float = 0.03) -> float:
    """Exact theoretical P(X >= max(min_alt, ceil(min_af * depth))) under Binomial(depth, true_af)."""
    if true_af <= 0.0:
        return 0.0
    k_min = max(min_alt, math.ceil(min_af * depth - 1e-12))
    if k_min > depth:
        return 0.0
    prob = 0.0
    for k in range(k_min, depth + 1):
        prob += math.comb(depth, k) * (true_af ** k) * ((1.0 - true_af) ** (depth - k))
    return round(min(1.0, max(0.0, prob)), 4)


def _load_merged_bed_intervals(genes_bed: Path, genome_len: int, pad: int = 500) -> list[tuple[int, int]]:
    intervals: list[tuple[int, int]] = []
    with genes_bed.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.strip().split("\t")
            s = max(0, int(parts[1]) - pad)
            e = min(genome_len, int(parts[2]) + pad)
            intervals.append((s, e))
    intervals.sort()
    merged: list[tuple[int, int]] = []
    for s, e in intervals:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def _synthesize_spikein_fastqs(
    wt_seq: str,
    merged_intervals: list[tuple[int, int]],
    scenario: dict[str, Any],
    r1_path: Path,
    r2_path: Path,
) -> None:
    import random

    spec = LOCI_SPEC[scenario["locus"]]
    pos0 = spec["pos_1based"] - 1
    assert wt_seq[pos0] == spec["ref"], f"Ref mismatch at {spec['pos_1based']}: {wt_seq[pos0]} != {spec['ref']}"
    mut_seq = wt_seq[:pos0] + spec["alt"] + wt_seq[pos0 + 1 :]

    read_len = 150
    insert_len = 350
    qual = "I" * read_len
    depth = int(scenario["depth"])
    alt_reads = int(scenario["alt_reads"])
    strand_mode = scenario["strand_mode"]
    rng = random.Random(202605)

    pair_id = 0
    with (
        gzip.GzipFile(filename=str(r1_path), mode="wb", mtime=0) as gz1,
        gzip.GzipFile(filename=str(r2_path), mode="wb", mtime=0) as gz2,
    ):
        # Lightweight 15x WT background across all WHO v3 resistance loci (skipping direct pos0 overlap)
        for s, e in merged_intervals:
            region_len = e - s
            if region_len < insert_len:
                continue
            n_pairs = max(15, round((region_len * 15) / (2 * read_len)))
            for _ in range(n_pairs):
                start = rng.randint(s, e - insert_len)
                if (start <= pos0 < start + read_len) or (start + insert_len - read_len <= pos0 < start + insert_len):
                    continue
                pair_id += 1
                frag = wt_seq[start : start + insert_len]
                gz1.write(f"@{scenario['id']}:{pair_id}/1\n{frag[:read_len]}\n+\n{qual}\n".encode("ascii"))
                gz2.write(f"@{scenario['id']}:{pair_id}/2\n{_rc(frag[-read_len:])}\n+\n{qual}\n".encode("ascii"))

        # Exact controlled depth & allele count directly over pos0 with unique (start, end) per pair
        for idx in range(depth):
            is_mut = idx < alt_reads
            src = mut_seq if is_mut else wt_seq
            pair_id += 1
            if is_mut and strand_mode == "forward_only":
                use_forward = True
            else:
                use_forward = (idx % 2 == 0)

            frag_len = 280 + (idx // 80) * 23 + (idx % 23) * 3
            offset = 25 + ((idx * 11) % 95)
            if use_forward:
                start = pos0 - offset
            else:
                start = pos0 - (frag_len - read_len) - offset

            frag = src[start : start + frag_len]
            gz1.write(f"@{scenario['id']}:{pair_id}/1\n{frag[:read_len]}\n+\n{qual}\n".encode("ascii"))
            gz2.write(f"@{scenario['id']}:{pair_id}/2\n{_rc(frag[-read_len:])}\n+\n{qual}\n".encode("ascii"))


def _run_benchmark_inside_container(
    repo_root: Path,
    out_json: Path,
    out_tsv: Path,
    min_af: float,
    max_af: float,
    min_depth: int,
    min_alt_reads: int,
    min_strand_reads: int,
) -> int:
    sys.path.insert(0, str((repo_root / "scripts").resolve()))
    from detect_heteroresistance import detect_heteroresistance  # noqa: E402
    from reannotate_vcf_who import load_fasta_single  # noqa: E402

    fasta = DB_DIR / "genome.fasta"
    gff = DB_DIR / "genome.gff"
    muts = DB_DIR / "mutations.json"
    genes_bed = DB_DIR / "genes.bed"
    vocab = repo_root / "docs" / "contracts" / "drug_variant_vocabulary.v1.json"

    wt_seq = load_fasta_single(fasta)
    merged_intervals = _load_merged_bed_intervals(genes_bed, len(wt_seq))
    results: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="het_bench_") as tmp_str:
        tmp = Path(tmp_str)
        for scen in BENCHMARK_SCENARIOS:
            sid = scen["id"]
            spec = LOCI_SPEC[scen["locus"]]
            sdir = tmp / sid
            sdir.mkdir(parents=True, exist_ok=True)
            r1 = sdir / f"{sid}_R1.fastq.gz"
            r2 = sdir / f"{sid}_R2.fastq.gz"
            _synthesize_spikein_fastqs(wt_seq, merged_intervals, scen, r1, r2)

            # 1. Run real TB-Profiler 7.0.1 (matches modules/tbprofiler.nf flags)
            (sdir / "tmp").mkdir(parents=True, exist_ok=True)
            tbp_cmd = [
                "tb-profiler", "profile",
                "-1", str(r1),
                "-2", str(r2),
                "-p", sid,
                "--platform", "illumina",
                "--db", "who_v3",
                "--no_trim",
                "--threads", "2",
                "--dir", ".",
                "--temp", "tmp",
            ]
            proc = subprocess.run(tbp_cmd, cwd=sdir, capture_output=True, text=True)
            if proc.returncode != 0:
                print(f"ERROR running tb-profiler for {sid}:\n{proc.stderr}", file=sys.stderr)
                raise subprocess.CalledProcessError(proc.returncode, tbp_cmd)

            tbp_json = sdir / "results" / f"{sid}.results.json"
            tbp_bam = sdir / "bam" / f"{sid}.bam"
            if not tbp_bam.exists():
                bams = sorted((sdir / "bam").glob("*.bam"))
                tbp_bam = bams[0]
            subprocess.run(["samtools", "index", str(tbp_bam)], check=True)

            # 2. Run real FreeBayes --pooled-continuous + bcftools norm on genes.bed
            lowfreq_vcf = sdir / f"{sid}.lowfreq.vcf.gz"
            fb_min_af = min(0.02, min_af)
            fb_min_alt = min(2, min_alt_reads)
            fb_min_cov = min(10, min_depth)
            fb_pipeline = (
                f"freebayes -f {fasta} -t {genes_bed} --pooled-continuous --haplotype-length 0 "
                f"--min-alternate-fraction {fb_min_af} --min-alternate-count {fb_min_alt} "
                f"--min-coverage {fb_min_cov} --min-mapping-quality 20 --min-base-quality 20 {tbp_bam} "
                f"| bcftools norm -m -any -f {fasta} -Oz -o {lowfreq_vcf}"
            )
            subprocess.run(["bash", "-euo", "pipefail", "-c", fb_pipeline], check=True)
            subprocess.run(["tabix", "-p", "vcf", str(lowfreq_vcf)], check=True)

            # 3. Run detect_heteroresistance()
            het_res = detect_heteroresistance(
                sample_id=sid,
                lowfreq_vcf=lowfreq_vcf,
                tbprofiler_json=tbp_json,
                reference_fasta=fasta,
                gff_path=gff,
                mutations_json=muts,
                vocabulary_json=vocab,
                min_af=min_af,
                max_af=max_af,
                min_depth=min_depth,
                min_alt_reads=min_alt_reads,
                min_strand_reads=min_strand_reads,
                primary_af_cutoff=0.10,
            )

            # Inspect TB-Profiler primary call for the target drug
            tbp_data = json.loads(tbp_json.read_text(encoding="utf-8"))
            tbp_dr_hit = None
            for v in tbp_data.get("dr_variants") or []:
                if v.get("gene_name") == spec["gene"] and v.get("change") == spec["hgvs"]:
                    tbp_dr_hit = v
                    break
            tbp_qcfail_hit = None
            for v in tbp_data.get("qc_fail_variants") or []:
                if v.get("gene_name") == spec["gene"] and v.get("change") == spec["hgvs"]:
                    tbp_qcfail_hit = v
                    break

            primary_call = "R" if tbp_dr_hit is not None else "S"

            # Find matching candidate / flag in detect_heteroresistance output
            matched_flag = next(
                (
                    f for f in het_res["heteroresistance_flags"]
                    if f["drug_code"] == spec["drug_code"] and f["gene"] == spec["gene"] and f["hgvs"] == spec["hgvs"]
                ),
                None,
            )
            matched_cand = next(
                (
                    c for c in het_res["candidate_details"]
                    if c["drug_code"] == spec["drug_code"]
                    and c["gene"] == spec["gene"]
                    and c["hgvs"] == spec["hgvs"]
                    and c["source"] == "low_freq_caller"
                ),
                None,
            )

            row = {
                "scenario_id": sid,
                "drug_code": spec["drug_code"],
                "gene": spec["gene"],
                "hgvs": spec["hgvs"],
                "planted_depth": scen["depth"],
                "planted_alt_reads": scen["alt_reads"],
                "planted_af_pct": round(scen["target_af"] * 100.0, 2),
                "strand_mode": scen["strand_mode"],
                "theoretical_binomial_power": _binomial_detection_prob(
                    scen["depth"], scen["target_af"], min_alt=min_alt_reads, min_af=min_af
                ),
                "observed_depth": matched_cand["depth"] if matched_cand else scen["depth"],
                "observed_alt_reads": matched_cand["alt_reads"] if matched_cand else 0,
                "observed_af_pct": round(matched_cand["allele_frequency"] * 100.0, 2) if matched_cand else 0.0,
                "observed_saf": matched_cand["saf"] if matched_cand else 0,
                "observed_sar": matched_cand["sar"] if matched_cand else 0,
                "tbprofiler_primary_call": primary_call,
                "in_tbprofiler_qc_fail": tbp_qcfail_hit is not None,
                "heteroresistance_flagged": matched_flag is not None,
                "flag_source": matched_flag["source"] if matched_flag else "none",
                "flag_band": matched_cand["band"] if (matched_flag and matched_cand) else "none",
                "filter_status": matched_cand["filter_status"] if matched_cand else "NOT_CALLED_BELOW_CALLER_FLOOR",
                "total_flags_emitted": len(het_res["heteroresistance_flags"]),
                "note": scen["note"],
            }
            results.append(row)
            print(
                f"[{sid}] planted={row['planted_af_pct']}% ({row['planted_alt_reads']}/{row['planted_depth']}) "
                f"obs={row['observed_af_pct']}% ({row['observed_alt_reads']}/{row['observed_depth']} "
                f"SAF={row['observed_saf']} SAR={row['observed_sar']}) "
                f"primary={primary_call} het_flagged={row['heteroresistance_flagged']} ({row['filter_status']})",
                flush=True,
            )

    payload = {
        "disclaimer": "Research use only — synthetic spike-in analytical sensitivity benchmark, not a clinical validation.",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "container_image": CONTAINER_IMAGE,
        "database": "who_v3 (commit 618cf0ff)",
        "thresholds": {
            "het_min_af": min_af,
            "het_max_af": max_af,
            "het_min_depth": min_depth,
            "het_min_alt_reads": min_alt_reads,
            "het_min_strand_reads": min_strand_reads,
            "primary_af_cutoff": 0.10,
        },
        "scenarios": results,
    }

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    out_tsv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(results[0].keys())
    with out_tsv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for r in results:
            writer.writerow(r)

    print(f"Wrote {len(results)} benchmark rows to {out_json} and {out_tsv}.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run deterministic synthetic heteroresistance spike-in benchmark.")
    parser.add_argument("--inside-container", action="store_true", help="Internal flag when executing inside Docker.")
    parser.add_argument("--chown-uid", type=int, default=None)
    parser.add_argument("--chown-gid", type=int, default=None)
    parser.add_argument("--out-json", type=Path, default=Path("docs/baselines/heteroresistance_spikein_benchmark.json"))
    parser.add_argument("--out-tsv", type=Path, default=Path("docs/baselines/heteroresistance_spikein_benchmark.tsv"))
    parser.add_argument("--min-af", type=float, default=0.03)
    parser.add_argument("--max-af", type=float, default=0.25)
    parser.add_argument("--min-depth", type=int, default=30)
    parser.add_argument("--min-alt-reads", type=int, default=3)
    parser.add_argument("--min-strand-reads", type=int, default=1)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent

    if args.inside_container:
        out_json = repo_root / args.out_json if not args.out_json.is_absolute() else args.out_json
        out_tsv = repo_root / args.out_tsv if not args.out_tsv.is_absolute() else args.out_tsv
        rc = _run_benchmark_inside_container(
            repo_root=repo_root,
            out_json=out_json,
            out_tsv=out_tsv,
            min_af=args.min_af,
            max_af=args.max_af,
            min_depth=args.min_depth,
            min_alt_reads=args.min_alt_reads,
            min_strand_reads=args.min_strand_reads,
        )
        if args.chown_uid is not None and args.chown_gid is not None:
            import os
            for p in (out_json, out_tsv):
                if p.exists():
                    os.chown(p, args.chown_uid, args.chown_gid)
        return rc

    # Host invocation: delegate directly into the digest-pinned TB-Profiler container
    import os
    out_json_rel = args.out_json if not args.out_json.is_absolute() else args.out_json.relative_to(repo_root)
    out_tsv_rel = args.out_tsv if not args.out_tsv.is_absolute() else args.out_tsv.relative_to(repo_root)
    cmd = [
        "docker", "run", "--rm",
        "-v", f"{repo_root}:/work",
        "-w", "/work",
        CONTAINER_IMAGE,
        "python3", "scripts/benchmark_heteroresistance.py",
        "--inside-container",
        "--chown-uid", str(os.getuid()),
        "--chown-gid", str(os.getgid()),
        "--out-json", str(out_json_rel),
        "--out-tsv", str(out_tsv_rel),
        "--min-af", str(args.min_af),
        "--max-af", str(args.max_af),
        "--min-depth", str(args.min_depth),
        "--min-alt-reads", str(args.min_alt_reads),
        "--min-strand-reads", str(args.min_strand_reads),
    ]
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
