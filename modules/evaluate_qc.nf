process EVALUATE_QC {
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/qc", mode: 'copy'

    input:
    path json_files
    path genome_cov_jsons
    path fastp_jsons
    path eval_script

    output:
    path "qc_summary.tsv",  emit: tsv
    path "qc_summary.json", emit: json

    script:
    """
    set -euo pipefail

    python3 ${eval_script} \\
        --tbprofiler-dir . \\
        --fastp-dir . \\
        --depth-metric ${params.qc_depth_metric} \\
        --min-depth ${params.min_mean_depth} \\
        --min-pct-mapped ${params.min_pct_mapped} \\
        --min-genome-cov-10x ${params.min_genome_cov_10x} \\
        --out-tsv qc_summary.tsv \\
        --out-json qc_summary.json
    """
}
