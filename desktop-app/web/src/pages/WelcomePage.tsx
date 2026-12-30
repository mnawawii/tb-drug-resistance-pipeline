import React from "react";
import type { EnvStatus, PageId } from "../types";
import { useI18n, LangSwitch } from "../i18n";
import { Icon, StatusDot } from "../components/Icons";

interface Props {
  env: EnvStatus | null;
  onNavigate: (p: PageId) => void;
  onRefreshEnv: () => void;
}

export const WelcomePage: React.FC<Props> = ({ env, onNavigate, onRefreshEnv }) => {
  const { t } = useI18n();

  return (
    <div style={{ display: "flex", height: "100vh", background: "var(--bg-white)" }}>
      {/* Left 56% Editorial Pane */}
      <div
        style={{
          flex: "0 0 56%",
          padding: "56px 72px 44px",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          borderRight: "1px solid var(--line)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span
              className="mono"
              style={{
                width: 28,
                height: 28,
                borderRadius: 6,
                background: "var(--ink)",
                color: "#fff",
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: 12,
                fontWeight: 700,
              }}
            >
              TB
            </span>
            <span style={{ fontSize: 16, fontWeight: 700, letterSpacing: "-0.02em" }}>TB-Guard</span>
            <span className="mono" style={{ fontSize: 12, color: "var(--subtle)" }}>
              v1.0 · tb-drug-resistance-pipeline
            </span>
          </div>
          <LangSwitch />
        </div>

        <div style={{ maxWidth: 580, display: "flex", flexDirection: "column", gap: 22 }}>
          <h1 style={{ margin: 0, fontSize: 36, lineHeight: 1.24, fontWeight: 700, letterSpacing: "-0.03em" }}>
            {t("TB drug resistance analysis", "Analisis resistensi obat TB")}
            <br />
            {t("without the command line.", "tanpa baris perintah.")}
          </h1>
          <p style={{ margin: 0, fontSize: 15, lineHeight: 1.65, color: "var(--body)" }}>
            {t(
              "A local desktop workbench to run the Mycobacterium tuberculosis WGS resistance pipeline powered by Nextflow DSL2 and the WHO v3 catalogue — from FASTQ input to print-ready PDF reports.",
              "Antarmuka lokal untuk menjalankan pipeline prediksi resistensi Mycobacterium tuberculosis berbasis Nextflow DSL2 dan katalog WHO v3 — mulai dari unggah FASTQ hingga laporan PDF siap cetak."
            )}
          </p>
          <div style={{ display: "flex", gap: 12, marginTop: 6 }}>
            <button className="btn btn-primary btn-lg" onClick={() => onNavigate("guide")}>
              <Icon name="book" size={15} color="#fff" />
              <span>{t("Open User Guide →", "Buka Panduan Penggunaan →")}</span>
            </button>
            <button className="btn btn-outline btn-lg" onClick={() => onNavigate("home")}>
              {t("Go to Workspace", "Langsung ke Workspace")}
            </button>
          </div>
        </div>

        <div style={{ borderTop: "1px solid var(--line)", paddingTop: 14 }}>
          <p style={{ margin: 0, fontSize: 12, color: "var(--muted)", lineHeight: 1.6, maxWidth: 600 }}>
            {t(
              "Research Use Only — Not a validated clinical diagnostic tool and must not be used for patient diagnosis or treatment decisions.",
              "Khusus Penelitian (Research Use Only) — Tidak divalidasi sebagai alat diagnostik klinis dan tidak boleh digunakan untuk keputusan diagnosis atau pengobatan pasien."
            )}
          </p>
        </div>
      </div>

      {/* Right 44% Environment Readiness Pane */}
      <div
        style={{
          flex: 1,
          background: "var(--bg-pane)",
          padding: "56px 56px 44px",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={{ fontSize: 11, fontWeight: 600, color: "var(--subtle)", letterSpacing: "0.06em" }}>
            {t("COMPONENT & SETUP STATUS", "STATUS KOMPONEN & INSTALASI")} ({env?.os.label || "Linux"})
          </span>
          <h2 style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>
            {t("Automated Pipeline Environment", "Lingkungan Pipeline Otomatis")}
          </h2>
          <p style={{ margin: 0, fontSize: 13, color: "var(--body)", lineHeight: 1.6 }}>
            {t(
              "All bioinformatics tools run inside isolated containers so you never have to install them manually one by one.",
              "Semua perangkat bioinformatika dijalankan melalui kontainer terisolasi sehingga Anda tidak perlu menginstalnya manual satu per satu."
            )}
          </p>
        </div>

        <div style={{ borderTop: "1px solid var(--line)", borderBottom: "1px solid var(--line)" }}>
          {[
            {
              title: "Nextflow & Java",
              sub: env?.nextflow.ok
                ? `${env.nextflow.detail} · ${env.java.detail}`
                : t(
                    "Nextflow is not installed yet — can be installed in one click from the Setup Guide.",
                    "Nextflow belum terpasang — dapat diunduh otomatis 1-klik di Panduan Instalasi."
                  ),
              status: env?.nextflow.ok ? t("Installed", "Terpasang") : t("Setup needed", "Perlu unduh"),
              color: env?.nextflow.ok ? "var(--ok)" : "var(--accent)",
            },
            {
              title: "Container Engine (Docker / Podman)",
              sub: env?.container.ok
                ? t(`${env.container.detail} — ready to run BioContainers.`, `${env.container.detail} — siap menjalankan BioContainers.`)
                : t("Not running. Make sure Docker or Podman service is active.", "Belum aktif. Pastikan layanan Docker atau Podman berjalan."),
              status: env?.container.ok ? t("Active", "Aktif") : t("Inactive", "Belum aktif"),
              color: env?.container.ok ? "var(--ok)" : "var(--warn)",
            },
            {
              title: "BioContainers (TB-Profiler 7.0.1 · WHO v3)",
              sub: "FastQC, fastp, TB-Profiler, FreeBayes, IQ-TREE & MultiQC (~3.8 GB).",
              status: env?.biocontainers.ok ? t("Cached locally", "Tersedia lokal") : t("Ready to pull", "Siap unduh"),
              color: env?.biocontainers.ok ? "var(--ok)" : "var(--accent)",
            },
            {
              title: t("Kraken2 Standard-8 Database (Optional)", "Database Kraken2 Standard-8 (Opsional)"),
              sub: t(
                "Non-MTBC contamination screening (~8 GB, one-time download).",
                "Pemeriksaan kontaminasi non-MTBC (~8 GB, cukup unduh sekali)."
              ),
              status: env?.kraken2.ok ? t("Available", "Tersedia") : t("Optional", "Opsional"),
              color: env?.kraken2.ok ? "var(--ok)" : "var(--subtle)",
            },
          ].map((item, idx) => (
            <div
              key={item.title}
              style={{
                padding: "16px 0",
                borderTop: idx > 0 ? "1px solid var(--line-soft)" : "none",
                display: "flex",
                flexDirection: "column",
                gap: 4,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: 14, fontWeight: 600 }}>{item.title}</span>
                <StatusDot label={item.status} color={item.color} textColor={item.color} />
              </div>
              <span style={{ fontSize: 12, color: "var(--muted)", lineHeight: 1.5 }}>{item.sub}</span>
            </div>
          ))}
        </div>

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span style={{ fontSize: 12, color: "var(--muted)" }}>
            {t("Components are downloaded once and cached locally.", "Pengunduhan komponen cukup dilakukan sekali di awal.")}
          </span>
          <div style={{ display: "flex", gap: 8 }}>
            <button className="btn btn-outline btn-sm" onClick={onRefreshEnv}>
              {t("Re-check", "Cek Ulang")}
            </button>
            <button className="btn btn-primary btn-sm" onClick={() => onNavigate("guide_install")}>
              <Icon name="download" size={13} color="#fff" />
              <span>{t("Prepare Components", "Siapkan Komponen")}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
