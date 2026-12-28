# Lineage, Masked Core-SNP Phylogeny & Transmission Clustering Methodology

> **Research Use Only — Not an Outbreak Dataset:** Phylogeny and SNP cluster outputs in this pipeline are for bioinformatics research and method demonstration only. Neither the committed 30-isolate multi-site CRyPTIC cohort (spanning 8 global laboratories) nor the synthetic 6-isolate CI cohort is an outbreak dataset, and genomic SNP clusters alone never prove direct patient-to-patient transmission without epidemiological contact tracing.

---

## 1. Subworkflow Architecture (`PHYLOGENY_CLUSTERING`)

Running automatically on QC-passing (`PASS`/`WARN`) samples when `--run_phylogeny true` (default), `subworkflows/local/phylogeny_clustering/main.nf` consumes each isolate's retained coordinate-sorted BAM (`results/aligned/<sample_id>.bam`) and executes four stages:

1. **`CALL_CORE_SNPS`** (`bcftools 1.23.1` + `samtools 1.23` inside digest-pinned `tb-profiler:7.0.1`):
   - Calls whole-genome haploid SNPs (`bcftools mpileup -q 30 -Q 20 --skip-indels -a FORMAT/AD,FORMAT/DP | bcftools call -m -v --ploidy 1`).
   - Emits a compact per-sample callable-coverage BED (`samtools depth -q 20 -Q 30` with depth `≥ core_min_depth`, default `10×`) so invariant core sites and missing (`N`) positions are tracked to exact single-base resolution without bloated all-sites VCFs.
2. **`CORE_SNP_ALIGNMENT`** (`scripts/build_core_snp_alignment.py`):
   - Filters homozygous SNP calls (`DP ≥ 10`, `AF ≥ 0.75`); low-depth or mixed sites (`0.25 < AF < 0.75`) are masked as `N`.
   - Applies the H37Rv repetitive & DR-gene mask (Section 2), enforces `--core_min_call_rate` (default `0.95`), emits `core_snps.aln.fa`, computes exact invariant base counts (`fconst.txt`: `A,C,G,T`), builds the symmetric pairwise core-SNP distance matrix (`snp_distance_matrix.{tsv,json}`), and runs deterministic single-linkage clustering (`clusters.{json,tsv}`).
3. **`IQTREE_PHYLOGENY`** (digest-pinned `quay.io/biocontainers/iqtree:3.1.4--h8471819_0@sha256:6e5792be...`):
   - Runs automatically when `≥ 3` QC-passing samples and `≥ 1` core-SNP site exist (`-m GTR+G -fconst <A,C,G,T> -B 1000 -seed 2026`), emitting `core_snps.treefile` and `.iqtree`.
   - Gracefully skips tree inference when `< 3` passing samples exist (preserving fast single-sample `-profile test,docker` execution).
4. **`BUILD_MANIFESTS` & `PLOT_PHYLOGENY`** (`scripts/plot_phylogeny_and_clusters.py`):
   - Records `cluster` (`cluster_id`, `nearest_neighbour_id`, `nearest_neighbour_snp_distance`, `snp_threshold`, `cluster_size`, `method`) in every passing sample's Results Manifest v1, plus `summary.cluster_count`, `artifacts.phylogeny_tree`, and `artifacts.snp_distance_matrix` in the Batch Manifest v1.
   - Generates reproducible static SVG figures (`phylogeny_annotated.svg` and `snp_distance_heatmap.svg`) directly from the Newick tree, distance matrix, clusters JSON, and batch manifest.

---

## 2. Masking Strategy & Documented DR-Gene Decision

*Mycobacterium tuberculosis* H37Rv (`NC_000962.3`, `4,411,532 bp`) contains repetitive, GC-rich, and mobile regions where short-read mapping produces systematic false SNPs.

| Mask Layer | Source (Pinned `who_v3`) | Intervals | Footprint | Default Status | Rationale |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Repetitive / low-mappability mask** | `/usr/local/share/tbprofiler/who_v3/mask.bed` | `2,300` | `311,910 bp` (`7.07%`) | **Always masked** | Excludes PE/PPE gene families, IS6110/mobile elements, phage regions, and repetitive/low-mappability loci (Marin et al. 2022 / TB-Profiler H37Rv mask). |
| **Drug-resistance loci mask** | `/usr/local/share/tbprofiler/who_v3/genes.bed` | `76` (`61` merged) | `133,133 bp` (`129,449 bp` additional) | **Masked by default** (`--mask_dr_genes true`) | Canonical AMR mutations (e.g., `rpoB p.Ser450Leu`, `katG p.Ser315Thr`) evolve repeatedly by convergent selection (homoplasy) across unrelated lineages. Masking DR loci prevents convergent resistance from artificially shrinking pairwise SNP distances or distorting ML tree topology. Set `--mask_dr_genes false` to include them. |
| **Combined unmasked core space** | H37Rv minus both masks | — | `3,970,173 bp` (`90.00%`) | Default | Clean core genome space for unbiased phylogeny and SNP-distance estimation. |

---

## 3. Phylogeny Engine Justification: IQ-TREE `3.1.4` vs FastTree

**Choice:** Digest-pinned **IQ-TREE `3.1.4`** (`-m GTR+G -fconst A,C,G,T -B 1000 -seed 2026`).

