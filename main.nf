nextflow.enable.dsl = 2

// Shared modules/subworkflows vendored at pinned nf-variant-calling v2.0.0
include { VALIDATE_SAMPLESHEET } from './modules/nf-variant-calling/subworkflows/local/validate_samplesheet/main'
include { PREPROCESS_QC        } from './modules/nf-variant-calling/subworkflows/local/preprocess_qc/main'
include { MULTIQC              } from './modules/nf-variant-calling/modules/local/multiqc/main'

// TB-specific pipeline modules & subworkflows
include { DOWNLOAD_ENA; GENERATE_TEST_READS; GENERATE_CONTAMINATED_TEST_READS; GENERATE_HETERORESISTANCE_TEST_READS; GENERATE_PHYLO_COHORT_READS } from './modules/download_ena'
include { QC_GATE                                                                                                                                  } from './subworkflows/local/qc_gate/main'
include { TBPROFILER_PROFILE; TBPROFILER_COLLATE                                                                                                   } from './modules/tbprofiler'
include { INTERPRET_RESISTANCE                                                                                                                     } from './modules/interpret_resistance'
include { DETECT_HETERORESISTANCE                                                                                                                  } from './modules/detect_heteroresistance'
include { PHYLOGENY_CLUSTERING                                                                                                                     } from './subworkflows/local/phylogeny_clustering/main'
include { BUILD_MANIFESTS                                                                                                                          } from './modules/build_manifests'
include { GENERATE_REPORTS                                                                                                                         } from './modules/generate_reports'
include { PLOT_PHYLOGENY                                                                                                                           } from './modules/plot_phylogeny'
include { VALIDATE_PDST                                                                                                                            } from './modules/validate_pdst'

