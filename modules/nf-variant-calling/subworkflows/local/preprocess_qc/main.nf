include { FASTQC } from '../../../modules/local/fastqc/main'
include { FASTP  } from '../../../modules/local/fastp/main'

workflow PREPROCESS_QC {
    take:
    ch_reads // channel: tuple val(sample_id), path(reads)

    main:
    ch_versions = Channel.empty()

    FASTQC(ch_reads)
    ch_versions = ch_versions.mix(FASTQC.out.versions.first())

    FASTP(ch_reads)
    ch_versions = ch_versions.mix(FASTP.out.versions.first())

    emit:
    trimmed_reads = FASTP.out.reads
    fastqc_html   = FASTQC.out.html
    fastqc_zip    = FASTQC.out.zip
    fastp_json    = FASTP.out.json
    fastp_html    = FASTP.out.html
    versions      = ch_versions
}
