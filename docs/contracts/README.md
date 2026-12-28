# Shared Data Contracts (v1.0.0)

> **Research Use Only:** These schemas govern research and portfolio bioinformatics workflows using public (ENA/SRA/CRyPTIC) or synthetic data. They are not certified for clinical diagnostic use.

This directory is the canonical source of truth for all versioned data contracts shared across the connected TB genomics portfolio (`lims-simulation`, `nf-variant-calling`, `tb-drug-resistance-pipeline`, synthetic tNGS reporting templates, and `portfolio`).

## Files

| Artifact | File | Role |
| :--- | :--- | :--- |
| Samplesheet v1 Schema | [`samplesheet.v1.schema.json`](samplesheet.v1.schema.json) | Draft 2020-12 / `nf-schema`-compatible schema for CSV samplesheets |
| Sample Results Manifest v1 Schema | [`results_manifest.sample.v1.schema.json`](results_manifest.sample.v1.schema.json) | Per-sample output JSON contract |
| Batch Results Manifest v1 Schema | [`results_manifest.batch.v1.schema.json`](results_manifest.batch.v1.schema.json) | Batch-level summary + embedded per-sample manifests |
| Drug & Variant Vocabulary v1 | [`drug_variant_vocabulary.v1.json`](drug_variant_vocabulary.v1.json) + [schema](drug_variant_vocabulary.v1.schema.json) | Canonical 3-letter drug codes, aliases, H37Rv genes, HGVS patterns, WHO grades |
| Validator CLI & Library | [`validate_contracts.py`](validate_contracts.py) | Zero-dependency Python 3 stdlib validator |
| Examples | [`examples/`](examples/) | Valid and invalid CSV/JSON fixtures for every contract |

---

## 1. Samplesheet v1 (`samplesheet.v1.schema.json`)

CSV header columns:

| Column | Required | Allowed Values / Format |
| :--- | :---: | :--- |
| `sample_id` | Yes | Pseudonymous ID: `^[A-Za-z][A-Za-z0-9_-]{2,63}$`, no embedded `YYYYMMDD` dates, no spaces/emails/pure-digit MRNs |
| `fastq_1` | Yes | Local path or `http(s)://`/`ftp://` URL ending in `.fastq[.gz]` or `.fq[.gz]` |
| `fastq_2` | Conditional | Required for `illumina`; empty for single-end `nanopore`; must differ from `fastq_1` |
| `platform` | Yes | `illumina` \| `nanopore` |
| `assay` | Yes | `wgs` \| `tngs_amplicon` |
| `batch_id` | Yes | `^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$` |
| `collection_date` | No | ISO 8601 `YYYY-MM-DD` or coarsened `YYYY-MM` (empty if omitted) |
| `pdst_file` | No | Path to `.csv` or `.tsv` pDST file (empty if omitted) |
| `fastq_1_md5`, `fastq_2_md5` | No | Optional lowercase 32-char hex MD5 checksums for remote ENA downloads |

### Pseudonymous `sample_id` Policy

- **Accepted examples:** `ERR2184327`, `S-26-0001`, `S-26-0001-A1`, `SYN-TB-0001`, `synthetic_h37rv_rpoB_S450L`, `sample1`.
- **Rejected examples:** `John Doe` (spaces), `1234567890123456` (numeric MRN/NIK), `PT_19900115_01` (embedded `YYYYMMDD` date), `user@example.com` (email), `../sample` (path traversal).

---

## 2. Results Manifest v1 (`results_manifest.*.v1.schema.json`)

Every pipeline run emits one JSON manifest per sample plus one batch manifest summarizing the run:

- **Provenance:** `schema_version` (`1.0.0`), `disclaimer`, `sample_id`, `batch_id`, `platform`, `assay`, `generated_at_utc`, `pipeline_name`, `pipeline_version`, `tool_versions`, `reference` (`H37Rv`, `NC_000962.3`, `4411532`), `catalogue` (`name`, `version`, `commit`, `release_date`).
- **QC (`qc`):** `status` (`PASS` \| `WARN` \| `FAIL`), machine-readable `reasons` (empty iff `PASS`), and `metrics` (`mean_depth`, `median_depth`, `breadth_10x_pct`, `pct_mapped`, `contamination_estimate_pct`). Samples with `qc.status == "FAIL"` **must not** emit resistance calls (`resistance: []`), yet **must** remain present in the batch manifest.
- **Lineage & Resistance:** `lineage` (`main_lineage`, `sub_lineage`, `mixed_infection`, `supporting_lineages`), `dr_type`, per-drug `resistance[]` (`drug_code`, `drug_name`, `call` in `S|R|U`, `supporting_variants[]` with `gene`, canonical `hgvs`, `allele_frequency`, `depth`, `who_confidence_grade`), and exploratory `heteroresistance_flags[]` (never silently altering `call`).
- **Clustering & Artifacts:** nullable `cluster` (`cluster_id`, `nearest_neighbour_id`, `nearest_neighbour_snp_distance`, `snp_threshold`, `cluster_size`, `method`) and `artifacts` (`multiqc_report`, `vcf`, `vcf_index`, `bam`, `bam_index`, `tbprofiler_json`, `report`).

---

## 3. Drug & Variant Vocabulary v1 (`drug_variant_vocabulary.v1.json`)

- **Canonical 3-letter drug codes:** `RIF`, `INH`, `EMB`, `PZA`, `LEV` (aliases `LFX`, `LVX`), `MXF`, `BDQ`, `LZD`, `CFZ`, `CYC` (aliases `CS`, `DCS`), `DLM`, `PMD`, `AMI` (alias `AMK`), `STM`, `ETH`, `KAN`, `CAP`, `RFB`, `PAS`.
- **Canonical variant naming:** HGVS Nomenclature relative to H37Rv (`NC_000962.3`) — e.g., `p.Ser450Leu`, `c.-777C>T`, `n.1401A>G`. Single-letter shorthand (`S450L`, `Q497R`) is rejected in manifests and permitted only as secondary display text in human-facing UI.
- **WHO confidence grades → `S|R|U`:**
  - `Assoc w R` (Group 1) or `Assoc w R - Interim` (Group 2) → `R`
  - `Uncertain significance` (Group 3) without Group 1/2 call, or locus dropout → `U` (note: binary pDST validation in Phase 4 documents its explicit mapping of `U` calls)
  - `Not assoc w R - Interim` (Group 4), `Not assoc w R` (Group 5), or wild-type with adequate locus coverage → `S`

---

## 4. Verification

```bash
# Run built-in contract self-check on vocabulary and valid/invalid examples
python3 docs/contracts/validate_contracts.py self-check

# Validate an individual file
python3 docs/contracts/validate_contracts.py samplesheet docs/contracts/examples/valid_samplesheet.v1.csv
python3 docs/contracts/validate_contracts.py sample-manifest docs/contracts/examples/valid_sample_manifest.v1.json
python3 docs/contracts/validate_contracts.py batch-manifest docs/contracts/examples/valid_batch_manifest.v1.json

# Run full repository unit tests (including tests/test_contracts.py)
python3 -m unittest discover -s tests -v
```
