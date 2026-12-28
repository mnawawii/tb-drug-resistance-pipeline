# Baseline Record — `tb-drug-resistance-pipeline` (`v1.0.0`, pre-Phase 2)

> **Research Use Only:** Recorded exclusively from committed public CRyPTIC Consortium validation outputs and saved GitHub Actions CI logs. Not a clinical diagnostic tool.

**Recorded on (UTC):** 2026-12-27  
**Baseline `main` commit:** `022b9d4ca201f8704b49ab0440b834b3d4091d1a`  
**Source:** Saved repository outputs (`report/tables/*`, `data/provenance.json`) and GitHub Actions CI run `51964692052` (no re-download of the 7.52 GB CRyPTIC FASTQ cohort performed in Phase 1).

---

## 1. Saved CI Smoke Test Baseline

- **Workflow:** `CI - TB Drug Resistance Pipeline` (`.github/workflows/ci.yml`)
- **Run ID:** `51964692052` (`2026-12-26T14:58:45Z`, conclusion: `success`, total job duration: `1m 57s`)
- **Nextflow version observed in CI:** `26.10.9 build 15737` (Java 21 Temurin)
- **Unit tests (`python3 -m unittest discover -s tests -v`):** `Ran 9 tests in 0.000s — OK` (re-verified locally on 2026-12-27: `Ran 9 tests in 0.001s — OK`)
- **Synthetic Nextflow test (`nextflow run main.nf -profile test,docker`):**
  - Duration: `1m 28s`, Succeeded tasks: `7`
  - QC summary: `passed = 1`, `failed = 0`
  - Sample: `synthetic_h37rv_rpoB_S450L`
  - Resistance call: `drtype = "RR-TB"`, detected `("rpoB", "p.Ser450Leu")` in `dr_variants`
  - MultiQC report generated: `results_test/multiqc/multiqc_report.html`

---

## 2. Saved 30-Isolate Public CRyPTIC Cohort Baseline

- **Cohort provenance:** `data/provenance.json` (`SEED = 2026`, 30 paired-end Illumina isolates across 8 CRyPTIC sites, `7.52 GB` FASTQ, `who_v3` commit `618cf0ff`, TB-Profiler `7.0.1`).
- **QC thresholds:** `genome_median_depth >= 30.0x`, `pct_reads_mapped >= 90.0%`, `genome_cov_10x_pct >= 95.0%`.
- **QC outcome:** **29 / 30 PASS**, **1 / 30 FAIL**.
  - Excluded isolate: **`ERR2184327`** (`Susceptible`, `lineage4.3.2`) — `LOW_GENOME_COV_10X(<95.0%)` with `genome_cov_10x_pct = 87.29%`, `genome_median_depth = 110.0x`, `genome_mean_depth = 104.86x`, `pct_reads_mapped = 99.54%`, `gc_content_after = 63.05%`.
- **Overall primary concordance (`n = 29` QC-passing × 6 drugs):** **155 / 174 (89.08%)** (`TP = 68`, `TN = 87`, `FP = 11`, `FN = 8`).
- **All-samples sensitivity analysis (`n = 30` × 6 drugs):** **161 / 180 (89.44%)** (`TP = 68`, `TN = 93`, `FP = 11`, `FN = 8`).
- **Discordant pairs (primary):** **19** pairs across **6** unique isolates (`ERR4796869`, `ERR4797695`, `ERR4798358`, `ERR4809063`, `ERR4813274`, `ERR4813953`), including sub-threshold `embB p.Gln497Arg` in `ERR4813953` (`depth = 98`, `AF = 0.0918`, `qc_fail_variants`).

### Per-Drug Validation Metrics (`report/tables/validation_metrics.tsv`)

| Drug | Code | `n` (R / S) | TP | TN | FP | FN | Sensitivity % (95% Wilson CI) | Specificity % (95% Wilson CI) | PPV % (95% Wilson CI) | NPV % (95% Wilson CI) | Accuracy % |
| :--- | :---: | :---: | ---: | ---: | ---: | ---: | :---: | :---: | :---: | :---: | ---: |
| rifampicin | RIF | 29 (22 / 7) | 21 | 5 | 2 | 1 | 95.45 (78.20–99.19) | 71.43 (35.89–91.78) | 91.30 (73.20–97.58) | 83.33 (43.65–96.99) | 89.66 |
| isoniazid | INH | 29 (17 / 12) | 16 | 10 | 2 | 1 | 94.12 (73.02–98.95) | 83.33 (55.20–95.30) | 88.89 (67.20–96.90) | 90.91 (62.26–98.38) | 89.66 |
| ethambutol | EMB | 29 (16 / 13) | 14 | 12 | 1 | 2 | 87.50 (63.98–96.50) | 92.31 (66.69–98.63) | 93.33 (70.18–98.81) | 85.71 (60.06–95.99) | 89.66 |
| levofloxacin | LEV | 29 (8 / 21) | 7 | 19 | 2 | 1 | 87.50 (52.91–97.76) | 90.48 (71.09–97.35) | 77.78 (45.26–93.68) | 95.00 (76.39–99.11) | 89.66 |
| moxifloxacin | MXF | 29 (7 / 22) | 6 | 19 | 3 | 1 | 85.71 (48.69–97.43) | 86.36 (66.67–95.25) | 66.67 (35.42–87.94) | 95.00 (76.39–99.11) | 86.21 |
| amikacin | AMI | 29 (6 / 23) | 4 | 22 | 1 | 2 | 66.67 (30.00–90.32) | 95.65 (79.01–99.23) | 80.00 (37.55–96.38) | 91.67 (74.15–97.68) | 89.66 |

---

## 3. Baseline Artifact Checksums (SHA-256)

```text
412ed89f0e6387aae0f5ecef8144dac95d9354777479ec7a19992991e0c0e933  samplesheet.csv
35c4a01e75735b4207dc2fee1461f109f7f1da1704a10ad8ec89c5a332039ffd  phenotypes.csv
367ed3719fb47175954892c27f75f5c01bacbd06a98e1c36010ff8bd660c1a8f  data/provenance.json
84869dd48554027b7e9bea82b47271adc768d063ba4e7f8120a010df92508629  report/tables/qc_summary.tsv
f1a030995d7dc63433c166970acaf5235b4d94e9eb4ea5f1f210c244832f95b5  report/tables/validation_metrics.tsv
0844e434b8a30ae67685abd213e9929bab8879456629aadcb9ff7f8b8cd97a83  report/tables/discordant_cases.tsv
e8280c5d9123ef7fc1d3130e8ead5f5ef1eead7940442671eac344c53559c88f  report/tables/validation_summary.json
5112a2b0611464b8ed1dbfa4ece0b484e89e3921451fafdb7f82ade5a7df2520  report/figures/lineage_distribution.svg
8d2c8f21c4f6669cd6dbbb80b3bcaf828a7684d72a72d8259773c6afb378343d  report/figures/performance_wilson_ci.svg
382967be0cdbf7e9cb5aa64f136ae7d0c26c9a2e72ec181b27b871eff197abc9  report/figures/qc_coverage_depth.svg
87122f853f15967ba8288f606784f28057536078d0b0261ff75aa2ac611881ae  report/figures/resistance_heatmap.svg
d0a41524734ed9490186d7ca65e1ebf79f87a6081c1f16e7897d2408d5c14e03  report/tb_resistance_report.html
```
