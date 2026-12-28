process FASTQC {
    tag "${sample_id}"
    label 'process_low'
    container 'quay.io/biocontainers/fastqc:0.13.0--hdfd78af_0@sha256:edb831dc3579dce16f49c7d8fd664eb74d0cfc0ed54ad4ea19ef409d254be934'

    publishDir "${params.outdir}/qc/fastqc", mode: 'copy', pattern: "*.{html,zip}"

    input:
    tuple val(sample_id), path(reads)

    output:
    tuple val(sample_id), path("*.html"), emit: html
    tuple val(sample_id), path("*.zip"),  emit: zip
    path "versions.yml",                  emit: versions

    script:
    """
    set -euo pipefail

    fastqc \\
        --threads ${task.cpus} \\
        --quiet \\
        ${reads}

    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        fastqc: \$(fastqc --version | sed -e "s/FastQC v//g")
    END_VERSIONS
    """
}
