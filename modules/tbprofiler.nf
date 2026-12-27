process TBPROFILER_PROFILE {
    tag "${sample_id}"
    label 'process_high'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/tbprofiler", mode: 'copy', pattern: "results/*.results.{json,txt,csv}", saveAs: { filename -> file(filename).name }

    input:
    tuple val(sample_id), path(reads)

    output:
    tuple val(sample_id), path("results/${sample_id}.results.json"), emit: json
    path "results/${sample_id}.genome_cov.json",                     emit: genome_cov
    path "results/${sample_id}.results.txt",                         emit: txt
    path "results/${sample_id}.results.csv",                         emit: csv
    path "versions.yml",                                             emit: versions

    script:
    """
    set -euo pipefail

    export HOME="\$PWD"
    mkdir -p tmp

    # Verify pinned TB-Profiler resistance database name and commit hash
    DB_INFO=\$(tb-profiler list_db | awk -v db="${params.tbprofiler_db}" '\$1 == db {print \$1 "\\t" \$2}')
    if [ -z "\$DB_INFO" ]; then
        echo "ERROR: Required TB-Profiler database '${params.tbprofiler_db}' not found." >&2
        exit 1
    fi
    DB_COMMIT=\$(echo "\$DB_INFO" | cut -f2)
    if [ "${params.tbprofiler_db_commit}" != "" ] && [ "\$DB_COMMIT" != "${params.tbprofiler_db_commit}" ]; then
        echo "ERROR: TB-Profiler DB commit mismatch: expected ${params.tbprofiler_db_commit}, got \$DB_COMMIT" >&2
        exit 1
    fi

    tb-profiler profile \\
        -1 ${reads[0]} \\
        -2 ${reads[1]} \\
        -p ${sample_id} \\
        --platform illumina \\
        --db ${params.tbprofiler_db} \\
        --no_trim \\
        --txt \\
        --csv \\
        --threads ${task.cpus} \\
        --dir . \\
        --temp tmp

    # Measure exact H37Rv whole-genome breadth (>=10x) and mean depth before deleting BAM
    samtools depth -a bam/${sample_id}.bam | awk '
        BEGIN { total = 0; cov10 = 0; sum = 0 }
        { total++; sum += \$3; if (\$3 >= 10) cov10++ }
        END {
            mean = (total > 0) ? sum / total : 0;
            pct10 = (total > 0) ? (100.0 * cov10 / total) : 0;
            printf "{\\"sample_id\\":\\"${sample_id}\\",\\"genome_len\\":%d,\\"genome_mean_depth\\":%.2f,\\"genome_cov_10x_pct\\":%.2f}\\n", total, mean, pct10
        }
    ' > results/${sample_id}.genome_cov.json

    # Clean up large intermediate BAM/VCF files inside work dir
    rm -rf bam vcf tmp
    chmod -R a+rwX results

    TBP_VER=\$(tb-profiler version 2>&1 | awk '{for(i=1;i<=NF;i++) if(\$i ~ /^[0-9]+\\.[0-9]+/) {print \$i; exit}}' || echo "7.0.1")
    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        tb_profiler: \${TBP_VER:-7.0.1}
    END_VERSIONS
    """
}

process TBPROFILER_COLLATE {
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/collated", mode: 'copy'

    input:
    path json_files

    output:
    path "tbprofiler.txt",               emit: summary_txt
    path "tbprofiler.variants.txt",      emit: variants_txt, optional: true
    path "tbprofiler.lineage.txt",       emit: lineage_txt,  optional: true
    path "tbprofiler.*",                 emit: all_files

    script:
    """
    set -euo pipefail

    export HOME="\$PWD"
    mkdir -p results tmp
    cp ${json_files} results/

    tb-profiler collate \\
        --dir results \\
        --prefix tbprofiler \\
        --full \\
        --all_variants \\
        --mark_missing \\
        --db ${params.tbprofiler_db} \\
        --temp tmp
    """
}
