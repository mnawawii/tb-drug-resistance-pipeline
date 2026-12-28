#!/usr/bin/env python3
"""
Generate reproducible static SVG figures from Phase 6 phylogeny & clustering
outputs and Results Manifest v1:
  1. phylogeny_annotated.svg  — Midpoint-rooted ML tree annotated with lineage,
                                DR type, 8-drug resistance strip, and SNP clusters
  2. snp_distance_heatmap.svg — Pairwise masked core-SNP distance heatmap with
                                integer cell labels and <=5 / <=12 SNP highlights

Both figures carry a prominent research-use-only and non-outbreak method
demonstration disclaimer and avoid color-only encoding (letters & numbers are
rendered explicitly alongside colors).

Uses only the Python 3 standard library.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path
from typing import Any


PLOT_DRUGS = ("RIF", "INH", "EMB", "PZA", "LEV", "MXF", "BDQ", "AMI")

LINEAGE_COLORS = {
    "lineage1": ("#d97706", "#fef3c7"),
    "lineage2": ("#1d4ed8", "#dbeafe"),
    "lineage3": ("#7e22ce", "#f3e8ff"),
    "lineage4": ("#15803d", "#dcfce7"),
    "lineage5": ("#0f766e", "#ccfbf1"),
    "lineage6": ("#0369a1", "#e0f2fe"),
    "unknown":  ("#475569", "#f1f5f9"),
}

DR_TYPE_COLORS = {
    "Susceptible": ("#166534", "#dcfce7"),
    "HR-TB":       ("#92400e", "#fef3c7"),
    "RR-TB":       ("#9a3412", "#ffedd5"),
    "MDR-TB":      ("#b91c1c", "#fee2e2"),
    "Pre-XDR-TB":  ("#881337", "#ffe4e6"),
    "XDR-TB":      ("#581c87", "#f3e8ff"),
    "Other":       ("#334155", "#f1f5f9"),
}


class TreeNode:
    def __init__(self, name: str = "", length: float = 0.0, support: str = "") -> None:
        self.name = name
        self.length = max(0.0, float(length))
        self.support = support
        self.children: list[TreeNode] = []

    def is_leaf(self) -> bool:
        return len(self.children) == 0


def parse_newick(text: str) -> TreeNode:
    """Minimal recursive-descent Newick parser supporting branch lengths and bootstrap labels."""
    s = text.strip()
    if s.endswith(";"):
        s = s[:-1]
    pos = 0
    n = len(s)

    def skip_ws() -> None:
        nonlocal pos
        while pos < n and s[pos].isspace():
            pos += 1

    def read_token() -> str:
        nonlocal pos
        skip_ws()
        start = pos
        if pos < n and s[pos] in ("'", '"'):
            q = s[pos]
            pos += 1
            start = pos
            while pos < n and s[pos] != q:
                pos += 1
            tok = s[start:pos]
            if pos < n:
                pos += 1
            return tok
        while pos < n and s[pos] not in ",():;":
            pos += 1
        return s[start:pos].strip()

    def parse_subtree() -> TreeNode:
        nonlocal pos
        skip_ws()
        node = TreeNode()
        if pos < n and s[pos] == "(":
            pos += 1
            while True:
                node.children.append(parse_subtree())
                skip_ws()
                if pos < n and s[pos] == ",":
                    pos += 1
                elif pos < n and s[pos] == ")":
                    pos += 1
                    break
                else:
                    break
            lbl = read_token()
            if lbl:
                node.support = lbl
        else:
            node.name = read_token()

        skip_ws()
        if pos < n and s[pos] == ":":
            pos += 1
            val = read_token()
            try:
                node.length = max(0.0, float(val))
            except ValueError:
                node.length = 0.0
        return node

    return parse_subtree()


def midpoint_root(root: TreeNode) -> TreeNode:
    """Midpoint-root an unrooted or rooted Newick tree and ladderize leaves deterministically."""
    # Assign integer IDs and build undirected weighted adjacency list
    nodes: list[TreeNode] = []
    adj: dict[int, list[tuple[int, float]]] = {}
    node_meta: dict[int, tuple[str, str]] = {}

    def collect(u: TreeNode, parent_id: int | None) -> int:
        uid = len(nodes)
        nodes.append(u)
        adj[uid] = []
        node_meta[uid] = (u.name, u.support)
        if parent_id is not None:
            w = max(0.0, u.length)
            adj[uid].append((parent_id, w))
            adj[parent_id].append((uid, w))
        for ch in u.children:
            collect(ch, uid)
        return uid

    collect(root, None)
    leaves = [i for i, nbrs in adj.items() if len(nbrs) <= 1 and node_meta[i][0]]
    if len(leaves) < 2:
        return root

    def farthest_leaf(start_id: int) -> tuple[int, dict[int, float], dict[int, int | None]]:
        dist: dict[int, float] = {start_id: 0.0}
        parent: dict[int, int | None] = {start_id: None}
        stack = [start_id]
        while stack:
            cur = stack.pop()
            for nb, w in adj[cur]:
                if nb not in dist:
                    dist[nb] = dist[cur] + w
                    parent[nb] = cur
                    stack.append(nb)
        far = max(leaves, key=lambda lid: (dist.get(lid, -1.0), node_meta[lid][0]))
        return far, dist, parent

    u_leaf, _, _ = farthest_leaf(leaves[0])
    v_leaf, dist_u, parent_u = farthest_leaf(u_leaf)
    diameter = dist_u[v_leaf]

    # Reconstruct path from u_leaf to v_leaf
    path: list[int] = []
    cur: int | None = v_leaf
    while cur is not None:
        path.append(cur)
        cur = parent_u[cur]
    path.reverse()

    half = diameter / 2.0
    split_a, split_b, da, db = path[0], path[1], 0.0, 0.0
    for i in range(len(path) - 1):
        a, b = path[i], path[i + 1]
        if dist_u[a] <= half <= dist_u[b]:
            split_a, split_b = a, b
            edge_w = dist_u[b] - dist_u[a]
            da = max(0.0, half - dist_u[a])
            db = max(0.0, edge_w - da)
            break

    # Rebuild rooted tree from new midpoint root between split_a and split_b
    def build_directed(uid: int, blocked: int, branch_len: float) -> TreeNode:
        name, support = node_meta[uid]
        nbrs = [(nb, w) for nb, w in adj[uid] if nb != blocked]
        tn = TreeNode(name=name if not nbrs else "", length=branch_len, support=support if nbrs else "")
        for nb, w in nbrs:
            tn.children.append(build_directed(nb, uid, w))
        # Collapse degree-2 internal node left over from original arbitrary root
        if len(tn.children) == 1 and not tn.name:
            only = tn.children[0]
            only.length += tn.length
            return only
        return tn

    new_root = TreeNode(name="", length=0.0, support="")
    new_root.children.append(build_directed(split_a, split_b, da))
    new_root.children.append(build_directed(split_b, split_a, db))

    # Deterministic ladderize
    def sort_key(node: TreeNode) -> tuple[int, str]:
        if node.is_leaf():
            return (1, node.name)
        keys = [sort_key(c) for c in node.children]
        node.children = [c for _, c in sorted(zip(keys, node.children), key=lambda x: x[0])]
        total = sum(k[0] for k in keys)
        min_name = min(k[1] for k in keys)
        return (total, min_name)

    sort_key(new_root)
    return new_root


def get_leaf_order(root: TreeNode) -> list[str]:
    out: list[str] = []

    def walk(node: TreeNode) -> None:
        if node.is_leaf():
            out.append(node.name)
        else:
            for c in node.children:
                walk(c)

    walk(root)
    return out


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _load_sample_annotations(batch_manifest_path: Path | None) -> dict[str, dict[str, Any]]:
    ann: dict[str, dict[str, Any]] = {}
    if not batch_manifest_path or not batch_manifest_path.exists():
        return ann
    bm = json.loads(batch_manifest_path.read_text(encoding="utf-8"))
    for sm in bm.get("samples") or []:
        sid = sm["sample_id"]
        lin = sm.get("lineage") or {}
        res_map = {r["drug_code"]: r["call"] for r in (sm.get("resistance") or [])}
        ann[sid] = {
            "main_lineage": lin.get("main_lineage") or "unknown",
            "sub_lineage": lin.get("sub_lineage") or "NA",
            "dr_type": sm.get("dr_type") or "Other",
            "resistance": res_map,
        }
    return ann


def render_annotated_tree_svg(
    tree_root: TreeNode,
    annotations: dict[str, dict[str, Any]],
    clusters_data: dict[str, Any],
    out_svg: Path,
) -> None:
    leaves = get_leaf_order(tree_root)
    n_leaves = len(leaves)
    row_h = 34
    top_margin = 92
    bottom_margin = 90
    left_margin = 28
    tree_w = 290

    # Compute x (cumulative branch length) and y (leaf index) coordinates
    x_pos: dict[int, float] = {}
    y_pos: dict[int, float] = {}
    leaf_idx = 0

    def assign_coords(node: TreeNode, cur_x: float) -> float:
        nonlocal leaf_idx
        nx = cur_x + node.length
        x_pos[id(node)] = nx
        if node.is_leaf():
            ny = top_margin + leaf_idx * row_h + row_h / 2.0
            leaf_idx += 1
            y_pos[id(node)] = ny
            return ny
        ys = [assign_coords(c, nx) for c in node.children]
        ny = (min(ys) + max(ys)) / 2.0
        y_pos[id(node)] = ny
        return ny

    assign_coords(tree_root, 0.0)
    max_x = max(x_pos.values()) if x_pos else 1.0
    if max_x <= 0.0:
        max_x = 1.0

    def sx(val: float) -> float:
        return left_margin + (val / max_x) * tree_w

    # Annotation column x-offsets
    col_sid = left_margin + tree_w + 16
    col_lin = col_sid + 175
    col_dr = col_lin + 112
    col_drugs = col_dr + 94
    drug_cell_w = 24
    col_clust = col_drugs + len(PLOT_DRUGS) * drug_cell_w + 14
    width = col_clust + 200
    height = top_margin + max(n_leaves, 1) * row_h + bottom_margin

    p_cl = clusters_data.get("primary_clustering") or {}
    t_cl = clusters_data.get("tight_clustering") or {}
    p_thr = p_cl.get("snp_threshold", 12)
    t_thr = t_cl.get("snp_threshold", 5)
    p_per = p_cl.get("per_sample") or {}
    t_per = t_cl.get("per_sample") or {}
    mstats = clusters_data.get("masking_stats") or {}
    core_snps = mstats.get("core_polymorphic_snp_sites", "NA")
    callable_bp = mstats.get("core_callable_unmasked_bp", 0)
    mask_dr = (clusters_data.get("parameters") or {}).get("mask_dr_genes", True)

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Annotated M. tuberculosis core-SNP maximum-likelihood phylogeny">',
        '<style>'
        'text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; fill: #0f172a; }'
        '.title { font-size: 16px; font-weight: 700; }'
        '.subtitle { font-size: 11px; fill: #991b1b; font-weight: 600; }'
        '.hdr { font-size: 10px; font-weight: 700; fill: #475569; text-transform: uppercase; }'
        '.sid { font-size: 11px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-weight: 600; }'
        '.pill { font-size: 10px; font-weight: 600; }'
        '.cell-txt { font-size: 9.5px; font-weight: 700; text-anchor: middle; }'
        '.boot { font-size: 8.5px; fill: #475569; }'
        '.foot { font-size: 10px; fill: #475569; }'
        '</style>',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{left_margin}" y="26" class="title">M. tuberculosis Masked Core-SNP Maximum-Likelihood Phylogeny (IQ-TREE GTR+G)</text>',
        f'<text x="{left_margin}" y="44" class="subtitle">RESEARCH USE ONLY — METHOD DEMONSTRATION (NOT AN OUTBREAK DATASET OR CLINICAL DIAGNOSTIC)</text>',
        f'<line x1="{left_margin}" y1="54" x2="{width - 20}" y2="54" stroke="#cbd5e1" stroke-width="1"/>',
    ]

    # Column headers
    hdr_y = top_margin - 14
    lines.append(f'<text x="{left_margin}" y="{hdr_y}" class="hdr">Midpoint-Rooted ML Tree</text>')
    lines.append(f'<text x="{col_sid}" y="{hdr_y}" class="hdr">Sample ID</text>')
    lines.append(f'<text x="{col_lin}" y="{hdr_y}" class="hdr">Lineage</text>')
    lines.append(f'<text x="{col_dr}" y="{hdr_y}" class="hdr">DR Profile</text>')
    for idx, dcode in enumerate(PLOT_DRUGS):
        cx = col_drugs + idx * drug_cell_w + drug_cell_w / 2.0
        lines.append(f'<text x="{cx:.1f}" y="{hdr_y}" class="hdr" text-anchor="middle">{dcode}</text>')
    lines.append(f'<text x="{col_clust}" y="{hdr_y}" class="hdr">Clusters (&le;{p_thr} / &le;{t_thr} SNPs) &amp; NN</text>')

    # Subtle alternating row backgrounds across annotation tracks
    for idx in range(n_leaves):
        ry = top_margin + idx * row_h
        if idx % 2 == 1:
            lines.append(
                f'<rect x="{col_sid - 6}" y="{ry}" width="{width - col_sid - 12}" height="{row_h}" fill="#f8fafc"/>'
            )

    # Draw tree branches
    def draw_node(node: TreeNode) -> None:
        nx = sx(x_pos[id(node)])
        ny = y_pos[id(node)]
        if not node.is_leaf():
            c_ys = [y_pos[id(c)] for c in node.children]
            lines.append(
                f'<line x1="{nx:.1f}" y1="{min(c_ys):.1f}" x2="{nx:.1f}" y2="{max(c_ys):.1f}" stroke="#334155" stroke-width="1.6"/>'
            )
            if node.support:
                try:
                    if float(node.support) >= 70:
                        lines.append(f'<text x="{nx - 4:.1f}" y="{ny - 4:.1f}" class="boot" text-anchor="end">{_esc(node.support)}</text>')
                except ValueError:
                    pass
            for c in node.children:
                cx = sx(x_pos[id(c)])
                cy = y_pos[id(c)]
                lines.append(
                    f'<line x1="{nx:.1f}" y1="{cy:.1f}" x2="{cx:.1f}" y2="{cy:.1f}" stroke="#334155" stroke-width="1.6"/>'
                )
                draw_node(c)
        else:
            # Dotted guide from tip to label column
            lines.append(
                f'<line x1="{nx + 2:.1f}" y1="{ny:.1f}" x2="{col_sid - 8:.1f}" y2="{ny:.1f}" stroke="#cbd5e1" stroke-dasharray="2,2" stroke-width="1"/>'
            )
            lines.append(f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="3.2" fill="#0f766e"/>')

    draw_node(tree_root)

    # Draw annotation rows per leaf
    for idx, sid in enumerate(leaves):
        cy = top_margin + idx * row_h + row_h / 2.0
        a = annotations.get(sid, {"main_lineage": "unknown", "sub_lineage": "NA", "dr_type": "Other", "resistance": {}})

        # Sample ID
        lines.append(f'<text x="{col_sid}" y="{cy + 4:.1f}" class="sid">{_esc(sid)}</text>')

        # Lineage pill
        main_lin = a["main_lineage"]
        sub_lin = a["sub_lineage"] if a["sub_lineage"] != "NA" else main_lin
        l_fg, l_bg = LINEAGE_COLORS.get(main_lin, LINEAGE_COLORS["unknown"])
        lines.append(f'<rect x="{col_lin}" y="{cy - 10:.1f}" width="102" height="20" rx="4" fill="{l_bg}" stroke="{l_fg}" stroke-width="0.8"/>')
        lines.append(f'<text x="{col_lin + 51}" y="{cy + 3.5:.1f}" class="pill" text-anchor="middle" style="fill:{l_fg}">{_esc(sub_lin[:14])}</text>')

        # DR type pill
        drt = a["dr_type"]
        d_fg, d_bg = DR_TYPE_COLORS.get(drt, DR_TYPE_COLORS["Other"])
        lines.append(f'<rect x="{col_dr}" y="{cy - 10:.1f}" width="84" height="20" rx="4" fill="{d_bg}" stroke="{d_fg}" stroke-width="0.8"/>')
        lines.append(f'<text x="{col_dr + 42}" y="{cy + 3.5:.1f}" class="pill" text-anchor="middle" style="fill:{d_fg}">{_esc(drt)}</text>')

        # 8-drug AMR strip (color + letter S/R/U)
        res_map = a["resistance"]
        for d_idx, dcode in enumerate(PLOT_DRUGS):
            call = res_map.get(dcode, "-")
            rx = col_drugs + d_idx * drug_cell_w
            if call == "R":
                fill, txt_col = "#dc2626", "#ffffff"
            elif call == "U":
                fill, txt_col = "#f59e0b", "#0f172a"
            elif call == "S":
                fill, txt_col = "#e2e8f0", "#334155"
            else:
                fill, txt_col = "#f8fafc", "#94a3b8"
            lines.append(f'<rect x="{rx + 2}" y="{cy - 9:.1f}" width="{drug_cell_w - 4}" height="18" rx="3" fill="{fill}"/>')
            lines.append(f'<text x="{rx + drug_cell_w / 2.0:.1f}" y="{cy + 3.5:.1f}" class="cell-txt" style="fill:{txt_col}">{_esc(call)}</text>')

        # Cluster membership + nearest neighbour distance
        p_info = p_per.get(sid, {})
        t_info = t_per.get(sid, {})
        p_cid = p_info.get("cluster_id") or "Singleton"
        t_cid = t_info.get("cluster_id") or "Singleton"
        nn_d = p_info.get("nearest_neighbour_snp_distance")
        nn_str = f"NN={nn_d} SNP" if nn_d is not None else "NN=NA"
        cl_text = f"{p_cid} / {t_cid} ({nn_str})"
        cl_color = "#0f766e" if p_info.get("cluster_id") else "#64748b"
        lines.append(f'<text x="{col_clust}" y="{cy + 4:.1f}" class="pill" style="fill:{cl_color}">{_esc(cl_text)}</text>')

    # Scale bar
    scale_y = top_margin + n_leaves * row_h + 26
    bar_subs = max_x / 4.0
    bar_px = (bar_subs / max_x) * tree_w
    approx_snps = round(bar_subs * callable_bp) if callable_bp else 0
    scale_lbl = f"{bar_subs:.5f} subs/site (~{approx_snps} SNPs)" if callable_bp else f"{bar_subs:.5f} subs/site"
    lines.append(f'<line x1="{left_margin}" y1="{scale_y}" x2="{left_margin + bar_px:.1f}" y2="{scale_y}" stroke="#0f172a" stroke-width="2"/>')
    lines.append(f'<text x="{left_margin}" y="{scale_y + 15}" class="foot">{_esc(scale_lbl)}</text>')

    # Footer provenance
    mask_desc = "who_v3/mask.bed (PE/PPE/repeats) + who_v3/genes.bed (DR loci)" if mask_dr else "who_v3/mask.bed (PE/PPE/repeats only)"
    foot_y = height - 18
    lines.append(
        f'<text x="{left_margin}" y="{foot_y}" class="foot">'
        f'Core SNPs: {_esc(core_snps)} | Callable unmasked core: {_esc(f"{callable_bp:,}")} bp | Mask: {_esc(mask_desc)} | '
        f'Clusters ({p_thr} SNPs): {p_cl.get("cluster_count", 0)}, ({t_thr} SNPs): {t_cl.get("cluster_count", 0)}'
        '</text>'
    )
    lines.append("</svg>\n")

    out_svg.parent.mkdir(parents=True, exist_ok=True)
    out_svg.write_text("\n".join(lines), encoding="utf-8")


def render_distance_heatmap_svg(
    sample_order: list[str],
    dist_matrix: dict[str, dict[str, int]],
    annotations: dict[str, dict[str, Any]],
    clusters_data: dict[str, Any],
    out_svg: Path,
) -> None:
    n = len(sample_order)
    cell = 44 if n <= 12 else (28 if n <= 24 else 22)
    left_margin = 185
    top_margin = 155
    right_margin = 36
    bottom_margin = 74

    width = left_margin + n * cell + right_margin
    height = top_margin + n * cell + bottom_margin

    p_thr = (clusters_data.get("primary_clustering") or {}).get("snp_threshold", 12)
    t_thr = (clusters_data.get("tight_clustering") or {}).get("snp_threshold", 5)

    def cell_style(d: int, is_diag: bool) -> tuple[str, str, str]:
        if is_diag:
            return "#f1f5f9", "#64748b", "none"
        if d <= t_thr:
            return "#0f766e", "#ffffff", "#042f2e"
        if d <= p_thr:
            return "#5eead4", "#0f172a", "#0f766e"
        if d <= 50:
            return "#fde68a", "#78350f", "#ffffff"
        return "#e2e8f0", "#334155", "#ffffff"

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Pairwise masked core-SNP distance heatmap">',
        '<style>'
        'text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; fill: #0f172a; }'
        '.title { font-size: 15px; font-weight: 700; }'
        '.subtitle { font-size: 10.5px; fill: #991b1b; font-weight: 600; }'
        '.lbl { font-size: 10.5px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-weight: 600; }'
        '.val { font-size: 11px; font-weight: 700; text-anchor: middle; }'
        '.leg { font-size: 10px; fill: #334155; }'
        '</style>',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="20" y="26" class="title">Pairwise Masked Core-SNP Distance Matrix</text>',
        f'<text x="20" y="43" class="subtitle">RESEARCH USE ONLY — METHOD DEMONSTRATION (NOT AN OUTBREAK DATASET)</text>',
    ]

    # Column labels (rotated -45 deg)
    for j, sid in enumerate(sample_order):
        cx = left_margin + j * cell + cell / 2.0
        cy = top_margin - 10
        lines.append(
            f'<text x="{cx:.1f}" y="{cy:.1f}" class="lbl" transform="rotate(-45 {cx:.1f} {cy:.1f})">{_esc(sid)}</text>'
        )

    # Rows + lineage color strip + heatmap cells
    for i, s1 in enumerate(sample_order):
        ry = top_margin + i * cell
        lin = annotations.get(s1, {}).get("main_lineage", "unknown")
        l_fg, _ = LINEAGE_COLORS.get(lin, LINEAGE_COLORS["unknown"])
        lines.append(f'<rect x="{left_margin - 12}" y="{ry + 2}" width="6" height="{cell - 4}" rx="2" fill="{l_fg}"/>')
        lines.append(f'<text x="{left_margin - 18}" y="{ry + cell / 2.0 + 4:.1f}" class="lbl" text-anchor="end">{_esc(s1)}</text>')

        for j, s2 in enumerate(sample_order):
            rx = left_margin + j * cell
            d = int(dist_matrix[s1][s2])
            fill, txt_col, stroke = cell_style(d, i == j)
            sw = "1.6" if (i != j and d <= p_thr) else "0.8"
            lines.append(f'<rect x="{rx + 1}" y="{ry + 1}" width="{cell - 2}" height="{cell - 2}" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
            lines.append(f'<text x="{rx + cell / 2.0:.1f}" y="{ry + cell / 2.0 + 4:.1f}" class="val" style="fill:{txt_col}">{d}</text>')

    # Legend
    ly = top_margin + n * cell + 28
    legend_items = [
        ("#0f766e", "#ffffff", f"0–{t_thr} SNPs (tight cluster)"),
        ("#5eead4", "#0f172a", f"{t_thr + 1}–{p_thr} SNPs (linked cluster)"),
        ("#fde68a", "#78350f", f"{p_thr + 1}–50 SNPs (intermediate)"),
        ("#e2e8f0", "#334155", ">50 SNPs (distant)"),
    ]
    lx = 20
    for bg, _fg, label in legend_items:
        lines.append(f'<rect x="{lx}" y="{ly - 10}" width="14" height="14" rx="2" fill="{bg}" stroke="#475569" stroke-width="0.6"/>')
        lines.append(f'<text x="{lx + 20}" y="{ly + 1}" class="leg">{_esc(label)}</text>')
        lx += 165 if width >= 660 else 135

    lines.append("</svg>\n")
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    out_svg.write_text("\n".join(lines), encoding="utf-8")


def load_distance_tsv(path: Path) -> tuple[list[str], dict[str, dict[str, int]]]:
    with path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh, delimiter="\t"))
    header = rows[0][1:]
    matrix: dict[str, dict[str, int]] = {}
    for row in rows[1:]:
        sid = row[0]
        matrix[sid] = {header[i]: int(row[i + 1]) for i in range(len(header))}
    return header, matrix


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate static annotated phylogeny & SNP-distance heatmap SVGs.")
    parser.add_argument("--treefile", type=Path, required=True, help="IQ-TREE Newick .treefile")
    parser.add_argument("--dist-tsv", type=Path, required=True, help="snp_distance_matrix.tsv")
    parser.add_argument("--clusters-json", type=Path, required=True, help="clusters.json")
    parser.add_argument("--batch-manifest", type=Path, default=None, help="batch_*.manifest.v1.json")
    parser.add_argument("--out-tree-svg", type=Path, required=True)
    parser.add_argument("--out-heatmap-svg", type=Path, required=True)
    args = parser.parse_args()

    raw_tree = parse_newick(args.treefile.read_text(encoding="utf-8"))
    rooted = midpoint_root(raw_tree)
    leaf_order = get_leaf_order(rooted)

    sample_ids, dist_matrix = load_distance_tsv(args.dist_tsv)
    # Use tree leaf order when all leaves match distance matrix
    order = leaf_order if set(leaf_order) == set(sample_ids) else sample_ids

    clusters_data = json.loads(args.clusters_json.read_text(encoding="utf-8"))
    annotations = _load_sample_annotations(args.batch_manifest)

    render_annotated_tree_svg(rooted, annotations, clusters_data, args.out_tree_svg)
    render_distance_heatmap_svg(order, dist_matrix, annotations, clusters_data, args.out_heatmap_svg)
    print(f"Wrote {args.out_tree_svg} and {args.out_heatmap_svg} ({len(order)} isolates).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