- **Ascertainment-bias correction (`-fconst`)**: Because MTB core-SNP alignments contain only polymorphic sites (`< 0.1%` of the 4.41 Mb genome), uncorrected ML models severely overestimate substitution rates and distort branch lengths. IQ-TREE natively accepts exact invariant base counts (`-fconst A,C,G,T`) calculated from the unmasked callable core genome; FastTree lacks native `-fconst` invariant-site correction.
- **Exact ML optimization & deterministic reproducibility**: IQ-TREE optimizes exact GTR+G likelihoods with a fixed random seed (`--phylo_seed 2026`) and provides ultrafast bootstrap branch support (`-B 1000`), whereas FastTree uses approximate ML heuristics.
- **Runtime**: On typical clinical TB batches (`5–200` isolates, hundreds to thousands of core SNPs), IQ-TREE completes in seconds to minutes.

---

## 4. Lineage Assignment & Transmission Cluster Thresholds

- **Lineage typing**: Assigned per sample by TB-Profiler `7.0.1` using the pinned Coll / Freschi barcode (`who_v3/barcode.bed`) and stored in `lineage.{main_lineage, sub_lineage, mixed_infection, supporting_lineages}` of Results Manifest v1.
- **Single-linkage SNP clustering**: Two QC-passing isolates are linked when their pairwise masked core-SNP distance is `≤ threshold`; connected components of size `≥ 2` receive deterministic IDs (`CLUST-01`, `CLUST-02`, ... ordered by `(-size, min_sample_id)`).
  - **Primary threshold (`--cluster_snp_threshold 12`, default)**: Standard epidemiological-linkage upper bound established by Walker et al. (*Lancet Infectious Diseases* 2013;13:137–146) for MTB WGS surveillance; recorded in each sample manifest's `cluster` object.
  - **Secondary tight threshold (`--cluster_tight_snp_threshold 5`, default)**: Higher-specificity threshold associated with recent direct transmission (Walker et al. 2013); reported alongside the 12-SNP threshold in `clusters.json`, `clusters.tsv`, and static figures.
  - Both thresholds are fully configurable via CLI parameters.

---

## 5. Honest Method Demonstration & Limitations

1. **Multi-site 30-isolate CRyPTIC cohort is NOT an outbreak dataset**: The 30 CRyPTIC isolates span 8 independent global collection sites selected by stratified resistance class. Any genomic proximity observed when running locally on that cohort is purely a **method demonstration**, not epidemiological transmission evidence.
2. **Synthetic 6-isolate live Docker demonstration (`-profile phylo_test,docker`)**: Verified outputs (`core_snps.treefile`, `snp_distance_matrix.tsv`, `clusters.json`, `batch_SYNTHETIC-PHYLO-01.manifest.v1.json`, `phylogeny_annotated.svg`, and `snp_distance_heatmap.svg`) are committed under [`docs/baselines/phylo_demo/`](baselines/phylo_demo/). They confirm:
   - Exact exclusion of `5` planted PE/PPE SNPs (`mask.bed`) and `7` planted DR-gene SNPs (`genes.bed`, including convergent `rpoB p.Ser450Leu` on `SYNTH-OUTGRP-02`).
   - Exact pairwise masked distances (`CLUSTA-01 ↔ CLUSTA-02 = 3 SNPs`, `CLUSTA-01 ↔ CLUSTA-03 = 9 SNPs`, `CLUSTA-02 ↔ CLUSTA-03 = 12 SNPs`, `OUTGRP-01 ↔ OUTGRP-02 = 30 SNPs`).
   - Threshold sensitivity: `CLUST-01` has size `3` at `≤ 12` SNPs and tightens to size `2` (`SYNTH-CLUSTA-03` becomes a singleton) at `≤ 5` SNPs.
3. **Full 30-isolate CRyPTIC phylogeny (`TODO: run locally`)**: Per Phase 1 scope, the 7.52 GB raw CRyPTIC FASTQs are not re-downloaded in the CI VM, so executing `PHYLOGENY_CLUSTERING` across all 29 QC-passing CRyPTIC BAMs remains `TODO: run locally`.
4. **Molecular clock & mixed-infection caveats**: MTB evolves slowly (`~0.3–0.5 SNPs/genome/year`), so a `≤ 5` or `≤ 12` SNP distance does not reveal transmission directionality and can also occur across long latency intervals. Polyclonal/mixed infections (such as `ERR4813953`) have heterozygous positions masked as `N`, which can reduce callable core overlap and slightly underestimate pairwise SNP distance.

---

## References

1. Walker TM, Ip CL, Harrell RH, et al. (2013). *Whole-genome sequencing to delineate Mycobacterium tuberculosis outbreaks: a retrospective observational study*. **The Lancet Infectious Diseases**, 13(2): 137–146. https://doi.org/10.1016/S1473-3099(12)70277-3
2. Marin M, Vargas R, Harris M, et al. (2022). *Benchmarking the empirical accuracy of short-read sequencing across the M. tuberculosis genome*. **Bioinformatics**, 38(7): 1781–1787. https://doi.org/10.1093/bioinformatics/btac023
3. Minh BQ, Schmidt HA, Chernomor O, et al. (2020). *IQ-TREE 2: New models and efficient methods for phylogenetic inference in the genomic era*. **Molecular Biology and Evolution**, 37(5): 1530–1534. https://doi.org/10.1093/molbev/msaa015
4. Coll F, McNerney R, Guerra-Assunção JA, et al. (2014). *A robust SNP barcode for typing Mycobacterium tuberculosis complex strains*. **Nature Communications**, 5: 4812. https://doi.org/10.1038/ncomms5812
