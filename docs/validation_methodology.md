# Resistance Interpretation & pDST Validation Methodology and Limitations

> **Research Use Only:** This workflow benchmarks public *Mycobacterium tuberculosis* sequencing and phenotypic DST datasets for research and software engineering evaluation only. It is **not** a validated clinical diagnostic tool.

## 1. Separation of Calling and Interpretation

Starting in `v1.4.0`, variant calling and drug-resistance interpretation are explicitly separated:

1. **Calling (`TBPROFILER_PROFILE`)** retains and publishes both the coordinate-sorted indexed alignment (`results/aligned/<sample_id>.bam{,.bai}`) and the bgzip/tabix-indexed VCF (`results/variants/<sample_id>.vcf.gz{,.tbi}`).
2. **Independent Re-Annotation (`INTERPRET_RESISTANCE` / `scripts/reannotate_vcf_who.py`)** reads the raw VCF coordinates (`POS`, `REF`, `ALT`, `DP`, `AD`) without consuming TB-Profiler's internal `BCSQ` annotations, translates coding (`p.`), upstream promoter (`c.-`), and rRNA (`n.`) variants directly from the pinned H37Rv `genome.fasta` and `genome.gff`, looks up the SHA-256-verified `who_v3/mutations.json` catalogue, and outputs:
   - `results/interpretation/<sample_id>.independent_interp.json`
   - `results/interpretation/<sample_id>.interpretation_comparison.{tsv,json}` comparing TB-Profiler's calls side-by-side against the independent annotator across 13 canonical drugs (`EXACT_MATCH`, `U_VS_S_DIFFERENCE`, or `CALL_DISCORDANCE`).

## 2. Ternary `S | R | U` Manifest Calls vs. Binary 2×2 pDST Validation

In **Results Manifest v1**, each drug receives a ternary call:
- **`R`**: ≥1 WHO Group 1 (`Assoc w R`) or Group 2 (`Assoc w R - Interim`) variant passing depth/AF thresholds.
- **`U`**: No Group 1/2 call, but ≥1 WHO Group 3 (`Uncertain significance`) variant in a drug-associated locus.
- **`S`**: No Group 1/2/3 variant detected with adequate locus coverage.

Because phenotypic DST (CRyPTIC broth microdilution ECOFFs) yields binary `S`/`R` labels, `scripts/validate_predictions.py` reports **both**:
1. **Primary analysis (`U → S`, WHO catalogue binary convention):** Maps `U` calls to predicted `S` so sensitivity/specificity reflect WHO's operational rule and reproduce the committed CRyPTIC baseline (`155/174`, `89.08%`, `n = 29` QC-passing isolates, `19` discordant pairs across `6` isolates).
2. **Sensitivity analysis (`sensitivity_analysis_u_excluded`):** Excludes genotypic `U` calls from 2×2 denominators and reports `n_geno_u_excluded` per drug so reviewers can see the exact effect of uncertain variants.

## 3. One-Command Reproducibility

```bash
# Re-verify the committed 30-isolate CRyPTIC baseline (155/174, 19 discordant pairs)
# and confirm byte-for-byte regeneration of table-driven SVG figures:
python3 scripts/run_validation_and_figures.py --verify-baseline

# Run standalone pDST validation directly from any batch Results Manifest v1 + pdst_file:
python3 scripts/run_validation_and_figures.py \
  --batch-manifest results/manifests/batch_<batch_id>.manifest.v1.json \
  --pdst-file phenotypes.csv \
  --outdir results/validation_out
```

## 4. Honest Limitations

1. **Small, resistance-enriched cohort (`n = 29` evaluated after QC):** Per-drug resistant counts are small for second-line agents (`LEV: 8 R`, `MXF: 7 R`, `AMI: 6 R`), producing wide 95% Wilson confidence intervals (e.g., AMI sensitivity `66.67%`, 95% CI `30.00–90.32%`). Stratified enrichment for MDR/pre-XDR/XDR isolates means **PPV and NPV do not reflect real-world clinical prevalence**.
2. **CRyPTIC–WHO catalogue data overlap (optimism bias):** Public CRyPTIC Consortium isolates contributed substantially to training the WHO *M. tuberculosis* mutation catalogues (`v1`/`v2`/`v3`). Observed sensitivity and specificity on CRyPTIC isolates are therefore optimistic compared with an independent prospective cohort.
3. **Catalogue version dependence:** Results are tied to the pinned `who_v3` catalogue (`commit 618cf0ff`, `2026-03-11`, SHA-256 verified at runtime). Earlier workflows (such as the private RC3ID Deeplex tNGS R Markdown workflow using WHO v2, 2023) can differ on newly graded Group 2/3 mutations; every manifest records `catalogue.version` and `catalogue.commit` explicitly.
4. **Phenotypic ECOFF compression & pre-analytical sample swaps:** Binary ECOFF thresholds split continuous MICs around borderline mutations (`gyrA p.Ala90Val`, `gyrA p.Asp94His`, `embB p.Gln497Arg`), while two suspected culture–WGS sample swaps (`ERR4796869`, `ERR4809063`) account for 12 of the 19 discordant pairs in this small cohort.
5. **Independent VCF re-annotator scope:** `reannotate_vcf_who.py` independently translates SNPs, promoters, rRNA variants, and simple indels from the sample VCF; complex multi-nucleotide replacements or large structural deletions (>1 kb) rely on specialized callers/annotations and are flagged as `CALL_DISCORDANCE` for manual review if they diverge from TB-Profiler.
