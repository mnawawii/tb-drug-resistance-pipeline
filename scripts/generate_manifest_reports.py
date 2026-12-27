#!/usr/bin/env python3
"""
Manifest-only sample-level and batch-level self-contained HTML (and print-to-PDF
friendly) report generator for M. tuberculosis WGS and tNGS amplicon results.

Reads ONLY schema-validated Results Manifest v1 files (`batch_*.manifest.v1.json`
and/or `*.manifest.v1.json`) and the shared drug vocabulary — never raw caller
outputs. Output HTML is 100% deterministic (byte-for-byte reproducible from the
same manifest) and conforms to WCAG 2.1 AA contrast, semantic HTML5 headings,
non-color-only status encoding, and `@media print` pagination rules.

Uses only the Python 3 standard library.
Research use only — not a validated clinical diagnostic tool.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any


RESEARCH_DISCLAIMER_TITLE = "RESEARCH USE ONLY — NOT A VALIDATED CLINICAL DIAGNOSTIC TOOL"
RESEARCH_DISCLAIMER_BODY = (
    "This report is generated from public or synthetic sequencing data for research, "
    "method evaluation, and laboratory bioinformatics workflow demonstration only. "
    "It must NOT be used to diagnose disease, select patient therapy, or infer "
    "epidemiological transmission without independent clinical validation and contact tracing."
)

# Shared WCAG 2.1 AA high-contrast palette (every fg/bg pair verified >= 6.7:1)
REPORT_CSS = """
:root {
  --bg: #ffffff;
  --surface: #f8fafc;
  --border: #cbd5e1;
  --text: #0f172a;
  --muted: #475569;
  --link: #1d4ed8;
  --pass-fg: #14532d;
  --pass-bg: #dcfce7;
  --pass-bd: #15803d;
  --warn-fg: #78350f;
  --warn-bg: #fef3c7;
  --warn-bd: #b45309;
  --fail-fg: #7f1d1d;
  --fail-bg: #fee2e2;
  --fail-bd: #b91c1c;
  --info-fg: #1e3a8a;
  --info-bg: #dbeafe;
  --info-bd: #1d4ed8;
  --neutral-fg: #1e293b;
  --neutral-bg: #e2e8f0;
  --neutral-bd: #64748b;
  --disclaimer-fg: #7f1d1d;
  --disclaimer-bg: #fef2f2;
  --disclaimer-bd: #b91c1c;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  padding: 24px 16px 40px;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  font-size: 14px;
  line-height: 1.5;
  color: var(--text);
  background: var(--bg);
}
.container {
  max-width: 1080px;
  margin: 0 auto;
}
.skip-link {
  position: absolute;
  left: -9999px;
  top: 0;
  background: var(--info-bg);
  color: var(--info-fg);
  padding: 8px 12px;
  border: 2px solid var(--info-bd);
  font-weight: 700;
}
.skip-link:focus {
  left: 16px;
  top: 12px;
  z-index: 1000;
}
a { color: var(--link); text-decoration: underline; }
.disclaimer-banner {
  background: var(--disclaimer-bg);
  color: var(--disclaimer-fg);
  border: 2px solid var(--disclaimer-bd);
  border-radius: 6px;
  padding: 12px 16px;
  margin-bottom: 18px;
}
.disclaimer-title {
  font-weight: 800;
  font-size: 13px;
  letter-spacing: 0.03em;
  margin: 0 0 4px 0;
}
.disclaimer-body {
  margin: 0;
  font-size: 12.5px;
}
header.report-header {
  border-bottom: 2px solid var(--text);
  padding-bottom: 14px;
  margin-bottom: 20px;
}
h1 {
  font-size: 22px;
  line-height: 1.25;
  margin: 0 0 6px 0;
  color: var(--text);
}
.header-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  align-items: center;
  font-size: 13px;
  color: var(--muted);
}
h2 {
  font-size: 16px;
  line-height: 1.3;
  margin: 24px 0 10px 0;
  padding-bottom: 5px;
  border-bottom: 1px solid var(--border);
  color: var(--text);
}
h3 {
  font-size: 14px;
  line-height: 1.3;
  margin: 14px 0 8px 0;
  color: var(--text);
}
.grid-2 {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 14px;
}
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 12px 14px;
}
.kpi-label {
  font-size: 11.5px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--muted);
  font-weight: 700;
  margin: 0 0 4px 0;
}
.kpi-value {
  font-size: 22px;
  font-weight: 800;
  color: var(--text);
  margin: 0;
}
.kpi-sub {
  font-size: 12px;
  color: var(--muted);
  margin: 2px 0 0 0;
}
dl.kv-list {
  display: grid;
  grid-template-columns: minmax(135px, auto) 1fr;
  gap: 4px 12px;
  margin: 0;
  font-size: 13px;
}
dl.kv-list dt {
  font-weight: 700;
  color: var(--muted);
}
dl.kv-list dd {
  margin: 0;
  color: var(--text);
  word-break: break-word;
}
.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12.5px;
}
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 700;
  border: 1px solid transparent;
  white-space: nowrap;
}
.badge-pass { color: var(--pass-fg); background: var(--pass-bg); border-color: var(--pass-bd); }
.badge-warn { color: var(--warn-fg); background: var(--warn-bg); border-color: var(--warn-bd); }
.badge-fail { color: var(--fail-fg); background: var(--fail-bg); border-color: var(--fail-bd); }
.badge-info { color: var(--info-fg); background: var(--info-bg); border-color: var(--info-bd); }
.badge-neutral { color: var(--neutral-fg); background: var(--neutral-bg); border-color: var(--neutral-bd); }
.callout {
  border-radius: 6px;
  padding: 10px 14px;
  margin: 10px 0 14px 0;
  font-size: 13px;
  border: 1px solid var(--border);
  background: var(--surface);
}
.callout-warn {
  color: var(--warn-fg);
  background: var(--warn-bg);
  border-color: var(--warn-bd);
}
.callout-fail {
  color: var(--fail-fg);
  background: var(--fail-bg);
  border-color: var(--fail-bd);
}
.table-wrap {
  width: 100%;
  overflow-x: auto;
  margin-bottom: 12px;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
  background: var(--bg);
}
caption {
  text-align: left;
  font-size: 12px;
  font-weight: 700;
  color: var(--muted);
  margin-bottom: 6px;
}
th, td {
  border: 1px solid var(--border);
  padding: 7px 9px;
  text-align: left;
  vertical-align: top;
}
th {
  background: var(--surface);
  color: var(--text);
  font-weight: 700;
  font-size: 12px;
}
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
.chart-box {
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 10px;
  background: var(--bg);
  margin-bottom: 14px;
  overflow-x: auto;
}
footer.report-footer {
  margin-top: 28px;
  padding-top: 12px;
  border-top: 1px solid var(--border);
  font-size: 12px;
  color: var(--muted);
}
@media print {
  @page { size: A4; margin: 12mm; }
  body {
    padding: 0;
    font-size: 11px;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
  .skip-link, .no-print { display: none !important; }
  .card, section, tr, .disclaimer-banner, .callout, .chart-box {
    break-inside: avoid;
    page-break-inside: avoid;
  }
  h2 { break-after: avoid; page-break-after: avoid; }
  a { color: var(--text); text-decoration: none; }
}
""".strip()


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: Any, suffix: str = "", digits: int = 2) -> str:
    if val is None:
        return "NA"
    if isinstance(val, bool):
        return "Yes" if val else "No"
    if isinstance(val, int):
        return f"{val:,}{suffix}"
    if isinstance(val, float):
        return f"{val:.{digits}f}{suffix}"
    return _esc(val)


def _qc_badge(status: str) -> str:
    st = (status or "UNKNOWN").upper()
    if st == "PASS":
        return '<span class="badge badge-pass">&#10003; PASS</span>'
    if st == "WARN":
        return '<span class="badge badge-warn">&#9888; WARN</span>'
    if st == "FAIL":
        return '<span class="badge badge-fail">&#10005; FAIL</span>'
    return f'<span class="badge badge-neutral">{_esc(st)}</span>'


def _call_badge(call: str) -> str:
    c = (call or "").upper()
    if c == "R":
        return '<span class="badge badge-fail">&#9679; R (Resistant)</span>'
    if c == "U":
        return '<span class="badge badge-warn">&#9670; U (Uncertain)</span>'
    if c == "S":
        return '<span class="badge badge-pass">&#9675; S (Susceptible)</span>'
    return f'<span class="badge badge-neutral">{_esc(c or "NA")}</span>'


def _assay_badge(assay: str, platform: str) -> str:
    label = "tNGS Amplicon" if assay == "tngs_amplicon" else "WGS"
    return f'<span class="badge badge-info">{_esc(label)} &middot; {_esc(platform.capitalize())}</span>'


def _dr_type_badge(dr_type: str | None) -> str:
    dt = dr_type or "Not_Evaluated"
    if dt == "Susceptible":
        return f'<span class="badge badge-pass">&#9675; {_esc(dt)}</span>'
    if dt in ("RR-TB", "HR-TB", "MDR-TB", "Pre-XDR-TB", "XDR-TB"):
        return f'<span class="badge badge-fail">&#9679; {_esc(dt)}</span>'
    if dt == "Not_Evaluated":
        return '<span class="badge badge-neutral">&#8212; Not Evaluated</span>'
    return f'<span class="badge badge-warn">{_esc(dt)}</span>'


def _render_horizontal_bar_svg(
    title: str,
    rows: list[tuple[str, int, int, str]],
    bar_fill: str = "#1d4ed8",
) -> str:
    """
    Render an accessible inline horizontal SVG bar chart.
    rows: list of (label, count, denominator, right_text)
    """
    if not rows:
        return '<p class="kpi-sub">No data available for chart.</p>'
    row_h = 26
    top_pad = 10
    bottom_pad = 10
    left_w = 135
    bar_max_w = 340
    right_w = 155
    width = left_w + bar_max_w + right_w
    height = top_pad + len(rows) * row_h + bottom_pad

    max_val = max((r[1] for r in rows), default=1)
    max_denom = max((r[2] for r in rows), default=1)
    scale_denom = max(max_denom, max_val, 1)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{_esc(title)}">',
        '<style>'
        'text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; font-size: 11.5px; fill: #0f172a; }'
        '.lbl { font-weight: 700; }'
        '.val { fill: #334155; font-variant-numeric: tabular-nums; }'
        '</style>',
    ]
    for idx, (label, count, _denom, right_text) in enumerate(rows):
        y = top_pad + idx * row_h
        bw = round((count / scale_denom) * bar_max_w, 1) if count > 0 else 0
        parts.append(f'<text x="{left_w - 8}" y="{y + 16}" text-anchor="end" class="lbl">{_esc(label)}</text>')
        parts.append(f'<rect x="{left_w}" y="{y + 4}" width="{bar_max_w}" height="16" rx="3" fill="#e2e8f0"/>')
        if bw > 0:
            parts.append(f'<rect x="{left_w}" y="{y + 4}" width="{bw}" height="16" rx="3" fill="{bar_fill}"/>')
        parts.append(f'<text x="{left_w + bar_max_w + 8}" y="{y + 16}" class="val">{_esc(right_text)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def render_sample_report_html(
    manifest: dict[str, Any],
    vocab_order: list[str] | None = None,
    batch_report_href: str | None = None,
) -> str:
    """Render a self-contained, print-friendly sample HTML report strictly from a Results Manifest v1 dict."""
    sid = manifest["sample_id"]
    batch_id = manifest["batch_id"]
    assay = manifest.get("assay", "wgs")
    platform = manifest.get("platform", "illumina")
    qc = manifest["qc"]
    qc_status = qc["status"]
    qc_reasons = qc.get("reasons") or []
    qm = qc.get("metrics") or {}
    ref = manifest["reference"]
    cat = manifest["catalogue"]
    tools = manifest.get("tool_versions") or {}
    lineage = manifest.get("lineage")
    cluster = manifest.get("cluster")
    resistance = list(manifest.get("resistance") or [])
    het_flags = list(manifest.get("heteroresistance_flags") or [])
    artifacts = manifest.get("artifacts") or {}

    if vocab_order:
        order_idx = {code: i for i, code in enumerate(vocab_order)}
        resistance.sort(key=lambda r: (order_idx.get(r["drug_code"], 999), r["drug_code"]))

    # Provenance tool versions string
    tools_str = ", ".join(f"{k} {v}" for k, v in sorted(tools.items())) if tools else "NA"
    ref_sha = f"{ref['sha256'][:12]}..." if ref.get("sha256") else "not recorded"
    cat_rel = f" ({cat['release_date']})" if cat.get("release_date") else ""

    # QC reasons HTML
    if qc_reasons:
        reasons_html = " ".join(f'<span class="badge badge-warn mono">{_esc(r)}</span>' for r in qc_reasons)
    else:
        reasons_html = '<span class="badge badge-pass">NONE — All QC thresholds met</span>'

    # QC FAIL gate notice
    fail_notice = ""
    if qc_status == "FAIL":
        fail_notice = (
            '<div class="callout callout-fail" role="alert">'
            "<strong>Downstream Interpretation Gated Off:</strong> Because this sample failed the pre-interpretation "
            "QC gate, variant resistance calling, heteroresistance screening, lineage typing, and clustering were "
            "intentionally skipped. Review QC reasons above and repeat library preparation or sequencing."
            "</div>"
        )

    # Resistance rows
    if qc_status == "FAIL":
        res_section_body = (
            "<p>No drug-resistance calls emitted (sample gated off at QC FAIL).</p>"
        )
    elif not resistance:
        res_section_body = "<p>No drug-resistance panel entries recorded in manifest.</p>"
    else:
        res_rows: list[str] = []
        for entry in resistance:
            svs = entry.get("supporting_variants") or []
            if svs:
                var_lines = []
                grade_lines = []
                for v in svs:
                    af_pct = f"{float(v['allele_frequency']) * 100:.1f}%"
                    nuc = f" ({v['nucleotide_change']})" if v.get("nucleotide_change") else ""
                    var_lines.append(
                        f'<span class="mono"><strong>{_esc(v["gene"])}</strong> {_esc(v["hgvs"])}{_esc(nuc)}</span> '
                        f'[AF={af_pct}, depth={int(v["depth"])}&times;]'
                    )
                    grade_lines.append(_esc(v["who_confidence_grade"]))
                vars_html = "<br/>".join(var_lines)
                grades_html = "<br/>".join(grade_lines)
            else:
                vars_html = "Wild-type (no WHO Group 1/2/3 variant detected)"
                grades_html = "—"
            note_html = _esc(entry.get("interpretation_note") or "—")
            res_rows.append(
                "<tr>"
                f'<td class="mono"><strong>{_esc(entry["drug_code"])}</strong></td>'
                f'<td>{_esc(entry["drug_name"].capitalize())}</td>'
                f'<td>{_call_badge(entry["call"])}</td>'
                f"<td>{vars_html}</td>"
                f"<td>{grades_html}</td>"
                f"<td>{note_html}</td>"
                "</tr>"
            )
        res_section_body = (
            '<div class="table-wrap"><table>'
            "<caption>Per-drug genotypic resistance predictions ordered by shared vocabulary (v1)</caption>"
            "<thead><tr>"
            '<th scope="col">Code</th>'
            '<th scope="col">Antibiotic</th>'
            '<th scope="col">Call</th>'
            '<th scope="col">Supporting Variants (Gene, HGVS, AF, Depth)</th>'
            '<th scope="col">WHO Confidence Grade</th>'
            '<th scope="col">Note</th>'
            "</tr></thead>"
            f"<tbody>{''.join(res_rows)}</tbody>"
            "</table></div>"
        )

    # Heteroresistance section
    if het_flags:
        het_rows = []
        for fl in het_flags:
            het_rows.append(
                "<tr>"
                f'<td class="mono"><strong>{_esc(fl["drug_code"])}</strong></td>'
                f'<td class="mono">{_esc(fl["gene"])} {_esc(fl["hgvs"])}</td>'
                f'<td class="num">{float(fl["allele_frequency"]) * 100:.2f}%</td>'
                f'<td class="num">{int(fl["depth"])}&times;</td>'
                f'<td>{_esc(fl["who_confidence_grade"])}</td>'
                f'<td class="mono">{_esc(fl["source"])}</td>'
                f'<td>{_esc(fl.get("note") or "—")}</td>'
                "</tr>"
            )
        het_body = (
            '<div class="callout callout-warn">'
            "<strong>Exploratory Signal Only:</strong> Minority/sub-threshold heteroresistance flags below "
            "<strong>do not</strong> alter primary S/R/U drug calls above. Review alignments or confirm with deep tNGS/pDST."
            "</div>"
            '<div class="table-wrap"><table>'
            "<caption>Exploratory sub-threshold and minority heteroresistance flags</caption>"
            "<thead><tr>"
            '<th scope="col">Drug</th>'
            '<th scope="col">Variant</th>'
            '<th scope="col" class="num">Allele Freq</th>'
            '<th scope="col" class="num">Depth</th>'
            '<th scope="col">WHO Grade</th>'
            '<th scope="col">Source</th>'
            '<th scope="col">Interpretation Note</th>'
            "</tr></thead>"
            f"<tbody>{''.join(het_rows)}</tbody>"
            "</table></div>"
        )
    else:
        het_body = (
            "<p>None detected. <em>(Exploratory heteroresistance screen never overrides primary S/R/U calls.)</em></p>"
        )

    # Lineage card body
    if lineage:
        supp = ", ".join(lineage.get("supporting_lineages") or []) or "—"
        mixed_badge = (
            '<span class="badge badge-warn">&#9888; Yes (Mixed/Polyclonal)</span>'
            if lineage.get("mixed_infection")
            else '<span class="badge badge-pass">&#10003; No</span>'
        )
        lineage_html = (
            '<dl class="kv-list">'
            f'<dt>Main Lineage</dt><dd class="mono">{_esc(lineage.get("main_lineage") or "NA")}</dd>'
            f'<dt>Sub-Lineage</dt><dd class="mono">{_esc(lineage.get("sub_lineage") or "NA")}</dd>'
            f"<dt>Mixed Infection</dt><dd>{mixed_badge}</dd>"
            f'<dt>Supporting Lineages</dt><dd class="mono">{_esc(supp)}</dd>'
            "</dl>"
        )
    else:
        lineage_html = "<p>Not evaluated (QC FAIL or lineage not run).</p>"

    # Cluster card body
    if cluster:
        cid = cluster.get("cluster_id")
        cid_html = (
            f'<span class="badge badge-info mono">{_esc(cid)} (size {cluster.get("cluster_size", "?")})</span>'
            if cid
            else '<span class="badge badge-neutral">Singleton (unclustered)</span>'
        )
        nn_id = cluster.get("nearest_neighbour_id") or "NA"
        nn_dist = (
            f'{cluster["nearest_neighbour_snp_distance"]} SNPs'
            if cluster.get("nearest_neighbour_snp_distance") is not None
            else "NA"
        )
        cluster_html = (
            '<dl class="kv-list">'
            f"<dt>Cluster ID</dt><dd>{cid_html}</dd>"
            f'<dt>SNP Threshold</dt><dd>&le; {int(cluster["snp_threshold"])} masked core SNPs</dd>'
            f'<dt>Nearest Neighbour</dt><dd class="mono">{_esc(nn_id)} ({_esc(nn_dist)})</dd>'
            f'<dt>Method</dt><dd class="mono">{_esc(cluster.get("method") or "single_linkage")}</dd>'
            "</dl>"
            '<p class="kpi-sub" style="margin-top:8px;"><em>Method demonstration only: genomic proximity alone does not prove direct transmission without epidemiological investigation.</em></p>'
        )
    else:
        cluster_html = (
            "<p>Not evaluated (single-sample batch, tNGS amplicon assay, or clustering disabled).</p>"
        )

    # Artifacts list
    art_rows = []
    for key in ("multiqc_report", "vcf", "vcf_index", "bam", "bam_index", "tbprofiler_json", "report"):
        if key in artifacts:
            val = artifacts.get(key)
            art_rows.append(
                f'<tr><td class="mono">{_esc(key)}</td><td class="mono">{_esc(val or "null")}</td></tr>'
            )

    back_link = (
        f' &middot; <a class="no-print" href="{_esc(batch_report_href)}">&larr; Back to Batch Report ({_esc(batch_id)})</a>'
        if batch_report_href
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>TB Genomics Sample Report — {_esc(sid)} ({_esc(batch_id)})</title>
  <style>{REPORT_CSS}</style>
</head>
<body>
  <a class="skip-link" href="#main-content">Skip to main content</a>
  <div class="container">
    <div class="disclaimer-banner" role="note" aria-label="Research use only disclaimer">
      <p class="disclaimer-title">&#9888; {RESEARCH_DISCLAIMER_TITLE}</p>
      <p class="disclaimer-body">{RESEARCH_DISCLAIMER_BODY}</p>
    </div>

    <header class="report-header">
      <h1><em>Mycobacterium tuberculosis</em> Sample Report: <span class="mono">{_esc(sid)}</span></h1>
      <div class="header-meta">
        <span>Batch: <strong class="mono">{_esc(batch_id)}</strong></span>
        {_assay_badge(assay, platform)}
        <span>QC: {_qc_badge(qc_status)}</span>
        <span>DR Classification: {_dr_type_badge(manifest.get("dr_type"))}</span>
        {back_link}
      </div>
    </header>

    <main id="main-content">
      {fail_notice}

      <section aria-labelledby="sec-provenance">
        <h2 id="sec-provenance">1. Analysis Provenance &amp; Software Versions</h2>
        <div class="grid-2">
          <div class="card">
            <h3>Pipeline &amp; Contract</h3>
            <dl class="kv-list">
              <dt>Pipeline</dt><dd class="mono">{_esc(manifest["pipeline_name"])} v{_esc(manifest["pipeline_version"])}</dd>
              <dt>Manifest Schema</dt><dd class="mono">Results Manifest v{_esc(manifest["schema_version"])}</dd>
              <dt>Generated (UTC)</dt><dd class="mono">{_esc(manifest["generated_at_utc"])}</dd>
              <dt>Tool Versions</dt><dd class="mono">{_esc(tools_str)}</dd>
            </dl>
          </div>
          <div class="card">
            <h3>Reference &amp; Resistance Catalogue</h3>
            <dl class="kv-list">
              <dt>Reference</dt><dd>{_esc(ref["name"])} (<span class="mono">{_esc(ref["accession"])}</span>, {int(ref["length_bp"]):,} bp)</dd>
              <dt>Reference SHA-256</dt><dd class="mono">{_esc(ref_sha)}</dd>
              <dt>Catalogue</dt><dd>{_esc(cat["name"])} <span class="mono">{_esc(cat["version"])}</span>{_esc(cat_rel)}</dd>
              <dt>Catalogue Commit</dt><dd class="mono">{_esc(cat["commit"])}</dd>
            </dl>
          </div>
        </div>
      </section>

      <section aria-labelledby="sec-qc">
        <h2 id="sec-qc">2. Sequencing Quality Control Gate</h2>
        <div class="card" style="margin-bottom:12px;">
          <dl class="kv-list">
            <dt>QC Gate Decision</dt><dd>{_qc_badge(qc_status)}</dd>
            <dt>Machine-Readable Reasons</dt><dd>{reasons_html}</dd>
          </dl>
        </div>
        <div class="table-wrap">
          <table>
            <caption>Per-sample sequencing quality and contamination metrics</caption>
            <thead>
              <tr>
                <th scope="col" class="num">Mean Depth</th>
                <th scope="col" class="num">Median Depth</th>
                <th scope="col" class="num">Breadth &ge;10&times;</th>
                <th scope="col" class="num">% Mapped</th>
                <th scope="col" class="num">Contamination</th>
                <th scope="col">Contam. Method</th>
                <th scope="col" class="num">Q30 Rate</th>
                <th scope="col" class="num">GC Content</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td class="num">{_fmt_num(qm.get("mean_depth"), "&times;")}</td>
                <td class="num">{_fmt_num(qm.get("median_depth"), "&times;")}</td>
                <td class="num">{_fmt_num(qm.get("breadth_10x_pct"), "%")}</td>
                <td class="num">{_fmt_num(qm.get("pct_mapped"), "%")}</td>
                <td class="num">{_fmt_num(qm.get("contamination_estimate_pct"), "%")}</td>
                <td class="mono">{_esc(qm.get("contamination_method") or "none")}</td>
                <td class="num">{_fmt_num(qm.get("q30_rate_pct"), "%")}</td>
                <td class="num">{_fmt_num(qm.get("gc_content_pct"), "%")}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="sec-resistance">
        <h2 id="sec-resistance">3. Drug-Resistance Interpretation (WHO Catalogue Graded)</h2>
        {res_section_body}
      </section>

      <section aria-labelledby="sec-het">
        <h2 id="sec-het">4. Exploratory Heteroresistance Flags</h2>
        {het_body}
      </section>

      <section aria-labelledby="sec-lineage-cluster">
        <h2 id="sec-lineage-cluster">5. Lineage Assignment &amp; Transmission Cluster Summary</h2>
        <div class="grid-2">
          <div class="card">
            <h3>MTBC Lineage</h3>
            {lineage_html}
          </div>
          <div class="card">
            <h3>Core-SNP Cluster Membership</h3>
            {cluster_html}
          </div>
        </div>
      </section>

      <section aria-labelledby="sec-artifacts">
        <h2 id="sec-artifacts">6. Linked Pipeline Artifacts</h2>
        <div class="table-wrap">
          <table>
            <caption>Relative paths to supporting pipeline artifacts recorded in manifest</caption>
            <thead>
              <tr><th scope="col">Artifact</th><th scope="col">Path</th></tr>
            </thead>
            <tbody>{''.join(art_rows)}</tbody>
          </table>
        </div>
      </section>
    </main>

    <footer class="report-footer">
      Generated strictly from Results Manifest v{_esc(manifest["schema_version"])} (<span class="mono">{_esc(sid)}.manifest.v1.json</span>).
      Research use only — not a validated clinical diagnostic tool.
    </footer>
  </div>
</body>
</html>
"""


def render_batch_report_html(
    batch_manifest: dict[str, Any],
    vocab_drugs: list[dict[str, Any]] | None = None,
    sample_link_prefix: str = "samples/",
) -> str:
    """Render a self-contained, print-friendly batch summary HTML report strictly from a Batch Results Manifest v1 dict."""
    batch_id = batch_manifest["batch_id"]
    summary = batch_manifest["summary"]
    samples = list(batch_manifest.get("samples") or [])
    ref = batch_manifest["reference"]
    cat = batch_manifest["catalogue"]
    tools = batch_manifest.get("tool_versions") or {}
    artifacts = batch_manifest.get("artifacts") or {}

    total = int(summary["total_samples"])
    qc_pass = int(summary["qc_pass"])
    qc_warn = int(summary["qc_warn"])
    qc_fail = int(summary["qc_fail"])
    eval_n = qc_pass + qc_warn
    pass_rate = (100.0 * eval_n / total) if total > 0 else 0.0
    het_n = int(summary["flagged_heteroresistance_samples"])
    clust_n = summary.get("cluster_count")

    assays = sorted({s.get("assay", "wgs") for s in samples})
    platforms = sorted({s.get("platform", "illumina") for s in samples})
    assay_str = ", ".join(assays)
    platform_str = ", ".join(platforms)
    tools_str = ", ".join(f"{k} {v}" for k, v in sorted(tools.items())) if tools else "NA"

    # 1. QC Summary Table
    qc_rows = []
    for sm in samples:
        sid = sm["sample_id"]
        q = sm["qc"]
        qm = q.get("metrics") or {}
        reasons = "; ".join(q.get("reasons") or []) or "NONE"
        lin_sub = (sm.get("lineage") or {}).get("sub_lineage") or "—"
        cl = sm.get("cluster")
        cl_str = (
            f'{cl["cluster_id"]} (NN={cl["nearest_neighbour_snp_distance"]})'
            if (cl and cl.get("cluster_id"))
            else (f'Singleton (NN={cl["nearest_neighbour_snp_distance"]})' if cl else "—")
        )
        het_cnt = len(sm.get("heteroresistance_flags") or [])
        href = f"{sample_link_prefix}{sid}.report.html"
        qc_rows.append(
            "<tr>"
            f'<td class="mono"><a href="{_esc(href)}"><strong>{_esc(sid)}</strong></a></td>'
            f'<td>{_qc_badge(q["status"])}</td>'
            f'<td class="mono">{_esc(reasons)}</td>'
            f'<td class="num">{_fmt_num(qm.get("mean_depth"), "&times;", 1)}</td>'
            f'<td class="num">{_fmt_num(qm.get("breadth_10x_pct"), "%", 1)}</td>'
            f'<td class="num">{_fmt_num(qm.get("pct_mapped"), "%", 1)}</td>'
            f'<td class="num">{_fmt_num(qm.get("contamination_estimate_pct"), "%", 1)}</td>'
            f'<td class="mono">{_esc(lin_sub)}</td>'
            f'<td>{_dr_type_badge(sm.get("dr_type"))}</td>'
            f'<td class="mono">{_esc(cl_str)}</td>'
            f'<td class="num">{het_cnt}</td>'
            "</tr>"
        )

    # 2. Resistance Prevalence by Drug
    drug_names = {d["code"]: d["name"] for d in (vocab_drugs or [])}
    vocab_order = [d["code"] for d in (vocab_drugs or [])]
    order_idx = {code: i for i, code in enumerate(vocab_order)}
    res_counts = summary.get("resistance_counts_by_drug") or {}
    sorted_drugs = sorted(res_counts.keys(), key=lambda c: (order_idx.get(c, 999), c))

    drug_rows = []
    drug_chart_data: list[tuple[str, int, int, str]] = []
    for code in sorted_drugs:
        c = res_counts[code]
        r_n = int(c.get("R", 0))
        u_n = int(c.get("U", 0))
        s_n = int(c.get("S", 0))
        denom = r_n + u_n + s_n
        r_pct = (100.0 * r_n / denom) if denom > 0 else 0.0
        dname = drug_names.get(code, code).capitalize()
        drug_rows.append(
            "<tr>"
            f'<td class="mono"><strong>{_esc(code)}</strong></td>'
            f"<td>{_esc(dname)}</td>"
            f'<td class="num">{r_n}</td>'
            f'<td class="num">{u_n}</td>'
            f'<td class="num">{s_n}</td>'
            f'<td class="num">{denom}</td>'
            f'<td class="num"><strong>{r_pct:.1f}%</strong></td>'
            "</tr>"
        )
        drug_chart_data.append((f"{code} ({dname[:10]})", r_n, max(denom, 1), f"{r_n}/{denom} R ({r_pct:.1f}%)"))

    drug_svg = _render_horizontal_bar_svg(
        "Genotypic resistance prevalence by drug",
        drug_chart_data,
        bar_fill="#b91c1c",
    )

    # 3. Lineage Distribution
    lin_counts = summary.get("lineage_counts") or {}
    sorted_lins = sorted(lin_counts.items(), key=lambda kv: (-int(kv[1]), kv[0]))
    lin_rows = []
    lin_chart_data: list[tuple[str, int, int, str]] = []
    for lin, cnt in sorted_lins:
        cnt_i = int(cnt)
        pct = (100.0 * cnt_i / eval_n) if eval_n > 0 else 0.0
        lin_rows.append(
            f'<tr><td class="mono">{_esc(lin)}</td><td class="num">{cnt_i}</td><td class="num">{pct:.1f}%</td></tr>'
        )
        lin_chart_data.append((lin[:18], cnt_i, max(eval_n, 1), f"{cnt_i}/{eval_n} ({pct:.1f}%)"))
    if not lin_rows:
        lin_rows.append('<tr><td colspan="3">No lineage calls recorded for evaluated samples.</td></tr>')
    lin_svg = _render_horizontal_bar_svg(
        "MTBC main lineage distribution across evaluated samples",
        lin_chart_data,
        bar_fill="#0f766e",
    )

    # 4. Flagged & Failed Samples Review Table
    flagged_rows = []
    for sm in samples:
        sid = sm["sample_id"]
        q_st = sm["qc"]["status"]
        q_rs = sm["qc"].get("reasons") or []
        hfs = sm.get("heteroresistance_flags") or []
        if q_st in ("FAIL", "WARN") or hfs:
            if hfs:
                hf_str = "; ".join(
                    f"{f['drug_code']}: {f['gene']} {f['hgvs']} ({float(f['allele_frequency']) * 100:.1f}%, {int(f['depth'])}x, {f['source']})"
                    for f in hfs
                )
            else:
                hf_str = "None"
            href = f"{sample_link_prefix}{sid}.report.html"
            flagged_rows.append(
                "<tr>"
                f'<td class="mono"><a href="{_esc(href)}"><strong>{_esc(sid)}</strong></a></td>'
                f"<td>{_qc_badge(q_st)}</td>"
                f'<td class="mono">{_esc("; ".join(q_rs) or "NONE")}</td>'
                f"<td>{_esc(hf_str)}</td>"
                "</tr>"
            )
    if not flagged_rows:
        flagged_html = "<p>No QC FAIL, QC WARN, or exploratory heteroresistance flags in this batch.</p>"
    else:
        flagged_html = (
            '<div class="table-wrap"><table>'
            "<caption>Samples requiring review (QC FAIL, QC WARN, or exploratory heteroresistance flags)</caption>"
            "<thead><tr>"
            '<th scope="col">Sample ID</th>'
            '<th scope="col">QC Status</th>'
            '<th scope="col">QC Reasons</th>'
            '<th scope="col">Exploratory Heteroresistance Flags (Do Not Alter Primary Calls)</th>'
            "</tr></thead>"
            f"<tbody>{''.join(flagged_rows)}</tbody>"
            "</table></div>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>TB Genomics Batch Report — {_esc(batch_id)}</title>
  <style>{REPORT_CSS}</style>
</head>
<body>
  <a class="skip-link" href="#main-content">Skip to main content</a>
  <div class="container">
    <div class="disclaimer-banner" role="note" aria-label="Research use only disclaimer">
      <p class="disclaimer-title">&#9888; {RESEARCH_DISCLAIMER_TITLE}</p>
      <p class="disclaimer-body">{RESEARCH_DISCLAIMER_BODY}</p>
    </div>

    <header class="report-header">
      <h1><em>Mycobacterium tuberculosis</em> Batch Summary Report: <span class="mono">{_esc(batch_id)}</span></h1>
      <div class="header-meta">
        <span>Pipeline: <strong class="mono">{_esc(batch_manifest["pipeline_name"])} v{_esc(batch_manifest["pipeline_version"])}</strong></span>
        <span>Assay: <strong class="mono">{_esc(assay_str)}</strong> ({_esc(platform_str)})</span>
        <span>Catalogue: <strong class="mono">{_esc(cat["version"])}</strong> (<span class="mono">{_esc(cat["commit"])}</span>)</span>
        <span>Generated (UTC): <span class="mono">{_esc(batch_manifest["generated_at_utc"])}</span></span>
      </div>
    </header>

    <main id="main-content">
      <section aria-labelledby="sec-kpis">
        <h2 id="sec-kpis">1. Batch Overview &amp; Provenance</h2>
        <div class="kpi-grid">
          <div class="card">
            <p class="kpi-label">Total Samples</p>
            <p class="kpi-value">{total}</p>
            <p class="kpi-sub">{eval_n} evaluated ({pass_rate:.1f}% pass/warn)</p>
          </div>
          <div class="card">
            <p class="kpi-label">QC Gate Outcomes</p>
            <p class="kpi-value">{qc_pass} / {qc_warn} / {qc_fail}</p>
            <p class="kpi-sub">PASS / WARN / FAIL</p>
          </div>
          <div class="card">
            <p class="kpi-label">Heteroresistance Flagged</p>
            <p class="kpi-value">{het_n}</p>
            <p class="kpi-sub">Exploratory flags only</p>
          </div>
          <div class="card">
            <p class="kpi-label">Core-SNP Clusters</p>
            <p class="kpi-value">{_esc("NA" if clust_n is None else clust_n)}</p>
            <p class="kpi-sub">Method demonstration only</p>
          </div>
        </div>
        <div class="card">
          <dl class="kv-list">
            <dt>Reference Genome</dt><dd>{_esc(ref["name"])} (<span class="mono">{_esc(ref["accession"])}</span>, {int(ref["length_bp"]):,} bp)</dd>
            <dt>Catalogue</dt><dd>{_esc(cat["name"])} <span class="mono">{_esc(cat["version"])}</span> (commit <span class="mono">{_esc(cat["commit"])}</span>)</dd>
            <dt>Tool Versions</dt><dd class="mono">{_esc(tools_str)}</dd>
            <dt>Batch Artifacts</dt><dd class="mono">MultiQC={_esc(artifacts.get("multiqc_report") or "null")}, Tree={_esc(artifacts.get("phylogeny_tree") or "null")}, SNP Matrix={_esc(artifacts.get("snp_distance_matrix") or "null")}</dd>
          </dl>
        </div>
      </section>

      <section aria-labelledby="sec-qc-table">
        <h2 id="sec-qc-table">2. Sample QC, Lineage, Resistance &amp; Cluster Summary</h2>
        <div class="table-wrap">
          <table>
            <caption>Per-sample summary table across batch {_esc(batch_id)}</caption>
            <thead>
              <tr>
                <th scope="col">Sample ID</th>
                <th scope="col">QC</th>
                <th scope="col">QC Reasons</th>
                <th scope="col" class="num">Mean Depth</th>
                <th scope="col" class="num">Cov &ge;10&times;</th>
                <th scope="col" class="num">% Mapped</th>
                <th scope="col" class="num">Contam %</th>
                <th scope="col">Sub-Lineage</th>
                <th scope="col">DR Profile</th>
                <th scope="col">Cluster / NN</th>
                <th scope="col" class="num">Het Flags</th>
              </tr>
            </thead>
            <tbody>{''.join(qc_rows)}</tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="sec-res-prev">
        <h2 id="sec-res-prev">3. Genotypic Resistance Prevalence by Drug</h2>
        <div class="chart-box">{drug_svg}</div>
        <div class="table-wrap">
          <table>
            <caption>Per-drug genotypic resistance counts (R / U / S) across evaluated samples</caption>
            <thead>
              <tr>
                <th scope="col">Code</th>
                <th scope="col">Antibiotic</th>
                <th scope="col" class="num">R</th>
                <th scope="col" class="num">U</th>
                <th scope="col" class="num">S</th>
                <th scope="col" class="num">Evaluated</th>
                <th scope="col" class="num">% Resistant</th>
              </tr>
            </thead>
            <tbody>{''.join(drug_rows)}</tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="sec-lineage-dist">
        <h2 id="sec-lineage-dist">4. Lineage Distribution</h2>
        <div class="chart-box">{lin_svg}</div>
        <div class="table-wrap">
          <table>
            <caption>Main MTBC lineage counts across evaluated samples</caption>
            <thead>
              <tr>
                <th scope="col">Main Lineage</th>
                <th scope="col" class="num">Count</th>
                <th scope="col" class="num">% Evaluated</th>
              </tr>
            </thead>
            <tbody>{''.join(lin_rows)}</tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="sec-flagged">
        <h2 id="sec-flagged">5. Flagged &amp; Failed Samples for Review</h2>
        {flagged_html}
      </section>
    </main>

    <footer class="report-footer">
      Generated strictly from Batch Results Manifest v{_esc(batch_manifest["schema_version"])} (<span class="mono">batch_{_esc(batch_id)}.manifest.v1.json</span>).
      Research use only — not an outbreak investigation or validated clinical diagnostic tool.
    </footer>
  </div>
</body>
</html>
"""


def generate_from_batch_manifest(
    batch_manifest_path: Path,
    contracts_dir: Path,
    outdir: Path,
) -> dict[str, Any]:
    """Validate batch manifest v1 and emit batch HTML report + per-sample HTML reports."""
    sys.path.insert(0, str(contracts_dir.resolve()))
    import validate_contracts as vc  # noqa: E402

    vocab_path = contracts_dir / "drug_variant_vocabulary.v1.json"
    batch_schema_path = contracts_dir / "results_manifest.batch.v1.schema.json"
    errors = vc.validate_batch_manifest(batch_manifest_path, schema_path=batch_schema_path, vocab_path=vocab_path)
    if errors:
        raise ValueError(f"Invalid batch manifest {batch_manifest_path}: " + "; ".join(errors))

    vocab = vc.load_vocabulary(vocab_path)
    vocab_drugs = vocab.get("drugs") or []
    vocab_order = [d["code"] for d in vocab_drugs]

    batch_data = json.loads(batch_manifest_path.read_text(encoding="utf-8"))
    batch_id = batch_data["batch_id"]

    samples_dir = outdir / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)

    batch_report_name = f"batch_{batch_id}.report.html"
    batch_report_path = outdir / batch_report_name
    batch_html = render_batch_report_html(batch_data, vocab_drugs=vocab_drugs, sample_link_prefix="samples/")
    batch_report_path.write_text(batch_html, encoding="utf-8")

    sample_paths: list[Path] = []
    for sm in batch_data.get("samples") or []:
        sp = samples_dir / f"{sm['sample_id']}.report.html"
        sample_html = render_sample_report_html(
            sm,
            vocab_order=vocab_order,
            batch_report_href=f"../{batch_report_name}",
        )
        sp.write_text(sample_html, encoding="utf-8")
        sample_paths.append(sp)

    return {
        "batch_report": batch_report_path,
        "sample_reports": sample_paths,
    }


def generate_from_sample_manifest(
    sample_manifest_path: Path,
    contracts_dir: Path,
    out_html: Path,
) -> Path:
    """Validate one per-sample manifest v1 and emit a single standalone HTML report."""
    sys.path.insert(0, str(contracts_dir.resolve()))
    import validate_contracts as vc  # noqa: E402

    vocab_path = contracts_dir / "drug_variant_vocabulary.v1.json"
    sample_schema_path = contracts_dir / "results_manifest.sample.v1.schema.json"
    errors = vc.validate_sample_manifest(sample_manifest_path, schema_path=sample_schema_path, vocab_path=vocab_path)
    if errors:
        raise ValueError(f"Invalid sample manifest {sample_manifest_path}: " + "; ".join(errors))

    vocab = vc.load_vocabulary(vocab_path)
    vocab_order = [d["code"] for d in (vocab.get("drugs") or [])]
    sample_data = json.loads(sample_manifest_path.read_text(encoding="utf-8"))

    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(render_sample_report_html(sample_data, vocab_order=vocab_order), encoding="utf-8")
    return out_html


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate self-contained print-friendly HTML reports strictly from Results Manifest v1 JSONs."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--batch-manifest", type=Path, help="Path to batch_*.manifest.v1.json")
    group.add_argument("--sample-manifest", type=Path, help="Path to <sample_id>.manifest.v1.json")
    parser.add_argument(
        "--contracts-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "docs" / "contracts",
        help="Path to docs/contracts directory containing schemas and vocabulary",
    )
    parser.add_argument("--outdir", type=Path, default=None, help="Output directory (required with --batch-manifest)")
    parser.add_argument("--out-html", type=Path, default=None, help="Output HTML file (required with --sample-manifest)")
    args = parser.parse_args(argv)

    if args.batch_manifest:
        if not args.outdir:
            parser.error("--outdir is required when --batch-manifest is used.")
        out = generate_from_batch_manifest(args.batch_manifest, args.contracts_dir, args.outdir)
        print(
            f"REPORTS GENERATED: {out['batch_report']} and {len(out['sample_reports'])} sample report(s) in {args.outdir / 'samples'}."
        )
        return 0

    if not args.out_html:
        parser.error("--out-html is required when --sample-manifest is used.")
    sp = generate_from_sample_manifest(args.sample_manifest, args.contracts_dir, args.out_html)
    print(f"SAMPLE REPORT GENERATED: {sp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
