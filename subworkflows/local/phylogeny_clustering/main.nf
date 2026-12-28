include { CALL_CORE_SNPS     } from '../../../modules/call_core_snps'
include { CORE_SNP_ALIGNMENT } from '../../../modules/core_snp_alignment'
include { IQTREE_PHYLOGENY   } from '../../../modules/iqtree'

workflow PHYLOGENY_CLUSTERING {
    take:
    ch_bams // channel: [ val(sample_id), path(bam), path(bai) ]

    main:
    ch_versions = channel.empty()

    CALL_CORE_SNPS(ch_bams)
    ch_versions = ch_versions.mix(CALL_CORE_SNPS.out.versions.first())

    // Run masked core-SNP alignment & pairwise clustering when >=2 QC-passing samples exist
    ch_grouped = CALL_CORE_SNPS.out.core_calls
        .toList()
        .filter { rows -> rows.size() >= 2 }

    ch_vcfs = ch_grouped.map { rows -> rows.collect { row -> row[1] } }
    ch_tbis = ch_grouped.map { rows -> rows.collect { row -> row[2] } }
    ch_beds = ch_grouped.map { rows -> rows.collect { row -> row[3] } }
    ch_align_script = channel.value(file("${projectDir}/scripts/build_core_snp_alignment.py", checkIfExists: true))

    CORE_SNP_ALIGNMENT(ch_vcfs, ch_tbis, ch_beds, ch_align_script)

    // Run ML tree inference only when >=3 taxa and >=1 polymorphic core SNP exist
    ch_iqtree_ready = CORE_SNP_ALIGNMENT.out.alignment
        .combine(CORE_SNP_ALIGNMENT.out.fconst)
        .combine(CORE_SNP_ALIGNMENT.out.stats_json)
        .filter { _aln, _fc, stats_file ->
            def stats = new groovy.json.JsonSlurper().parseText(stats_file.text)
            return (stats.sample_ids.size() >= 3) && (stats.masking_stats.core_polymorphic_snp_sites >= 1)
        }

    ch_iq_aln    = ch_iqtree_ready.map { aln, _fc, _st -> aln }
    ch_iq_fconst = ch_iqtree_ready.map { _aln, fc, _st -> fc }

    IQTREE_PHYLOGENY(ch_iq_aln, ch_iq_fconst)
    ch_versions = ch_versions.mix(IQTREE_PHYLOGENY.out.versions)

    emit:
    alignment     = CORE_SNP_ALIGNMENT.out.alignment
    dist_tsv      = CORE_SNP_ALIGNMENT.out.dist_tsv
    dist_json     = CORE_SNP_ALIGNMENT.out.dist_json
    clusters_json = CORE_SNP_ALIGNMENT.out.clusters_json
    clusters_tsv  = CORE_SNP_ALIGNMENT.out.clusters_tsv
    stats_json    = CORE_SNP_ALIGNMENT.out.stats_json
    treefile      = IQTREE_PHYLOGENY.out.treefile
    versions      = ch_versions
}
