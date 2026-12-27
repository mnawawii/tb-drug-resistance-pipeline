#!/usr/bin/env python3
"""
Automated accessibility (WCAG 2.1 AA contrast, semantic HTML5 landmarks,
heading hierarchy, table semantics, non-color-only status encoding) and
print-to-PDF CSS checker for generated manifest HTML reports.

Uses only the Python 3 standard library.
"""

from __future__ import annotations

import argparse
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


def _srgb_channel(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return 0.2126 * _srgb_channel(r) + 0.7152 * _srgb_channel(g) + 0.0722 * _srgb_channel(b)


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


class _ReportHTMLAuditor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.html_lang: str | None = None
        self.has_title = False
        self.has_header = False
        self.has_main = False
        self.has_footer = False
        self.has_skip_link = False
        self.headings: list[int] = []
        self.tables: list[dict[str, Any]] = []
        self.svgs: list[dict[str, Any]] = []
        self.badges: list[str] = []
        self._in_table: dict[str, Any] | None = None
        self._in_badge = False
        self._badge_buf: list[str] = []
        self._in_style = False
        self.style_chunks: list[str] = []
        self.text_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = dict(attrs)
        cls = amap.get("class") or ""
        if tag == "html":
            self.html_lang = amap.get("lang")
        elif tag == "title":
            self.has_title = True
        elif tag == "header":
            self.has_header = True
        elif tag == "main":
            self.has_main = True
        elif tag == "footer":
            self.has_footer = True
        elif tag == "a" and "skip-link" in cls:
            self.has_skip_link = True
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.headings.append(int(tag[1]))
        elif tag == "table":
            self._in_table = {"has_caption": False, "th_count": 0, "th_with_scope": 0}
            self.tables.append(self._in_table)
        elif tag == "caption" and self._in_table is not None:
            self._in_table["has_caption"] = True
        elif tag == "th" and self._in_table is not None:
            self._in_table["th_count"] += 1
            if amap.get("scope") in ("col", "row", "colgroup", "rowgroup"):
                self._in_table["th_with_scope"] += 1
        elif tag == "svg":
            self.svgs.append({"role": amap.get("role"), "aria_label": amap.get("aria-label")})
        elif tag == "span" and "badge" in cls.split():
            self._in_badge = True
            self._badge_buf = []
        elif tag == "style":
            self._in_style = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "table":
            self._in_table = None
        elif tag == "span" and self._in_badge:
            self.badges.append("".join(self._badge_buf).strip())
            self._in_badge = False
            self._badge_buf = []
        elif tag == "style":
            self._in_style = False

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self.style_chunks.append(data)
        else:
            self.text_chunks.append(data)
            if self._in_badge:
                self._badge_buf.append(data)


def audit_html_report(html_path: Path) -> dict[str, Any]:
    raw = html_path.read_text(encoding="utf-8")
    auditor = _ReportHTMLAuditor()
    auditor.feed(raw)

    errors: list[str] = []

    # 1. Document language & landmarks
    if not auditor.html_lang:
        errors.append("Missing <html lang='...'> attribute.")
    if not auditor.has_title:
        errors.append("Missing <title> element.")
    if not auditor.has_header:
        errors.append("Missing <header> landmark.")
    if not auditor.has_main:
        errors.append("Missing <main> landmark.")
    if not auditor.has_footer:
        errors.append("Missing <footer> landmark.")
    if not auditor.has_skip_link:
        errors.append("Missing keyboard skip-to-content link.")

    # 2. Monotonic heading hierarchy with single <h1>
    h1_count = sum(1 for lvl in auditor.headings if lvl == 1)
    if h1_count != 1:
        errors.append(f"Expected exactly one <h1>, found {h1_count}.")
    for prev, cur in zip(auditor.headings, auditor.headings[1:]):
        if cur > prev + 1:
            errors.append(f"Skipped heading level: h{prev} -> h{cur}.")

    # 3. Table semantics
    for idx, tbl in enumerate(auditor.tables, start=1):
        if not tbl["has_caption"]:
            errors.append(f"Table #{idx} is missing a <caption>.")
        if tbl["th_count"] == 0 or tbl["th_with_scope"] < tbl["th_count"]:
            errors.append(
                f"Table #{idx} has {tbl['th_with_scope']}/{tbl['th_count']} <th> elements with scope attributes."
            )

    # 4. Accessible SVGs
    for idx, svg in enumerate(auditor.svgs, start=1):
        if svg.get("role") != "img" or not svg.get("aria_label"):
            errors.append(f"Inline SVG #{idx} must specify role='img' and non-empty aria-label.")

    # 5. Non-color-only badge text
    empty_badges = [b for b in auditor.badges if not re.search(r"[A-Za-z0-9]", b)]
    if empty_badges:
        errors.append(f"Found {len(empty_badges)} badge(s) without visible alphanumeric text (color-only encoding).")

    # 6. Print-to-PDF CSS rules & self-contained check (no external stylesheet/script links)
    css = "\n".join(auditor.style_chunks)
    if "@media print" not in css:
        errors.append("Missing @media print CSS rules for print-to-PDF output.")
    if "print-color-adjust" not in css:
        errors.append("Missing print-color-adjust CSS rule for readable print badges.")
    if "break-inside: avoid" not in css:
        errors.append("Missing break-inside: avoid pagination guards for print.")
    if re.search(r"<(script|link)\b[^>]+https?://", raw, flags=re.IGNORECASE):
        errors.append("Report is not self-contained: found external http(s) script or stylesheet reference.")

    # 7. Mandatory research-use disclaimer
    full_text = " ".join(auditor.text_chunks).lower()
    if "research use only" not in full_text or "not a validated clinical diagnostic" not in full_text:
        errors.append("Missing mandatory research-use-only disclaimer text.")

    # 8. Mathematical WCAG 2.1 AA contrast check on CSS custom property pairs
    css_vars = dict(re.findall(r"--([a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{3,6})", css))
    contrast_checks = [
        ("body_text", "text", "bg", 4.5),
        ("muted_on_bg", "muted", "bg", 4.5),
        ("muted_on_surface", "muted", "surface", 4.5),
        ("link_on_bg", "link", "bg", 4.5),
        ("pass_badge", "pass-fg", "pass-bg", 4.5),
        ("warn_badge", "warn-fg", "warn-bg", 4.5),
        ("fail_badge", "fail-fg", "fail-bg", 4.5),
        ("info_badge", "info-fg", "info-bg", 4.5),
        ("neutral_badge", "neutral-fg", "neutral-bg", 4.5),
        ("disclaimer_banner", "disclaimer-fg", "disclaimer-bg", 4.5),
    ]
    contrast_results: dict[str, float] = {}
    for label, fg_key, bg_key, min_ratio in contrast_checks:
        if fg_key in css_vars and bg_key in css_vars:
            ratio = contrast_ratio(css_vars[fg_key], css_vars[bg_key])
            contrast_results[label] = ratio
            if ratio < min_ratio:
                errors.append(
                    f"Contrast failure for {label} ({css_vars[fg_key]} on {css_vars[bg_key]}): "
                    f"{ratio}:1 < {min_ratio}:1 WCAG AA."
                )

    return {
        "file": str(html_path),
        "passed": len(errors) == 0,
        "headings": auditor.headings,
        "table_count": len(auditor.tables),
        "svg_count": len(auditor.svgs),
        "badge_count": len(auditor.badges),
        "min_contrast_ratio": min(contrast_results.values()) if contrast_results else None,
        "contrast_ratios": contrast_results,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit HTML reports for WCAG 2.1 AA accessibility & print CSS.")
    parser.add_argument("html_files", nargs="+", type=Path, help="HTML report files to check")
    args = parser.parse_args(argv)

    failed = 0
    for p in args.html_files:
        res = audit_html_report(p)
        status = "PASS" if res["passed"] else "FAIL"
        print(
            f"[{status}] {p} (tables={res['table_count']}, badges={res['badge_count']}, "
            f"min_contrast={res['min_contrast_ratio']}:1, errors={len(res['errors'])})"
        )
        for err in res["errors"]:
            print(f"  - {err}", file=sys.stderr)
        if not res["passed"]:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
