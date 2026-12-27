#!/usr/bin/env python3
"""
Generate a self-contained HTML validation report and standalone SVG figures
from pipeline QC, TB-Profiler, and Phase 3 validation outputs.

Research use only — not a clinical diagnostic tool.
Uses only the Python standard library.
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
import html
import json
from pathlib import Path
import shutil
from typing import Any


PRIMARY_DRUGS = (
    ("rifampicin", "RIF"),
    ("isoniazid", "INH"),
    ("ethambutol", "EMB"),
    ("levofloxacin", "LEV"),
    ("moxifloxacin", "MXF"),
    ("amikacin", "AMI"),
)


def esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def build_qc_svg(samples: list[dict[str, Any]], thresholds: dict[str, Any]) -> str:
    """Scatter plot: Genome median depth (x) vs Genome >=10x coverage breadth (y)."""
    w, h = 760, 320
    ml, mr, mt, mb = 64, 30, 32, 52
    pw, ph = w - ml - mr, h - mt - mb

    min_depth = float(thresholds.get("min_depth", 30.0))
    min_cov = float(thresholds.get("min_genome_cov_10x", 95.0))

    max_x = max(145.0, max((float(s["genome_median_depth"] or 0) for s in samples), default=140.0) + 10.0)
    min_y, max_y = 84.0, 100.5

    def sx(x: float) -> float:
        return ml + (max(0.0, min(x, max_x)) / max_x) * pw

    def sy(y: float) -> float:
        clamped = max(min_y, min(y, max_y))
        return mt + ph - ((clamped - min_y) / (max_y - min_y)) * ph

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-label="Genome median depth versus genome breadth at 10x coverage">',
        '<rect width="100%" height="100%" fill="#ffffff" rx="8"/>',
        f'<text x="{ml}" y="20" font-family="Inter,system-ui,sans-serif" font-size="13" font-weight="600" fill="#0f172a">'
        'WGS Depth vs. Genome Coverage Breadth (&gt;=10x) across 30 CRyPTIC Isolates</text>',
        # Pass zone shading
        f'<rect x="{sx(min_depth):.1f}" y="{sy(100.0):.1f}" '
        f'width="{sx(max_x)-sx(min_depth):.1f}" height="{sy(min_cov)-sy(100.0):.1f}" '
        'fill="#f0fdfa" stroke="none"/>',
    ]

    # Grid lines
    for ytick in (85, 90, 95, 100):
        yy = sy(ytick)
        parts.append(f'<line x1="{ml}" y1="{yy:.1f}" x2="{w-mr}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(
            f'<text x="{ml-8}" y="{yy+4:.1f}" text-anchor="end" font-family="ui-monospace,monospace" '
            f'font-size="10" fill="#64748b">{ytick}%</text>'
        )
    for xtick in (0, 30, 60, 90, 120, 140):
        if xtick > max_x:
            continue
        xx = sx(xtick)
        parts.append(f'<line x1="{xx:.1f}" y1="{mt}" x2="{xx:.1f}" y2="{h-mb}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(
            f'<text x="{xx:.1f}" y="{h-mb+16}" text-anchor="middle" font-family="ui-monospace,monospace" '
            f'font-size="10" fill="#64748b">{xtick}x</text>'
        )

    # Threshold lines
    parts.append(
        f'<line x1="{sx(min_depth):.1f}" y1="{mt}" x2="{sx(min_depth):.1f}" y2="{h-mb}" '
        'stroke="#0f766e" stroke-width="1.5" stroke-dasharray="5 4"/>'
    )
    parts.append(
        f'<line x1="{ml}" y1="{sy(min_cov):.1f}" x2="{w-mr}" y2="{sy(min_cov):.1f}" '
        'stroke="#0f766e" stroke-width="1.5" stroke-dasharray="5 4"/>'
    )
    parts.append(
        f'<text x="{sx(min_depth)+5:.1f}" y="{mt+13}" font-family="ui-monospace,monospace" '
        f'font-size="10" fill="#0f766e">min depth {min_depth:.0f}x</text>'
    )
    parts.append(
        f'<text x="{w-mr-4}" y="{sy(min_cov)-5:.1f}" text-anchor="end" font-family="ui-monospace,monospace" '
        f'font-size="10" fill="#0f766e">min cov &gt;=10x: {min_cov:.0f}%</text>'
    )

    # Axes
    parts.append(f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{h-mb}" stroke="#94a3b8" stroke-width="1.2"/>')
    parts.append(f'<line x1="{ml}" y1="{h-mb}" x2="{w-mr}" y2="{h-mb}" stroke="#94a3b8" stroke-width="1.2"/>')
    parts.append(
        f'<text x="{ml+pw/2:.1f}" y="{h-12}" text-anchor="middle" font-family="Inter,system-ui,sans-serif" '
        'font-size="11" fill="#475569">Genome Median Depth (x)</text>'
    )
    parts.append(
        f'<text x="16" y="{mt+ph/2:.1f}" text-anchor="middle" font-family="Inter,system-ui,sans-serif" '
        f'font-size="11" fill="#475569" transform="rotate(-90 16 {mt+ph/2:.1f})">Genome Breadth &gt;=10x (%)</text>'
    )

    # Points
    for s in samples:
        x = float(s.get("genome_median_depth") or 0)
        y = float(s.get("genome_cov_10x_pct") or 0)
        passed = s.get("qc_status") == "PASS"
        fill = "#0f766e" if passed else "#dc2626"
        cx, cy = sx(x), sy(y)
        title = f"{s['sample_id']} ({s['qc_status']}): depth={x}x, cov10x={y}%, mapped={s.get('pct_reads_mapped')}%"
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{5.5 if not passed else 4.5}" '
            f'fill="{fill}" fill-opacity="0.85" stroke="#ffffff" stroke-width="1.2">'
            f'<title>{esc(title)}</title></circle>'
        )
        if not passed:
            parts.append(
                f'<text x="{cx-8:.1f}" y="{cy+4:.1f}" text-anchor="end" font-family="ui-monospace,monospace" '
                f'font-size="10" font-weight="600" fill="#b91c1c">{esc(s["sample_id"])} ({y:.1f}%)</text>'
            )

    parts.append("</svg>")
    return "\n".join(parts)


def build_lineage_svg(samples: list[dict[str, Any]]) -> str:
    """Horizontal bar chart of TB-Profiler main and sub-lineage counts."""
    sub_counts = Counter(s.get("sub_lineage") or "NA" for s in samples)
    main_counts = Counter(s.get("main_lineage") or "NA" for s in samples)
    items = sub_counts.most_common()

    w = 820
    row_h = 26
    mt, mb, ml, mr = 46, 30, 265, 70
    h = mt + mb + len(items) * row_h
    pw = w - ml - mr
    max_n = max((n for _, n in items), default=1)

    color_map = {
        "lineage1": "#6366f1",
        "lineage2": "#0f766e",
        "lineage3": "#d97706",
        "lineage4": "#0284c7",
    }

    main_summary = " · ".join(f"{k}: {v}" for k, v in sorted(main_counts.items()))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        'role="img" aria-label="Mycobacterium tuberculosis lineage distribution across 30 isolates">',
        '<rect width="100%" height="100%" fill="#ffffff" rx="8"/>',
        f'<text x="16" y="22" font-family="Inter,system-ui,sans-serif" font-size="13" font-weight="600" fill="#0f172a">'
        'M. tuberculosis Sub-lineage Distribution (n = 30)</text>',
        f'<text x="16" y="38" font-family="ui-monospace,monospace" font-size="10" fill="#64748b">'
        f'Main lineages: {esc(main_summary)}</text>',
    ]

    for idx, (sub, count) in enumerate(items):
        y = mt + idx * row_h
        bar_w = (count / max_n) * pw
        main_key = sub.split(".")[0].split(";")[0]
        bar_color = "#dc2626" if ";" in sub else color_map.get(main_key, "#475569")
        label = sub + (" (mixed)" if ";" in sub else "")
        parts.append(
            f'<text x="{ml-10}" y="{y+16}" text-anchor="end" font-family="ui-monospace,monospace" '
            f'font-size="11" fill="#334155">{esc(label)}</text>'
        )
        parts.append(
            f'<rect x="{ml}" y="{y+4}" width="{max(4.0, bar_w):.1f}" height="16" rx="4" fill="{bar_color}" fill-opacity="0.88"/>'
        )
        parts.append(
            f'<text x="{ml+bar_w+8:.1f}" y="{y+16}" font-family="ui-monospace,monospace" '
            f'font-size="11" font-weight="600" fill="#0f172a">{count}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)


def build_heatmap_svg(
    phenotypes: list[dict[str, str]],
    tb_jsons: dict[str, dict[str, Any]],
    qc_map: dict[str, dict[str, Any]],
) -> str:
    """30 samples x 6 drugs concordance heatmap (TP, TN, FP, FN, QC-FAIL)."""
    w = 780
    cell_w, cell_h = 74, 21
    ml, mt, mb = 250, 64, 42
    h = mt + len(phenotypes) * cell_h + mb

    colors = {
        "TP": ("#0f766e", "#ffffff"),
        "TN": ("#e2e8f0", "#334155"),
        "FP": ("#f59e0b", "#0f172a"),
        "FN": ("#dc2626", "#ffffff"),
        "QC-FAIL": ("#cbd5e1", "#475569"),
    }

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        'role="img" aria-label="Per-sample genotype versus phenotype drug resistance heatmap">',
        '<rect width="100%" height="100%" fill="#ffffff" rx="8"/>',
        '<text x="16" y="22" font-family="Inter,system-ui,sans-serif" font-size="13" font-weight="600" fill="#0f172a">'
        'Genotype vs. Phenotype Resistance Concordance Matrix (30 Isolates x 6 Drugs)</text>',
        '<text x="16" y="38" font-family="ui-monospace,monospace" font-size="10" fill="#64748b">'
        'Cell text: Phenotype/Genotype (R/S). Hover cells for mutations. ERR2184327 excluded from primary metrics (QC FAIL).</text>',
    ]

    # Column headers
    for ci, (_drug, code) in enumerate(PRIMARY_DRUGS):
        cx = ml + ci * cell_w + cell_w / 2
        parts.append(
            f'<text x="{cx:.1f}" y="{mt-10}" text-anchor="middle" font-family="ui-monospace,monospace" '
            f'font-size="11" font-weight="700" fill="#0f172a">{code}</text>'
        )

    for ri, row in enumerate(phenotypes):
        sid = row["sample_id"]
        cls = row["resistance_class"]
        y = mt + ri * cell_h
        qc_status = qc_map.get(sid, {}).get("qc_status", "PASS")
        tb = tb_jsons.get(sid, {})
        sub_lin = tb.get("sub_lineage") or "NA"

        label_color = "#991b1b" if qc_status == "FAIL" else "#1e293b"
        parts.append(
            f'<text x="{ml-10}" y="{y+14}" text-anchor="end" font-family="ui-monospace,monospace" '
            f'font-size="10" fill="{label_color}">{esc(sid)} · {esc(cls)}</text>'
        )

        # Build drug -> variants map
        drug_vars: dict[str, list[str]] = {d: [] for d, _ in PRIMARY_DRUGS}
        for v in tb.get("dr_variants", []) or []:
            for entry in v.get("drugs") or v.get("annotation") or []:
                d = entry.get("drug")
                if d in drug_vars:
                    drug_vars[d].append(f"{v.get('gene_name')} {v.get('change')} (AF={v.get('freq')})")

        for ci, (drug, _code) in enumerate(PRIMARY_DRUGS):
            x = ml + ci * cell_w
            pheno = row.get(drug, "NA")
            geno = "R" if drug_vars[drug] else "S"
            if qc_status == "FAIL":
                status = "QC-FAIL"
            elif pheno == "R" and geno == "R":
                status = "TP"
            elif pheno == "S" and geno == "S":
                status = "TN"
            elif pheno == "S" and geno == "R":
                status = "FP"
            else:
                status = "FN"

            bg, fg = colors[status]
            mut_str = "; ".join(drug_vars[drug]) if drug_vars[drug] else "none"
            tip = f"{sid} ({sub_lin}) | {drug}: pDST={pheno} (MIC {row.get(drug+'_mic')}), Pred={geno} [{status}] | DR vars: {mut_str}"
            parts.append(
                f'<g><rect x="{x+2}" y="{y+2}" width="{cell_w-4}" height="{cell_h-4}" rx="3" fill="{bg}">'
                f'<title>{esc(tip)}</title></rect>'
                f'<text x="{x+cell_w/2:.1f}" y="{y+14}" text-anchor="middle" font-family="ui-monospace,monospace" '
                f'font-size="9.5" font-weight="600" fill="{fg}">{pheno}/{geno}'
                f'{"*" if status in ("FP","FN") else ""}</text></g>'
            )

    # Legend
    ly = h - 18
    lx = ml
    for label, key in [
        ("TP (R/R)", "TP"),
        ("TN (S/S)", "TN"),
        ("FP (S/R*)", "FP"),
        ("FN (R/S*)", "FN"),
        ("QC-FAIL (excl.)", "QC-FAIL"),
    ]:
        bg, _ = colors[key]
        parts.append(f'<rect x="{lx}" y="{ly-10}" width="12" height="12" rx="2" fill="{bg}"/>')
        parts.append(
            f'<text x="{lx+16}" y="{ly}" font-family="ui-monospace,monospace" font-size="10" fill="#334155">{label}</text>'
        )
        lx += 98

    parts.append("</svg>")
    return "\n".join(parts)


def build_performance_svg(metrics_by_drug: dict[str, dict[str, Any]]) -> str:
    """Forest/interval plot of Sensitivity and Specificity with 95% Wilson CIs per drug."""
    w = 800
    row_h = 46
    ml, mr, mt, mb = 160, 155, 48, 44
    h = mt + mb + len(PRIMARY_DRUGS) * row_h
    pw = w - ml - mr

    def sx(pct: float) -> float:
        return ml + (max(0.0, min(pct, 100.0)) / 100.0) * pw

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        'role="img" aria-label="Sensitivity and specificity with 95 percent Wilson confidence intervals per drug">',
        '<rect width="100%" height="100%" fill="#ffffff" rx="8"/>',
        '<text x="16" y="22" font-family="Inter,system-ui,sans-serif" font-size="13" font-weight="600" fill="#0f172a">'
        'Genotypic Prediction Performance per Drug (n = 29 QC-Passing Isolates, 95% Wilson CIs)</text>',
        '<circle cx="24" cy="38" r="4" fill="#0f766e"/>'
        '<text x="33" y="42" font-family="ui-monospace,monospace" font-size="10" fill="#334155">Sensitivity</text>'
        '<circle cx="122" cy="38" r="4" fill="#0284c7"/>'
        '<text x="131" y="42" font-family="ui-monospace,monospace" font-size="10" fill="#334155">Specificity</text>',
    ]

    for tick in (0, 25, 50, 75, 100):
        xx = sx(tick)
        parts.append(f'<line x1="{xx:.1f}" y1="{mt}" x2="{xx:.1f}" y2="{h-mb}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(
            f'<text x="{xx:.1f}" y="{h-mb+16}" text-anchor="middle" font-family="ui-monospace,monospace" '
            f'font-size="10" fill="#64748b">{tick}%</text>'
        )

    for idx, (drug, code) in enumerate(PRIMARY_DRUGS):
        m = metrics_by_drug[drug]
        y_mid = mt + idx * row_h + row_h / 2
        y_sens = y_mid - 8
        y_spec = y_mid + 8

        parts.append(
            f'<text x="{ml-12}" y="{y_mid+4:.1f}" text-anchor="end" font-family="Inter,system-ui,sans-serif" '
            f'font-size="12" font-weight="600" fill="#0f172a">{drug.capitalize()} ({code})</text>'
        )
        # Sensitivity CI
        s_pt, s_lo, s_hi = m["sensitivity_pct"], m["sensitivity_ci_low_pct"], m["sensitivity_ci_high_pct"]
        parts.append(
            f'<line x1="{sx(s_lo):.1f}" y1="{y_sens:.1f}" x2="{sx(s_hi):.1f}" y2="{y_sens:.1f}" '
            'stroke="#0f766e" stroke-width="2.5" stroke-linecap="round"/>'
        )
        parts.append(f'<circle cx="{sx(s_pt):.1f}" cy="{y_sens:.1f}" r="4.5" fill="#0f766e"/>')
        parts.append(
            f'<text x="{w-mr+10}" y="{y_sens+3.5:.1f}" font-family="ui-monospace,monospace" font-size="10" fill="#0f766e">'
            f'Se {s_pt:.1f}% ({s_lo:.1f}-{s_hi:.1f})</text>'
        )
        # Specificity CI
        sp_pt, sp_lo, sp_hi = m["specificity_pct"], m["specificity_ci_low_pct"], m["specificity_ci_high_pct"]
        parts.append(
            f'<line x1="{sx(sp_lo):.1f}" y1="{y_spec:.1f}" x2="{sx(sp_hi):.1f}" y2="{y_spec:.1f}" '
            'stroke="#0284c7" stroke-width="2.5" stroke-linecap="round"/>'
        )
        parts.append(f'<circle cx="{sx(sp_pt):.1f}" cy="{y_spec:.1f}" r="4.5" fill="#0284c7"/>')
        parts.append(
            f'<text x="{w-mr+10}" y="{y_spec+3.5:.1f}" font-family="ui-monospace,monospace" font-size="10" fill="#0284c7">'
            f'Sp {sp_pt:.1f}% ({sp_lo:.1f}-{sp_hi:.1f})</text>'
        )

    parts.append(
        f'<text x="{ml+pw/2:.1f}" y="{h-10}" text-anchor="middle" font-family="Inter,system-ui,sans-serif" '
        'font-size="11" fill="#475569">Metric Percentage (%) with 95% Wilson Score Confidence Interval</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def render_html(
    provenance: dict[str, Any],
    qc_summary: dict[str, Any],
    validation: dict[str, Any],
    qc_svg: str,
    lineage_svg: str,
    heatmap_svg: str,
    perf_svg: str,
) -> str:
    samples = qc_summary["samples"]
    excl = validation["exclusions"]
    metrics = validation["primary_analysis_qc_pass"]["metrics_by_drug"]
    discordant = validation["primary_analysis_qc_pass"]["discordant_cases"]
    policy = validation["exclusion_policy"]
    limitations = validation["limitations"]

    total_eval = sum(metrics[d]["n_evaluated"] for d, _ in PRIMARY_DRUGS)
    total_conc = sum(metrics[d]["tp"] + metrics[d]["tn"] for d, _ in PRIMARY_DRUGS)
    conc_pct = (100.0 * total_conc / total_eval) if total_eval else 0.0
    unique_disc_samples = len({c["sample_id"] for c in discordant})

    # Per-drug metrics rows
    metric_rows_html = []
    for drug, code in PRIMARY_DRUGS:
        m = metrics[drug]
        metric_rows_html.append(
            f"<tr>"
            f"<td><strong>{esc(drug.capitalize())}</strong> <code>{code}</code></td>"
            f"<td>{m['n_evaluated']} <span class='muted'>({m['n_pheno_r']}R / {m['n_pheno_s']}S)</span></td>"
            f"<td>{m['tp']}</td><td>{m['tn']}</td><td>{m['fp']}</td><td>{m['fn']}</td>"
            f"<td><strong>{m['sensitivity_pct']:.2f}%</strong><br><span class='muted'>({m['sensitivity_ci_low_pct']:.2f}–{m['sensitivity_ci_high_pct']:.2f})</span></td>"
            f"<td><strong>{m['specificity_pct']:.2f}%</strong><br><span class='muted'>({m['specificity_ci_low_pct']:.2f}–{m['specificity_ci_high_pct']:.2f})</span></td>"
            f"<td>{m['ppv_pct']:.2f}%<br><span class='muted'>({m['ppv_ci_low_pct']:.2f}–{m['ppv_ci_high_pct']:.2f})</span></td>"
            f"<td>{m['npv_pct']:.2f}%<br><span class='muted'>({m['npv_ci_low_pct']:.2f}–{m['npv_ci_high_pct']:.2f})</span></td>"
            f"</tr>"
        )

    # QC rows
    qc_rows_html = []
    for s in samples:
        badge = (
            "<span class='badge pass'>PASS</span>"
            if s["qc_status"] == "PASS"
            else f"<span class='badge fail'>FAIL</span> <span class='muted'>{esc(s['qc_flags'])}</span>"
        )
        qc_rows_html.append(
            f"<tr>"
            f"<td><code>{esc(s['sample_id'])}</code></td>"
            f"<td>{badge}</td>"
            f"<td>{s['genome_median_depth']}x</td>"
            f"<td>{s['target_median_depth']}x</td>"
            f"<td>{s['pct_reads_mapped']}%</td>"
            f"<td>{s['genome_cov_10x_pct']}%</td>"
            f"<td>{s['q30_rate_after']}%</td>"
            f"<td><code>{esc(s['sub_lineage'])}</code></td>"
            f"<td>{esc(s['drtype'])}</td>"
            f"</tr>"
        )

    # Discordant rows
    def fmt_var_badges(vlist: list[dict[str, Any]]) -> str:
        if not vlist:
            return "<span class='muted'>none</span>"
        out = []
        for v in vlist:
            out.append(
                f"<div><code>{esc(v['gene'])} {esc(v['change'])}</code> "
                f"<span class='muted'>(depth={v['depth']}, AF={v['freq']}, {esc(v['confidence'])})</span></div>"
            )
        return "".join(out)

    disc_rows_html = []
    for c in discordant:
        dtype_cls = "fp" if c["discordance_type"] == "FP" else "fn"
        hyps_html = "".join(f"<li>{esc(h)}</li>" for h in c["hypotheses"])
        other_or_fail = []
        if c["qc_fail_variants"]:
            other_or_fail.append(
                "<div class='subhead'>qc_fail_variants:</div>" + fmt_var_badges(c["qc_fail_variants"])
            )
        if c["other_variants"]:
            # Show non-'Not assoc w R' first, capped cleanly for readability
            notable = [
                v for v in c["other_variants"]
                if "Not assoc w R" not in (v.get("confidence") or "")
            ] or c["other_variants"][:2]
            other_or_fail.append(
                "<div class='subhead'>other_variants (Group 3 / uncatalogued):</div>"
                + fmt_var_badges(notable[:4])
            )
        extra_vars_html = "".join(other_or_fail) or "<span class='muted'>none</span>"
        disc_rows_html.append(
            f"<tr>"
            f"<td><code>{esc(c['sample_id'])}</code><br><span class='muted'>{esc(c['sub_lineage'])} · {c['genome_median_depth']}x</span></td>"
            f"<td><strong>{esc(c['drug'].capitalize())}</strong></td>"
            f"<td><span class='badge {dtype_cls}'>{esc(c['discordance_type'])}</span></td>"
            f"<td><strong>{esc(c['phenotypic_dst'])}</strong> <span class='muted'>({esc(c['mic_mg_l'])} mg/L)</span> → <strong>{esc(c['genotypic_prediction'])}</strong></td>"
            f"<td>{fmt_var_badges(c['dr_variants'])}{extra_vars_html}</td>"
            f"<td><ul class='hyp-list'>{hyps_html}</ul></td>"
            f"</tr>"
        )

    lims_html = "".join(f"<li>{esc(item)}</li>" for item in limitations)
    policy_html = "".join(
        f"<li><strong>{esc(k.replace('_', ' ').capitalize())}:</strong> {esc(v)}</li>"
        for k, v in policy.items()
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>tb-drug-resistance-pipeline — WGS Drug-Resistance Validation Report</title>
<style>
  :root {{
    --bg: #f8fafc;
    --card: #ffffff;
    --border: #e2e8f0;
    --ink: #0f172a;
    --muted: #64748b;
    --teal: #0f766e;
    --teal-soft: #f0fdfa;
    --amber-soft: #fffbeb;
    --amber-ink: #92400e;
    --red-soft: #fef2f2;
    --red-ink: #991b1b;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: Inter, ui-sans-serif, system-ui, -apple-system, sans-serif;
    line-height: 1.55;
    font-size: 14px;
  }}
  .wrap {{ max-width: 1120px; margin: 0 auto; padding: 28px 20px 60px; }}
  .disclaimer {{
    background: var(--amber-soft);
    border: 1px solid #fcd34d;
    color: var(--amber-ink);
    border-radius: 8px;
    padding: 10px 14px;
    font-size: 13px;
    margin-bottom: 20px;
  }}
  header {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 24px 28px;
    margin-bottom: 22px;
  }}
  header h1 {{ margin: 0 0 6px; font-size: 24px; letter-spacing: -0.02em; }}
  header p {{ margin: 0; color: var(--muted); }}
  .kpis {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 14px;
    margin-bottom: 24px;
  }}
  .kpi {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px 18px;
  }}
  .kpi .label {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); font-family: ui-monospace, monospace; }}
  .kpi .value {{ font-size: 24px; font-weight: 700; color: var(--teal); margin-top: 4px; }}
  .kpi .sub {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}
  section {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 22px 24px;
    margin-bottom: 22px;
  }}
  h2 {{ margin: 0 0 12px; font-size: 18px; letter-spacing: -0.01em; border-bottom: 1px solid var(--border); padding-bottom: 8px; }}
  .chart-box {{ overflow-x: auto; border: 1px solid var(--border); border-radius: 8px; padding: 10px; background: #fff; margin: 14px 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; margin-top: 12px; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top; }}
  th {{ background: #f8fafc; font-family: ui-monospace, monospace; font-size: 11px; text-transform: uppercase; color: #475569; }}
  .table-wrap {{ overflow-x: auto; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11.5px; background: #f1f5f9; padding: 1px 4px; border-radius: 4px; }}
  .muted {{ color: var(--muted); font-size: 11.5px; }}
  .badge {{ display: inline-block; padding: 2px 7px; border-radius: 999px; font-family: ui-monospace, monospace; font-size: 11px; font-weight: 600; }}
  .badge.pass {{ background: #dcfce7; color: #166534; }}
  .badge.fail, .badge.fn {{ background: #fee2e2; color: #991b1b; }}
  .badge.fp {{ background: #fef3c7; color: #92400e; }}
  .subhead {{ font-family: ui-monospace, monospace; font-size: 10.5px; color: var(--muted); margin-top: 6px; text-transform: uppercase; }}
  .hyp-list {{ margin: 0; padding-left: 16px; }}
  .hyp-list li {{ margin-bottom: 4px; }}
  footer {{ text-align: center; color: var(--muted); font-size: 12px; margin-top: 28px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="disclaimer">
    <strong>Research Use Only:</strong> This report is part of an open bioinformatics portfolio and research benchmarking project using public CRyPTIC Consortium WGS data. It is <strong>not</strong> a validated clinical diagnostic tool and must not be used for patient management.
  </div>

  <header>
    <h1>Mycobacterium tuberculosis WGS Drug-Resistance Validation Report</h1>
    <p>
      Pipeline: <code>tb-drug-resistance-pipeline</code> (Nextflow DSL2 + Docker BioContainers) ·
      TB-Profiler <code>7.0.1</code> (<code>who_v3</code>, commit <code>618cf0ff</code>) ·
      Public cohort: CRyPTIC Consortium (accessed <code>{esc(provenance['access_date_utc'])}</code>)
    </p>
  </header>

  <div class="kpis">
    <div class="kpi">
      <div class="label">Cohort Processed</div>
      <div class="value">{excl['total_cohort_samples']}</div>
      <div class="sub">8 CRyPTIC global sites · MD5 verified</div>
    </div>
    <div class="kpi">
      <div class="label">QC Pass / Excluded</div>
      <div class="value">{excl['qc_passed_samples']} / {excl['qc_failed_samples']}</div>
      <div class="sub">Failed: {', '.join(excl['qc_failed_ids']) or 'none'}</div>
    </div>
    <div class="kpi">
      <div class="label">Overall Concordance</div>
      <div class="value">{conc_pct:.1f}%</div>
      <div class="sub">{total_conc} / {total_eval} QC-passing drug tests</div>
    </div>
    <div class="kpi">
      <div class="label">Discordant Cases</div>
      <div class="value">{len(discordant)}</div>
      <div class="sub">Across {unique_disc_samples} unique isolates</div>
    </div>
  </div>

  <section id="performance">
    <h2>1. Per-Drug Validation Performance (n = {excl['qc_passed_samples']}, 95% Wilson CIs)</h2>
    <p>
      Genotypic predictions from TB-Profiler (WHO v3 catalogue, Groups 1 &amp; 2) were compared against HIGH-quality CRyPTIC broth microdilution pDST across 6 antibiotics (5 core drugs + amikacin).
    </p>
    <div class="chart-box">{perf_svg}</div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Drug</th><th>n (R/S)</th><th>TP</th><th>TN</th><th>FP</th><th>FN</th>
            <th>Sensitivity (95% CI)</th><th>Specificity (95% CI)</th>
            <th>PPV (95% CI)</th><th>NPV (95% CI)</th>
          </tr>
        </thead>
        <tbody>
          {''.join(metric_rows_html)}
        </tbody>
      </table>
    </div>
    <p class="muted" style="margin-top:10px;">
      Note: Because this 30-isolate cohort is intentionally stratified and enriched for drug resistance, PPV and NPV do not reflect routine clinical prevalence.
    </p>
  </section>

  <section id="heatmap">
    <h2>2. Sample-by-Drug Resistance Concordance Heatmap</h2>
    <div class="chart-box">{heatmap_svg}</div>
  </section>

  <section id="lineages">
    <h2>3. Phylogenetic Lineage Distribution</h2>
    <div class="chart-box">{lineage_svg}</div>
  </section>

  <section id="qc">
    <h2>4. Sequencing &amp; Alignment Quality Control Summary</h2>
    <p>
      Thresholds: median genome depth &ge; <code>{qc_summary['thresholds']['min_depth']}x</code>,
      reads mapped to H37Rv &ge; <code>{qc_summary['thresholds']['min_pct_mapped']}%</code>,
      whole-genome breadth at &ge;10x depth &ge; <code>{qc_summary['thresholds']['min_genome_cov_10x']}%</code>.
    </p>
    <div class="chart-box">{qc_svg}</div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Sample (ENA Run)</th><th>QC Status</th><th>Genome Depth</th><th>Target Depth</th>
            <th>Mapped %</th><th>Genome &ge;10x</th><th>Q30 %</th><th>Sub-lineage</th><th>Predicted DR Type</th>
          </tr>
        </thead>
        <tbody>
          {''.join(qc_rows_html)}
        </tbody>
      </table>
    </div>
  </section>

  <section id="discordant">
    <h2>5. Discordant Case Investigation ({len(discordant)} pairs across {unique_disc_samples} isolates)</h2>
    <p>
      Every discordant call in the QC-passing cohort is listed below with observed resistance mutations, candidate-gene Group 3 / <code>qc_fail_variants</code>, read depth, allele frequency (AF), and plausible explanations explicitly labelled as <strong>hypotheses</strong>.
    </p>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Sample</th><th>Drug</th><th>Type</th><th>pDST (MIC) &rarr; Pred</th>
            <th>Observed Variants (Depth, AF, Grade)</th><th>Plausible Explanations (Hypotheses)</th>
          </tr>
        </thead>
        <tbody>
          {''.join(disc_rows_html)}
        </tbody>
      </table>
    </div>
  </section>

  <section id="methodology-limitations">
    <h2>6. Exclusion Policy, Limitations &amp; Data Provenance</h2>
    <h3>Pre-specified Handling Rules</h3>
    <ul>{policy_html}</ul>
    <h3>Key Limitations</h3>
    <ul>{lims_html}</ul>
    <h3>Verified Public Data Sources (Accessed {esc(provenance['access_date_utc'])})</h3>
    <ul>
      <li><strong>CRyPTIC Compendium:</strong> {esc(provenance['sources']['cryptic_compendium_paper']['citation'])} (<a href="{esc(provenance['sources']['cryptic_compendium_paper']['url'])}">DOI: {esc(provenance['sources']['cryptic_compendium_paper']['doi'])}</a>)</li>
      <li><strong>CRyPTIC Reuse Table:</strong> <a href="{esc(provenance['sources']['cryptic_reuse_table_url'])}">{esc(provenance['sources']['cryptic_reuse_table_url'])}</a></li>
      <li><strong>ENA Portal API:</strong> <a href="{esc(provenance['sources']['ena_portal_api_url'])}">{esc(provenance['sources']['ena_portal_api_url'])}</a></li>
    </ul>
  </section>

  <footer>
    Generated by <code>scripts/generate_report.py</code> · Research project only — not a diagnostic tool.
  </footer>
</div>
</body>
</html>
"""


