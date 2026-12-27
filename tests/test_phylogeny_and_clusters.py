#!/usr/bin/env python3
"""
Unit tests for Phase 6 masked core-SNP alignment, PE/PPE & DR-gene masking,
pairwise SNP distance calculation, 5/12-SNP single-linkage clustering,
Results Manifest v1 cluster/phylogeny schema integration, and Newick midpoint
rooting + static SVG figure generation.

Uses only the Python 3 standard library.
"""

from __future__ import annotations

import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
CONTRACTS_DIR = REPO_ROOT / "docs" / "contracts"
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(CONTRACTS_DIR))

import build_core_snp_alignment as bcs  # noqa: E402
import build_manifests as bm  # noqa: E402
import plot_phylogeny_and_clusters as ppc  # noqa: E402
import validate_contracts as vc  # noqa: E402


def _write_gz(path: Path, content: str) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        fh.write(content)


def _make_vcf(sample_id: str, records: list[tuple[int, str, str, int, int]]) -> str:
    """records: list of (pos_1based, ref, alt, ref_ad, alt_ad)"""
    lines = [
        "##fileformat=VCFv4.2",
        f"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\t{sample_id}",
    ]
    for pos, ref, alt, rad, aad in records:
        dp = rad + aad
        gt = "1" if aad >= rad else "0"
        lines.append(f"Chromosome\t{pos}\t.\t{ref}\t{alt}\t100\t.\tDP={dp}\tGT:DP:AD\t{gt}:{dp}:{rad},{aad}")
    return "\n".join(lines) + "\n"


