process KRAKEN2_BUILD_TEST_DB {
    label 'process_low'
    container 'quay.io/biocontainers/kraken2:2.17.2--pl5321h3be2455_0@sha256:db5d772d9df323cf0ddc644fb9793c0fca25b61f86469be42f1a9f5b903b9fdf'

    input:
    path h37rv_targets_fa

    output:
    path "kraken2_test_db", emit: db
    path "versions.yml",    emit: versions

    script:
    """
    set -euo pipefail

    mkdir -p kraken2_test_db/taxonomy kraken2_test_db/library

    # Minimal valid NCBI-format taxonomy (root=1 -> Bacteria=2 -> MTBC=77643 -> MTB=1773; decoy non-MTB=562)
    cat <<'EOF' > kraken2_test_db/taxonomy/nodes.dmp
1	|	1	|	no rank	|	-	|	8	|	0	|	1	|	0	|	0	|	0	|	0	|	0	|	|
2	|	1	|	superkingdom	|	-	|	0	|	0	|	11	|	0	|	0	|	0	|	0	|	0	|	|
77643	|	2	|	species group	|	-	|	0	|	0	|	11	|	0	|	0	|	0	|	0	|	0	|	|
1773	|	77643	|	species	|	-	|	0	|	0	|	11	|	0	|	0	|	0	|	0	|	0	|	|
562	|	2	|	species	|	-	|	0	|	0	|	11	|	0	|	0	|	0	|	0	|	0	|	|
EOF

    cat <<'EOF' > kraken2_test_db/taxonomy/names.dmp
1	|	root	|		|	scientific name	|
2	|	Bacteria	|		|	scientific name	|
77643	|	Mycobacterium tuberculosis complex	|		|	scientific name	|
1773	|	Mycobacterium tuberculosis	|		|	scientific name	|
562	|	Escherichia coli	|		|	scientific name	|
EOF

    # Deterministic 20 kb synthetic non-MTB decoy contig (cross-language LCG, seed=9001)
    perl -e '
        my \$state = 9001;
        my @b = ("A","C","G","T");
        print ">decoy_non_mtb|kraken:taxid|562\\n";
        my \$seq = "";
        for (1..20000) {
            \$state = (\$state * 1103515245 + 12345) & 0x7fffffff;
            \$seq .= \$b[(\$state >> 16) & 3];
        }
        for (my \$i = 0; \$i < length(\$seq); \$i += 80) {
            print substr(\$seq, \$i, 80), "\\n";
        }
    ' > decoy_non_mtb.fa

    kraken2-build --add-to-library ${h37rv_targets_fa} --db kraken2_test_db
    kraken2-build --add-to-library decoy_non_mtb.fa --db kraken2_test_db
    kraken2-build --build --db kraken2_test_db --kmer-len 31 --minimizer-len 25 --minimizer-spaces 4 --threads ${task.cpus}

    KRAKEN_VER=\$(kraken2 --version | awk 'NR==1 {print \$3}')
    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        kraken2: \${KRAKEN_VER}
    END_VERSIONS
    """
}

process KRAKEN2_CONTAMINATION {
    tag "${sample_id}"
    label 'process_medium'
    maxForks 1
    container 'quay.io/biocontainers/kraken2:2.17.2--pl5321h3be2455_0@sha256:db5d772d9df323cf0ddc644fb9793c0fca25b61f86469be42f1a9f5b903b9fdf'

    publishDir "${params.outdir}/qc/kraken2", mode: 'copy', pattern: "*.kraken2.report.txt"

    input:
    tuple val(sample_id), path(reads)
    path kraken2_db

    output:
    tuple val(sample_id), path("${sample_id}.kraken2.report.txt"), emit: report
    path "versions.yml",                                           emit: versions

    script:
    """
    set -euo pipefail

    kraken2 \\
        --db ${kraken2_db} \\
        --memory-mapping \\
        --threads ${task.cpus} \\
        --paired \\
        --report ${sample_id}.kraken2.report.txt \\
        --output /dev/null \\
        ${reads[0]} ${reads[1]}

    KRAKEN_VER=\$(kraken2 --version | awk 'NR==1 {print \$3}')
    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        kraken2: \${KRAKEN_VER}
    END_VERSIONS
    """
}