def _qc_summary_from_tsv(qc_tsv: Path, thresholds: dict[str, Any]) -> dict[str, Any]:
    """Reconstruct qc_summary dict from committed qc_summary.tsv when qc_summary.json is absent."""
    float_cols = {
        "effective_depth",
        "genome_median_depth",
        "genome_mean_depth",
        "target_median_depth",
        "pct_reads_mapped",
        "genome_cov_10x_pct",
        "target_cov_10x_pct",
        "q30_rate_after",
        "gc_content_after",
    }
    int_cols = {
        "num_reads_mapped",
        "raw_reads",
        "trimmed_reads",
        "trimmed_bases",
        "n_dr_variants",
        "n_other_variants",
        "n_qc_fail_variants",
    }
    samples: list[dict[str, Any]] = []
    with qc_tsv.open("r", encoding="utf-8", newline="") as fh:
        for raw in csv.DictReader(fh, delimiter="\t"):
            rec: dict[str, Any] = {}
            for k, v in raw.items():
                if v == "":
                    rec[k] = None
                elif k in float_cols:
                    rec[k] = float(v)
                elif k in int_cols:
                    rec[k] = int(v)
                else:
                    rec[k] = v
            samples.append(rec)
    return {
        "thresholds": thresholds or {
            "depth_metric": "genome",
            "min_depth": 30.0,
            "min_pct_mapped": 90.0,
            "min_genome_cov_10x": 95.0,
        },
        "total_samples": len(samples),
        "passed": sum(1 for s in samples if s.get("qc_status") in ("PASS", "WARN")),
        "failed": sum(1 for s in samples if s.get("qc_status") == "FAIL"),
        "samples": samples,
    }


