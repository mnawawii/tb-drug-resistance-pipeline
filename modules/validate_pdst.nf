process VALIDATE_PDST {
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/validation", mode: 'copy'

    input:
    path batch_manifest
    path pdst_file
    path validate_script

    output:
    path "validation_metrics.tsv",  emit: metrics_tsv
    path "discordant_cases.tsv",    emit: discordant_tsv
    path "validation_summary.json", emit: summary_json

    script:
    """
    set -euo pipefail

    python3 ${validate_script} \\
        --batch-manifest ${batch_manifest} \\
        --pdst-file ${pdst_file} \\
        --outdir .
    """
}
