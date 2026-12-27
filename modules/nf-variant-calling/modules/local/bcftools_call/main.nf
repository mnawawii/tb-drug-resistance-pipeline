process BCFTOOLS_CALL {
    tag "${sample_id}"
    label 'process_medium'
    container 'quay.io/biocontainers/bcftools:1.25@sha256:029a49c916c4080cd1d71ce36906cbd97381dd19e4e769b017986a00598fe647'

    publishDir "${params.outdir}/variants", mode: 'copy', pattern: "*.{vcf.gz,tbi,txt}"

    input:
    tuple val(sample_id), path(bam), path(bai)
    path reference
    path fai

    output:
    tuple val(sample_id), path("${sample_id}.filtered.vcf.gz"), path("${sample_id}.filtered.vcf.gz.tbi"), emit: vcf
    path "${sample_id}.bcftools_stats.txt",                                                               emit: stats
    path "versions.yml",                                                                                  emit: versions

    script:
    """
    set -euo pipefail

    bcftools mpileup \\
        --threads ${task.cpus} \\
        -Ou \\
        -f ${reference} \\
        --annotate FORMAT/AD,FORMAT/DP,INFO/AD \\
        ${bam} \\
        | bcftools call \\
            --threads ${task.cpus} \\
            -mv \\
            -Ob \\
            -o ${sample_id}.raw.bcf

    bcftools filter \\
        --threads ${task.cpus} \\
        -i "QUAL>=${params.min_qual} && INFO/DP>=${params.min_depth}" \\
        -Oz \\
        -o ${sample_id}.filtered.vcf.gz \\
        ${sample_id}.raw.bcf

    bcftools index -t ${sample_id}.filtered.vcf.gz
    bcftools stats ${sample_id}.filtered.vcf.gz > ${sample_id}.bcftools_stats.txt

    BCFTOOLS_VER=\$(bcftools --version | awk 'NR==1 {print \$2}')
    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        bcftools: \${BCFTOOLS_VER}
    END_VERSIONS
    """
}
