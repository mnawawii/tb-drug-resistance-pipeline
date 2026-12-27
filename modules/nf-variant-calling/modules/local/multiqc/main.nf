process MULTIQC {
    label 'process_low'
    container 'quay.io/biocontainers/multiqc:1.35--pyhdfd78af_2@sha256:ceace1ca5329886d92600c225d34a523020c163b1599403e44c8d895d2dfb2a2'

    publishDir "${params.outdir}/multiqc", mode: 'copy', pattern: "multiqc_*"

    input:
    path '*'

    output:
    path "multiqc_report.html", emit: report
    path "multiqc_data",        emit: data
    path "versions.yml",        emit: versions

    script:
    """
    set -euo pipefail

    export HOME="\$PWD"
    export MPLCONFIGDIR="\$PWD/.matplotlib"
    export XDG_CACHE_HOME="\$PWD/.cache"

    multiqc . --force

    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        multiqc: \$(multiqc --version | sed -e "s/multiqc, version //g")
    END_VERSIONS
    """
}
