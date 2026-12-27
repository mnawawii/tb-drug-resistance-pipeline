nextflow.enable.dsl = 2

// Shared modules/subworkflows vendored at pinned nf-variant-calling v2.0.0
include { VALIDATE_SAMPLESHEET } from './modules/nf-variant-calling/subworkflows/local/validate_samplesheet/main'
include { PREPROCESS_QC        } from './modules/nf-variant-calling/subworkflows/local/preprocess_qc/main'
include { MULTIQC              } from './modules/nf-variant-calling/modules/local/multiqc/main'

// TB-specific pipeline modules
include { DOWNLOAD_ENA; GENERATE_TEST_READS       } from './modules/download_ena'
include { TBPROFILER_PROFILE; TBPROFILER_COLLATE  } from './modules/tbprofiler'
include { EVALUATE_QC                             } from './modules/evaluate_qc'

def helpMessage() {
    log.info """
    =====================================================================
     tb-drug-resistance-pipeline v${workflow.manifest.version} : M. tuberculosis WGS AMR Prediction
     RESEARCH USE ONLY — NOT A VALIDATED CLINICAL DIAGNOSTIC TOOL
    =====================================================================
    Usage:
      nextflow run main.nf -profile test,docker
      nextflow run main.nf -profile docker --input samplesheet.v1.csv --outdir results

    Required arguments (unless using -profile test):
      --input <path>                    Samplesheet v1 CSV (local paths or ENA URLs + optional MD5)

    Optional arguments:
      --outdir <path>                   Output directory [default: ${params.outdir}]
      --limit <int>                     Optional maximum number of samples to process [default: null]
      --allow_legacy_samplesheet <bool> Accept legacy 3-column samplesheets [default: ${params.allow_legacy_samplesheet}]
      --synthetic_test <bool>           Run built-in H37Rv rpoB p.Ser450Leu synthetic test [default: ${params.synthetic_test}]
      --tbprofiler_db <str>             TB-Profiler resistance catalogue [default: ${params.tbprofiler_db}]
      --tbprofiler_db_commit <str>      Expected TB-Profiler DB commit hash [default: ${params.tbprofiler_db_commit}]
      --min_mean_depth <float>          Minimum depth threshold (x) [default: ${params.min_mean_depth}]
      --min_pct_mapped <float>          Minimum % reads mapped to H37Rv [default: ${params.min_pct_mapped}]
      --min_genome_cov_10x <float>      Minimum % H37Rv genome covered >=10x [default: ${params.min_genome_cov_10x}]
      --qc_depth_metric <str>           Depth metric for QC ('genome' or 'target') [default: ${params.qc_depth_metric}]
      --max_cpus <int>                  Maximum CPUs per process [default: ${params.max_cpus}]
      --max_memory <str>                Maximum memory per process [default: ${params.max_memory}]
      --help                            Show this help message and exit

    Profiles:
      -profile docker                   Run with digest-pinned BioContainers via Docker
      -profile singularity              Run with digest-pinned BioContainers via Singularity
      -profile test,docker              Run built-in synthetic H37Rv rpoB p.Ser450Leu CI smoke test
    =====================================================================
    """.stripIndent()
}

workflow {
    if (params.help) {
        helpMessage()
        exit 0
    }

    log.info """
    =====================================================================
     tb-drug-resistance-pipeline v${workflow.manifest.version} : M. tuberculosis WGS AMR Prediction
     RESEARCH USE ONLY — NOT A VALIDATED CLINICAL DIAGNOSTIC TOOL
    =====================================================================
     Mode                 : ${params.synthetic_test ? 'Synthetic CI test' : 'Samplesheet v1 cohort'}
     Samplesheet          : ${params.synthetic_test ? '(generated from H37Rv)' : params.input}
     Sample limit         : ${params.limit ?: 'all'}
     Output dir           : ${params.outdir}
     TB-Profiler DB       : ${params.tbprofiler_db} (commit ${params.tbprofiler_db_commit})
     QC thresholds        : depth>=${params.min_mean_depth}x, mapped>=${params.min_pct_mapped}%, cov10x>=${params.min_genome_cov_10x}%
    =====================================================================
    """.stripIndent()

    if (params.synthetic_test) {
        ch_test_id = Channel.of('synthetic_h37rv_rpoB_S450L')
        GENERATE_TEST_READS(ch_test_id)
        ch_reads = GENERATE_TEST_READS.out.reads
    } else {
        if (!params.input) {
            error "Missing required parameter: --input <samplesheet.v1.csv>. Use '--help' or '-profile test,docker'."
        }

        ch_samplesheet = Channel.fromPath(params.input, checkIfExists: true)
        VALIDATE_SAMPLESHEET(ch_samplesheet, params.allow_legacy_samplesheet, params.limit)

        DOWNLOAD_ENA(VALIDATE_SAMPLESHEET.out.remote_reads)
        ch_reads = VALIDATE_SAMPLESHEET.out.local_reads.mix(DOWNLOAD_ENA.out.reads)
    }

    // 1. Shared raw read QC & adapter/quality trimming (from pinned nf-variant-calling)
    PREPROCESS_QC(ch_reads)

    // 2. TB-Profiler lineage & resistance calling (pinned image + pinned who_v3 DB)
    TBPROFILER_PROFILE(PREPROCESS_QC.out.trimmed_reads)

    // 3. Collate TB-Profiler predictions across all samples
    ch_tb_jsons = TBPROFILER_PROFILE.out.json
        .map { _sample_id, json_file -> json_file }
        .collect()
    TBPROFILER_COLLATE(ch_tb_jsons)

    // 4. Evaluate QC thresholds & flag failing samples
    ch_eval_script = Channel.value(file("${projectDir}/scripts/evaluate_qc.py", checkIfExists: true))
    EVALUATE_QC(
        ch_tb_jsons,
        TBPROFILER_PROFILE.out.genome_cov.collect(),
        PREPROCESS_QC.out.fastp_json.collect(),
        ch_eval_script
    )

    // 5. Shared MultiQC aggregation (from pinned nf-variant-calling)
    ch_multiqc_files = Channel.empty()
        .mix(PREPROCESS_QC.out.fastqc_zip.map { _sample_id, zips -> zips })
        .mix(PREPROCESS_QC.out.fastp_json)
        .mix(TBPROFILER_PROFILE.out.json.map { _sample_id, json_file -> json_file })
        .collect()
    MULTIQC(ch_multiqc_files)
}