def helpMessage() {
    log.info """
    =====================================================================
     tb-drug-resistance-pipeline v${workflow.manifest.version} : M. tuberculosis WGS AMR Prediction
     RESEARCH USE ONLY — NOT A VALIDATED CLINICAL DIAGNOSTIC TOOL
    =====================================================================
    Usage:
      nextflow run main.nf -profile test,docker
      nextflow run main.nf -profile phylo_test,docker
      nextflow run main.nf -profile docker --input samplesheet.v1.csv --outdir results

    Required arguments (unless using -profile test or -profile phylo_test):
      --input <path>                    Samplesheet v1 CSV (local paths or ENA URLs + optional MD5)

    Optional arguments:
      --outdir <path>                   Output directory [default: ${params.outdir}]
      --batch_id <str>                  Default batch identifier for manifests [default: ${params.batch_id}]
      --pdst_file <path>                Optional pDST CSV to run standalone validation inside pipeline [default: null]
      --limit <int>                     Optional maximum number of samples to process [default: null]
      --allow_legacy_samplesheet <bool> Accept legacy 3-column samplesheets [default: ${params.allow_legacy_samplesheet}]
      --synthetic_test <bool>           Run built-in H37Rv rpoB p.Ser450Leu synthetic test [default: ${params.synthetic_test}]
      --synthetic_include_fail <bool>   Also synthesize a contaminated FAIL sample to verify QC gating [default: ${params.synthetic_include_fail}]
      --synthetic_include_het <bool>    Also synthesize a 5% AF embB p.Gln497Arg heteroresistance sample [default: ${params.synthetic_include_het}]
      --synthetic_phylo_test <bool>     Run built-in 6-isolate multi-lineage & cluster phylogeny test [default: ${params.synthetic_phylo_test}]
      --tbprofiler_db <str>             TB-Profiler resistance catalogue [default: ${params.tbprofiler_db}]
      --tbprofiler_db_commit <str>      Expected TB-Profiler DB commit hash [default: ${params.tbprofiler_db_commit}]
      --interp_min_af <float>           Minimum AF for independent VCF WHO v3 re-annotation [default: ${params.interp_min_af}]
      --interp_min_depth <int>          Minimum depth for independent VCF WHO v3 re-annotation [default: ${params.interp_min_depth}]

    Heteroresistance screening (exploratory flags only; never alter primary S/R/U calls):
      --het_min_af <float>              Minimum minor allele frequency to flag [default: ${params.het_min_af}]
      --het_max_af <float>              Upper AF bound (exclusive) for heteroresistance flagging [default: ${params.het_max_af}]
      --het_min_depth <int>             Minimum total depth (x) at candidate locus [default: ${params.het_min_depth}]
      --het_min_alt_reads <int>         Minimum alternate-supporting reads [default: ${params.het_min_alt_reads}]
      --het_min_strand_reads <int>      Minimum alt reads required on BOTH strands (SAF/SAR) [default: ${params.het_min_strand_reads}]
      --het_min_mapq <int>              Minimum mapping quality for FreeBayes pooled-continuous [default: ${params.het_min_mapq}]
      --het_min_baseq <int>             Minimum base quality for FreeBayes pooled-continuous [default: ${params.het_min_baseq}]

    Phylogeny & transmission clustering (masked core-SNP + IQ-TREE 3.1.4; method demonstration):
      --run_phylogeny <bool>            Enable masked core-SNP alignment, clustering & IQ-TREE [default: ${params.run_phylogeny}]
      --mask_dr_genes <bool>            Mask WHO v3 resistance loci (genes.bed) in addition to mask.bed [default: ${params.mask_dr_genes}]
      --core_min_depth <int>            Minimum per-site depth for callable core consensus [default: ${params.core_min_depth}]
      --core_min_af <float>             Minimum allele frequency for homozygous core-SNP call [default: ${params.core_min_af}]
      --core_min_call_rate <float>      Minimum fraction of QC-passing samples called per SNP site [default: ${params.core_min_call_rate}]
      --cluster_snp_threshold <int>     Primary single-linkage SNP threshold recorded in manifest [default: ${params.cluster_snp_threshold}]
      --cluster_tight_snp_threshold <int> Secondary tight single-linkage SNP threshold [default: ${params.cluster_tight_snp_threshold}]
      --phylo_seed <int>                Random seed passed to IQ-TREE [default: ${params.phylo_seed}]

    QC Gate thresholds (FAIL blocks interpretation; WARN flags without blocking):
      --qc_depth_metric <str>           Depth metric ('genome' or 'target') [default: ${params.qc_depth_metric}]
      --min_mean_depth <float>          FAIL if depth < value (x) [default: ${params.min_mean_depth}]
      --min_pct_mapped <float>          FAIL if % reads mapped < value [default: ${params.min_pct_mapped}]
      --min_genome_cov_10x <float>      FAIL if % H37Rv genome >=10x < value [default: ${params.min_genome_cov_10x}]
      --max_contamination_pct <float>   FAIL if non-MTBC Kraken2 reads > value (%) [default: ${params.max_contamination_pct}]
      --warn_mean_depth <float>         WARN if depth < value (x) [default: ${params.warn_mean_depth}]
      --warn_pct_mapped <float>         WARN if % reads mapped < value [default: ${params.warn_pct_mapped}]
      --warn_genome_cov_10x <float>     WARN if % H37Rv genome >=10x < value [default: ${params.warn_genome_cov_10x}]
      --warn_contamination_pct <float>  WARN if non-MTBC reads > value (%) [default: ${params.warn_contamination_pct}]
      --warn_q30_rate_pct <float>       WARN if post-trim Q30 rate < value (%) [default: ${params.warn_q30_rate_pct}]
      --kraken2_db <path>               Optional Kraken2 database directory [default: null]
      --build_synthetic_kraken2_db      Build tiny deterministic MTB+decoy Kraken2 test DB [default: ${params.build_synthetic_kraken2_db}]
      --require_contamination_check     FAIL sample if Kraken2 report is absent [default: ${params.require_contamination_check}]

    Resource & runtime options:
      --max_cpus <int>                  Maximum CPUs per process [default: ${params.max_cpus}]
      --max_memory <str>                Maximum memory per process [default: ${params.max_memory}]
      --help                            Show this help message and exit

    Profiles:
      -profile docker                   Run with digest-pinned BioContainers via Docker
      -profile singularity              Run with digest-pinned BioContainers via Singularity
      -profile test,docker              Run built-in synthetic H37Rv + Kraken2 QC gate & manifest CI test
      -profile phylo_test,docker        Run built-in 6-isolate synthetic phylogeny & 5/12-SNP cluster test
    =====================================================================
    """.stripIndent()
}

