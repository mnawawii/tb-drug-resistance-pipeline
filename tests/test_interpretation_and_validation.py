#!/usr/bin/env python3
"""
Unit tests for Phase 4:
  - Independent VCF WHO v3 re-annotation (+ strand coding, - strand coding,
    promoter, rRNA, WHO Group 3 U calls, sub-threshold filtering)
  - Side-by-side TB-Profiler vs independent annotator comparison
  - Manifest-driven pDST validation with explicit U-call handling
  - One-command baseline verification & reproducible figure regeneration parity
"""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
CONTRACTS_DIR = REPO_ROOT / "docs" / "contracts"
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(CONTRACTS_DIR))

import reannotate_vcf_who as rv  # noqa: E402
import run_validation_and_figures as rvf  # noqa: E402
import validate_predictions as vp  # noqa: E402


class TestIndependentVcfReannotation(unittest.TestCase):
    def setUp(self) -> None:
        self.vocab = json.loads((CONTRACTS_DIR / "drug_variant_vocabulary.v1.json").read_text(encoding="utf-8"))

        # Construct a tiny 300 bp synthetic chromosome containing:
        #   - Rv0667 (rpoB, + strand, pos 101..109): ATG TCG TAA -> codon 2 TCG (Ser) -> TTG (Leu) at gpos 105 C>T -> p.Ser2Leu
        #   - Rv1908c (katG, - strand, pos 201..209): revcomp(ATG AGC TAA) = TTA GCT CAT -> codon 2 AGC (Ser) -> ACC (Thr) at gpos 205 C>G (tx G>C) -> p.Ser2Thr
        #   - Rv1484 (inhA, + strand, pos 150..158): upstream promoter -15 at gpos 135 C>T -> c.-15C>T
        #   - EBG00000313325 (rrs, rRNA, + strand, pos 250..260): pos 254 A>G -> n.5A>G
        seq = ["A"] * 300
        # + strand rpoB at 1-based 101..109 (0-based 100..109)
        seq[100:109] = list("ATGTCGTAA")
        # + strand inhA promoter -15 at 1-based 135 (0-based 134)
        seq[134] = "C"
        seq[149:158] = list("ATGCCCTAA")
        # - strand katG at 1-based 201..209 (0-based 200..209): revcomp("ATGAGCTAA") = "TTAGCTCAT"
        seq[200:209] = list(rv.revcomp("ATGAGCTAA"))
        # + strand rrs at 1-based 250..260 (0-based 249..260)
        seq[249:260] = list("GCTAACGTACG")
        self.genome_seq = "".join(seq)

        self.loci = [
            {"locus_tag": "Rv0667", "gene_name": "rpoB", "start": 101, "end": 109, "strand": "+", "biotype": "protein_coding"},
            {"locus_tag": "Rv1484", "gene_name": "inhA", "start": 150, "end": 158, "strand": "+", "biotype": "protein_coding"},
            {"locus_tag": "Rv1908c", "gene_name": "katG", "start": 201, "end": 209, "strand": "-", "biotype": "protein_coding"},
            {"locus_tag": "EBG00000313325", "gene_name": "rrs", "start": 250, "end": 260, "strand": "+", "biotype": "rRNA"},
        ]
        self.mutations_db = {
            "Rv0667": {
                "p.Ser2Leu": {
                    "annotations": [{"drug": "rifampicin", "confidence": "Assoc w R", "comment": "canonical"}]
                }
            },
            "Rv1484": {
                "c.-15C>T": {
                    "annotations": [{"drug": "isoniazid", "confidence": "Assoc w R", "comment": "promoter"}]
                }
            },
            "Rv1908c": {
                "p.Ser2Thr": {
                    "annotations": [{"drug": "isoniazid", "confidence": "Assoc w R", "comment": "minus strand"}]
                }
            },
            "EBG00000313325": {
                "n.5A>G": {
                    "annotations": [{"drug": "amikacin", "confidence": "Uncertain significance", "comment": "group 3"}]
                }
            },
        }

    def test_reannotates_coding_minus_strand_promoter_rrna_and_compares_with_tbprofiler(self) -> None:
        vcf_text = (
            "##fileformat=VCFv4.2\n"
            "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tSYN01\n"
            "Chromosome\t105\t.\tC\tT\t200\tPASS\tDP=80\tGT:DP:AD\t1/1:80:0,80\n"
            "Chromosome\t135\t.\tC\tT\t150\tPASS\tDP=60\tGT:DP:AD\t0/1:60:57,3\n"
            "Chromosome\t205\t.\tC\tG\t180\tPASS\tDP=70\tGT:DP:AD\t1/1:70:0,70\n"
            "Chromosome\t254\t.\tA\tG\t190\tPASS\tDP=90\tGT:DP:AD\t1/1:90:0,90\n"
        )
        with tempfile.TemporaryDirectory() as td:
            vcf_path = Path(td) / "syn01.vcf"
            vcf_path.write_text(vcf_text, encoding="utf-8")
            ind = rv.reannotate_vcf(
                sample_id="SYN01",
                vcf_path=vcf_path,
                genome_seq=self.genome_seq,
                loci=self.loci,
                mutations_db=self.mutations_db,
                vocab=self.vocab,
                min_af=0.10,
                min_depth=10,
            )

        calls = {r["drug_code"]: r["call"] for r in ind["resistance"]}
        self.assertEqual(calls["RIF"], "R")
        self.assertEqual(calls["INH"], "R")
        self.assertEqual(calls["AMI"], "U")
        self.assertEqual(calls["EMB"], "S")

        # Promoter hit at AF=3/60=0.05 (<0.10) should be recorded in sub_threshold_resistance_hits
        self.assertEqual(len(ind["sub_threshold_resistance_hits"]), 1)
        self.assertEqual(ind["sub_threshold_resistance_hits"][0]["hgvs"], "c.-15C>T")

        # Side-by-side comparison against matching TB-Profiler JSON
        tb_json = {
            "dr_variants": [
                {"gene_name": "rpoB", "change": "p.Ser2Leu", "drugs": [{"drug": "rifampicin", "confidence": "Assoc w R"}]},
                {"gene_name": "katG", "change": "p.Ser2Thr", "drugs": [{"drug": "isoniazid", "confidence": "Assoc w R"}]},
            ],
            "other_variants": [
                {"gene_name": "rrs", "change": "n.5A>G", "drugs": [{"drug": "amikacin", "confidence": "Uncertain significance"}]},
            ],
        }
        cmp = rv.compare_interpretations("SYN01", ind, tb_json, self.vocab)
        self.assertEqual(cmp["exact_matches"], 13)
        self.assertEqual(cmp["binary_rs_matches"], 13)
        self.assertEqual(cmp["call_discordances"], 0)


