process MULTIQC {
    label 'process_low'
    container 'quay.io/biocontainers/multiqc:1.35--pyhdfd78af_2'

    publishDir "${params.outdir}/multiqc", mode: 'copy'

    input:
    path '*'

    output:
    path "multiqc_report.html", emit: report
    path "multiqc_data",        emit: data

    script:
    """
    export HOME="\$PWD"
    export MPLCONFIGDIR="\$PWD/.matplotlib"
    export XDG_CACHE_HOME="\$PWD/.cache"

    multiqc . --force
    """
}
