process INTERPRET_RESISTANCE {
    tag "${sample_id}"
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/interpretation", mode: 'copy'

    input:
    tuple val(sample_id), path(vcf), path(tbi), path(tbprofiler_json)
    path vocabulary_json
    path reannotate_script

    output:
    tuple val(sample_id), path("${sample_id}.independent_interp.json"),      emit: independent_json
    tuple val(sample_id), path("${sample_id}.interpretation_comparison.tsv"), emit: comparison_tsv
    tuple val(sample_id), path("${sample_id}.interpretation_comparison.json"), emit: comparison_json

    script:
    """
    set -euo pipefail

    DB_DIR="/usr/local/share/tbprofiler/${params.tbprofiler_db}"

    python3 ${reannotate_script} \\
        --sample-id "${sample_id}" \\
        --vcf ${vcf} \\
        --tbprofiler-json ${tbprofiler_json} \\
        --reference-fasta "\${DB_DIR}/genome.fasta" \\
        --gff "\${DB_DIR}/genome.gff" \\
        --mutations-json "\${DB_DIR}/mutations.json" \\
        --vocabulary ${vocabulary_json} \\
        --min-af ${params.interp_min_af} \\
        --min-depth ${params.interp_min_depth} \\
        --out-json ${sample_id}.independent_interp.json \\
        --out-comparison-tsv ${sample_id}.interpretation_comparison.tsv \\
        --out-comparison-json ${sample_id}.interpretation_comparison.json
    """
}