class TestManifestDrivenValidationAndUHandling(unittest.TestCase):
    def test_validate_predictions_consumes_batch_manifest_and_reports_u_sensitivity(self) -> None:
        batch_manifest = {
            "schema_version": "1.0.0",
            "batch_id": "VAL-BATCH-01",
            "samples": [
                {
                    "sample_id": "SYN-001",
                    "qc": {"status": "PASS", "reasons": [], "metrics": {"mean_depth": 80.0, "median_depth": 80.0, "breadth_10x_pct": 99.0, "pct_mapped": 99.5}},
                    "lineage": {"main_lineage": "lineage2", "sub_lineage": "lineage2.2.1", "mixed_infection": False},
                    "dr_type": "RR-TB",
                    "resistance": [
                        {"drug_code": "RIF", "drug_name": "rifampicin", "call": "R", "supporting_variants": [{"gene": "rpoB", "hgvs": "p.Ser450Leu", "allele_frequency": 1.0, "depth": 80, "who_confidence_grade": "Assoc w R"}]},
                        {"drug_code": "INH", "drug_name": "isoniazid", "call": "S", "supporting_variants": []},
                        {"drug_code": "EMB", "drug_name": "ethambutol", "call": "S", "supporting_variants": []},
                        {"drug_code": "LEV", "drug_name": "levofloxacin", "call": "S", "supporting_variants": []},
                        {"drug_code": "MXF", "drug_name": "moxifloxacin", "call": "S", "supporting_variants": []},
                        {"drug_code": "AMI", "drug_name": "amikacin", "call": "U", "supporting_variants": [{"gene": "rrs", "hgvs": "n.-187C>T", "allele_frequency": 1.0, "depth": 90, "who_confidence_grade": "Uncertain significance"}]},
                    ],
                    "heteroresistance_flags": [],
                },
                {
                    "sample_id": "SYN-002",
                    "qc": {"status": "FAIL", "reasons": ["LOW_GENOME_COV_10X"], "metrics": {"mean_depth": 50.0, "median_depth": 50.0, "breadth_10x_pct": 85.0, "pct_mapped": 99.0}},
                    "lineage": None,
                    "dr_type": "Not_Evaluated",
                    "resistance": [],
                    "heteroresistance_flags": [],
                },
            ],
        }
        pdst_csv = (
            "sample_id,ena_sample,site,resistance_class,"
            "rifampicin,isoniazid,ethambutol,levofloxacin,moxifloxacin,amikacin,"
            "rifampicin_mic,isoniazid_mic,ethambutol_mic,levofloxacin_mic,moxifloxacin_mic,amikacin_mic,"
            "rifampicin_quality,isoniazid_quality,ethambutol_quality,levofloxacin_quality,moxifloxacin_quality,amikacin_quality\n"
            "SYN-001,ERS1,site.01,RR-TB,R,S,S,S,S,S,>4,0.05,1.0,0.5,0.25,0.5,HIGH,HIGH,HIGH,HIGH,HIGH,HIGH\n"
            "SYN-002,ERS2,site.01,Susceptible,S,S,S,S,S,S,0.12,0.05,1.0,0.5,0.25,0.5,HIGH,HIGH,HIGH,HIGH,HIGH,HIGH\n"
        )
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bm_path = root / "batch.manifest.v1.json"
            pdst_path = root / "pdst.csv"
            outdir = root / "val_out"
            bm_path.write_text(json.dumps(batch_manifest), encoding="utf-8")
            pdst_path.write_text(pdst_csv, encoding="utf-8")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = vp.main(["--batch-manifest", str(bm_path), "--pdst-file", str(pdst_path), "--outdir", str(outdir)])
            self.assertEqual(rc, 0)
            summary = json.loads((outdir / "validation_summary.json").read_text(encoding="utf-8"))

        self.assertEqual(summary["input_mode"], "results_manifest_v1")
        self.assertEqual(summary["exclusions"]["qc_failed_ids"], ["SYN-002"])
        # Primary maps AMI 'U' -> 'S' (TN=1), whereas sensitivity_analysis_u_excluded excludes it (n_geno_u_excluded=1, n_evaluated=0)
        self.assertEqual(summary["primary_analysis_qc_pass"]["metrics_by_drug"]["rifampicin"]["tp"], 1)
        self.assertEqual(summary["primary_analysis_qc_pass"]["metrics_by_drug"]["amikacin"]["tn"], 1)
        self.assertEqual(summary["primary_analysis_qc_pass"]["metrics_by_drug"]["amikacin"]["n_geno_u_mapped_to_s"], 1)
        self.assertEqual(summary["sensitivity_analysis_u_excluded"]["metrics_by_drug"]["amikacin"]["n_geno_u_excluded"], 1)
        self.assertEqual(summary["sensitivity_analysis_u_excluded"]["metrics_by_drug"]["amikacin"]["n_evaluated"], 0)


class TestOneCommandBaselineFigureParity(unittest.TestCase):
    def test_verify_baseline_reproduces_155_of_174_and_byte_identical_svgs(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = rvf.verify_baseline()
        self.assertEqual(rc, 0, f"Baseline verification failed:\n{buf.getvalue()}")
        out = buf.getvalue()
        self.assertIn("155/174 (89.08%)", out)
        self.assertIn("19 discordant pairs across 6 isolates", out)
        self.assertIn("qc_coverage_depth.svg: YES", out)
        self.assertIn("lineage_distribution.svg: YES", out)
        self.assertIn("performance_wilson_ci.svg: YES", out)


if __name__ == "__main__":
    unittest.main()
