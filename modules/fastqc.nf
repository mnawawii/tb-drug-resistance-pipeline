process FASTQC {
    tag "${sample_id}"
    label 'process_low'
    container 'quay.io/biocontainers/fastqc:0.13.0--hdfd78af_0'

    publishDir "${params.outdir}/qc/fastqc", mode: 'copy'

    input:
    tuple val(sample_id), path(reads)

    output:
    tuple val(sample_id), path("*.html"), emit: html
    tuple val(sample_id), path("*.zip"),  emit: zip

    script:
    """
    fastqc \\
        --threads ${task.cpus} \\
        --quiet \\
        ${reads}
    """
}
