import React, { useState } from "react";
import type { CohortData, DrugCode, EnvStatus, PageId, SampleRecord } from "../types";
import { useI18n } from "../i18n";
import { WorkbenchShell } from "../components/WorkbenchShell";
import { Icon } from "../components/Icons";
import { useToast } from "../components/Toast";

interface Props {
  env: EnvStatus | null;
  cohort: CohortData | null;
  selectedSampleId: string;
  onSelectSample: (id: string) => void;
  onNavigate: (p: PageId) => void;
}

const DRUG_KEYS: DrugCode[] = ["RIF", "INH", "EMB", "PZA", "LEV", "MXF", "BDQ", "LZD", "CFZ", "DLM", "AMI", "STM", "ETH"];

export const ResultsPage: React.FC<Props> = ({ env, cohort, selectedSampleId, onSelectSample, onNavigate }) => {
  const { t } = useI18n();
  const { showToast } = useToast();
  const [filter, setFilter] = useState("");
  const samples = cohort?.samples || [];

  const handleExportCsv = () => {
    if (!cohort) return;
    const csvCell = (val: unknown) => {
      const s = String(val ?? "");
      return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const headers = [
      "sample_id",
      "batch_id",
      "qc_status",
      "qc_flags",
      "dr_type",
      "lineage",
      "depth_x",
      "pct_mapped",
      "cov_10x_pct",
      "kraken2_status",
      "kraken2_mtbc_pct",
      "kraken2_non_mtbc_pct",
      "kraken2_top_species",
      ...DRUG_KEYS,
      "detected_mutations",
      "heteroresistance",
    ];
    const rows = samples.map((s) => [
      s.sample_id,
      cohort.batchId,
      s.qc_status,
      s.qc_flags,
      s.drtype,
      s.sub_lineage,
      s.depth.toFixed(1),
      s.pct_mapped.toFixed(2),
      s.cov_10x.toFixed(2),
      s.kraken2 ? s.kraken2.status : "",
      s.kraken2 ? s.kraken2.mtbcPct.toFixed(2) : "",
      s.kraken2 ? s.kraken2.nonMtbcPct.toFixed(2) : "",
      s.kraken2?.topSpecies?.[0] ? `${s.kraken2.topSpecies[0].name} (${s.kraken2.topSpecies[0].pct.toFixed(1)}%)` : "",
      ...DRUG_KEYS.map((d) => s.drugs[d] ?? ""),
      s.variants.map((v) => `${v.drug}:${v.gene} ${v.change} (${v.af})`).join("; "),
      s.hetNote ? `${s.hetNote.drug}: ${s.hetNote.variant} (${s.hetNote.af})` : "",
    ]);
    const csv = "\uFEFF" + [headers, ...rows].map((r) => r.map(csvCell).join(",")).join("\n") + "\n";
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${cohort.batchId}.results.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    showToast(t(`Exported ${cohort.batchId}.results.csv`, `Berhasil ekspor ${cohort.batchId}.results.csv`), "ok");
  };
  const filtered = samples.filter(
    (s) => s.sample_id.toLowerCase().includes(filter.toLowerCase()) || s.drtype.toLowerCase().includes(filter.toLowerCase())
  );
  const active: SampleRecord | undefined =
    samples.find((s) => s.sample_id === selectedSampleId) || samples.find((s) => s.sample_id === "ERR4813953") || samples[0];

  const mdrCount = samples.filter((s) => ["MDR-TB", "Pre-XDR-TB", "XDR-TB"].includes(s.drtype)).length;
  const rrCount = samples.filter((s) => s.drtype === "RR-TB").length;
  const mdrOnly = samples.filter((s) => s.drtype === "MDR-TB").length;
  const preXdrCount = samples.filter((s) => s.drtype === "Pre-XDR-TB").length;
  const xdrCount = samples.filter((s) => s.drtype === "XDR-TB").length;
  const reviewCount = cohort?.isRealRun
    ? samples.filter((s) => s.qc_status === "FAIL" || s.hetNote != null).length
    : 6;

  return (
    <WorkbenchShell
      active="results"
      onNavigate={onNavigate}
      env={env}
      noPad
      topLeft={
        <>
          <strong style={{ fontSize: 15 }}>{t("Results & Drugs", "Hasil & Obat")}</strong>
          {cohort && <span className="mono" style={{ fontSize: 13, color: "var(--muted)" }}>/ {cohort.batchId}</span>}
        </>
      }
      topRight={
        cohort ? (
          <>
            <button className="btn btn-outline" onClick={handleExportCsv}>
              <Icon name="download" size={14} />
              <span>Export CSV</span>
            </button>
            <button
              className="btn btn-outline"
              onClick={() => {
                const a = document.createElement("a");
                a.href = `/api/manifest?runId=${encodeURIComponent(cohort.batchId)}`;
                a.download = `batch_${cohort.batchId}.manifest.v1.json`;
                a.click();
                showToast(t(`Downloading batch_${cohort.batchId}.manifest.v1.json`, `Mengunduh batch_${cohort.batchId}.manifest.v1.json`), "info");
              }}
            >
              <Icon name="download" size={14} />
              <span>Manifest JSON</span>
            </button>
            <button className="btn btn-primary" onClick={() => onNavigate("report_batch")}>
              <Icon name="printer" size={14} color="#fff" />
              <span>{t("Batch PDF Report", "Laporan Batch PDF")}</span>
            </button>
          </>
        ) : (
          <button className="btn btn-primary" onClick={() => onNavigate("new")}>
            {t("New Analysis", "Analisis Baru")}
          </button>
        )
      }
    >
      {!cohort ? (
        <div style={{ padding: "36px 40px", maxWidth: 720, display: "flex", flexDirection: "column", gap: 14 }}>
          <h1 style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>
            {t("No Analysis Results Loaded", "Belum Ada Hasil Analisis yang Dibuka")}
          </h1>
          <p style={{ margin: 0, fontSize: 14, color: "var(--muted)", lineHeight: 1.6 }}>
            {t(
              "Run an analysis from New Analysis or select a completed batch from Overview. If you don't have FASTQ files yet, download the bundled sample FASTQ pair from the User Guide.",
              "Jalankan analisis dari menu Analisis Baru atau pilih batch yang sudah selesai dari Ringkasan. Jika belum punya file FASTQ, unduh pasangan FASTQ contoh di Panduan Penggunaan."
            )}
          </p>
          <div style={{ display: "flex", gap: 10 }}>
            <button className="btn btn-primary" onClick={() => onNavigate("new")}>
              {t("New Analysis", "Analisis Baru")}
            </button>
            <button className="btn btn-outline" onClick={() => onNavigate("guide_fastq")}>
              {t("Download Sample FASTQ", "Unduh FASTQ Contoh")}
            </button>
            <button className="btn btn-outline" onClick={() => onNavigate("home")}>
              {t("Saved Runs", "Riwayat Analisis")}
            </button>
          </div>
        </div>
      ) : (
      <>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", borderBottom: "1px solid var(--line)", background: "#fff", flexShrink: 0 }}>
        {[
          { lbl: t("QC GATE PASSED", "LOLOS KONTROL KUALITAS"), val: `${cohort?.qcPassed ?? 0} / ${cohort?.totalSamples ?? 0}`, sub: `${cohort?.qcFailed ?? 0} ${t("failed QC", "gagal QC")}`, col: "var(--ink)" },
          { lbl: t("pDST CONCORDANCE", "KECOCOKAN pDST"), val: cohort?.concordancePct != null ? `${cohort.concordancePct.toFixed(1)}%` : "N/A", sub: cohort?.concordancePairs || t("No pDST attached", "Tanpa file pDST"), col: "var(--accent)" },
          { lbl: "MDR / PRE-XDR / XDR", val: String(mdrCount), sub: `${rrCount} RR · ${mdrOnly} MDR · ${preXdrCount} Pre-XDR · ${xdrCount} XDR`, col: "var(--ink)" },
          { lbl: t("NEEDS REVIEW", "PERLU TINJAUAN"), val: `${reviewCount} ${t("isolates", "isolat")}`, sub: cohort?.isRealRun ? t("QC fail or heteroresistance", "Gagal QC atau heteroresistensi") : t("19 discordant pairs", "19 pasangan diskordan"), col: "var(--warn)" },
        ].map((m, i) => (
          <div key={m.lbl} style={{ padding: "14px 24px", borderLeft: i > 0 ? "1px solid var(--line)" : "none", display: "flex", flexDirection: "column", gap: 2 }}>
            <span style={{ fontSize: 10.5, fontWeight: 600, color: "var(--muted)", letterSpacing: "0.04em" }}>{m.lbl}</span>
            <strong style={{ fontSize: 23, fontWeight: 700, color: m.col, letterSpacing: "-0.02em" }}>{m.val}</strong>
            <span style={{ fontSize: 12, color: "var(--subtle)" }}>{m.sub}</span>
          </div>
        ))}
      </div>

      <div style={{ display: "flex", flex: 1, overflow: "hidden" }}>
        <div style={{ flex: 1, overflowY: "auto", padding: "16px 24px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <div>
              <strong style={{ fontSize: 14 }}>{t("13-Drug Resistance Matrix (WHO v3)", "Matriks Resistensi 13 Obat (WHO v3)")}</strong>
              <span style={{ fontSize: 12, color: "var(--muted)", marginLeft: 12 }}>
                {t("R: Resistant · S: Susceptible · U: Uncertain (WHO Grp 3) · S*: Heteroresistance", "R: Resisten · S: Sensitif · U: Belum Pasti (WHO Grp 3) · S*: Heteroresistensi")}
              </span>
            </div>
            <input
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder={t("Filter sample / class...", "Filter sampel / kelas...")}
              style={{ padding: "5px 10px", borderRadius: 6, border: "1px solid var(--line)", background: "var(--bg-pane)", fontSize: 12, width: 190 }}
            />
          </div>

          <div style={{ overflowX: "auto" }}>
          <table className="flat-table">
            <thead>
              <tr>
                <th>{t("Sample", "Sampel")}</th>
                <th>{t("Class", "Kelas")}</th>
                <th>QC</th>
                {DRUG_KEYS.map((d) => (
                  <th key={d} style={{ textAlign: "center", padding: "10px 4px" }}>{d}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filtered.map((s) => {
                const isSel = active?.sample_id === s.sample_id;
                return (
                  <tr key={s.sample_id} className={`clickable ${isSel ? "selected" : ""}`} onClick={() => onSelectSample(s.sample_id)}>
                    <td className="mono" style={{ fontWeight: isSel ? 700 : 600, color: isSel ? "var(--accent)" : "var(--ink)", whiteSpace: "nowrap" }}>{s.sample_id}</td>
                    <td style={{ color: s.qc_status === "FAIL" ? "var(--err)" : "var(--body)", whiteSpace: "nowrap" }}>{s.drtype}</td>
                    <td className="mono" style={{ fontSize: 11, fontWeight: 700, color: s.qc_status === "PASS" ? "var(--ok)" : s.qc_status === "WARN" ? "var(--warn)" : "var(--err)" }}>{s.qc_status}</td>
                    {DRUG_KEYS.map((d) => {
                      const val = s.drugs[d] ?? "-";
                      const cls = val === "R" ? "R" : val === "S" ? "S" : val === "U" ? "U" : val === "S*" ? "HET" : "NONE";
                      return (
                        <td key={d} style={{ textAlign: "center", padding: "11px 3px" }}>
                          <span className={`drug-cell ${cls}`} style={{ width: 25, height: 22, fontSize: 11 }}>{val === "-" ? "—" : val}</span>
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
          </div>
        </div>

        {active && (
          <aside style={{ width: 440, flexShrink: 0, background: "var(--bg-pane)", borderLeft: "1px solid var(--line)", padding: "24px 28px", display: "flex", flexDirection: "column", justifyContent: "space-between", overflowY: "auto" }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                <div>
                  <strong className="mono" style={{ fontSize: 20, display: "block" }}>{active.sample_id}</strong>
                  <span style={{ fontSize: 12, fontWeight: 600, color: active.sub_lineage.includes(";") ? "var(--warn)" : "var(--muted)" }}>
                    {active.sub_lineage}
                    {active.sub_lineage.includes(";") ? t(" (Mixed Infection)", " (Infeksi Campuran)") : ""}
                  </span>
                </div>
                <span className="mono" style={{ fontSize: 12, fontWeight: 700, color: active.drtype === "Susceptible" ? "var(--ok)" : "var(--err)" }}>
                  {active.drtype}
                </span>
              </div>

              <div style={{ borderTop: "1px solid var(--line)", borderBottom: "1px solid var(--line)", padding: "14px 0", display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 8 }}>
                <div>
                  <span style={{ fontSize: 10, fontWeight: 600, color: "var(--subtle)", display: "block" }}>{t("DEPTH", "KEDALAMAN")}</span>
                  <strong className="mono" style={{ fontSize: 15 }}>{Math.round(active.depth)}×</strong>
                </div>
                <div>
                  <span style={{ fontSize: 10, fontWeight: 600, color: "var(--subtle)", display: "block" }}>{t("MAPPED", "TERPETAKAN")}</span>
                  <strong className="mono" style={{ fontSize: 15 }}>{active.pct_mapped.toFixed(1)}%</strong>
                </div>
                <div>
                  <span style={{ fontSize: 10, fontWeight: 600, color: "var(--subtle)", display: "block" }}>{t("10× COV", "CAKUPAN 10×")}</span>
                  <strong className="mono" style={{ fontSize: 15, color: active.qc_flags.includes("LOW_GENOME_COV_10X") ? "var(--err)" : "var(--ink)" }}>{active.cov_10x.toFixed(1)}%</strong>
                </div>
                <div>
                  <span style={{ fontSize: 10, fontWeight: 600, color: "var(--subtle)", display: "block" }}>{t("QC STATUS", "STATUS QC")}</span>
                  <strong className="mono" style={{ fontSize: 15, color: active.qc_status === "PASS" ? "var(--ok)" : active.qc_status === "WARN" ? "var(--warn)" : "var(--err)" }}>
                    {active.qc_status === "PASS" ? t("PASS", "LOLOS") : active.qc_status === "WARN" ? "WARN" : t("FAIL", "GAGAL")}
                  </strong>
                </div>
              </div>

              {active.qc_status === "FAIL" && (
                <div className="left-callout warn">
                  <strong style={{ fontSize: 13, display: "block", marginBottom: 4, color: "var(--err)" }}>
                    {t("QC Gate Failed — Resistance Profiling Bypassed", "Gagal Gerbang QC — Profil Resistensi Dilewati")}
                  </strong>
                  <p className="mono" style={{ margin: "0 0 6px", fontSize: 11.5, color: "var(--err)" }}>
                    {active.qc_flags}
                  </p>
                  <p style={{ margin: 0, fontSize: 12.5, color: "var(--body)", lineHeight: 1.55 }}>
                    {active.qc_flags.includes("CONTAMINATION_DETECTED")
                      ? t(
                          "Kraken2 detected >5% non-MTBC reads (e.g., oral/sputum flora or host DNA). Resistance profiling is blocked to prevent false variant calls. Inspect the Kraken2 breakdown below or re-run without Kraken2 if analyzing unpurified clinical sputum.",
                          "Kraken2 mendeteksi >5% read non-MTBC (mis. flora saluran napas/sputum atau DNA host). Profil resistensi diblokir untuk mencegah panggilan mutasi palsu. Periksa rincian Kraken2 di bawah atau jalankan ulang tanpa Kraken2 jika memang menganalisis sampel sputum langsung."
                        )
                      : t(
                          "Strict WGS thresholds require ≥30× depth, ≥90% mapped reads, and ≥95% genome ≥10× breadth. If this sample is targeted sequencing (tNGS/amplicon) or low-depth data, switch Assay to tNGS or uncheck 'Strict WGS Quality Gate' in New Analysis and re-run.",
                          "Ambang ketat WGS membutuhkan kedalaman ≥30×, read terpetakan ≥90%, dan cakupan genom ≥10× sebesar ≥95%. Jika sampel ini berasal dari sekuensing target (tNGS/amplikon) atau kedalaman rendah, pilih mode Assay tNGS atau hapus centang 'Gerbang Kualitas WGS Ketat' di Analisis Baru lalu jalankan ulang."
                        )}
                  </p>
                </div>
              )}

              {active.hetNote && (
                <div className="left-callout warn">
                  <strong style={{ fontSize: 13, display: "block", marginBottom: 4 }}>
                    {t(`Exploratory Heteroresistance (${active.hetNote.drug})`, `Temuan Heteroresistensi (${active.hetNote.drug})`)}
                  </strong>
                  <p style={{ margin: 0, fontSize: 13, color: "var(--body)", lineHeight: 1.55 }}>
                    {active.sample_id === "ERR4813953"
                      ? t(
                          "Canonical WHO Group 1 variant embB p.Gln497Arg detected at 9.18% AF (98× depth, dual-strand) in mixed lineage 4.1.2.1;4.3.3 — just below TB-Profiler's 10% cutoff. Explains resistant pDST (8.0 mg/L); primary S/R calls remain unchanged.",
                          active.hetNote.detail
                        )
                      : active.hetNote.detail}
                  </p>
                </div>
              )}

              {active.kraken2 && (
                <div className={`left-callout ${active.kraken2.status !== "PASS" || active.kraken2.ntmDetected ? "warn" : ""}`}>
                  <strong style={{ fontSize: 13, display: "block", marginBottom: 4 }}>
                    {t("Kraken2 Taxonomic Screening", "Skrining Taksonomi Kraken2")} · {active.kraken2.status}
                  </strong>
                  <p className="mono" style={{ margin: "0 0 6px", fontSize: 11.5, color: "var(--body)" }}>
                    MTBC {active.kraken2.mtbcPct.toFixed(1)}% · Non-MTBC {active.kraken2.nonMtbcPct.toFixed(2)}% · Uncl. {active.kraken2.unclassifiedPct.toFixed(1)}%
                  </p>
                  {active.kraken2.topSpecies.length > 0 && (
                    <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
                      {active.kraken2.topSpecies.slice(0, 3).map((sp) => (
                        <div key={`${sp.taxid}-${sp.name}`} style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, color: "var(--muted)" }}>
                          <span style={{ fontStyle: sp.category === "Unclassified" ? "normal" : "italic" }}>{sp.name}</span>
                          <span className="mono">{sp.pct.toFixed(1)}%</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              <div>
                <span style={{ fontSize: 11, fontWeight: 600, color: "var(--subtle)", letterSpacing: "0.05em", display: "block", marginBottom: 8 }}>
                  {t(`WHO v3 RESISTANCE VARIANTS (${active.variants.length})`, `VARIAN RESISTENSI WHO v3 (${active.variants.length})`)}
                </span>
                {active.variants.length === 0 ? (
                  <span style={{ fontSize: 13, color: "var(--muted)" }}>
                    {t("No WHO Group 1/2 resistance variants detected.", "Tidak ditemukan varian resistensi Grup 1/2 WHO v3.")}
                  </span>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", maxHeight: 240, overflowY: "auto" }}>
                    {active.variants.map((v, idx) => (
                      <div key={`${v.drug}-${v.gene}-${v.change}-${idx}`} style={{ display: "flex", justifyContent: "space-between", padding: "7px 0", borderBottom: "1px solid var(--line-soft)", gap: 8 }}>
                        <span className="mono" style={{ fontSize: 12.5, fontWeight: 600 }}>{v.gene} {v.change}</span>
                        <span className="mono" style={{ fontSize: 11.5, fontWeight: 600, color: "var(--err)", whiteSpace: "nowrap" }}>{v.drug} · AF {v.af}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <button className="btn btn-primary" style={{ width: "100%", padding: "10px 16px", marginTop: 18 }} onClick={() => onNavigate("report_sample")}>
              <Icon name="printer" size={14} color="#fff" />
              <span>{t("Open & Print Sample Report (PDF)", "Buka & Cetak Laporan Sampel (PDF)")}</span>
            </button>
          </aside>
        )}
      </div>
      </>
      )}
    </WorkbenchShell>
  );
};
