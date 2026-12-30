# tb-drug-resistance-pipeline

[![CI - TB Drug Resistance Pipeline](https://github.com/mnawawii/tb-drug-resistance-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/mnawawii/tb-drug-resistance-pipeline/actions/workflows/ci.yml)
[![Desktop UI - TB-Guard](https://img.shields.io/badge/TB--Guard%20Desktop%20UI-Under%20Development%20(Beta)-d97706)](#desktop-application-tb-guard--under-active-development)

> **Research Use Only:** This repository is a bioinformatics research and portfolio project built exclusively on public sequencing and phenotypic datasets. It is **not** a validated clinical diagnostic tool and must **not** be used for patient diagnosis or treatment decisions.

## Biological Question

Can a fully containerized, version-pinned whole-genome sequencing (WGS) workflow accurately predict *Mycobacterium tuberculosis* drug resistance across first- and second-line antitubercular drugs compared with quantitative broth microdilution phenotypic drug susceptibility testing (pDST) — and what biological or technical mechanisms plausibly explain remaining genotype–phenotype discordances?

This pipeline processes paired-end Illumina WGS reads from the public **CRyPTIC Consortium** compendium (`n = 30` stratified isolates across 8 global sites) using **Nextflow (DSL2)**, **Docker (BioContainers)**, and **TB-Profiler `7.0.1`** with the pinned **`who_v3`** resistance catalogue (`commit 618cf0ff`), then benchmarks genotypic calls against `HIGH`-quality CRyPTIC pDST across six antibiotics (**rifampicin, isoniazid, ethambutol, levofloxacin, moxifloxacin, and amikacin**). It forms the analytical core of the [**Connected TB Genomics Portfolio**](https://github.com/mnawawii/portfolio/blob/main/docs/SERIES_OVERVIEW.md), consuming **Samplesheet v1 CSVs** from `lims-simulation`, reusing pinned modules from `nf-variant-calling v2.0.0`, and emitting **Results Manifest v1 JSON** consumed by manifest-only reports, the LIMS simulation, and the static portfolio dashboard.

> **One-command quick start (synthetic H37Rv CI smoke test):** `nextflow run main.nf -profile test,docker`
>
> **Zero-CLI Desktop App (`desktop-app/` — Under Active Development / Beta):** Prefer a graphical interface? **TB-Guard** provides a cross-platform desktop workbench (English default, switchable to Bahasa Indonesia) for Linux (`.rpm`, `.AppImage`, `.deb`), macOS (`.dmg`), and Windows (`.exe` + automatic WSL2 bridge) with guided FASTQ pairing, WGS & tNGS (Deeplex/Amplicon) modes, 13-drug WHO v3 matrix, Wilson 95% CI & Core-SNP visualizations, and monochrome A4 print-to-PDF reports. See the [Desktop Application preview below](#desktop-application-tb-guard--under-active-development) or [`desktop-app/README.md`](desktop-app/README.md).

## Desktop Application (TB-Guard — Under Active Development)

> [!WARNING]
> **Under Active Development (Beta / Work in Progress):** The `desktop-app/` graphical workbench (**TB-Guard**) is currently in active development. Features, layouts, and packaging (Linux `.rpm`/`.AppImage`/`.deb`, macOS `.dmg`, Windows `.exe` + WSL2) are still evolving and being tested on real WGS and tNGS (Deeplex Myc-TB) cohorts. **Research Use Only — not for clinical diagnosis.**

TB-Guard wraps this Nextflow DSL2 pipeline in a local zero-CLI desktop application (English default, switchable to Bahasa Indonesia) covering onboarding & automated tool setup, local FASTQ folder pairing, WGS & tNGS (`tngs_amplicon`) modes, live Nextflow run monitoring, a full **13-drug WHO v3** susceptibility matrix (`RIF, INH, EMB, PZA, LEV, MXF, BDQ, LZD, CFZ, DLM, AMI, STM, ETH`), Wilson 95% CI & Core-SNP phylogeny visualizations, and monochrome A4 print-to-PDF reports.

| Welcome & Environment Readiness | New Analysis (Split-Pane Setup) |
| :---: | :---: |
| ![TB-Guard Welcome Screen](desktop-app/docs/screenshots/01-welcome.png) | ![TB-Guard New Analysis](desktop-app/docs/screenshots/02-new-analysis.png) |

| Cohort Results & Sample Inspector | Validation (Wilson 95% CI) & Core-SNP Tree |
| :---: | :---: |
| ![TB-Guard Results Matrix](desktop-app/docs/screenshots/03-results-matrix.png) | ![TB-Guard Validation & Phylogeny](desktop-app/docs/screenshots/04-validation-phylogeny.png) |

<p align="center">
  <img src="desktop-app/docs/screenshots/05-report-a4-sample.png" alt="TB-Guard Monochrome A4 Sample Report" width="460" />
</p>

See [`desktop-app/README.md`](desktop-app/README.md) for local build and multi-OS packaging instructions.

## Workflow Architecture & Shared Modules

Core preprocessing, validation, and QC aggregation modules (`VALIDATE_SAMPLESHEET`, `PREPROCESS_QC` [`FASTQC`, `FASTP`], and `MULTIQC`, plus `BWA_ALIGN`/`BCFTOOLS_CALL`) are **reused at a pinned version** from [`nf-variant-calling`](https://github.com/mnawawii/nf-variant-calling) (`v2.0.0`, commit `5d3b64e3ccb0`), verified byte-for-byte in CI via [`modules/nf-variant-calling/MODULES_LOCK.json`](modules/nf-variant-calling/MODULES_LOCK.json) and [`scripts/sync_shared_modules.py`](scripts/sync_shared_modules.py).

```mermaid
flowchart LR
    subgraph SHARED["Shared Modules (nf-variant-calling v2.0.0 · SHA-256 locked)"]
        VS["VALIDATE_SAMPLESHEET<br/>(Samplesheet v1 + Pseudonymous IDs)"]
        FQC["FASTQC<br/>(0.13.0)"]
        FP["FASTP<br/>(Q20 & adapter trim)"]
        MQC["MULTIQC<br/>(Aggregated QC)"]
    end

    SS["samplesheet.v1.csv<br/>(Local paths or ENA URLs + MD5)"] --> VS
    VS -->|"Remote URIs"| DL["DOWNLOAD_ENA<br/>(wget + MD5 check)"]
    VS -->|"Local FASTQs"| FQC
    VS -->|"Local FASTQs"| FP
    TEST["-profile test<br/>(H37Rv rpoB S450L)"] -.-> GEN["GENERATE_TEST_READS<br/>(synthetic PE150)"]
    DL --> FQC
    DL --> FP
    GEN -.-> FQC
    GEN -.-> FP
    FP --> QCG["QC_GATE<br/>(H37Rv BWA/samtools depth +<br/>Kraken2 contamination + PASS/WARN/FAIL)"]
    QCG -->|"PASS / WARN"| TBP["TBPROFILER_PROFILE<br/>(TB-Profiler 7.0.1 + who_v3<br/>retains BAM/BAI & VCF.gz/TBI)"]
    QCG -->|"FAIL bypasses interpretation"| MAN["BUILD_MANIFESTS<br/>(Per-sample & batch Results Manifest v1<br/>+ in-pipeline schema validation)"]
    TBP -->|"VCF + JSON"| INT["INTERPRET_RESISTANCE<br/>(Independent WHO v3 VCF re-annotation<br/>+ side-by-side TB-Profiler comparison)"]
    TBP -->|"BAM + JSON"| HET["DETECT_HETERORESISTANCE<br/>(FreeBayes pooled-continuous 3%–25% AF<br/>exploratory flags; S/R calls unchanged)"]
    TBP -->|"Retained BAMs"| PHY["PHYLOGENY_CLUSTERING<br/>(Masked core-SNP + IQ-TREE 3.1.4<br/>+ 5/12-SNP single-linkage clusters)"]
    TBP --> COL["TBPROFILER_COLLATE<br/>(Cohort matrix)"]
    TBP --> MAN
    HET --> MAN
    PHY --> MAN
    MAN --> HREP["GENERATE_REPORTS<br/>(Manifest-only sample & batch<br/>WCAG-AA print-to-PDF HTML)"]
    PHY --> PLT["PLOT_PHYLOGENY<br/>(Annotated tree & SNP heatmap SVGs)"]
    MAN --> PLT
    FQC --> MQC
    FP --> MQC
    QCG --> MQC
    TBP --> MQC
    MAN --> VAL["VALIDATE_PDST / run_validation_and_figures.py<br/>(Wilson 95% CIs, U-call sensitivity & Discordances)"]
    PH["phenotypes.csv (--pdst_file)<br/>(CRyPTIC HIGH pDST)"] --> VAL
    VAL --> REP["generate_report.py<br/>(HTML Report + Reproducible SVG Figures)"]
```

## Shared Data Contracts

Canonical v1 contracts (Samplesheet v1, Per-Sample & Batch Results Manifest v1, and Drug & Variant Vocabulary v1) live in [`docs/contracts/`](docs/contracts/README.md). Every pipeline run emits validated JSON manifests under `results/manifests/samples/<sample_id>.manifest.v1.json` and `results/manifests/batch_<batch_id>.manifest.v1.json` (failing the run if any manifest violates the schema).

## Pinned Containers & Database

| Component | Version / Pin | Digest-Pinned Container / Source |
| :--- | :--- | :--- |
| FastQC *(shared)* | `0.13.0` | `quay.io/biocontainers/fastqc:0.13.0--hdfd78af_0@sha256:edb831dc...` |
| fastp *(shared)* | `1.4.0` | `quay.io/biocontainers/fastp:1.4.0--h43da1c4_0@sha256:7dcc9e12...` |
| Kraken2 | `2.17.2` | `quay.io/biocontainers/kraken2:2.17.2--pl5321h3be2455_0@sha256:db5d772d...` |
| TB-Profiler | `7.0.1` | `quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659a...` |
| TB-Profiler Resistance DB | `who_v3` (commit `618cf0ff`, `2026-03-11`) | Bundled inside `tb-profiler:7.0.1--pyhdfd78af_0`, programmatically asserted at runtime |
| IQ-TREE | `3.1.4` | `quay.io/biocontainers/iqtree:3.1.4--h8471819_0@sha256:6e5792be...` |
| MultiQC *(shared)* | `1.35` | `quay.io/biocontainers/multiqc:1.35--pyhdfd78af_2@sha256:ceace1ca...` |
| Shared Modules | `nf-variant-calling v2.0.0` (`5d3b64e3ccb0`) | `modules/nf-variant-calling/MODULES_LOCK.json` |

### Formal WGS Quality Control Gate (`nextflow.config`)

The pre-interpretation `QC_GATE` subworkflow evaluates every sample into **`PASS`**, **`WARN`** (flagged, continues to interpretation), or **`FAIL`** (blocks TB-Profiler interpretation while retaining the sample in the batch manifest):

- **`min_mean_depth = 30.0` (`warn_mean_depth = 40.0`)**: Minimum median genome/target depth (×) required for reliable SNP/indel calling and heteroresistance sensitivity.
- **`min_pct_mapped = 90.0` (`warn_pct_mapped = 95.0`)**: Minimum percentage of trimmed reads mapped to H37Rv.
- **`min_genome_cov_10x = 95.0` (`warn_genome_cov_10x = 97.0`)**: Minimum percentage of the 4.41 Mb H37Rv genome covered at ≥ 10× depth, guarding against GC-bias locus dropout.
- **`max_contamination_pct = 5.0` (`warn_contamination_pct = 2.0`)**: Maximum percentage of non-MTBC reads classified by Kraken2. Fetch a local Standard-8 database with `bash scripts/fetch_kraken2_db.sh` and pass `--kraken2_db <dir>` (in `-profile test`, a tiny deterministic MTB+decoy database is built on the fly inside `work/`).

## Quickstart

### Prerequisites
- **Nextflow** `>= 22.10.0` (CI pinned to `26.10.9`, Java 21)
- **Docker** or **Singularity**
- **nf-test** `0.9.5` (for Nextflow module/pipeline tests)
- **Python 3.10+** (standard library only — zero external Python dependencies)

### 1. Clone, Check Contracts/Shared Modules & Run Fast CI Smoke Test (`-profile test,docker`)

Synthesizes targeted H37Rv paired-end reads containing a planted canonical `rpoB p.Ser450Leu` mutation inside `work/` (no FASTQ files are stored in Git), runs all pipeline stages, and finishes in ~1–2 minutes:

```bash
git clone https://github.com/mnawawii/tb-drug-resistance-pipeline.git
cd tb-drug-resistance-pipeline
python3 scripts/sync_shared_modules.py --check
python3 docs/contracts/validate_contracts.py self-check
python3 -m unittest discover -s tests -v
nextflow run main.nf --help
nf-test test --profile docker
nextflow run main.nf -profile test,docker
```

All CLI parameters are documented in [`nextflow_schema.json`](nextflow_schema.json).

### 2. Run on the Public 30-Sample CRyPTIC Cohort (Samplesheet v1)

Test one real ENA isolate first, then run all 30 isolates using `-resume` (accepts both local FASTQs and ENA URLs via [`samplesheet.v1.csv`](samplesheet.v1.csv)):

```bash
# Process 1 isolate first (verifies ENA download, MD5 check, and full WGS profiling)
nextflow run main.nf -profile docker --limit 1

# Run full 30-isolate cohort reusing cached tasks (~7.52 GB ENA FASTQ download)
nextflow run main.nf -profile docker -resume
```

### 3. Independent Resistance Interpretation & One-Command pDST Validation

Each QC-passing sample retains its coordinate-sorted BAM/BAI (`results/aligned/`) and bgzipped/tabix-indexed VCF (`results/variants/`). The `INTERPRET_RESISTANCE` step (`scripts/reannotate_vcf_who.py`) independently translates raw VCF coordinates against the pinned H37Rv FASTA/GFF and `who_v3/mutations.json` (recording the catalogue SHA-256) and emits a side-by-side comparison against TB-Profiler (`results/interpretation/<sample_id>.interpretation_comparison.{tsv,json}`).

You can run pDST validation either **inside Nextflow** (pass `--pdst_file phenotypes.csv`) or **standalone in one command** from a batch Results Manifest v1 (or verify baseline reproducibility and SVG figure byte-parity):

```bash
# Verify committed 30-isolate CRyPTIC baseline (155/174 concordance, 19 discordant pairs) & SVG figure parity
python3 scripts/run_validation_and_figures.py --verify-baseline

# Run manifest-driven validation + reproducible SVG figures & HTML report in one command
python3 scripts/run_validation_and_figures.py \
  --batch-manifest results/manifests/batch_BATCH-DEFAULT.manifest.v1.json \
  --pdst-file phenotypes.csv \
  --outdir results/validation_report
```

See [`docs/validation_methodology.md`](docs/validation_methodology.md) for the calling/interpretation boundary, ternary `U` (WHO Group 3) sensitivity policy, and statistical limitations.

### 4. Exploratory Heteroresistance Screening & Detection-Limit Benchmark

`DETECT_HETERORESISTANCE` (`freebayes --pooled-continuous` over `who_v3/genes.bed` + `scripts/detect_heteroresistance.py`) screens QC-passing BAMs for WHO Group 1/2 resistance variants in the configurable minority window (`3% ≤ AF < 25%`, `depth ≥ 30×`, `alt ≥ 3`, `SAF ≥ 1` & `SAR ≥ 1`) and populates `heteroresistance_flags` in Results Manifest v1 **without** altering primary `S`/`R`/`U` calls.

```bash
# Re-run the 15-condition synthetic spike-in detection-limit benchmark in Docker (0%, 2%, 5%, 9.2%, 10%, 20% AF)
python3 scripts/benchmark_heteroresistance.py

# Summarize exploratory heteroresistance linkage across the 19 committed CRyPTIC discordant pairs
python3 scripts/analyze_heteroresistance_discordance.py
```

See [`docs/heteroresistance_methodology.md`](docs/heteroresistance_methodology.md) and [`docs/baselines/heteroresistance_spikein_benchmark.tsv`](docs/baselines/heteroresistance_spikein_benchmark.tsv) for empirical detection limits (5% AF reliably detected at `≥ 100×` depth, rejected at `50×` and on single-strand artifacts) and honest exploratory framing.

### 5. Masked Core-SNP Phylogeny & Transmission Clusters (Method Demonstration)

When `≥ 2` QC-passing samples are present, `PHYLOGENY_CLUSTERING` masks repetitive H37Rv loci (`who_v3/mask.bed`, `2,300` intervals) and canonical WHO v3 resistance loci (`who_v3/genes.bed`, `--mask_dr_genes true`), builds a pairwise core-SNP distance matrix, assigns deterministic single-linkage clusters at configurable thresholds (default `12` and `5` SNPs), infers an ML tree with digest-pinned **IQ-TREE `3.1.4`** (`-m GTR+G -fconst`), records cluster metadata in Results Manifest v1, and renders static annotated SVGs (`results/phylogeny/figures/`):

```bash
# Run the self-contained 6-isolate synthetic multi-lineage & 5/12-SNP cluster cohort in Docker
nextflow run main.nf -profile phylo_test,docker
```

> **Non-Outbreak Disclaimer:** The 30-isolate CRyPTIC cohort spans 8 global laboratories and is **not an outbreak dataset**; clusters are demonstrations of method and do not prove direct transmission. See [`docs/phylogeny_methodology.md`](docs/phylogeny_methodology.md) and synthetic demo outputs in [`docs/baselines/phylo_demo/`](docs/baselines/phylo_demo/).

### 6. Manifest-Only Sample & Batch Reports (WGS + Synthetic tNGS)

`GENERATE_REPORTS` (`scripts/generate_manifest_reports.py`) reads **only** schema-validated Results Manifest v1 JSONs and emits self-contained, WCAG 2.1 AA high-contrast, `@media print` PDF-ready HTML reports for every sample (`results/reports/samples/<sample_id>.report.html`) and the full batch (`results/reports/batch_<batch_id>.report.html`).

```bash
# Regenerate unified reports directly from a WGS or synthetic tNGS batch manifest
python3 scripts/generate_manifest_reports.py \
  --batch-manifest examples/tngs/batch_SYNTHETIC-TNGS-01.manifest.v1.json \
  --outdir examples/tngs/reports

# Run WCAG 2.1 AA contrast, semantic heading, non-color-only badge & print CSS checks
python3 scripts/check_report_accessibility.py examples/tngs/reports/batch_SYNTHETIC-TNGS-01.report.html examples/tngs/reports/samples/*.report.html

# Scan repository for accidental PII, private clinical IDs, or raw sequencing files
python3 scripts/scan_private_data.py
```

For laboratories running targeted amplicon sequencing (e.g., Deeplex Myc-TB + MiSeq i100 Plus in R Markdown), see [`docs/tngs_schema_mapping.md`](docs/tngs_schema_mapping.md) and the public synthetic R Markdown template in [`reports/tngs_rmarkdown/tb_tngs_manifest_report.Rmd`](reports/tngs_rmarkdown/tb_tngs_manifest_report.Rmd). All real clinical/RC3ID data remains strictly private.

## Public Data Sources (Accessed `2026-12-26`)

- **CRyPTIC Compendium Release Table**: `https://ftp.ebi.ac.uk/pub/databases/cryptic/release_june2022/reuse/CRyPTIC_reuse_table_20240917.csv` (12,287 isolates; [README](https://ftp.ebi.ac.uk/pub/databases/cryptic/release_june2022/reuse/README)).
- **Paired Illumina FASTQ URLs & MD5 Checksums**: Verified per run via the **ENA Portal API** (`https://www.ebi.ac.uk/ena/portal/api/filereport`).
- **Cohort Selection**: Reproducibly stratified (`scripts/select_cohort.py`, `SEED = 2026`) into **8 Susceptible**, **5 RR-TB**, **9 MDR-TB**, **6 pre-XDR-TB**, and **2 XDR-TB** isolates across **8 CRyPTIC laboratory sites**, requiring `HIGH`-quality binary `S`/`R` phenotypes across all 6 evaluated drugs. Provenance is recorded in [`data/provenance.json`](data/provenance.json).

## Validation Results (`n = 29` QC-Passing Isolates)

- **QC outcome**: **29 / 30** isolates passed all thresholds (`34×–132×` median depth, `99.28%–99.86%` mapped, `96.06%–99.54%` genome breadth ≥ 10×). **1 / 30** isolate (**`ERR2184327`**, `Susceptible`, `lineage4.3.2`) failed `LOW_GENOME_COV_10X` (`87.29%` ≥ 10× genome breadth, `63.05%` GC, `150` missing resistance positions) due to GC-bias dropout and was excluded from primary validation (`n_excluded_qc = 1`, `n_excluded_phenotype = 0`).
- **Overall concordance**: **155 / 174 (89.08%)** across all 6 drugs (`19` discordant pairs across `6` unique isolates).
- Full interactive report and figures: [`report/tb_resistance_report.html`](report/tb_resistance_report.html) and [`report/figures/`](report/figures/).

| Drug | `n` (R / S) | TP | TN | FP | FN | Sensitivity % (95% Wilson CI) | Specificity % (95% Wilson CI) | PPV % (95% Wilson CI) | NPV % (95% Wilson CI) |
| :--- | :---: | ---: | ---: | ---: | ---: | :---: | :---: | :---: | :---: |
| **Rifampicin** | 29 (22 / 7) | 21 | 5 | 2 | 1 | **95.45** (78.20–99.19) | **71.43** (35.89–91.78) | **91.30** (73.20–97.58) | **83.33** (43.65–96.99) |
| **Isoniazid** | 29 (17 / 12) | 16 | 10 | 2 | 1 | **94.12** (73.02–98.95) | **83.33** (55.20–95.30) | **88.89** (67.20–96.90) | **90.91** (62.26–98.38) |
| **Ethambutol** | 29 (16 / 13) | 14 | 12 | 1 | 2 | **87.50** (63.98–96.50) | **92.31** (66.69–98.63) | **93.33** (70.18–98.81) | **85.71** (60.06–95.99) |
| **Levofloxacin** | 29 (8 / 21) | 7 | 19 | 2 | 1 | **87.50** (52.91–97.76) | **90.48** (71.09–97.35) | **77.78** (45.26–93.68) | **95.00** (76.39–99.11) |
| **Moxifloxacin** | 29 (7 / 22) | 6 | 19 | 3 | 1 | **85.71** (48.69–97.43) | **86.36** (66.67–95.25) | **66.67** (35.42–87.94) | **95.00** (76.39–99.11) |
| **Amikacin** | 29 (6 / 23) | 4 | 22 | 1 | 2 | **66.67** (30.00–90.32) | **95.65** (79.01–99.23) | **80.00** (37.55–96.38) | **91.67** (74.15–97.68) |

### Key Discordant Case Findings (Hypotheses)
- **Pan-drug inversions (12 / 19 discordant pairs)**: `ERR4796869` (6/6 FP — phenotypically pan-susceptible yet carrying `AF = 1.00` canonical mutations across `rpoB`, `katG`, `inhA`, `embB`, `gyrA`) and `ERR4809063` (6/6 FN — phenotypically high-MIC XDR-TB yet completely wild-type at `94×` depth). *Hypothesis*: sample swap / tube mislabeling between pDST plating and WGS library prep.
- **Sub-clonal / sub-threshold heteroresistance (4 / 19 pairs)**: `ERR4813274` (`132×`) carried `rpoB p.Ser450Leu` at `19.9%` AF and `inhA c.-777C>T` at `13.0%` AF despite susceptible MICs; `ERR4813953` (mixed `lineage4.1.2.1;lineage4.3.3` infection, EMB `8.0 mg/L` R) carried canonical `embB p.Gln497Arg` at **`9.18%` AF** (`98×` depth) in `qc_fail_variants`, just below TB-Profiler's default `10%` AF threshold.
- **Borderline fluoroquinolone MICs near ECOFF (3 / 19 pairs)**: `ERR4798358` (`gyrA p.Ala90Val`, AF `1.00`, LEV `0.5 mg/L` / MXF `0.25 mg/L`) and `ERR4797695` (`gyrA p.Asp94His`, AF `1.00`, LEV `2.0 mg/L` R / MXF `1.0 mg/L` S right on the `1.0 mg/L` ECOFF).

## Limitations

1. **Small, resistance-enriched sample set (`n = 29` evaluated)**: Stratified enrichment for MDR/RR/pre-XDR/XDR isolates means **PPV and NPV do not reflect real-world clinical prevalence**, and 95% Wilson confidence intervals are wide (particularly for drugs with fewer resistant samples such as LEV, MXF, and AMI).
2. **CRyPTIC–WHO catalogue data overlap**: Public CRyPTIC Consortium isolates contributed substantially to training the WHO *M. tuberculosis* mutation catalogues (`v1`/`v2`/`v3`) embedded in TB-Profiler (`who_v3`). Sensitivity and specificity observed here may therefore be optimistic relative to an independent prospective clinical cohort.
3. **Phenotypic reference & pre-analytical variability**: Binary ECOFF cutoffs compress continuous MIC distributions, creating expected discordance for low-level resistance variants straddling the ECOFF, while rare culture–WGS sample swaps can disproportionately impact small-cohort summary metrics.
4. **Ternary `U`-call handling & catalogue version dependence**: Primary binary 2×2 tables follow WHO convention by mapping WHO Group 3 (`U`, uncertain significance) calls to predicted `S` (`sensitivity_analysis_u_excluded` reports metrics excluding `U` calls). Re-running under a different catalogue release (e.g., WHO v2 vs v3) changes drug-grade assignments; see [`docs/validation_methodology.md`](docs/validation_methodology.md).

## Citations

1. The CRyPTIC Consortium (2022). *A data compendium associating the genomes of 12,289 Mycobacterium tuberculosis isolates with quantitative resistance phenotypes to 13 antibiotics*. **PLoS Biology**, 20(8): e3001721. https://doi.org/10.1371/journal.pbio.3001721
2. The CRyPTIC Consortium (2022). *Epidemiological cutoff values for a 96-well broth microdilution plate for high-throughput research antibiotic susceptibility testing of M. tuberculosis*. **European Respiratory Journal**, 60: 2200239. https://doi.org/10.1183/13993003.00239-2022
3. World Health Organization (2026). *Catalogue of mutations in Mycobacterium tuberculosis complex and their association with drug resistance, 3rd ed.* https://www.who.int/publications/i/item/9789240124653 (2nd ed., 2023, ISBN 978-92-4-008241-0: https://www.who.int/publications/i/item/9789240082410)
4. Phelan JE, O'Sullivan DM, Machado D, et al. (2019). *Integrating informatics tools and portable sequencing technology for rapid detection of resistance to anti-tuberculous drugs*. **Genome Medicine**, 11(1): 41. https://pmc.ncbi.nlm.nih.gov/articles/PMC6591855/
5. Di Tommaso P, Chatzou M, Floden EW, Barja PP, Palumbo E, Notredame C (2017). *Nextflow enables reproducible computational workflows*. **Nature Biotechnology**, 35(4): 316–319. https://doi.org/10.1038/nbt.3820
6. Wilson EB (1927). *Probable inference, the law of succession, and statistical inference*. **Journal of the American Statistical Association**, 22(158): 209–212. https://doi.org/10.1080/01621459.1927.10502953

## Software Citation & License

- **Citation:** Machine-readable metadata is provided in [`CITATION.cff`](CITATION.cff).
- **License:** Released under the [MIT License](LICENSE).
