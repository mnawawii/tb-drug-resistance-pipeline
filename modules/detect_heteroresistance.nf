process DETECT_HETERORESISTANCE {
    tag "${sample_id}"
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/heteroresistance", mode: 'copy'

    input:
    tuple val(sample_id), path(bam), path(bai), path(tbprofiler_json)
    path vocabulary_json
    path detect_script
    path reannotate_script

    output:
    tuple val(sample_id), path("${sample_id}.heteroresistance.json"), emit: het_json
    tuple val(sample_id), path("${sample_id}.heteroresistance.tsv"),  emit: het_tsv
    tuple val(sample_id), path("${sample_id}.lowfreq.vcf.gz"), path("${sample_id}.lowfreq.vcf.gz.tbi"), emit: lowfreq_vcf
    path "versions.yml",                                              emit: versions

    script:
    def fb_min_af = Math.min(0.02d, params.het_min_af as double)
    def fb_min_alt = Math.min(2, params.het_min_alt_reads as int)
    def fb_min_cov = Math.min(10, params.het_min_depth as int)
    """
    set -euo pipefail

    DB_DIR="/usr/local/share/tbprofiler/${params.tbprofiler_db}"

    freebayes \\
        -f "\${DB_DIR}/genome.fasta" \\
        -t "\${DB_DIR}/genes.bed" \\
        --pooled-continuous \\
        --haplotype-length 0 \\
        --min-alternate-fraction ${fb_min_af} \\
        --min-alternate-count ${fb_min_alt} \\
        --min-coverage ${fb_min_cov} \\
        --min-mapping-quality ${params.het_min_mapq} \\
        --min-base-quality ${params.het_min_baseq} \\
        ${bam} \\
        | bcftools norm -m -any -f "\${DB_DIR}/genome.fasta" -Ou \\
        | bcftools sort -Oz -o ${sample_id}.lowfreq.vcf.gz

    tabix -p vcf ${sample_id}.lowfreq.vcf.gz

    python3 ${detect_script} \\
        --sample-id "${sample_id}" \\
        --lowfreq-vcf ${sample_id}.lowfreq.vcf.gz \\
        --tbprofiler-json ${tbprofiler_json} \\
        --reference-fasta "\${DB_DIR}/genome.fasta" \\
        --gff "\${DB_DIR}/genome.gff" \\
        --mutations-json "\${DB_DIR}/mutations.json" \\
        --vocabulary ${vocabulary_json} \\
        --min-af ${params.het_min_af} \\
        --max-af ${params.het_max_af} \\
        --min-depth ${params.het_min_depth} \\
        --min-alt-reads ${params.het_min_alt_reads} \\
        --min-strand-reads ${params.het_min_strand_reads} \\
        --primary-af-cutoff ${params.interp_min_af} \\
        --out-json ${sample_id}.heteroresistance.json \\
        --out-tsv ${sample_id}.heteroresistance.tsv

    FB_VER=\$(freebayes --version 2>&1 | sed -n 's/.*v\\([0-9][0-9.]*\\).*/\\1/p' | head -n 1 || echo "1.3.10")
    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        freebayes: "\${FB_VER:-1.3.10}"
    END_VERSIONS
    """
}
