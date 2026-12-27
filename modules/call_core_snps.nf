process CALL_CORE_SNPS {
    tag "${sample_id}"
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/phylogeny/per_sample", mode: 'copy'

    input:
    tuple val(sample_id), path(bam), path(bai)

    output:
    tuple val(sample_id), path("${sample_id}.core.vcf.gz"), path("${sample_id}.core.vcf.gz.tbi"), path("${sample_id}.callable.bed.gz"), emit: core_calls
    path "versions.yml",                                                                                                                emit: versions

    script:
    """
    set -euo pipefail

    DB_DIR="/usr/local/share/tbprofiler/${params.tbprofiler_db}"

    # 1. Call whole-genome haploid SNPs (excluding indels) with AD/DP for consensus filtering
    bcftools mpileup \\
        -f "\${DB_DIR}/genome.fasta" \\
        -q ${params.core_min_mapq} \\
        -Q ${params.core_min_baseq} \\
        --skip-indels \\
        -a FORMAT/AD,FORMAT/DP \\
        -Ou ${bam} \\
        | bcftools call -m -v --ploidy 1 -Oz -o ${sample_id}.core.vcf.gz

    tabix -p vcf ${sample_id}.core.vcf.gz

    # 2. Emit merged 0-based half-open BED of callable positions (depth >= core_min_depth)
    samtools depth \\
        -q ${params.core_min_baseq} \\
        -Q ${params.core_min_mapq} \\
        ${bam} \\
        | awk -v min_dp=${params.core_min_depth} '
            \$3 >= min_dp {
                pos0 = \$2 - 1
                if (in_iv && \$1 == chr && pos0 == end0) {
                    end0 = \$2
                } else {
                    if (in_iv) print chr "\\t" start0 "\\t" end0
                    chr = \$1; start0 = pos0; end0 = \$2; in_iv = 1
                }
            }
            END {
                if (in_iv) print chr "\\t" start0 "\\t" end0
            }
        ' | gzip -c > ${sample_id}.callable.bed.gz

    BCF_VER=\$(bcftools --version | head -n 1 | awk '{print \$2}' || echo "1.23.1")
    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        bcftools_core_snp: "\${BCF_VER:-1.23.1}"
    END_VERSIONS
    """
}
