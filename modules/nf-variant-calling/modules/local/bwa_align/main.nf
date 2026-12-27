process BWA_INDEX {
    tag "${reference.name}"
    label 'process_low'
    container 'quay.io/biocontainers/mulled-v2-fe8faa35dbf6dc65a0f7f5d4ea12e31a79f73e40:f45ad9036aa41bb10f875a330fa877d8869018a1-0@sha256:be6c03d4184f1665f6581698a76ac4d3b040c8ce79de302633089030a9066077'

    input:
    path reference

    output:
    path "${reference}",                      emit: fasta
    path "${reference}.fai",                  emit: fai
    path "${reference}.{amb,ann,bwt,pac,sa}", emit: index
    path "versions.yml",                      emit: versions

    script:
    """
    set -euo pipefail

    bwa index ${reference}
    samtools faidx ${reference}

    BWA_VER=\$(bwa 2>&1 | awk '/^Version:/ {print \$2; exit}' || true)
    SAMTOOLS_VER=\$(samtools --version | awk 'NR==1 {print \$2}')
    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        bwa: \${BWA_VER:-unknown}
        samtools: \${SAMTOOLS_VER}
    END_VERSIONS
    """
}

process BWA_ALIGN {
    tag "${sample_id}"
    label 'process_medium'
    container 'quay.io/biocontainers/mulled-v2-fe8faa35dbf6dc65a0f7f5d4ea12e31a79f73e40:f45ad9036aa41bb10f875a330fa877d8869018a1-0@sha256:be6c03d4184f1665f6581698a76ac4d3b040c8ce79de302633089030a9066077'

    publishDir "${params.outdir}/aligned", mode: 'copy', pattern: "*.{bam,bai,txt}"

    input:
    tuple val(sample_id), path(reads)
    path reference
    path bwa_index

    output:
    tuple val(sample_id), path("${sample_id}.sorted.bam"), path("${sample_id}.sorted.bam.bai"), emit: bam
    path "${sample_id}.flagstat.txt",                                                           emit: flagstat
    path "${sample_id}.stats.txt",                                                              emit: stats
    path "versions.yml",                                                                        emit: versions

    script:
    """
    set -euo pipefail

    bwa mem \\
        -t ${task.cpus} \\
        -R "@RG\\tID:${sample_id}\\tSM:${sample_id}\\tPL:ILLUMINA\\tLB:${sample_id}" \\
        ${reference} \\
        ${reads[0]} ${reads[1]} \\
        | samtools sort -@ ${task.cpus} -o ${sample_id}.sorted.bam -

    samtools index -@ ${task.cpus} ${sample_id}.sorted.bam
    samtools flagstat -@ ${task.cpus} ${sample_id}.sorted.bam > ${sample_id}.flagstat.txt
    samtools stats -@ ${task.cpus} ${sample_id}.sorted.bam > ${sample_id}.stats.txt

    BWA_VER=\$(bwa 2>&1 | awk '/^Version:/ {print \$2; exit}' || true)
    SAMTOOLS_VER=\$(samtools --version | awk 'NR==1 {print \$2}')
    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        bwa: \${BWA_VER:-unknown}
        samtools: \${SAMTOOLS_VER}
    END_VERSIONS
    """
}
