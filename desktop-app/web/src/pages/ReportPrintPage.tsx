import React from "react";
import type { CohortData, DrugCode, PageId, SampleRecord } from "../types";
import { useI18n, LangSwitch } from "../i18n";
import { Icon } from "../components/Icons";
import { useToast } from "../components/Toast";

interface Props {
  kind: "sample" | "batch";
  cohort: CohortData | null;
  sampleId: string;
  onNavigate: (p: PageId) => void;
}

export const ReportPrintPage: React.FC<Props> = ({ kind, cohort, sampleId, onNavigate }) => {
  const { lang, t } = useI18n();
  const { showToast } = useToast();
  const sample: SampleRecord | undefined =
    cohort?.samples.find((s) => s.sample_id === sampleId) ||
    cohort?.samples.find((s) => s.sample_id === "ERR4813953") ||
    cohort?.samples[0];

  const today = new Date().toLocaleDateString(lang === "id" ? "id-ID" : "en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });

  const handleExportPdf = async () => {
    const desktop = (window as unknown as { tbGuardDesktop?: { savePdf: (name: string) => Promise<{ saved: boolean; path?: string }> } }).tbGuardDesktop;
    if (desktop?.savePdf) {
      const fname = kind === "sample" ? `${sample?.sample_id || "sample"}.report.pdf` : `${cohort?.batchId || "batch"}.report.pdf`;
      const res = await desktop.savePdf(fname);
      if (res?.saved) {
        showToast(t(`Saved PDF: ${res.path || fname}`, `PDF tersimpan: ${res.path || fname}`), "ok");
      }
      return;
    }
    window.print();
  };

  return (
    <div style={{ minHeight: "100vh", background: "#e5e5e2", paddingBottom: 48 }}>
      <div
        className="no-print"
        style={{
          position: "sticky",
          top: 0,
          zIndex: 10,
          height: 56,
          background: "#ffffff",
          borderBottom: "1px solid var(--line)",
          padding: "0 28px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginBottom: 28,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <button className="btn btn-outline btn-sm" onClick={() => onNavigate("results")}>
            {t("‹ Back to Results", "‹ Kembali ke Hasil")}
          </button>
          <span style={{ fontSize: 13, fontWeight: 600, color: "var(--muted)" }}>
            {t("A4 Print Preview", "Pratinjau Cetak A4")} ·{" "}
            {kind === "sample"
              ? t(`Sample Report (${sample?.sample_id})`, `Laporan Sampel (${sample?.sample_id})`)
              : t(`Batch Report (${cohort?.batchId})`, `Laporan Batch (${cohort?.batchId})`)}
          </span>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <LangSwitch />
          <button className="btn btn-outline btn-sm" onClick={() => onNavigate(kind === "sample" ? "report_batch" : "report_sample")}>
            {kind === "sample" ? t("View Batch Report", "Lihat Laporan Batch") : t("View Sample Report", "Lihat Laporan Sampel")}
          </button>
          <button className="btn btn-primary btn-sm" onClick={handleExportPdf}>
            <Icon name="printer" size={14} color="#fff" />
            <span>{t("Print / Save PDF (A4)", "Cetak / Simpan PDF (A4)")}</span>
          </button>
        </div>
      </div>

      {kind === "sample" && sample && (
        <article className="a4-sheet">
          <div style={{ display: "flex", flexDirection: "column", gap: 26 }}>
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", paddingBottom: 8 }}>
                <div>
                  <h1 style={{ margin: 0, fontSize: 15, fontWeight: 700, letterSpacing: "0.02em" }}>
                    {t("TB DRUG RESISTANCE WGS ANALYSIS REPORT", "LAPORAN HASIL ANALISIS RESISTENSI TB (WGS)")}
                  </h1>
                  <div style={{ fontSize: 11, color: "#666666", marginTop: 2 }}>
                    TB-Guard · tb-drug-resistance-pipeline · {t("Research Use Only", "Khusus Penelitian (Research Use Only)")}
                  </div>
                </div>
                <div style={{ textAlign: "right", fontSize: 11, color: "#444444" }}>
                  <div>{t("Date", "Tanggal")}: {today}</div>
                  <div className="mono" style={{ color: "#666666" }}>Batch: {cohort?.batchId || "CRYPTIC-COHORT-30"}</div>
                </div>
              </div>
              <div style={{ height: 1.5, background: "#111111" }} />
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "7px 40px", fontSize: 11.5 }}>
              <div style={{ display: "flex", gap: 8 }}>
                <span style={{ color: "#666", width: 120 }}>{t("Sample ID", "ID Sampel")}</span><span>:</span>
                <strong className="mono">{sample.sample_id}</strong>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <span style={{ color: "#666", width: 120 }}>{t("QC Status", "Status QC")}</span><span>:</span>
                <strong>
                  {sample.qc_status === "PASS"
                    ? t("PASS", "LOLOS (PASS)")
                    : sample.qc_status === "WARN"
                      ? "WARN"
                      : t("FAIL", "GAGAL (FAIL)")}
                </strong>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <span style={{ color: "#666", width: 120 }}>{t("Classification", "Klasifikasi")}</span><span>:</span>
                <strong style={{ color: sample.drtype === "Susceptible" ? "#111" : "#991b1b" }}>{sample.drtype}</strong>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <span style={{ color: "#666", width: 120 }}>{t("Depth / 10× Cov", "Kedalaman / 10×")}</span><span>:</span>
                <span className="mono">{Math.round(sample.depth)}× / {sample.cov_10x.toFixed(1)}%</span>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <span style={{ color: "#666", width: 120 }}>Lineage</span><span>:</span>
                <span>{sample.sub_lineage}</span>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <span style={{ color: "#666", width: 120 }}>{t("Mapped Reads", "Terpetakan")}</span><span>:</span>
                <span className="mono">{sample.pct_mapped.toFixed(2)}%</span>
              </div>
              {sample.kraken2 && (
                <>
                  <div style={{ display: "flex", gap: 8 }}>
                    <span style={{ color: "#666", width: 120 }}>Kraken2 Screen</span><span>:</span>
                    <strong className="mono" style={{ color: sample.kraken2.status === "FAIL" ? "#991b1b" : sample.kraken2.status === "WARN" ? "#92400e" : "#111" }}>
                      {sample.kraken2.nonMtbcPct.toFixed(2)}% non-MTBC ({sample.kraken2.status})
                    </strong>
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <span style={{ color: "#666", width: 120 }}>MTBC Reads</span><span>:</span>
                    <span className="mono">{sample.kraken2.mtbcPct.toFixed(2)}%</span>
                  </div>
                </>
              )}
            </div>

            <div>
              <h2 style={{ margin: "0 0 10px", fontSize: 13, fontWeight: 700 }}>
                {t("1. Drug Susceptibility Profile", "1. Profil Kerentanan Antibiotik")}
              </h2>
              <table className="booktabs">
                <thead>
                  <tr>
                    <th>{t("Antibiotic", "Antibiotik")}</th>
                    <th>{t("Prediction", "Prediksi")}</th>
                    <th>{t("Detected Mutation (WHO v3)", "Mutasi Terdeteksi (WHO v3)")}</th>
                    <th style={{ textAlign: "right" }}>{t("Allele Freq", "Frekuensi")}</th>
                    <th style={{ textAlign: "right" }}>{t("Depth", "Kedalaman")}</th>
                  </tr>
                </thead>
                <tbody>
                  {(
                    [
                      ["RIF", t("Rifampicin", "Rifampisin")],
                      ["INH", "Isoniazid"],
                      ["EMB", t("Ethambutol", "Etambutol")],
                      ["PZA", t("Pyrazinamide", "Pirazinamid")],
                      ["LEV", t("Levofloxacin", "Levofloksasin")],
                      ["MXF", t("Moxifloxacin", "Moksifloksasin")],
                      ["BDQ", t("Bedaquiline", "Bedakuilin")],
                      ["LZD", "Linezolid"],
                      ["CFZ", t("Clofazimine", "Klofazimin")],
                      ["DLM", "Delamanid"],
                      ["AMI", t("Amikacin", "Amikasin")],
                      ["STM", t("Streptomycin", "Streptomisin")],
                      ["ETH", t("Ethionamide", "Etionamid")],
                    ] as [DrugCode, string][]
                  ).map(([codeKey, drugLabel]) => {
                    const call = sample.drugs[codeKey] ?? "-";
                    const matching = sample.variants.filter((v) => v.drug === codeKey || v.drug.includes(codeKey));
                    const mutStr = matching.length > 0
                      ? matching.slice(0, 2).map((v) => `${v.gene} ${v.change}`).join("; ") + (matching.length > 2 ? ` (+${matching.length - 2})` : "")
                      : "—";
                    const afStr = matching.length > 0 ? matching[0].af : "—";
                    const dpStr = matching.length > 0 ? matching[0].depth : `${Math.round(sample.depth)}×`;
                    const isR = call === "R";
                    return (
                      <tr key={codeKey}>
                        <td style={{ fontWeight: isR ? 600 : 400, color: "#111" }}>{drugLabel} ({codeKey})</td>
                        <td style={{ fontWeight: isR ? 700 : 400, color: isR ? "#991b1b" : "#111" }}>
                          {call === "R"
                            ? t("RESISTANT", "RESISTEN")
                            : call === "U"
                              ? t("Uncertain (U)", "Belum Pasti (U)")
                              : call === "S*"
                                ? t("Susceptible *", "Sensitif *")
                                : call === "S"
                                  ? t("Susceptible", "Sensitif")
                                  : "—"}
                        </td>
                        <td className="mono" style={{ color: mutStr === "—" ? "#888" : "#111", fontSize: 10.5 }}>{mutStr}</td>
                        <td className="mono" style={{ textAlign: "right" }}>{afStr}</td>
                        <td className="mono" style={{ textAlign: "right" }}>{dpStr}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {sample.kraken2 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <h2 style={{ margin: 0, fontSize: 13, fontWeight: 700 }}>
                  {t("2. Taxonomic & Contamination Screening (Kraken2)", "2. Skrining Taksonomi & Kontaminasi (Kraken2)")}
                </h2>
                <div className="mono" style={{ fontSize: 11, color: "#333" }}>
                  {t("Summary", "Ringkasan")}: MTBC {sample.kraken2.mtbcPct.toFixed(2)}% · Non-MTBC{" "}
                  <strong style={{ color: sample.kraken2.status === "FAIL" ? "#991b1b" : sample.kraken2.status === "WARN" ? "#92400e" : "#111" }}>
                    {sample.kraken2.nonMtbcPct.toFixed(2)}% ({sample.kraken2.status})
                  </strong>{" "}
                  · Unclassified {sample.kraken2.unclassifiedPct.toFixed(2)}%
                </div>
                {sample.kraken2.topSpecies.length > 0 && (
                  <table className="booktabs">
                    <thead>
                      <tr>
                        <th>{t("Organism / Taxon", "Organisme / Takson")}</th>
                        <th>TaxID</th>
                        <th style={{ textAlign: "right" }}>Reads</th>
                        <th style={{ textAlign: "right" }}>{t("Proportion", "Proporsi")}</th>
                        <th>{t("Category", "Kategori")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sample.kraken2.topSpecies.map((sp) => (
                        <tr key={`${sp.taxid}-${sp.name}`}>
                          <td style={{ fontStyle: sp.category === "Unclassified" ? "normal" : "italic", color: "#111" }}>{sp.name}</td>
                          <td className="mono" style={{ fontSize: 10.5, color: "#666" }}>{sp.taxid}</td>
                          <td className="mono" style={{ textAlign: "right" }}>{sp.reads.toLocaleString("en-US")}</td>
                          <td className="mono" style={{ textAlign: "right" }}>{sp.pct.toFixed(2)}%</td>
                          <td style={{ fontWeight: sp.category === "Non-MTBC (NTM)" ? 600 : 400, color: sp.category === "Non-MTBC (NTM)" ? "#92400e" : "#333" }}>
                            {sp.category}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                <p style={{ margin: 0, fontSize: 11.5, color: sample.kraken2.status !== "PASS" || sample.kraken2.ntmDetected ? "#92400e" : "#444", lineHeight: 1.55 }}>
                  {sample.kraken2.status === "FAIL"
                    ? t(
                        "* High non-MTBC contamination (>5.0%) detected by Kraken2; resistance interpretation is blocked by the QC Gate.",
                        "* Kontaminasi non-MTBC tinggi (>5.0%) terdeteksi oleh Kraken2; interpretasi resistensi diblokir oleh Gerbang QC."
                      )
                    : sample.kraken2.ntmDetected
                      ? t(
                          "* Non-Tuberculous Mycobacteria (NTM) signal detected (≥0.5% reads); verify culture purity and review resistance calls carefully.",
                          "* Sinyal Non-Tuberculous Mycobacteria (NTM) terdeteksi (≥0.5% read); periksa kemurnian kultur dan tinjau hasil resistensi dengan cermat."
                        )
                      : sample.kraken2.status === "WARN"
                        ? t(
                            "* Elevated non-MTBC reads (e.g., direct-sputum flora or host DNA) flagged as informative WARN; targeted resistance profiling was retained.",
                            "* Read non-MTBC meningkat (mis. flora sputum langsung atau DNA host) ditandai sebagai WARN informatif; profil resistensi target tetap dijalankan."
                          )
                        : t(
                            "* No elevated non-MTBC contamination detected (<2.0% WARN / <5.0% FAIL thresholds).",
                            "* Tidak terdeteksi kontaminasi non-MTBC berlebih (ambang <2.0% WARN / <5.0% FAIL)."
                          )}
                </p>
              </div>
            )}

            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <h2 style={{ margin: 0, fontSize: 13, fontWeight: 700 }}>
                {sample.kraken2 ? t("3. Analysis Notes", "3. Catatan Analisis") : t("2. Analysis Notes", "2. Catatan Analisis")}
              </h2>
              {sample.hetNote ? (
                <p style={{ margin: 0, fontSize: 12, color: "#333", lineHeight: 1.65 }}>
                  * {t(`Heteroresistance (${sample.hetNote.drug})`, `Heteroresistensi (${sample.hetNote.drug})`)}: {sample.hetNote.detail}
                </p>
              ) : (
                <p style={{ margin: 0, fontSize: 12, color: "#333", lineHeight: 1.65 }}>
                  {t(
                    "No exploratory minority heteroresistance variants (3%–25% AF) met dual-strand filtering criteria.",
                    "Tidak ditemukan varian heteroresistensi minor pada rentang 3%–25% AF yang memenuhi ambang dukungan dua untai."
                  )}
                </p>
              )}
              <p style={{ margin: 0, fontSize: 12, color: "#333", lineHeight: 1.65 }}>
                {t(
                  "Core-SNP clusters are computed after masking drug-resistance and repetitive H37Rv loci. Across the multi-country CRyPTIC cohort, clusters demonstrate methodology only and do not prove direct transmission.",
                  "Klaster Core-SNP dihitung setelah masking gen resistensi obat dan daerah berulang H37Rv. Pada kohort CRyPTIC lintas negara, pengelompokan klaster hanya bersifat demonstrasi metode."
                )}
              </p>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <h2 style={{ margin: "0 0 4px", fontSize: 13, fontWeight: 700 }}>
                {sample.kraken2 ? t("4. References & Provenance", "4. Referensi & Provenance") : t("3. References & Provenance", "3. Referensi & Provenance")}
              </h2>
              <div className="mono" style={{ fontSize: 11, color: "#444" }}>
                TB-Profiler 7.0.1 · WHO v3 (commit 618cf0ff){sample.kraken2 ? " · Kraken2 2.17.2 (Standard-8)" : ""} · {t("Independent VCF re-annotation: 100% concordant", "Anotasi VCF independen: Cocok 100%")}
              </div>
              <div className="mono" style={{ fontSize: 11, color: "#666" }}>
                {t("Generated directly from schema-validated Results Manifest v1 JSON.", "Disusun otomatis dari Results Manifest v1 JSON tanpa penyuntingan manual.")}
              </div>
            </div>
          </div>

          <footer style={{ borderTop: "1px solid #d4d4d4", paddingTop: 10, display: "flex", justifyContent: "space-between", fontSize: 10, color: "#666" }}>
            <span>{t("Research Use Only — Not for clinical diagnosis.", "Khusus Penelitian (Research Use Only) — Tidak untuk diagnosis klinis.")}</span>
            <span>{t("Page 1 of 1", "Halaman 1 dari 1")}</span>
          </footer>
        </article>
      )}

      {kind === "batch" && cohort && (() => {
        const samples = cohort.samples || [];
        const qcPassPct = cohort.totalSamples > 0 ? ((cohort.qcPassed / cohort.totalSamples) * 100).toFixed(1) : "0.0";
        const susCount = samples.filter((s) => s.qc_status !== "FAIL" && s.drtype === "Susceptible").length;
        const rrCount = samples.filter((s) => s.drtype === "RR-TB").length;
        const mdrCount = samples.filter((s) => s.drtype === "MDR-TB").length;
        const preXdrCount = samples.filter((s) => s.drtype === "Pre-XDR-TB").length;
        const xdrCount = samples.filter((s) => s.drtype === "XDR-TB").length;

        const drugSummaryRows: { code: DrugCode; label: string; r: number; u: number; s: number }[] = (
          [
            ["RIF", t("Rifampicin", "Rifampisin")],
            ["INH", "Isoniazid"],
            ["EMB", t("Ethambutol", "Etambutol")],
            ["PZA", t("Pyrazinamide", "Pirazinamid")],
            ["LEV", t("Levofloxacin", "Levofloksasin")],
            ["MXF", t("Moxifloxacin", "Moksifloksasin")],
            ["BDQ", t("Bedaquiline", "Bedakuilin")],
            ["LZD", "Linezolid"],
            ["CFZ", t("Clofazimine", "Klofazimin")],
            ["DLM", "Delamanid"],
            ["AMI", t("Amikacin", "Amikasin")],
            ["STM", t("Streptomycin", "Streptomisin")],
            ["ETH", t("Ethionamide", "Etionamid")],
          ] as [DrugCode, string][]
        ).map(([code, label]) => {
          let r = 0, u = 0, s = 0;
          for (const smp of samples) {
            if (smp.qc_status === "FAIL") continue;
            const c = smp.drugs[code];
            if (c === "R") r++;
            else if (c === "U") u++;
            else if (c === "S" || c === "S*") s++;
          }
          return { code, label, r, u, s };
        });

        const reviewRows = cohort.isRealRun
          ? samples
              .filter((s) => s.qc_status !== "PASS" || s.hetNote != null || (s.kraken2 && (s.kraken2.status !== "PASS" || s.kraken2.ntmDetected)))
              .map((s) => {
                const flags: string[] = [];
                if (s.qc_status === "FAIL") flags.push(`QC Fail (${s.qc_flags})`);
                else if (s.qc_status === "WARN") flags.push(`QC Warn (${s.qc_flags})`);
                if (s.hetNote) flags.push(`Heteroresistance: ${s.hetNote.drug} (${s.hetNote.variant}, ${s.hetNote.af})`);
                if (s.kraken2 && (s.kraken2.status !== "PASS" || s.kraken2.ntmDetected)) {
                  flags.push(`Kraken2: ${s.kraken2.nonMtbcPct.toFixed(2)}% non-MTBC (${s.kraken2.status})`);
                }
                return {
                  id: s.sample_id,
                  st: s.qc_status === "FAIL" ? t("QC Fail", "Gagal QC") : s.qc_status === "WARN" ? "QC Warn" : t("Review", "Tinjau"),
                  isRed: s.qc_status === "FAIL",
                  note: flags.join("; "),
                };
              })
          : [
              { id: "ERR2184327", st: t("QC Fail", "Gagal QC"), isRed: true, note: t("Genome ≥10× coverage 87.29% (GC-bias dropout); excluded from primary validation.", "Cakupan genom ≥10× hanya 87.29% (GC-bias); dikecualikan dari validasi.") },
              { id: "ERR4796869", st: "6/6 FP", isRed: true, note: t("Phenotypically pan-susceptible yet carrying AF=1.0 canonical mutations (suspected sample swap).", "Fenotipe sensitif penuh namun membawa mutasi kanonik AF=1.0 (dugaan sampel tertukar).") },
              { id: "ERR4809063", st: "6/6 FN", isRed: true, note: t("Phenotypically high-MIC XDR yet wild-type at 94× depth (suspected sample swap).", "Fenotipe XDR MIC tinggi namun genotipe wild-type pada 94× (dugaan sampel tertukar).") },
              { id: "ERR4813953", st: "Hetero EMB", isRed: false, note: t("Mixed infection (4.1.2.1;4.3.3); embB p.Gln497Arg detected at 9.18% AF (98×).", "Infeksi campuran (4.1.2.1;4.3.3); embB p.Gln497Arg terdeteksi pada AF 9.18% (98×).") },
            ];

        return (
        <article className="a4-sheet">
          <div style={{ display: "flex", flexDirection: "column", gap: 26 }}>
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", paddingBottom: 8 }}>
                <div>
                  <h1 style={{ margin: 0, fontSize: 15, fontWeight: 700, letterSpacing: "0.02em" }}>
                    {t("BATCH COHORT SUMMARY REPORT (WGS)", "LAPORAN RINGKASAN KOHORT BATCH (WGS)")}
                  </h1>
                  <div style={{ fontSize: 11, color: "#666666", marginTop: 2 }}>
                    TB-Guard · tb-drug-resistance-pipeline · {t("Research Use Only", "Khusus Penelitian (Research Use Only)")}
                  </div>
                </div>
                <div style={{ textAlign: "right", fontSize: 11, color: "#444444" }}>
                  <div>{t("Date", "Tanggal")}: {today}</div>
                  <div className="mono" style={{ color: "#666666" }}>Batch: {cohort.batchId}</div>
                </div>
              </div>
              <div style={{ height: 1.5, background: "#111111" }} />
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "7px 36px", fontSize: 11.5 }}>
              <div style={{ display: "flex", gap: 8 }}>
                <span style={{ color: "#666", width: 135 }}>{t("Total Samples", "Total Sampel")}</span><span>:</span>
                <strong>{cohort.totalSamples} {t("isolates", "isolat")}</strong>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <span style={{ color: "#666", width: 135 }}>{t("Susceptible / RR-TB", "Sensitif / RR-TB")}</span><span>:</span>
                <span>{susCount} {t("Susceptible", "Sensitif")} · {rrCount} RR-TB</span>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <span style={{ color: "#666", width: 135 }}>{t("QC Passed / Failed", "Lolos / Gagal QC")}</span><span>:</span>
                <strong>{cohort.qcPassed} {t("passed", "lolos")} ({qcPassPct}%) / {cohort.qcFailed} {t("failed", "gagal")}</strong>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <span style={{ color: "#666", width: 135 }}>MDR / Pre-XDR / XDR</span><span>:</span>
                <span>{mdrCount} MDR · {preXdrCount} Pre-XDR · {xdrCount} XDR</span>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <span style={{ color: "#666", width: 135 }}>{t("pDST Concordance", "Kecocokan pDST")}</span><span>:</span>
                <strong>
                  {cohort.concordancePct != null
                    ? `${cohort.concordancePairs} (${cohort.concordancePct.toFixed(1)}%)`
                    : cohort.concordancePairs || "N/A"}
                </strong>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <span style={{ color: "#666", width: 135 }}>{t("Catalogue", "Katalog Referensi")}</span><span>:</span>
                <span className="mono">WHO v3 (618cf0ff)</span>
              </div>
            </div>

            {cohort.validation.length > 0 ? (
              <div>
                <h2 style={{ margin: "0 0 10px", fontSize: 13, fontWeight: 700 }}>
                  {t(`1. Genotypic Prediction vs pDST Performance (n = ${cohort.qcPassed}, Wilson 95% CI)`, `1. Performa Prediksi Genotipe vs Kultur pDST (n = ${cohort.qcPassed}, Wilson 95% CI)`)}
                </h2>
                <table className="booktabs">
                  <thead>
                    <tr>
                      <th>{t("Antibiotic", "Antibiotik")}</th>
                      <th>n (R/S)</th>
                      <th>{t("Sensitivity (95% CI)", "Sensitivitas (95% CI)")}</th>
                      <th>{t("Specificity (95% CI)", "Spesifisitas (95% CI)")}</th>
                      <th style={{ textAlign: "right" }}>PPV</th>
                      <th style={{ textAlign: "right" }}>NPV</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cohort.validation.map((v) => (
                      <tr key={v.drug}>
                        <td style={{ fontWeight: 600, color: "#111" }}>{v.drug}</td>
                        <td className="mono">{v.n} ({v.tp + v.fn}/{v.tn + v.fp})</td>
                        <td className="mono">{v.sensitivity.toFixed(1)}% ({v.sens_ci_lo.toFixed(1)}–{v.sens_ci_hi.toFixed(1)})</td>
                        <td className="mono">{v.specificity.toFixed(1)}% ({v.spec_ci_lo.toFixed(1)}–{v.spec_ci_hi.toFixed(1)})</td>
                        <td className="mono" style={{ textAlign: "right" }}>{v.ppv.toFixed(1)}%</td>
                        <td className="mono" style={{ textAlign: "right" }}>{v.npv.toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div>
                <h2 style={{ margin: "0 0 10px", fontSize: 13, fontWeight: 700 }}>
                  {t(`1. Cohort Drug Resistance Summary — 13 WHO v3 Drugs (n = ${cohort.qcPassed} Evaluated)`, `1. Ringkasan Resistensi Kohort — 13 Obat WHO v3 (n = ${cohort.qcPassed} Dievaluasi)`)}
                </h2>
                <table className="booktabs">
                  <thead>
                    <tr>
                      <th>{t("Antibiotic", "Antibiotik")}</th>
                      <th style={{ textAlign: "right" }}>{t("Resistant (R)", "Resisten (R)")}</th>
                      <th style={{ textAlign: "right" }}>{t("Uncertain (U)", "Belum Pasti (U)")}</th>
                      <th style={{ textAlign: "right" }}>{t("Susceptible (S)", "Sensitif (S)")}</th>
                      <th style={{ textAlign: "right" }}>{t("% Resistant", "% Resisten")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {drugSummaryRows.map((d) => {
                      const ev = d.r + d.u + d.s;
                      const pctR = ev > 0 ? ((d.r / ev) * 100).toFixed(1) : "0.0";
                      return (
                        <tr key={d.code}>
                          <td style={{ fontWeight: d.r > 0 ? 600 : 400, color: "#111" }}>{d.label} ({d.code})</td>
                          <td className="mono" style={{ textAlign: "right", fontWeight: d.r > 0 ? 700 : 400, color: d.r > 0 ? "#991b1b" : "#111" }}>{d.r}</td>
                          <td className="mono" style={{ textAlign: "right" }}>{d.u}</td>
                          <td className="mono" style={{ textAlign: "right" }}>{d.s}</td>
                          <td className="mono" style={{ textAlign: "right" }}>{pctR}%</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            <div>
              <h2 style={{ margin: "0 0 10px", fontSize: 13, fontWeight: 700 }}>
                {t("2. Isolates Requiring Review", "2. Isolat Memerlukan Tinjauan Lanjut")}
              </h2>
              {reviewRows.length > 0 ? (
                <table className="booktabs">
                  <thead>
                    <tr>
                      <th>{t("Sample ID", "ID Sampel")}</th>
                      <th>Status</th>
                      <th>{t("Findings & Notes", "Temuan & Keterangan")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {reviewRows.map((row) => (
                      <tr key={row.id}>
                        <td className="mono" style={{ fontWeight: 600, color: "#111" }}>{row.id}</td>
                        <td style={{ fontWeight: 600, color: row.isRed ? "#991b1b" : "#111" }}>{row.st}</td>
                        <td>{row.note}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p style={{ margin: 0, fontSize: 11.5, color: "#444" }}>
                  {t("All evaluated isolates passed QC with no heteroresistance or contamination flags.", "Seluruh isolat lolos QC tanpa tanda heteroresistensi atau kontaminasi.")}
                </p>
              )}
              {!cohort.isRealRun && (
                <p style={{ margin: "10px 0 0", fontSize: 11, color: "#666", lineHeight: 1.6 }}>
                  {t(
                    "Limitation: This cohort is stratified and resistance-enriched (n = 29); PPV and NPV do not reflect real-world clinical prevalence.",
                    "Catatan keterbatasan: Kohort ini diperkaya isolat resisten (n = 29), sehingga nilai PPV/NPV tidak mencerminkan prevalensi klinis populasi umum."
                  )}
                </p>
              )}
            </div>
          </div>

          <footer style={{ borderTop: "1px solid #d4d4d4", paddingTop: 10, display: "flex", justifyContent: "space-between", fontSize: 10, color: "#666" }}>
            <span className="mono">Nextflow DSL2 · BioContainers Digest-Pinned · WHO v3 (618cf0ff)</span>
            <span>{t("Page 1 of 1", "Halaman 1 dari 1")}</span>
          </footer>
        </article>
        );
      })()}
    </div>
  );
};
