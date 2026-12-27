process IQTREE_PHYLOGENY {
    label 'process_medium'
    container 'quay.io/biocontainers/iqtree:3.1.4--h8471819_0@sha256:6e5792be5219238604dcf8b7b8ba6677c49b7764e410475dd00cbc691594fc63'

    publishDir "${params.outdir}/phylogeny", mode: 'copy', pattern: "core_snps.{treefile,iqtree,log}"

    input:
    path alignment_fa
    path fconst_txt

    output:
    path "core_snps.treefile", emit: treefile
    path "core_snps.iqtree",   emit: report
    path "core_snps.log",      emit: log_file
    path "versions.yml",       emit: versions

    script:
    """
    set -euo pipefail

    FCONST=\$(tr -d '[:space:]' < ${fconst_txt})
    N_TAXA=\$(grep -c '^>' ${alignment_fa} || echo 0)
    SEQ_LEN=\$(awk 'BEGIN{len=0} /^>/{if(len>0) exit; next} {len+=length(\$0)} END{print len}' ${alignment_fa})

    if [ "\${N_TAXA}" -lt 3 ] || [ "\${SEQ_LEN}" -lt 1 ]; then
        echo "ERROR: IQTREE_PHYLOGENY requires >=3 taxa and >=1 core SNP site (got taxa=\${N_TAXA}, sites=\${SEQ_LEN})." >&2
        exit 1
    fi

    FCONST_FLAG=""
    if [ "\${FCONST}" != "0,0,0,0" ] && [ -n "\${FCONST}" ]; then
        FCONST_FLAG="-fconst \${FCONST}"
    fi

    # Attempt GTR+G with UFBoot (-B 1000) when >=4 taxa and >=4 sites; fall back to GTR+G ML without UFBoot if too few informative sites
    if [ "\${N_TAXA}" -ge 4 ] && [ "\${SEQ_LEN}" -ge 4 ]; then
        if ! iqtree -s ${alignment_fa} -m GTR+G \${FCONST_FLAG} -B 1000 -seed ${params.phylo_seed} -T ${task.cpus} -pre core_snps --redo; then
            echo "WARN: Retrying IQ-TREE without UFBoot (-B 1000) due to low parsimony-informative site count." >&2
            iqtree -s ${alignment_fa} -m GTR+G \${FCONST_FLAG} -seed ${params.phylo_seed} -T ${task.cpus} -pre core_snps --redo
        fi
    else
        iqtree -s ${alignment_fa} -m GTR+G \${FCONST_FLAG} -seed ${params.phylo_seed} -T ${task.cpus} -pre core_snps --redo
    fi

    IQ_VER=\$(iqtree --version 2>&1 | sed -n 's/.*version \\([0-9][0-9.]*\\).*/\\1/p' | head -n 1 || echo "3.1.4")
    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        iqtree: "\${IQ_VER:-3.1.4}"
    END_VERSIONS
    """
}
