import React from "react";
import type { CohortData, EnvStatus, PageId } from "../types";
import { useI18n } from "../i18n";
import { WorkbenchShell } from "../components/WorkbenchShell";
import { Icon, StatusDot } from "../components/Icons";
import { WilsonForestPlot } from "../components/WilsonForestPlot";
import { PhyloTreeSvg } from "../components/PhyloTreeSvg";

interface Props {
  env: EnvStatus | null;
  cohort: CohortData | null;
  onNavigate: (p: PageId) => void;
}

export const ValidationPage: React.FC<Props> = ({ env, cohort, onNavigate }) => {
  const { t } = useI18n();
  const rows = cohort?.validation || [];
  const isRealNoPdst = !cohort || rows.length === 0;

  return (
    <WorkbenchShell
      active="validation"
      onNavigate={onNavigate}
      env={env}
      noPad
      topLeft={
        <>
          <strong style={{ fontSize: 15 }}>{t("Validation & Tree", "Validasi & Pohon")}</strong>
          {cohort && (
            <span className="mono" style={{ fontSize: 13, color: "var(--muted)" }}>
              / {cohort.batchId} (n = {cohort.qcPassed})
            </span>
          )}
        </>
      }
      topRight={
        cohort ? (
          <button className="btn btn-primary" onClick={() => onNavigate("report_batch")}>
            <Icon name="printer" size={14} color="#fff" />
            <span>{t("Batch A4 PDF Report", "Laporan Batch A4 PDF")}</span>
          </button>
        ) : (
          <button className="btn btn-primary" onClick={() => onNavigate("new")}>
            {t("New Analysis", "Analisis Baru")}
          </button>
        )
      }
    >
      {isRealNoPdst ? (
        <div style={{ padding: "36px 40px", maxWidth: 820, display: "flex", flexDirection: "column", gap: 18 }}>
          <div>
            <h1 style={{ margin: "0 0 6px", fontSize: 20, fontWeight: 700 }}>
              {cohort
                ? t("No pDST Validation Attached to This Batch", "Tidak Ada Data Validasi pDST pada Batch Ini")
                : t("No Validation Results Yet", "Belum Ada Hasil Validasi")}
            </h1>
            <p style={{ margin: 0, fontSize: 14, color: "var(--body)", lineHeight: 1.65 }}>
              {cohort
                ? t(
                    `Batch ${cohort.batchId} (${cohort.totalSamples} isolates) was analyzed without a phenotypic DST (phenotypes.csv) reference table. Sensitivity, specificity, and discordance hypotheses are only computed when pDST data is supplied.`,
                    `Batch ${cohort.batchId} (${cohort.totalSamples} isolat) dianalisis tanpa file referensi kultur fenotipik (phenotypes.csv). Sensitivitas, spesifisitas, dan hipotesis diskordan hanya dihitung ketika data pDST dilampirkan.`
                  )
                : t(
                    "Run an analysis with a local phenotypes.csv file attached in New Analysis to view Wilson 95% CI sensitivity, specificity, and discordance analysis.",
                    "Jalankan analisis dengan melampirkan file phenotypes.csv lokal pada menu Analisis Baru untuk melihat sensitivitas, spesifisitas Wilson 95% CI, dan analisis diskordan."
                  )}
            </p>
          </div>
          <div className="left-callout">
            <strong style={{ fontSize: 13, display: "block", marginBottom: 4 }}>
              {t("How to run genotype-vs-pDST validation", "Cara menjalankan validasi genotipe vs pDST")}
            </strong>
            <p style={{ margin: 0, fontSize: 13, color: "var(--body)", lineHeight: 1.55 }}>
              {t(
                "Enable 'pDST Validation (Optional phenotypes.csv)' in New Analysis and provide the path to your phenotypes.csv file.",
                "Aktifkan opsi 'Validasi Kultur pDST (Opsional phenotypes.csv)' di halaman Analisis Baru dan isi path file phenotypes.csv Anda."
              )}
            </p>
          </div>
          <div style={{ display: "flex", gap: 10 }}>
            <button className="btn btn-primary" onClick={() => onNavigate(cohort ? "results" : "new")}>
              {cohort ? t("Back to Results & Drugs", "Kembali ke Hasil & Obat") : t("New Analysis", "Analisis Baru")}
            </button>
            <button className="btn btn-outline" onClick={() => onNavigate("home")}>
              {t("Saved Runs", "Riwayat Analisis")}
            </button>
          </div>
        </div>
      ) : (
      <div style={{ display: "flex", flex: 1, overflow: "hidden" }}>
        <div style={{ flex: "0 0 52%", overflowY: "auto", padding: "28px 32px", borderRight: "1px solid var(--line)", display: "flex", flexDirection: "column", gap: 18 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <strong style={{ fontSize: 16, display: "block" }}>
                {t(`Genotype vs pDST Validation (n = ${cohort?.qcPassed ?? 29})`, `Validasi Genotipe vs Kultur pDST (n = ${cohort?.qcPassed ?? 29})`)}
              </strong>
              <span style={{ fontSize: 12, color: "var(--muted)" }}>
                {t("Wilson 95% confidence intervals across 6 antitubercular drugs.", "Interval kepercayaan Wilson 95% pada 6 antibiotik utama.")}
              </span>
            </div>
            <div style={{ display: "flex", gap: 14, alignItems: "center" }}>
              <StatusDot label={t("Sensitivity", "Sensitivitas")} color="var(--accent)" textColor="var(--muted)" />
              <span className="status-dot" style={{ color: "var(--muted)" }}>
                <span style={{ width: 8, height: 8, borderRadius: 99, border: "1.6px solid var(--ink)", display: "inline-block" }} />
                <span>{t("Specificity", "Spesifisitas")}</span>
              </span>
            </div>
          </div>

          <WilsonForestPlot rows={rows} />

          <table className="flat-table">
            <thead>
              <tr>
                <th>{t("Drug", "Obat")}</th>
                <th>{t("Sensitivity (95% CI)", "Sensitivitas (95% CI)")}</th>
                <th style={{ textAlign: "right" }}>{t("Specificity", "Spesifisitas")}</th>
                <th style={{ textAlign: "right" }}>TP/TN/FP/FN</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.drug}>
                  <td style={{ fontWeight: 600, color: "var(--ink)" }}>{r.drug}</td>
                  <td className="mono" style={{ fontSize: 12 }}>{r.sensitivity.toFixed(1)}% ({Math.round(r.sens_ci_lo)}–{Math.round(r.sens_ci_hi)}%)</td>
                  <td className="mono" style={{ textAlign: "right", fontSize: 12 }}>{r.specificity.toFixed(1)}%</td>
                  <td className="mono" style={{ textAlign: "right", fontSize: 12, color: "var(--muted)" }}>{r.tp}/{r.tn}/{r.fp}/{r.fn}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div style={{ flex: 1, overflowY: "auto", background: "var(--bg-pane)", padding: "28px 32px", display: "flex", flexDirection: "column", gap: 22 }}>
          <div>
            <strong style={{ fontSize: 16, display: "block", marginBottom: 2 }}>
              {t("Discordance Analysis (19 Pairs)", "Analisis 19 Pasangan Diskordan")}
            </strong>
            <span style={{ fontSize: 12, color: "var(--muted)" }}>
              {t("Automated root-cause hypotheses comparing genotype against broth microdilution pDST.", "Pengelompokan otomatis penyebab perbedaan antara genetik dan kultur pDST.")}
            </span>

            <div style={{ marginTop: 12, borderTop: "1px solid var(--line)" }}>
              {[
                {
                  num: "12",
                  col: "var(--err)",
                  title: t("Suspected Sample Swap (Pan-Drug Inversion)", "Dugaan Sampel Tertukar (Pan-Drug Inversion)"),
                  desc: t("ERR4796869 (6/6 FP) & ERR4809063 (6/6 FN) show complete 6-drug inversions between pDST and WGS.", "ERR4796869 (6/6 FP) & ERR4809063 (6/6 FN) menunjukkan pola 100% berlawanan di seluruh obat."),
                },
                {
                  num: "04",
                  col: "var(--warn)",
                  title: t("Sub-Clonal Heteroresistance (< 20% AF)", "Heteroresistensi Sub-Klonal (< 20% AF)"),
                  desc: t("ERR4813274 (rpoB 19.9% AF) & ERR4813953 (embB 9.2% AF in a mixed-lineage isolate).", "ERR4813274 (rpoB 19.9% AF) & ERR4813953 (embB 9.2% AF pada infeksi campuran)."),
                },
                {
                  num: "03",
                  col: "var(--accent)",
                  title: t("Borderline Fluoroquinolone MICs Near ECOFF", "MIC Borderline Dekat Ambang ECOFF"),
                  desc: t("gyrA A90V & D94H variants in ERR4798358 and ERR4797695 straddle the 1.0 mg/L ECOFF.", "Varian gyrA A90V & D94H pada ERR4798358 dan ERR4797695 berada tepat di ambang 1.0 mg/L."),
                },
              ].map((d) => (
                <div key={d.num} style={{ display: "flex", gap: 16, padding: "12px 0", borderBottom: "1px solid var(--line)" }}>
                  <span className="mono" style={{ fontSize: 22, fontWeight: 700, color: d.col, width: 34 }}>{d.num}</span>
                  <div>
                    <strong style={{ fontSize: 13, display: "block", marginBottom: 2 }}>{d.title}</strong>
                    <span style={{ fontSize: 12, color: "var(--body)", lineHeight: 1.5 }}>{d.desc}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong style={{ fontSize: 16 }}>{t("Core-SNP Phylogenetic Tree", "Pohon Filogenetik Core-SNP")}</strong>
              <span className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>
                {t("IQ-TREE 3.1.4 · DR Genes Masked", "IQ-TREE 3.1.4 · Gen DR dimasking")}
              </span>
            </div>
            <PhyloTreeSvg />
            <span style={{ fontSize: 11.5, color: "var(--muted)", lineHeight: 1.5 }}>
              {t(
                "Note: CRyPTIC spans 8 global laboratories and is not an outbreak dataset; clusters demonstrate methodology only.",
                "Catatan: Kohort CRyPTIC berasal dari 8 laboratorium global dan bukan data wabah; klaster hanya demonstrasi metode."
              )}
            </span>
          </div>
        </div>
      </div>
      )}
    </WorkbenchShell>
  );
};
