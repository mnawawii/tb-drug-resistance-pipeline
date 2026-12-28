process GENERATE_REPORTS {
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/reports", mode: 'copy', pattern: "reports/**", saveAs: { fn -> fn.replaceFirst(/^reports\//, '') }

    input:
    path batch_manifest
    path contracts_dir
    path report_script

    output:
    path "reports/batch_*.report.html",  emit: batch_report
    path "reports/samples/*.report.html", emit: sample_reports

    script:
    """
    set -euo pipefail

    python3 ${report_script} \\
        --batch-manifest ${batch_manifest} \\
        --contracts-dir ${contracts_dir} \\
        --outdir reports
    """
}
