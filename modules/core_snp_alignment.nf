process CORE_SNP_ALIGNMENT {
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/phylogeny", mode: 'copy'

    input:
    path core_vcfs
    path core_tbis
    path callable_beds
    path align_script

    output:
    path "core_snps.aln.fa",          emit: alignment
    path "fconst.txt",                emit: fconst
    path "snp_distance_matrix.tsv",   emit: dist_tsv
    path "snp_distance_matrix.json",  emit: dist_json
    path "clusters.json",             emit: clusters_json
    path "clusters.tsv",              emit: clusters_tsv
    path "alignment_stats.json",      emit: stats_json

    script:
    def mask_dr = params.mask_dr_genes ? 'true' : 'false'
    """
    set -euo pipefail

    DB_DIR="/usr/local/share/tbprofiler/${params.tbprofiler_db}"
    mkdir -p core_in
    cp *.core.vcf.gz *.callable.bed.gz core_in/

    python3 ${align_script} \\
        --input-dir core_in \\
        --reference-fasta "\${DB_DIR}/genome.fasta" \\
        --mask-bed "\${DB_DIR}/mask.bed" \\
        --genes-bed "\${DB_DIR}/genes.bed" \\
        --mask-dr-genes ${mask_dr} \\
        --core-min-depth ${params.core_min_depth} \\
        --core-min-af ${params.core_min_af} \\
        --core-min-call-rate ${params.core_min_call_rate} \\
        --cluster-threshold ${params.cluster_snp_threshold} \\
        --cluster-tight-threshold ${params.cluster_tight_snp_threshold} \\
        --outdir .
    """
}
