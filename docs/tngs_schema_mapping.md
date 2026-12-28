# Mapping Private TB tNGS Workflows (Deeplex Myc-TB / MiSeq i100 Plus) to Results Manifest v1

> **Privacy Boundary & Research Use Only:** Real clinical laboratory outputs, proprietary Deeplex Myc-TB software exports, patient identifiers, and RC3ID laboratory spreadsheets are **strictly private** and are **never** committed to any public repository. This document describes the conceptual adapter contract so a private local tNGS reporting workflow (e.g., Deeplex Myc-TB + MiSeq i100 Plus + WHO catalogue v2/v3 in R Markdown) can emit the exact same **Results Manifest v1** JSON consumed by our public WGS report generator, LIMS prototype, and dashboard.

---

## 1. Why Unify WGS and tNGS on One Contract?

Clinical and reference TB laboratories frequently operate **both** targeted amplicon NGS (`tngs_amplicon`, rapid direct-from-sputum resistance profiling at `> 500×–1,500×` depth) and whole-genome sequencing (`wgs`, comprehensive resistance + lineage + core-SNP cluster surveillance at `30×–100×` depth). By translating both upstream pipelines into **Results Manifest v1** (`docs/contracts/results_manifest.{sample,batch}.v1.schema.json`) and the shared drug vocabulary (`docs/contracts/drug_variant_vocabulary.v1.json`):

1. Sample and batch reports (`scripts/generate_manifest_reports.py` and `reports/tngs_rmarkdown/tb_tngs_manifest_report.Rmd`) present identical provenance, QC badges, WHO confidence grades, and exploratory heteroresistance sections.
2. Downstream LIMS import (Phase 8) and portfolio dashboard aggregation (Phase 9) require zero assay-specific branching.

---

## 2. Field-by-Field Mapping (Private tNGS Output → Results Manifest v1)

| Private tNGS Concept (Deeplex Myc-TB / MiSeq i100 Plus) | Results Manifest v1 Field | Transformation / Validation Rules |
| :--- | :--- | :--- |
| Pseudonymous laboratory barcode (never patient name/MRN) | `sample_id` | Must match `^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$` and contain no PII tokens. |
| Sequencing run / MiSeq i100 Plus flowcell batch | `batch_id` | Pseudonymous batch code (e.g. `RUN-YYYYMMDD-01`). |
| Assay & sequencing chemistry | `assay`, `platform` | Set `assay = "tngs_amplicon"`, `platform = "illumina"`. |
| Software & panel release versions | `pipeline_name`, `pipeline_version`, `tool_versions` | Record local adapter version, caller/web-app release version, and WHO catalogue version. |
| Reference genome (`H37Rv`) | `reference` | `name: "Mycobacterium tuberculosis H37Rv"`, `accession: "NC_000962.3"`, `length_bp: 4411532`. |
| WHO MTB Mutation Catalogue release | `catalogue` | Record `version` (`who_v2` or `who_v3`), `commit`/edition string, and `release_date`. |
| Target amplicon depth, breadth ≥10×, read mapping, Q30 | `qc.metrics` | Map amplicon-panel mean/median depth, % target loci covered ≥10× (`breadth_10x_pct`), `% mapped`, `q30_rate_pct`; set `contamination_method = "none"` if Kraken2 is not run (or `"kraken2"` if run). |
| Amplicon dropout / failed internal control | `qc.status`, `qc.reasons` | `PASS` / `WARN` / `FAIL` with standard machine-readable reasons (`LOW_MEAN_DEPTH`, `LOW_GENOME_COV_10X`, `LOW_Q30_RATE`, etc.). **`FAIL` samples must emit `resistance: []`, `lineage: null`, `dr_type: "Not_Evaluated"`.** |
| Spoligotype / phylogenetic SNP typing | `lineage` | Map to `main_lineage`, `sub_lineage`, `mixed_infection`, `supporting_lineages`. |
| Drug-by-drug susceptibility interpretation | `resistance[]` | Map every panel drug to its canonical 3-letter `drug_code` in `drug_variant_vocabulary.v1.json` (`RIF`, `INH`, `EMB`, `PZA`, `LEV`, `MXF`, `BDQ`, `LZD`, `CFZ`, `DLM`, `AMI`, `STM`, `ETH`, etc.) with `call` in `{"R", "S", "U"}` and WHO confidence grade. |
| Minority / low-AF amplicon variants (`3%–10%` AF at deep coverage) | `heteroresistance_flags[]` | Record with `source: "amplicon_minority_call"`, `allele_frequency`, `depth`, and `who_confidence_grade`. **Never silently mutate primary `S`/`R`/`U` calls.** |
| Transmission clustering | `cluster` | Set `cluster: null` (targeted amplicon panels cover too few neutral genomic sites for core-SNP transmission clustering). |

---

## 3. Public Synthetic Reference Example

A complete, schema-validated synthetic tNGS batch manifest demonstrating all four clinical edge cases (`PASS` MDR-TB, `PASS` Susceptible + `4.8%` AF `amplicon_minority_call` `gyrA p.Asp94Gly` flag at `1,240×`, `WARN` RR-TB + WHO Group 3 `U` call in `Rv0678`, and `FAIL` amplicon dropout) is committed at:

- Manifest: [`examples/tngs/batch_SYNTHETIC-TNGS-01.manifest.v1.json`](../examples/tngs/batch_SYNTHETIC-TNGS-01.manifest.v1.json)
- R Markdown template: [`reports/tngs_rmarkdown/tb_tngs_manifest_report.Rmd`](../reports/tngs_rmarkdown/tb_tngs_manifest_report.Rmd)
- Pre-rendered HTML reports (generated from the manifest alone): [`examples/tngs/reports/`](../examples/tngs/reports/)
