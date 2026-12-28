#!/usr/bin/env python3
"""
Unit tests for Phase 5 low-frequency variant / heteroresistance detection,
manifest integration (including strict immutability of primary S/R/U calls),
known CRyPTIC cohort case (ERR4813953 embB p.Gln497Arg at 9.18% AF),
and exploratory pDST discordance linkage.

Uses only the Python 3 standard library.
"""

from __future__ import annotations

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

import analyze_heteroresistance_discordance as ahd  # noqa: E402
import build_manifests as bm  # noqa: E402
import detect_heteroresistance as dh  # noqa: E402
import validate_contracts as vc  # noqa: E402


class TestHeteroresistanceDetection(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.vocab_path = CONTRACTS_DIR / "drug_variant_vocabulary.v1.json"

        # Tiny synthetic reference carrying embB (codon 1 = CAG -> CGG = p.Gln1Arg, pos 102 A>G)
        # and rpoB (codon 1 = TCG -> TTG = p.Ser1Leu, pos 202 C>T)
        seq = ["A"] * 400
        seq[100:103] = list("CAG")  # 1-based 101..103 (embB codon 1)
        seq[200:203] = list("TCG")  # 1-based 201..203 (rpoB codon 1)
        self.fasta = self.root / "genome.fasta"
        self.fasta.write_text(">Chromosome\n" + "".join(seq) + "\n", encoding="utf-8")

        self.gff = self.root / "genome.gff"
        self.gff.write_text(
            "##gff-version 3\n"
            "Chromosome\tena\tgene\t101\t103\t.\t+\t.\tID=gene:Rv3795;Name=embB;biotype=protein_coding\n"
            "Chromosome\tena\tgene\t201\t203\t.\t+\t.\tID=gene:Rv0667;Name=rpoB;biotype=protein_coding\n",
            encoding="utf-8",
        )

        self.muts = self.root / "mutations.json"
        self.muts.write_text(
            json.dumps(
                {
                    "Rv3795": {
                        "p.Gln1Arg": {
                            "annotations": [
                                {"drug": "ethambutol", "confidence": "Assoc w R", "source": "WHOv3"}
                            ]
                        }
                    },
                    "Rv0667": {
                        "p.Ser1Leu": {
                            "annotations": [
                                {"drug": "rifampicin", "confidence": "Assoc w R", "source": "WHOv3"}
                            ]
                        }
                    },
                }
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_flags_sub_threshold_and_rejects_strand_bias_and_low_af(self) -> None:
        vcf = self.root / "lowfreq.vcf"
        vcf.write_text(
            "##fileformat=VCFv4.2\n"
            "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\n"
            # Valid 9.18% AF embB variant (9/98 reads, 5+/4-) -> FLAGGED (sub_threshold)
            "Chromosome\t102\t.\tA\tG\t120\tPASS\tDP=98;RO=89;AO=9;SAF=5;SAR=4\tGT:DP:AD\t0/1:98:89,9\n"
            # Single-strand biased 5.0% AF rpoB artifact (5/100 reads, 5+/0-) -> FILTERED:STRAND_BIAS
            "Chromosome\t202\t.\tC\tT\t60\tPASS\tDP=100;RO=95;AO=5;SAF=5;SAR=0\tGT:DP:AD\t0/1:100:95,5\n",
            encoding="utf-8",
        )

        res = dh.detect_heteroresistance(
            sample_id="SYNTH-HET-01",
            lowfreq_vcf=vcf,
            tbprofiler_json=None,
            reference_fasta=self.fasta,
            gff_path=self.gff,
            mutations_json=self.muts,
            vocabulary_json=self.vocab_path,
            min_af=0.03,
            max_af=0.25,
            min_depth=30,
            min_alt_reads=3,
            min_strand_reads=1,
        )

        self.assertEqual(res["summary"]["flagged_count"], 1)
        self.assertEqual(res["summary"]["sub_threshold_flagged_count"], 1)
        flag = res["heteroresistance_flags"][0]
        self.assertEqual(flag["drug_code"], "EMB")
        self.assertEqual(flag["gene"], "embB")
        self.assertEqual(flag["hgvs"], "p.Gln1Arg")
        self.assertAlmostEqual(flag["allele_frequency"], 0.0918, places=4)
        self.assertEqual(flag["depth"], 98)
        self.assertEqual(flag["source"], "low_freq_caller")

        # Confirm strand-biased rpoB candidate was explicitly filtered
        rpo_cand = [c for c in res["candidate_details"] if c["gene"] == "rpoB"][0]
        self.assertIn("STRAND_BIAS", rpo_cand["filter_status"])

        # Raising min_af above 0.10 removes the 9.18% flag deterministically
        res_strict = dh.detect_heteroresistance(
            sample_id="SYNTH-HET-01",
            lowfreq_vcf=vcf,
            tbprofiler_json=None,
            reference_fasta=self.fasta,
            gff_path=self.gff,
            mutations_json=self.muts,
            vocabulary_json=self.vocab_path,
            min_af=0.10,
        )
        self.assertEqual(res_strict["summary"]["flagged_count"], 0)

    def test_err4813953_known_case_flagged_without_changing_primary_s_call(self) -> None:
        """
        Reconstructs ERR4813953 (mixed lineage4.1.2.1;lineage4.3.3, EMB pDST=R,
        embB p.Gln497Arg at 9.18% AF, depth 98 in qc_fail_variants) and asserts:
          1. embB p.Gln497Arg is surfaced in heteroresistance_flags
          2. Primary EMB resistance call remains 'S' (flags NEVER mutate S/R calls)
          3. Emitted sample + batch manifests pass strict v1 schema validation.
        """
        tbp_err4813953 = {
            "main_lineage": "lineage4",
            "sub_lineage": "lineage4.1.2.1;lineage4.3.3",
            "drtype": "MDR-TB",
            "dr_variants": [
                {
                    "gene_name": "rpoB",
                    "locus_tag": "Rv0667",
                    "change": "p.Ser450Leu",
                    "nucleotide_change": "c.1349C>T",
                    "type": "missense_variant",
                    "freq": 1.0,
                    "depth": 110,
                    "filter": "pass",
                    "drugs": [{"drug": "rifampicin", "confidence": "Assoc w R"}],
                },
                {
                    "gene_name": "katG",
                    "locus_tag": "Rv1908c",
                    "change": "p.Ser315Thr",
                    "nucleotide_change": "c.944G>C",
                    "type": "missense_variant",
                    "freq": 1.0,
                    "depth": 108,
                    "filter": "pass",
                    "drugs": [{"drug": "isoniazid", "confidence": "Assoc w R"}],
                },
            ],
            "other_variants": [],
            "qc_fail_variants": [
                {
                    "gene_name": "embB",
                    "locus_tag": "Rv3795",
                    "change": "p.Gln497Arg",
                    "nucleotide_change": "c.1490A>G",
                    "type": "missense_variant",
                    "freq": 0.0918,
                    "depth": 98,
                    "filter": "fail_af",
                    "drugs": [{"drug": "ethambutol", "confidence": "Assoc w R"}],
                }
            ],
        }
        tbp_path = self.root / "ERR4813953.results.json"
        tbp_path.write_text(json.dumps(tbp_err4813953), encoding="utf-8")

        het_res = dh.detect_heteroresistance(
            sample_id="ERR4813953",
            lowfreq_vcf=None,
            tbprofiler_json=tbp_path,
            reference_fasta=None,
            gff_path=None,
            mutations_json=None,
            vocabulary_json=self.vocab_path,
        )
        self.assertEqual(het_res["summary"]["flagged_count"], 1)
        self.assertEqual(het_res["heteroresistance_flags"][0]["gene"], "embB")
        self.assertEqual(het_res["heteroresistance_flags"][0]["hgvs"], "p.Gln497Arg")
        self.assertAlmostEqual(het_res["heteroresistance_flags"][0]["allele_frequency"], 0.0918, places=4)

        # Build sample + batch manifest both WITHOUT and WITH external low_freq_caller flags
        vocab = vc.load_vocabulary(self.vocab_path)
        qc_dec = [
            {
                "sample_id": "ERR4813953",
                "status": "PASS",
                "reasons": [],
                "metrics": {
                    "mean_depth": 108.0,
                    "median_depth": 108.0,
                    "breadth_10x_pct": 99.1,
                    "pct_mapped": 99.6,
                    "contamination_estimate_pct": 0.0,
                    "contamination_method": "kraken2",
                    "q30_rate_pct": 94.0,
                    "gc_content_pct": 65.5,
                },
            }
        ]
        ref_info = {
            "reference": {"name": "Mycobacterium tuberculosis H37Rv", "accession": "NC_000962.3", "length_bp": 4411532, "sha256": None},
            "catalogue": {"name": "WHO MTB Mutation Catalogue", "version": "who_v3", "commit": "618cf0ff", "release_date": "2026-03-11"},
        }

        ext_flag = dict(het_res["heteroresistance_flags"][0])
        ext_flag["source"] = "low_freq_caller"

        sm_list, batch_manifest = bm.build_manifests(
            qc_decisions=qc_dec,
            tbprofiler_by_sample={"ERR4813953": tbp_err4813953},
            metadata_by_sample={"ERR4813953": {"sample_id": "ERR4813953", "batch_id": "CRYPTIC-TEST", "platform": "illumina", "assay": "wgs"}},
            reference_info=ref_info,
            tool_versions={"nextflow": "26.10.9", "tb_profiler": "7.0.1", "freebayes": "1.3.10"},
            vocab=vocab,
            pipeline_name="tb-drug-resistance-pipeline",
            pipeline_version="1.5.0",
            batch_id="CRYPTIC-TEST",
            heteroresistance_by_sample={"ERR4813953": [ext_flag]},
        )

        sm = sm_list[0]
        # Primary EMB call MUST remain 'S' despite embB p.Gln497Arg heteroresistance flag!
        emb_entry = next(r for r in sm["resistance"] if r["drug_code"] == "EMB")
        self.assertEqual(emb_entry["call"], "S")
        self.assertEqual(sm["dr_type"], "MDR-TB")
        # Deduplicated to 1 flag preferring low_freq_caller over qc_fail_variants
        self.assertEqual(len(sm["heteroresistance_flags"]), 1)
        self.assertEqual(sm["heteroresistance_flags"][0]["source"], "low_freq_caller")
        self.assertEqual(batch_manifest["summary"]["flagged_heteroresistance_samples"], 1)

        # Schema-validate both manifests
        sm_path = self.root / "ERR4813953.manifest.v1.json"
        bm_path = self.root / "batch_CRYPTIC-TEST.manifest.v1.json"
        sm_path.write_text(json.dumps(sm, indent=2), encoding="utf-8")
        bm_path.write_text(json.dumps(batch_manifest, indent=2), encoding="utf-8")
        self.assertEqual(vc.validate_sample_manifest(sm_path), [])
        self.assertEqual(vc.validate_batch_manifest(bm_path), [])


class TestExploratoryDiscordanceLinkage(unittest.TestCase):
    def test_committed_cryptic_discordance_summary_counts(self) -> None:
        disc_tsv = REPO_ROOT / "report" / "tables" / "discordant_cases.tsv"
        res = ahd.analyze_discordant_cases(disc_tsv)
        s = res["summary"]
        self.assertEqual(s["total_discordant_pairs"], 19)
        self.assertEqual(s["total_discordant_isolates"], 6)
        self.assertEqual(s["pandrug_swap_pairs"], 12)
        self.assertEqual(s["non_swap_discordant_pairs"], 7)
        self.assertEqual(s["pairs_with_sub_threshold_who_r_variant"], 1)
        self.assertEqual(s["pairs_with_any_het_flag_excluding_pandrug_swap"], 3)

        # Confirm ERR4813953 EMB is specifically categorized as sub_threshold_heteroresistance_fn
        err_emb = next(
            p for p in res["pairs"] if p["sample_id"] == "ERR4813953" and p["drug"] == "ethambutol"
        )
        self.assertEqual(err_emb["exploratory_category"], "sub_threshold_heteroresistance_fn")
        self.assertIn("embB p.Gln497Arg", err_emb["flagged_heteroresistance_variants"])


if __name__ == "__main__":
    unittest.main()