def _reconstruct_tb_jsons_from_validation(
    phenotypes: list[dict[str, str]],
    qc_map: dict[str, dict[str, Any]],
    validation: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """
    Reconstruct per-sample drug-resistance call records from committed validation_summary.json,
    phenotypes.csv, and qc_summary.tsv when raw tbprofiler/*.results.json are not on disk.
    """
    disc_lookup: dict[tuple[str, str], dict[str, Any]] = {}
    for case in validation.get("sensitivity_analysis_all_samples", {}).get("discordant_cases", []):
        disc_lookup[(case["sample_id"], case["drug"])] = case
    for case in validation.get("primary_analysis_qc_pass", {}).get("discordant_cases", []):
        disc_lookup[(case["sample_id"], case["drug"])] = case

    tb_jsons: dict[str, dict[str, Any]] = {}
    for row in phenotypes:
        sid = row["sample_id"]
        qc_row = qc_map.get(sid, {})
        dr_vars: list[dict[str, Any]] = []
        for drug, _code in PRIMARY_DRUGS:
            case = disc_lookup.get((sid, drug))
            if case is not None:
                if case.get("genotypic_prediction") == "R":
                    for v in case.get("dr_variants", []):
                        dr_vars.append(
                            {
                                "gene_name": v.get("gene"),
                                "change": v.get("change"),
                                "freq": v.get("freq"),
                                "drugs": [{"drug": drug}],
                            }
                        )
            else:
                if (row.get(drug) or "").strip() == "R":
                    dr_vars.append(
                        {
                            "gene_name": "WHO_v3_concordant_R",
                            "change": "(raw TB-Profiler JSON not staged)",
                            "freq": "NA",
                            "drugs": [{"drug": drug}],
                        }
                    )
        tb_jsons[sid] = {
            "main_lineage": qc_row.get("main_lineage") or "NA",
            "sub_lineage": qc_row.get("sub_lineage") or "NA",
            "dr_variants": dr_vars,
        }
    return tb_jsons


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate HTML validation report and SVG figures.")
    parser.add_argument("--phenotypes", type=Path, required=True)
    parser.add_argument("--provenance", type=Path, required=True)
    parser.add_argument("--qc-json", type=Path, default=None)
    parser.add_argument("--qc-tsv", type=Path, required=True)
    parser.add_argument("--validation-json", type=Path, required=True)
    parser.add_argument("--validation-dir", type=Path, required=True)
    parser.add_argument("--tbprofiler-dir", type=Path, default=None)
    parser.add_argument("--batch-manifest", type=Path, default=None)
    parser.add_argument("--outdir", type=Path, required=True)
    args = parser.parse_args(argv)

    fig_dir = args.outdir / "figures"
    tbl_dir = args.outdir / "tables"
    fig_dir.mkdir(parents=True, exist_ok=True)
    tbl_dir.mkdir(parents=True, exist_ok=True)

    with args.phenotypes.open("r", encoding="utf-8", newline="") as fh:
        phenotypes = list(csv.DictReader(fh))
    with args.provenance.open("r", encoding="utf-8") as fh:
        provenance = json.load(fh)
    with args.validation_json.open("r", encoding="utf-8") as fh:
        validation = json.load(fh)

    if args.qc_json is not None and args.qc_json.is_file():
        with args.qc_json.open("r", encoding="utf-8") as fh:
            qc_summary = json.load(fh)
    else:
        qc_summary = _qc_summary_from_tsv(args.qc_tsv, validation.get("qc_thresholds", {}))

    qc_map = {s["sample_id"]: s for s in qc_summary["samples"]}
    tb_jsons: dict[str, dict[str, Any]] = {}
    if args.tbprofiler_dir is not None and args.tbprofiler_dir.is_dir():
        for jp in sorted(args.tbprofiler_dir.glob("*.results.json")):
            sid = jp.name.removesuffix(".results.json")
            with jp.open("r", encoding="utf-8") as fh:
                tb_jsons[sid] = json.load(fh)
    elif args.batch_manifest is not None and args.batch_manifest.is_file():
        batch = json.loads(args.batch_manifest.read_text(encoding="utf-8"))
        for sm in batch.get("samples", []):
            sid = sm["sample_id"]
            lin = sm.get("lineage") or {}
            dr_vars = []
            for entry in sm.get("resistance", []):
                if entry.get("call") == "R":
                    for v in entry.get("supporting_variants", []):
                        dr_vars.append(
                            {
                                "gene_name": v.get("gene"),
                                "change": v.get("hgvs"),
                                "freq": v.get("allele_frequency"),
                                "drugs": [{"drug": entry["drug_name"]}],
                            }
                        )
            tb_jsons[sid] = {
                "main_lineage": lin.get("main_lineage") or "NA",
                "sub_lineage": lin.get("sub_lineage") or "NA",
                "dr_variants": dr_vars,
            }
    else:
        tb_jsons = _reconstruct_tb_jsons_from_validation(phenotypes, qc_map, validation)

    qc_svg = build_qc_svg(qc_summary["samples"], qc_summary["thresholds"])
    lineage_svg = build_lineage_svg(qc_summary["samples"])
    heatmap_svg = build_heatmap_svg(phenotypes, tb_jsons, qc_map)
    perf_svg = build_performance_svg(validation["primary_analysis_qc_pass"]["metrics_by_drug"])

    (fig_dir / "qc_coverage_depth.svg").write_text(qc_svg + "\n", encoding="utf-8")
    (fig_dir / "lineage_distribution.svg").write_text(lineage_svg + "\n", encoding="utf-8")
    (fig_dir / "resistance_heatmap.svg").write_text(heatmap_svg + "\n", encoding="utf-8")
    (fig_dir / "performance_wilson_ci.svg").write_text(perf_svg + "\n", encoding="utf-8")

    html_doc = render_html(
        provenance, qc_summary, validation, qc_svg, lineage_svg, heatmap_svg, perf_svg
    )
    report_path = args.outdir / "tb_resistance_report.html"
    report_path.write_text(html_doc, encoding="utf-8")

    # Copy lightweight curated summary tables into report/tables/ when source != destination
    def _copy_if_diff(src: Path, dst: Path) -> None:
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)

    _copy_if_diff(args.qc_tsv, tbl_dir / "qc_summary.tsv")
    _copy_if_diff(args.validation_dir / "validation_metrics.tsv", tbl_dir / "validation_metrics.tsv")
    _copy_if_diff(args.validation_dir / "discordant_cases.tsv", tbl_dir / "discordant_cases.tsv")
    _copy_if_diff(args.validation_json, tbl_dir / "validation_summary.json")

    print(f"HTML report written : {report_path} ({report_path.stat().st_size:,} bytes)")
    print(f"SVG figures written : {len(list(fig_dir.glob('*.svg')))} files in {fig_dir}")
    print(f"Summary tables      : {len(list(tbl_dir.iterdir()))} files in {tbl_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
