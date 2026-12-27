process PLOT_PHYLOGENY {
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/phylogeny/figures", mode: 'copy'

    input:
    path treefile
    path dist_tsv
    path clusters_json
    path batch_manifest
    path plot_script

    output:
    path "phylogeny_annotated.svg",  emit: tree_svg
    path "snp_distance_heatmap.svg", emit: heatmap_svg

    script:
    """
    set -euo pipefail

    python3 ${plot_script} \\
        --treefile ${treefile} \\
        --dist-tsv ${dist_tsv} \\
        --clusters-json ${clusters_json} \\
        --batch-manifest ${batch_manifest} \\
        --out-tree-svg phylogeny_annotated.svg \\
        --out-heatmap-svg snp_distance_heatmap.svg
    """
}
