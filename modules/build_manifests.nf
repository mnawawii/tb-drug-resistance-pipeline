process BUILD_MANIFESTS {
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/manifests", mode: 'copy', pattern: "manifests/**", saveAs: { fn -> fn.replaceFirst(/^manifests\//, '') }
    publishDir "${params.outdir}/qc",        mode: 'copy', pattern: "qc_summary.{tsv,json}"

    input:
    path qc_decisions
    path tbprofiler_jsons
    path heteroresistance_jsons
    path clusters_files
    path tree_files
    path metadata_json
    path reference_info
    path version_files, stageAs: 'versions/v*.yml'
    path contracts_dir
    path build_script

    output:
    path "manifests/samples/*.manifest.v1.json", emit: sample_manifests
    path "manifests/batch_*.manifest.v1.json",   emit: batch_manifest
    path "qc_summary.tsv",                       emit: qc_tsv
    path "qc_summary.json",                      emit: qc_json

    script:
    """
    set -euo pipefail

    mkdir -p qc_in tbp_in het_in manifests/samples
    cp *.qc_decision.json qc_in/
    shopt -s nullglob
    for f in *.results.json; do
        cp "\$f" tbp_in/
    done
    for f in *.heteroresistance.json; do
        cp "\$f" het_in/
    done
    shopt -u nullglob

    CLUSTER_ARGS=""
    if [ -f "clusters.json" ]; then
        CLUSTER_ARGS="--clusters-json clusters.json --has-snp-distance-matrix"
    fi
    TREE_ARGS=""
    if [ -f "core_snps.treefile" ]; then
        TREE_ARGS="--has-phylogeny-tree"
    fi

    python3 ${build_script} \\
        --qc-decisions-dir qc_in \\
        --tbprofiler-dir tbp_in \\
        --heteroresistance-dir het_in \\
        \${CLUSTER_ARGS} \\
        \${TREE_ARGS} \\
        --metadata-json ${metadata_json} \\
        --reference-info ${reference_info} \\
        --versions-dir versions \\
        --contracts-dir ${contracts_dir} \\
        --pipeline-name "${workflow.manifest.name}" \\
        --pipeline-version "${workflow.manifest.version}" \\
        --nextflow-version "${nextflow.version}" \\
        --batch-id "${params.batch_id}" \\
        --out-manifests-dir manifests \\
        --out-qc-tsv qc_summary.tsv \\
        --out-qc-json qc_summary.json
    """
}
