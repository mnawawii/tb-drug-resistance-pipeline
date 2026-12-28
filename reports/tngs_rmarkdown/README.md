# Unified tNGS / WGS R Markdown Report Template (Synthetic Public Edition)

> **Research Use Only:** This public R Markdown template operates strictly on schema-validated Results Manifest v1 JSON files (`examples/tngs/batch_SYNTHETIC-TNGS-01.manifest.v1.json` or any WGS batch manifest). Private RC3ID clinical spreadsheets and proprietary Deeplex Myc-TB raw exports remain completely outside this repository.

## Render Locally with R (`rmarkdown` + `jsonlite` + `knitr`)

*(Note: `Rscript` and `pandoc` are not installed in the CI container; run locally in an R environment with `rmarkdown`, `jsonlite`, and `knitr` installed — `TODO: run locally with R + rmarkdown`.)*

```bash
# Render full synthetic tNGS batch report
Rscript -e "rmarkdown::render(
  'reports/tngs_rmarkdown/tb_tngs_manifest_report.Rmd',
  params = list(
    batch_manifest = '../../examples/tngs/batch_SYNTHETIC-TNGS-01.manifest.v1.json',
    vocabulary_json = '../../docs/contracts/drug_variant_vocabulary.v1.json'
  ),
  output_file = 'SYNTHETIC-TNGS-01_rmarkdown_report.html'
)"

# Render a single sample from the same manifest
Rscript -e "rmarkdown::render(
  'reports/tngs_rmarkdown/tb_tngs_manifest_report.Rmd',
  params = list(
    batch_manifest = '../../examples/tngs/batch_SYNTHETIC-TNGS-01.manifest.v1.json',
    vocabulary_json = '../../docs/contracts/drug_variant_vocabulary.v1.json',
    sample_id = 'SYNTH-TNGS-02'
  ),
  output_file = 'SYNTH-TNGS-02_rmarkdown_report.html'
)"
```

## Zero-Dependency Python Equivalent (Verified in CI)

The exact same synthetic tNGS manifest renders identically through the zero-dependency Python generator (`scripts/generate_manifest_reports.py`):

```bash
python3 scripts/generate_manifest_reports.py \
  --batch-manifest examples/tngs/batch_SYNTHETIC-TNGS-01.manifest.v1.json \
  --outdir examples/tngs/reports
```

See [`docs/tngs_schema_mapping.md`](../../docs/tngs_schema_mapping.md) for the field-by-field mapping between a private Deeplex Myc-TB / MiSeq i100 Plus workflow and Results Manifest v1.
