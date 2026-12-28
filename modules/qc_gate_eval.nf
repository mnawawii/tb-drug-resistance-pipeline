process QC_GATE_EVAL {
    tag "${sample_id}"
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/qc/decisions", mode: 'copy', pattern: "*.qc_decision.json"

    input:
    tuple val(sample_id), path(metrics_json), path(fastp_json), path(kraken2_report)
    path eval_gate_script

    output:
    tuple val(sample_id), path("${sample_id}.qc_decision.json"), emit: decision

    script:
    def krakenArg = kraken2_report ? "--kraken2-report ${kraken2_report}" : ""
    def reqContamArg = params.require_contamination_check ? "--require-contamination-check" : ""
    """
    set -euo pipefail

    python3 ${eval_gate_script} \\
        --sample-id "${sample_id}" \\
        --metrics-json ${metrics_json} \\
        --fastp-json ${fastp_json} \\
        ${krakenArg} \\
        --depth-metric "${params.qc_depth_metric}" \\
        --min-mean-depth ${params.min_mean_depth} \\
        --min-pct-mapped ${params.min_pct_mapped} \\
        --min-genome-cov-10x ${params.min_genome_cov_10x} \\
        --max-contamination-pct ${params.max_contamination_pct} \\
        --warn-mean-depth ${params.warn_mean_depth} \\
        --warn-pct-mapped ${params.warn_pct_mapped} \\
        --warn-genome-cov-10x ${params.warn_genome_cov_10x} \\
        --warn-contamination-pct ${params.warn_contamination_pct} \\
        --warn-q30-rate-pct ${params.warn_q30_rate_pct} \\
        ${reqContamArg} \\
        --out-json ${sample_id}.qc_decision.json
    """
}