workflow {
    if (params.help) {
        helpMessage()
        exit 0
    }

    def run_mode = params.synthetic_phylo_test ? 'Synthetic 6-isolate phylogeny & cluster test'
                 : (params.synthetic_test ? 'Synthetic CI test' : 'Samplesheet v1 cohort')

    log.info """
    =====================================================================
     tb-drug-resistance-pipeline v${workflow.manifest.version} : M. tuberculosis WGS AMR Prediction
     RESEARCH USE ONLY — NOT A VALIDATED CLINICAL DIAGNOSTIC TOOL
    =====================================================================
     Mode                 : ${run_mode}
     Samplesheet          : ${(params.synthetic_test || params.synthetic_phylo_test) ? '(generated from H37Rv)' : params.input}
     Sample limit         : ${params.limit ?: 'all'}
     Output dir           : ${params.outdir}
     TB-Profiler DB       : ${params.tbprofiler_db} (commit ${params.tbprofiler_db_commit})
     QC Gate FAIL cutoffs : depth>=${params.min_mean_depth}x, mapped>=${params.min_pct_mapped}%, cov10x>=${params.min_genome_cov_10x}%, contam<=${params.max_contamination_pct}%
     Heteroresistance     : AF [${params.het_min_af}, ${params.het_max_af}), depth>=${params.het_min_depth}x, alt>=${params.het_min_alt_reads}, strand>=${params.het_min_strand_reads}
     Phylogeny & Clusters : ${params.run_phylogeny ? "enabled (mask_dr_genes=${params.mask_dr_genes}, thresholds=${params.cluster_snp_threshold}/${params.cluster_tight_snp_threshold} SNPs)" : 'disabled'}
     Kraken2 DB           : ${params.kraken2_db ?: (params.build_synthetic_kraken2_db ? '(synthetic MTB+decoy CI DB)' : 'disabled')}
    =====================================================================
    """.stripIndent()

    ch_versions = Channel.empty()

    if (params.synthetic_phylo_test) {
        def phylo_ids = [
            'SYNTH-CLUSTA-01',
            'SYNTH-CLUSTA-02',
            'SYNTH-CLUSTA-03',
            'SYNTH-OUTGRP-01',
            'SYNTH-OUTGRP-02',
            'SYNTH-H37RV-WT',
        ]
        ch_phylo_ids = Channel.fromList(phylo_ids)
        GENERATE_PHYLO_COHORT_READS(ch_phylo_ids)
        ch_reads = GENERATE_PHYLO_COHORT_READS.out.reads
        ch_meta_list = Channel.fromList(phylo_ids.collect { sid ->
            [
                sample_id      : sid,
                batch_id       : params.batch_id,
                platform       : 'illumina',
                assay          : 'wgs',
                collection_date: '',
                pdst_file      : '',
            ]
        })
    } else if (params.synthetic_test) {
        ch_pass_id = Channel.of('synthetic_h37rv_rpoB_S450L')
        GENERATE_TEST_READS(ch_pass_id)
        ch_reads = GENERATE_TEST_READS.out.reads
        ch_meta_list = Channel.of([
            sample_id      : 'synthetic_h37rv_rpoB_S450L',
            batch_id       : params.batch_id,
            platform       : 'illumina',
            assay          : 'wgs',
            collection_date: '',
            pdst_file      : '',
        ])

        if (params.synthetic_include_fail) {
            ch_fail_id = Channel.of('synthetic_contaminated_fail')
            GENERATE_CONTAMINATED_TEST_READS(ch_fail_id)
            ch_reads = ch_reads.mix(GENERATE_CONTAMINATED_TEST_READS.out.reads)
            ch_meta_list = ch_meta_list.mix(
                Channel.of([
                    sample_id      : 'synthetic_contaminated_fail',
                    batch_id       : params.batch_id,
                    platform       : 'illumina',
                    assay          : 'wgs',
                    collection_date: '',
                    pdst_file      : '',
                ])
            )
        }

        if (params.synthetic_include_het) {
            ch_het_id = Channel.of('synthetic_het_embB_Q497R_5pct')
            GENERATE_HETERORESISTANCE_TEST_READS(ch_het_id)
            ch_reads = ch_reads.mix(GENERATE_HETERORESISTANCE_TEST_READS.out.reads)
            ch_meta_list = ch_meta_list.mix(
                Channel.of([
                    sample_id      : 'synthetic_het_embB_Q497R_5pct',
                    batch_id       : params.batch_id,
                    platform       : 'illumina',
                    assay          : 'wgs',
                    collection_date: '',
                    pdst_file      : '',
                ])
            )
        }
    } else {
        if (!params.input) {
            error "Missing required parameter: --input <samplesheet.v1.csv>. Use '--help' or '-profile test,docker'."
        }

        ch_samplesheet = Channel.fromPath(params.input, checkIfExists: true)
        VALIDATE_SAMPLESHEET(ch_samplesheet, params.allow_legacy_samplesheet, params.limit)

        DOWNLOAD_ENA(VALIDATE_SAMPLESHEET.out.remote_reads)
        ch_reads = VALIDATE_SAMPLESHEET.out.local_reads.mix(DOWNLOAD_ENA.out.reads)
        ch_meta_list = VALIDATE_SAMPLESHEET.out.metadata.map { _sid, meta -> meta }
    }

    // Serialize samplesheet metadata to a JSON file for Results Manifest v1 provenance
    ch_metadata_json = ch_meta_list
        .collect()
        .map { metaList ->
            def jsonStr = groovy.json.JsonOutput.prettyPrint(groovy.json.JsonOutput.toJson(metaList))
            return jsonStr + "\n"
        }
        .collectFile(name: 'batch_metadata.json', storeDir: "${workflow.workDir}/metadata")

    // 1. Shared raw read QC & adapter/quality trimming (from pinned nf-variant-calling)
    PREPROCESS_QC(ch_reads)
    ch_versions = ch_versions.mix(PREPROCESS_QC.out.versions)

    // 2. Formal pre-interpretation QC Gate (H37Rv alignment coverage + Kraken2 contamination)
    QC_GATE(
        PREPROCESS_QC.out.trimmed_reads,
        PREPROCESS_QC.out.fastp_json,
        params.kraken2_db,
        params.build_synthetic_kraken2_db
    )
    ch_versions = ch_versions.mix(QC_GATE.out.versions)

    // 3. TB-Profiler lineage & resistance calling ONLY on QC PASS/WARN samples (FAIL samples gated off)
    TBPROFILER_PROFILE(QC_GATE.out.passed_reads)
    ch_versions = ch_versions.mix(TBPROFILER_PROFILE.out.versions.first())

    // 4. Independent VCF re-annotation against pinned WHO v3 + TB-Profiler comparison
    ch_interp_in = TBPROFILER_PROFILE.out.vcf
        .join(TBPROFILER_PROFILE.out.json, by: 0)
    ch_vocab_json = Channel.value(file("${projectDir}/docs/contracts/drug_variant_vocabulary.v1.json", checkIfExists: true))
    ch_reannot_script = Channel.value(file("${projectDir}/scripts/reannotate_vcf_who.py", checkIfExists: true))
    INTERPRET_RESISTANCE(ch_interp_in, ch_vocab_json, ch_reannot_script)

    // 5. Exploratory sub-threshold & minority heteroresistance screening (never alters primary S/R/U calls)
    ch_het_in = TBPROFILER_PROFILE.out.bam
        .join(TBPROFILER_PROFILE.out.json, by: 0)
    ch_detect_het_script = Channel.value(file("${projectDir}/scripts/detect_heteroresistance.py", checkIfExists: true))
    DETECT_HETERORESISTANCE(ch_het_in, ch_vocab_json, ch_detect_het_script, ch_reannot_script)
    ch_versions = ch_versions.mix(DETECT_HETERORESISTANCE.out.versions.first())

    // 6. Masked core-SNP alignment, pairwise SNP distances, single-linkage clusters, and IQ-TREE ML phylogeny
    if (params.run_phylogeny) {
        PHYLOGENY_CLUSTERING(TBPROFILER_PROFILE.out.bam)
        ch_versions = ch_versions.mix(PHYLOGENY_CLUSTERING.out.versions)
        ch_clusters_in = PHYLOGENY_CLUSTERING.out.clusters_json.collect().ifEmpty([])
        ch_tree_in     = PHYLOGENY_CLUSTERING.out.treefile.collect().ifEmpty([])
    } else {
        ch_clusters_in = Channel.value([])
        ch_tree_in     = Channel.value([])
    }

    // 7. Collate TB-Profiler predictions across passing samples (skipped automatically if 0 pass)
    ch_tb_jsons = TBPROFILER_PROFILE.out.json
        .map { _sample_id, json_file -> json_file }
        .collect()
    TBPROFILER_COLLATE(ch_tb_jsons)

    // 8. Emit and schema-validate Results Manifest v1 (per-sample + batch) & QC summary
    ch_all_decisions = QC_GATE.out.decisions
        .map { _sample_id, decision_file -> decision_file }
        .collect()
    ch_het_jsons = DETECT_HETERORESISTANCE.out.het_json
        .map { _sample_id, json_file -> json_file }
        .collect()
    ch_contracts_dir = Channel.value(file("${projectDir}/docs/contracts", checkIfExists: true))
    ch_build_script  = Channel.value(file("${projectDir}/scripts/build_manifests.py", checkIfExists: true))

    BUILD_MANIFESTS(
        ch_all_decisions,
        ch_tb_jsons.ifEmpty([]),
        ch_het_jsons.ifEmpty([]),
        ch_clusters_in,
        ch_tree_in,
        ch_metadata_json,
        QC_GATE.out.reference_info,
        ch_versions.collect().ifEmpty([]),
        ch_contracts_dir,
        ch_build_script
    )

    // 9. Manifest-only sample-level & batch-level HTML (print-to-PDF) report generation
    ch_report_script = Channel.value(file("${projectDir}/scripts/generate_manifest_reports.py", checkIfExists: true))
    GENERATE_REPORTS(
        BUILD_MANIFESTS.out.batch_manifest,
        ch_contracts_dir,
        ch_report_script
    )

    // 10. Reproducible annotated phylogeny & SNP-distance heatmap SVGs (runs automatically when treefile is produced)
    if (params.run_phylogeny) {
        ch_plot_script = Channel.value(file("${projectDir}/scripts/plot_phylogeny_and_clusters.py", checkIfExists: true))
        PLOT_PHYLOGENY(
            PHYLOGENY_CLUSTERING.out.treefile,
            PHYLOGENY_CLUSTERING.out.dist_tsv,
            PHYLOGENY_CLUSTERING.out.clusters_json,
            BUILD_MANIFESTS.out.batch_manifest,
            ch_plot_script
        )
    }

    // 10. Optional manifest-driven pDST validation when --pdst_file is provided
    if (params.pdst_file) {
        ch_pdst = Channel.value(file(params.pdst_file, checkIfExists: true))
        ch_val_script = Channel.value(file("${projectDir}/scripts/validate_predictions.py", checkIfExists: true))
        VALIDATE_PDST(BUILD_MANIFESTS.out.batch_manifest, ch_pdst, ch_val_script)
    }

    // 11. Shared MultiQC aggregation (from pinned nf-variant-calling)
    ch_multiqc_files = Channel.empty()
        .mix(PREPROCESS_QC.out.fastqc_zip.map { _sample_id, zips -> zips })
        .mix(PREPROCESS_QC.out.fastp_json)
        .mix(QC_GATE.out.flagstat)
        .mix(TBPROFILER_PROFILE.out.json.map { _sample_id, json_file -> json_file })
        .collect()
    MULTIQC(ch_multiqc_files)
}
