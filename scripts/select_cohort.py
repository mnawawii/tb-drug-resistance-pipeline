#!/usr/bin/env python3
"""
Reproducibly select a stratified 30-sample Mycobacterium tuberculosis cohort
from the public CRyPTIC Consortium compendium and verify paired-end Illumina
FASTQ URLs, MD5 checksums, and file sizes via the ENA Portal API.

Research use only — not a diagnostic tool.
Uses only the Python standard library.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import re
import sys
import urllib.error
import urllib.parse
import urllib.request


SEED = 2026
CRYPTIC_TABLE_URL = (
    "https://ftp.ebi.ac.uk/pub/databases/cryptic/release_june2022/reuse/"
    "CRyPTIC_reuse_table_20240917.csv"
)
CRYPTIC_README_URL = (
    "https://ftp.ebi.ac.uk/pub/databases/cryptic/release_june2022/reuse/README"
)
ENA_FILEREPORT_URL = "https://www.ebi.ac.uk/ena/portal/api/filereport"

H37RV_LENGTH_BP = 4_411_532

CORE_DRUGS = ("RIF", "INH", "EMB", "LEV", "MXF")
EXTRA_EVAL_DRUGS = ("AMI",)
XDR_DEFINING_DRUGS = ("BDQ", "LZD")
ALL_RECORDED_DRUGS = (
    ("RIF", "rifampicin"),
    ("INH", "isoniazid"),
    ("EMB", "ethambutol"),
    ("LEV", "levofloxacin"),
    ("MXF", "moxifloxacin"),
    ("AMI", "amikacin"),
    ("BDQ", "bedaquiline"),
    ("LZD", "linezolid"),
)

# Stratified 30-sample cohort targets (WHO 2021 definitions)
STRATUM_TARGETS = {
    "Susceptible": 8,
    "RR-TB": 5,
    "MDR-TB": 9,
    "pre-XDR-TB": 6,
    "XDR-TB": 2,
}

# Compressed paired FASTQ size window (bytes): ensures adequate depth (~30x+)
# while keeping total cohort download practical and reproducible.
MIN_PAIRED_BYTES = 40 * 1024 * 1024     # 40 MB
MAX_PAIRED_BYTES = 350 * 1024 * 1024    # 350 MB
MIN_RAW_COVERAGE = 30.0                 # nominal base_count / H37Rv length


def extract_site(uniqueid: str) -> str:
    match = re.search(r"(site\.\d+)", uniqueid)
    return match.group(1) if match else "unknown"


def is_high_sr(row: dict[str, str], drug: str) -> bool:
    return (
        row.get(f"{drug}_PHENOTYPE_QUALITY") == "HIGH"
        and row.get(f"{drug}_BINARY_PHENOTYPE") in ("S", "R")
    )


def classify_who_2021(row: dict[str, str]) -> str | None:
    """Classify an isolate into WHO 2021 resistance strata using HIGH-quality pDST."""
    for d in CORE_DRUGS + EXTRA_EVAL_DRUGS:
        if not is_high_sr(row, d):
            return None

    rif = row["RIF_BINARY_PHENOTYPE"]
    inh = row["INH_BINARY_PHENOTYPE"]
    emb = row["EMB_BINARY_PHENOTYPE"]
    lev = row["LEV_BINARY_PHENOTYPE"]
    mxf = row["MXF_BINARY_PHENOTYPE"]
    ami = row["AMI_BINARY_PHENOTYPE"]

    fq_r = lev == "R" or mxf == "R"
    bdq_hq = is_high_sr(row, "BDQ")
    lzd_hq = is_high_sr(row, "LZD")
    bdq_r = bdq_hq and row["BDQ_BINARY_PHENOTYPE"] == "R"
    lzd_r = lzd_hq and row["LZD_BINARY_PHENOTYPE"] == "R"
    bdq_s = bdq_hq and row["BDQ_BINARY_PHENOTYPE"] == "S"
    lzd_s = lzd_hq and row["LZD_BINARY_PHENOTYPE"] == "S"

    if rif == "S" and inh == "S" and emb == "S" and not fq_r and ami == "S":
        if not (bdq_r or lzd_r):
            return "Susceptible"
        return None
    if rif == "R" and inh == "S" and not fq_r:
        return "RR-TB"
    if rif == "R" and inh == "R" and not fq_r:
        return "MDR-TB"
    if rif == "R" and fq_r and (bdq_r or lzd_r):
        return "XDR-TB"
    if rif == "R" and fq_r and bdq_s and lzd_s:
        return "pre-XDR-TB"
    return None


def query_ena_run(run_accession: str) -> dict[str, str] | None:
    params = urllib.parse.urlencode(
        {
            "accession": run_accession,
            "result": "read_run",
            "fields": (
                "run_accession,sample_accession,instrument_platform,"
                "instrument_model,library_layout,read_count,base_count,"
                "fastq_bytes,fastq_md5,fastq_ftp"
            ),
            "format": "tsv",
        }
    )
    url = f"{ENA_FILEREPORT_URL}?{params}"
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            text = resp.read().decode("utf-8").strip()
    except (urllib.error.URLError, TimeoutError):
        return None

    lines = text.splitlines()
    if len(lines) < 2:
        return None
    headers = lines[0].split("\t")
    values = lines[1].split("\t")
    if len(values) != len(headers):
        return None
    return dict(zip(headers, values))


def parse_paired_ena(meta: dict[str, str]) -> dict[str, object] | None:
    if meta.get("instrument_platform") != "ILLUMINA":
        return None
    if meta.get("library_layout") != "PAIRED":
        return None

    ftps = [x for x in (meta.get("fastq_ftp") or "").split(";") if x]
    md5s = [x for x in (meta.get("fastq_md5") or "").split(";") if x]
    sizes = [x for x in (meta.get("fastq_bytes") or "").split(";") if x]

    # Require clean paired _1.fastq.gz and _2.fastq.gz files
    if len(ftps) != 2 or len(md5s) != 2 or len(sizes) != 2:
        return None
    if not (ftps[0].endswith("_1.fastq.gz") and ftps[1].endswith("_2.fastq.gz")):
        return None

    try:
        b1, b2 = int(sizes[0]), int(sizes[1])
        base_count = int(meta.get("base_count") or 0)
        read_count = int(meta.get("read_count") or 0)
    except ValueError:
        return None

    total_bytes = b1 + b2
    raw_cov = base_count / H37RV_LENGTH_BP if base_count > 0 else 0.0
    if not (MIN_PAIRED_BYTES <= total_bytes <= MAX_PAIRED_BYTES):
        return None
    if raw_cov < MIN_RAW_COVERAGE:
        return None

    return {
        "ena_sample_api": meta.get("sample_accession", ""),
        "instrument_model": meta.get("instrument_model", ""),
        "read_count": read_count,
        "base_count": base_count,
        "raw_coverage": round(raw_cov, 1),
        "fastq_1_url": f"https://{ftps[0]}",
        "fastq_2_url": f"https://{ftps[1]}",
        "fastq_1_md5": md5s[0],
        "fastq_2_md5": md5s[1],
        "fastq_1_bytes": b1,
        "fastq_2_bytes": b2,
        "total_bytes": total_bytes,
    }


def interleave_by_site(
    rows: list[dict[str, str]], rng: random.Random
) -> list[dict[str, str]]:
    """Deterministically shuffle within sites and round-robin across sites for geographic diversity."""
    by_site: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in sorted(rows, key=lambda r: r["ENA_RUN"]):
        by_site[extract_site(row["UNIQUEID"])].append(row)

    sites = sorted(by_site.keys())
    rng.shuffle(sites)
    for site in sites:
        rng.shuffle(by_site[site])

    ordered: list[dict[str, str]] = []
    idx = 0
    while True:
        added = False
        for site in sites:
            if idx < len(by_site[site]):
                ordered.append(by_site[site][idx])
                added = True
        if not added:
            break
        idx += 1
    return ordered


def ensure_cryptic_table(cache_path: Path) -> Path:
    if cache_path.is_file() and cache_path.stat().st_size > 1_000_000:
        return cache_path
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading CRyPTIC table from {CRYPTIC_TABLE_URL} ...")
    urllib.request.urlretrieve(CRYPTIC_TABLE_URL, cache_path)
    return cache_path


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    cache_path = repo_root / "data_cache" / "CRyPTIC_reuse_table_20240917.csv"
    ensure_cryptic_table(cache_path)

    strata_pool: dict[str, list[dict[str, str]]] = defaultdict(list)
    total_rows = 0
    with cache_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            total_rows += 1
            run = (row.get("ENA_RUN") or "").strip()
            if not run or run == "None" or "," in run or ";" in run:
                continue
            cls = classify_who_2021(row)
            if cls in STRATUM_TARGETS:
                strata_pool[cls].append(row)

    print(f"Parsed {total_rows:,} CRyPTIC isolates. Eligible HIGH-quality pools:")
    for cls, target in STRATUM_TARGETS.items():
        print(f"  {cls:12s}: {len(strata_pool[cls]):4d} eligible (target: {target})")

    rng = random.Random(SEED)
    selected: list[tuple[str, dict[str, str], dict[str, object]]] = []

    for cls, target in STRATUM_TARGETS.items():
        candidates = interleave_by_site(strata_pool[cls], rng)
        picked = 0
        checked = 0
        for row in candidates:
            if picked >= target:
                break
            checked += 1
            meta = query_ena_run(row["ENA_RUN"])
            if not meta:
                continue
            parsed = parse_paired_ena(meta)
            if not parsed:
                continue
            selected.append((cls, row, parsed))
            picked += 1
            print(
                f"  [{cls:10s}] {picked}/{target}: {row['ENA_RUN']} "
                f"({extract_site(row['UNIQUEID'])}, "
                f"{parsed['total_bytes'] / (1024**2):.1f} MB, "
                f"~{parsed['raw_coverage']}x, {parsed['instrument_model']})"
            )
        if picked < target:
            sys.exit(
                f"ERROR: Only found {picked}/{target} ENA-verified runs for stratum '{cls}' "
                f"after checking {checked} candidates."
            )

    # Sort deterministically by stratum order then ENA_RUN
    stratum_order = {k: i for i, k in enumerate(STRATUM_TARGETS.keys())}
    selected.sort(key=lambda item: (stratum_order[item[0]], item[1]["ENA_RUN"]))

    samplesheet_path = repo_root / "samplesheet.csv"
    phenotypes_path = repo_root / "phenotypes.csv"
    provenance_path = repo_root / "data" / "provenance.json"
    provenance_path.parent.mkdir(parents=True, exist_ok=True)

    with samplesheet_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(
            [
                "sample_id",
                "ena_run",
                "ena_sample",
                "cryptic_uniqueid",
                "resistance_class",
                "fastq_1_url",
                "fastq_2_url",
                "fastq_1_md5",
                "fastq_2_md5",
                "fastq_1_bytes",
                "fastq_2_bytes",
            ]
        )
        for cls, row, ena in selected:
            writer.writerow(
                [
                    row["ENA_RUN"],
                    row["ENA_RUN"],
                    row["ENA_SAMPLE"],
                    row["UNIQUEID"],
                    cls,
                    ena["fastq_1_url"],
                    ena["fastq_2_url"],
                    ena["fastq_1_md5"],
                    ena["fastq_2_md5"],
                    ena["fastq_1_bytes"],
                    ena["fastq_2_bytes"],
                ]
            )

    with phenotypes_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        header = [
            "sample_id",
            "ena_run",
            "ena_sample",
            "cryptic_uniqueid",
            "site",
            "resistance_class",
        ]
        for _, drug_name in ALL_RECORDED_DRUGS:
            header.append(drug_name)
        for _, drug_name in ALL_RECORDED_DRUGS:
            header.append(f"{drug_name}_mic")
        for _, drug_name in ALL_RECORDED_DRUGS:
            header.append(f"{drug_name}_quality")
        writer.writerow(header)

        for cls, row, _ena in selected:
            out_row = [
                row["ENA_RUN"],
                row["ENA_RUN"],
                row["ENA_SAMPLE"],
                row["UNIQUEID"],
                extract_site(row["UNIQUEID"]),
                cls,
            ]
            for code, _ in ALL_RECORDED_DRUGS:
                out_row.append(row.get(f"{code}_BINARY_PHENOTYPE", "NA"))
            for code, _ in ALL_RECORDED_DRUGS:
                out_row.append(row.get(f"{code}_MIC", "NA"))
            for code, _ in ALL_RECORDED_DRUGS:
                out_row.append(row.get(f"{code}_PHENOTYPE_QUALITY", "NA"))
            writer.writerow(out_row)

    total_bytes = sum(int(ena["total_bytes"]) for _, _, ena in selected)
    total_gb = total_bytes / (1024**3)
    site_counts = Counter(extract_site(row["UNIQUEID"]) for _, row, _ in selected)
    drug_summary = {}
    for code, name in ALL_RECORDED_DRUGS:
        vals = Counter(
            row.get(f"{code}_BINARY_PHENOTYPE", "NA") for _, row, _ in selected
        )
        quals = Counter(
            row.get(f"{code}_PHENOTYPE_QUALITY", "NA") for _, row, _ in selected
        )
        drug_summary[name] = {
            "code": code,
            "R": vals.get("R", 0),
            "S": vals.get("S", 0),
            "I": vals.get("I", 0),
            "NA": vals.get("NA", 0),
            "HIGH_quality": quals.get("HIGH", 0),
        }

    provenance = {
        "access_date_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "disclaimer": "Research project only — not a clinical diagnostic tool.",
        "sources": {
            "cryptic_compendium_paper": {
                "citation": "The CRyPTIC Consortium (2022). A data compendium associating the genomes of 12,289 Mycobacterium tuberculosis isolates with quantitative resistance phenotypes to 13 antibiotics. PLoS Biology 20(8): e3001721.",
                "doi": "10.1371/journal.pbio.3001721",
                "url": "https://journals.plos.org/plosbiology/article?id=10.1371/journal.pbio.3001721",
            },
            "cryptic_reuse_table_url": CRYPTIC_TABLE_URL,
            "cryptic_readme_url": CRYPTIC_README_URL,
            "ena_portal_api_url": ENA_FILEREPORT_URL,
        },
        "selection_parameters": {
            "random_seed": SEED,
            "core_drugs": list(CORE_DRUGS),
            "additional_evaluated_drugs": list(EXTRA_EVAL_DRUGS),
            "xdr_defining_drugs": list(XDR_DEFINING_DRUGS),
            "required_phenotype_quality": "HIGH",
            "min_paired_fastq_mb": MIN_PAIRED_BYTES // (1024**2),
            "max_paired_fastq_mb": MAX_PAIRED_BYTES // (1024**2),
            "min_nominal_raw_coverage_x": MIN_RAW_COVERAGE,
            "stratum_targets": STRATUM_TARGETS,
        },
        "cohort_summary": {
            "total_samples": len(selected),
            "stratum_counts": dict(Counter(cls for cls, _, _ in selected)),
            "unique_cryptic_sites": len(site_counts),
            "site_counts": dict(sorted(site_counts.items())),
            "drug_phenotype_counts": drug_summary,
            "total_fastq_bytes": total_bytes,
            "total_fastq_gb": round(total_gb, 2),
            "mean_sample_mb": round((total_bytes / len(selected)) / (1024**2), 1),
            "min_sample_mb": round(
                min(int(ena["total_bytes"]) for _, _, ena in selected) / (1024**2), 1
            ),
            "max_sample_mb": round(
                max(int(ena["total_bytes"]) for _, _, ena in selected) / (1024**2), 1
            ),
        },
    }

    with provenance_path.open("w", encoding="utf-8") as fh:
        json.dump(provenance, fh, indent=2)
        fh.write("\n")

    print("\n=== Cohort Selection Complete ===")
    print(f"Samples selected : {len(selected)}")
    print(f"Unique CRyPTIC sites: {len(site_counts)}")
    print(f"Total FASTQ size : {total_gb:.2f} GB ({total_bytes:,} bytes)")
    print(f"Written          : {samplesheet_path}, {phenotypes_path}, {provenance_path}")


if __name__ == "__main__":
    main()