class TestCoreSnpMaskingAndClustering(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        # 500 bp synthetic chromosome: all A
        self.fasta = self.root / "genome.fasta"
        self.fasta.write_text(">Chromosome\n" + ("A" * 500) + "\n", encoding="utf-8")
        # mask.bed: [50, 100) (PE/PPE)
        self.mask_bed = self.root / "mask.bed"
        self.mask_bed.write_text("Chromosome\t50\t100\n", encoding="utf-8")
        # genes.bed: [150, 200) (DR gene)
        self.genes_bed = self.root / "genes.bed"
        self.genes_bed.write_text("Chromosome\t150\t200\n", encoding="utf-8")

        # 4 samples:
        #   SYN-01: baseline unmasked SNP at pos 210 (A->G)
        #   SYN-02: pos 210 + 3 unmasked SNPs (220,221,222) + 2 masked PE/PPE SNPs (60,70) + 1 DR-gene SNP (160)
        #           -> distance to SYN-01 = 3 when mask_dr_genes=True, 4 when mask_dr_genes=False
        #   SYN-03: pos 210 + 8 unmasked SNPs (230..237) -> distance to SYN-01 = 8 (clusters at 12, singleton at 5)
        #   SYN-04: 20 unmasked SNPs (300..319) -> distant singleton (>20 SNPs from all)
        spec = {
            "SYN-01": [(210, "A", "G", 0, 40)],
            "SYN-02": [
                (210, "A", "G", 0, 40),
                (220, "A", "C", 0, 40), (221, "A", "C", 0, 40), (222, "A", "C", 0, 40),
                (60, "A", "T", 0, 40), (70, "A", "T", 0, 40),  # inside mask.bed
                (160, "A", "T", 0, 40),                        # inside genes.bed
            ],
            "SYN-03": [(210, "A", "G", 0, 40)] + [(230 + i, "A", "T", 0, 40) for i in range(8)],
            "SYN-04": [(300 + i, "A", "C", 0, 40) for i in range(20)],
        }
        self.inputs = []
        for sid, recs in spec.items():
            vcf = self.root / f"{sid}.core.vcf.gz"
            bed = self.root / f"{sid}.callable.bed.gz"
            _write_gz(vcf, _make_vcf(sid, recs))
            _write_gz(bed, "Chromosome\t0\t500\n")
            self.inputs.append((sid, vcf, bed))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_masks_pe_ppe_and_dr_genes_and_splits_5_vs_12_snp_clusters(self) -> None:
        res_masked = bcs.build_core_snp_alignment(
            sample_inputs=self.inputs,
            reference_fasta=self.fasta,
            mask_bed=self.mask_bed,
            genes_bed=self.genes_bed,
            mask_dr_genes=True,
            cluster_threshold=12,
            cluster_tight_threshold=5,
        )
        dist = res_masked["distance_matrix"]
        self.assertEqual(dist["SYN-01"]["SYN-02"], 3)   # PE/PPE (2) + DR gene (1) excluded
        self.assertEqual(dist["SYN-01"]["SYN-03"], 8)
        self.assertEqual(dist["SYN-02"]["SYN-03"], 11)
        self.assertEqual(dist["SYN-01"]["SYN-04"], 21)

        # Confirm masking counters
        ms = res_masked["masking_stats"]
        self.assertEqual(ms["total_excluded_mask_bed_calls"], 2)
        self.assertEqual(ms["total_excluded_dr_gene_calls"], 1)
        self.assertEqual(ms["unmasked_genome_bp"], 400)  # 500 - 50 (mask) - 50 (dr)

        # Primary threshold (12 SNPs): SYN-01, SYN-02, SYN-03 form CLUST-01 (size 3); SYN-04 singleton
        pc = res_masked["primary_clustering"]
        self.assertEqual(pc["cluster_count"], 1)
        self.assertEqual(pc["per_sample"]["SYN-01"]["cluster_id"], "CLUST-01")
        self.assertEqual(pc["per_sample"]["SYN-02"]["cluster_id"], "CLUST-01")
        self.assertEqual(pc["per_sample"]["SYN-03"]["cluster_id"], "CLUST-01")
        self.assertEqual(pc["per_sample"]["SYN-03"]["cluster_size"], 3)
        self.assertIsNone(pc["per_sample"]["SYN-04"]["cluster_id"])
        self.assertEqual(pc["per_sample"]["SYN-01"]["nearest_neighbour_id"], "SYN-02")
        self.assertEqual(pc["per_sample"]["SYN-01"]["nearest_neighbour_snp_distance"], 3)

        # Tight threshold (5 SNPs): SYN-01 & SYN-02 form CLUST-01 (size 2); SYN-03 & SYN-04 are singletons
        tc = res_masked["tight_clustering"]
        self.assertEqual(tc["cluster_count"], 1)
        self.assertEqual(tc["per_sample"]["SYN-01"]["cluster_id"], "CLUST-01")
        self.assertEqual(tc["per_sample"]["SYN-02"]["cluster_id"], "CLUST-01")
        self.assertEqual(tc["per_sample"]["SYN-02"]["cluster_size"], 2)
        self.assertIsNone(tc["per_sample"]["SYN-03"]["cluster_id"])

        # Disabling mask_dr_genes includes pos 160 -> SYN-01/SYN-02 distance increases from 3 to 4
        res_unmasked_dr = bcs.build_core_snp_alignment(
            sample_inputs=self.inputs,
            reference_fasta=self.fasta,
            mask_bed=self.mask_bed,
            genes_bed=self.genes_bed,
            mask_dr_genes=False,
        )
        self.assertEqual(res_unmasked_dr["distance_matrix"]["SYN-01"]["SYN-02"], 4)
        self.assertEqual(res_unmasked_dr["masking_stats"]["total_excluded_dr_gene_calls"], 0)

    def test_manifest_cluster_integration_and_svg_rendering(self) -> None:
        res = bcs.build_core_snp_alignment(
            sample_inputs=self.inputs,
            reference_fasta=self.fasta,
            mask_bed=self.mask_bed,
            genes_bed=self.genes_bed,
            mask_dr_genes=True,
        )
        outdir = self.root / "phylo_out"
        bcs.write_outputs(res, outdir)

        clusters_data = json.loads((outdir / "clusters.json").read_text(encoding="utf-8"))
        vocab = vc.load_vocabulary(CONTRACTS_DIR / "drug_variant_vocabulary.v1.json")
        qc_decisions = []
        tb_by_sample = {}
        meta_by_sample = {}
        for sid in ("SYN-01", "SYN-02", "SYN-03", "SYN-04"):
            qc_decisions.append(
                {
                    "sample_id": sid,
                    "status": "PASS",
                    "reasons": [],
                    "metrics": {
                        "mean_depth": 80.0,
                        "median_depth": 80.0,
                        "breadth_10x_pct": 99.0,
                        "pct_mapped": 99.5,
                        "contamination_estimate_pct": 0.0,
                        "contamination_method": "kraken2",
                        "q30_rate_pct": 95.0,
                        "gc_content_pct": 65.5,
                    },
                }
            )
            tb_by_sample[sid] = {
                "main_lineage": "lineage2" if sid != "SYN-04" else "lineage4",
                "sub_lineage": "lineage2.2.1" if sid != "SYN-04" else "lineage4.3.3",
                "drtype": "MDR-TB" if sid != "SYN-04" else "Susceptible",
                "dr_variants": [],
                "other_variants": [],
                "qc_fail_variants": [],
            }
            meta_by_sample[sid] = {
                "sample_id": sid,
                "batch_id": "PHYLO-UNIT-01",
                "platform": "illumina",
                "assay": "wgs",
            }
        ref_info = {
            "reference": {"name": "Mycobacterium tuberculosis H37Rv", "accession": "NC_000962.3", "length_bp": 4411532, "sha256": None},
            "catalogue": {"name": "WHO MTB Mutation Catalogue", "version": "who_v3", "commit": "618cf0ff", "release_date": "2026-03-11"},
        }
        sm_list, batch_manifest = bm.build_manifests(
            qc_decisions=qc_decisions,
            tbprofiler_by_sample=tb_by_sample,
            metadata_by_sample=meta_by_sample,
            reference_info=ref_info,
            tool_versions={"nextflow": "26.10.9", "tb_profiler": "7.0.1", "iqtree": "3.1.4"},
            vocab=vocab,
            pipeline_name="tb-drug-resistance-pipeline",
            pipeline_version="1.6.0",
            batch_id="PHYLO-UNIT-01",
            clusters_data=clusters_data,
            has_phylogeny_tree=True,
            has_snp_distance_matrix=True,
        )

        # Validate schema for all 4 sample manifests + batch manifest
        bm_path = self.root / "batch_PHYLO-UNIT-01.manifest.v1.json"
        bm_path.write_text(json.dumps(batch_manifest, indent=2), encoding="utf-8")
        self.assertEqual(vc.validate_batch_manifest(bm_path), [])
        self.assertEqual(batch_manifest["summary"]["cluster_count"], 1)
        self.assertEqual(batch_manifest["artifacts"]["phylogeny_tree"], "results/phylogeny/core_snps.treefile")
        self.assertEqual(batch_manifest["artifacts"]["snp_distance_matrix"], "results/phylogeny/snp_distance_matrix.tsv")

        for sm in sm_list:
            sp = self.root / f"{sm['sample_id']}.manifest.v1.json"
            sp.write_text(json.dumps(sm, indent=2), encoding="utf-8")
            self.assertEqual(vc.validate_sample_manifest(sp), [])
            self.assertIsNotNone(sm["cluster"])

        # Test Newick parsing, midpoint rooting, and SVG rendering
        tree_file = self.root / "core_snps.treefile"
        tree_file.write_text("((SYN-01:0.001,SYN-02:0.002)99:0.005,SYN-03:0.008,SYN-04:0.030);\n", encoding="utf-8")
        raw = ppc.parse_newick(tree_file.read_text(encoding="utf-8"))
        rooted = ppc.midpoint_root(raw)
        leaves = ppc.get_leaf_order(rooted)
        self.assertEqual(set(leaves), {"SYN-01", "SYN-02", "SYN-03", "SYN-04"})

        tree_svg = self.root / "phylogeny_annotated.svg"
        heat_svg = self.root / "snp_distance_heatmap.svg"
        annotations = ppc._load_sample_annotations(bm_path)
        ppc.render_annotated_tree_svg(rooted, annotations, clusters_data, tree_svg)
        ppc.render_distance_heatmap_svg(leaves, res["distance_matrix"], annotations, clusters_data, heat_svg)

        tree_text = tree_svg.read_text(encoding="utf-8")
        heat_text = heat_svg.read_text(encoding="utf-8")
        self.assertIn("<svg", tree_text)
        self.assertIn("NOT AN OUTBREAK DATASET", tree_text)
        self.assertIn("CLUST-01", tree_text)
        self.assertIn("<svg", heat_text)
        self.assertIn("NOT AN OUTBREAK DATASET", heat_text)
        self.assertIn(">21<", heat_text)


if __name__ == "__main__":
    unittest.main()
