nextflow.enable.dsl = 2

include { DOWNLOAD_ENA; GENERATE_TEST_READS    } from './modules/download_ena'
include { FASTQC                               } from './modules/fastqc'
include { FASTP                                } from './modules/fastp'
include { TBPROFILER_PROFILE; TBPROFILER_COLLATE } from './modules/tbprofiler'
include { EVALUATE_QC                          } from './modules/evaluate_qc'
include { MULTIQC                              } from './modules/multiqc'

workflow {
    log.info """
    =====================================================================
     tb-drug-resistance-pipeline : M. tuberculosis WGS AMR Prediction
     RESEARCH USE ONLY — NOT A CLINICAL DIAGNOSTIC TOOL
    =====================================================================
     Mode                 : ${params.synthetic_test ? 'Synthetic CI test' : 'Public ENA WGS cohort'}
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
            error "Missing required parameter: --input <samplesheet.csv>. Use '-profile test,docker' for the CI smoke test."
        }

        ch_ena = Channel
            .fromPath(params.input, checkIfExists: true)
            .splitCsv(header: true, strip: true)
            .map { row ->
                if (!row.sample_id || !row.fastq_1_url || !row.fastq_2_url || !row.fastq_1_md5 || !row.fastq_2_md5) {
                    error "Invalid samplesheet row (required: sample_id, fastq_1_url, fastq_2_url, fastq_1_md5, fastq_2_md5): ${row}"
                }
                tuple(
                    row.sample_id as String,
                    row.fastq_1_url as String,
                    row.fastq_2_url as String,
                    row.fastq_1_md5 as String,
                    row.fastq_2_md5 as String
                )
            }

        if (params.limit) {
            def maxSamples = params.limit as int
            ch_ena = ch_ena.toList().flatMap { rows -> rows.take(maxSamples) }
        }

        DOWNLOAD_ENA(ch_ena)
        ch_reads = DOWNLOAD_ENA.out.reads
    }

    // 1. Raw read QC
    FASTQC(ch_reads)

    // 2. Adapter trimming & quality filtering
    FASTP(ch_reads)

    // 3. TB-Profiler lineage & resistance calling (pinned image + pinned who_v3 DB)
    TBPROFILER_PROFILE(FASTP.out.reads)

    // 4. Collate TB-Profiler predictions across all samples
    ch_tb_jsons = TBPROFILER_PROFILE.out.json
        .map { _sample_id, json_file -> json_file }
        .collect()
    TBPROFILER_COLLATE(ch_tb_jsons)

    // 5. Evaluate QC thresholds & flag failing samples
    ch_eval_script = Channel.value(file("${projectDir}/scripts/evaluate_qc.py", checkIfExists: true))
    EVALUATE_QC(
        ch_tb_jsons,
        TBPROFILER_PROFILE.out.genome_cov.collect(),
        FASTP.out.json.collect(),
        ch_eval_script
    )

    // 6. Aggregate QC reports into MultiQC
    ch_multiqc_files = Channel.empty()
        .mix(FASTQC.out.zip.map { _sample_id, zips -> zips })
        .mix(FASTP.out.json)
        .mix(TBPROFILER_PROFILE.out.json.map { _sample_id, json_file -> json_file })
        .collect()
    MULTIQC(ch_multiqc_files)
}
