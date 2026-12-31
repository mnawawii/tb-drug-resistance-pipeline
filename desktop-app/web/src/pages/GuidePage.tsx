import React, { useEffect, useState } from "react";
import type { EnvStatus, PageId } from "../types";
import { api } from "../api";
import { useI18n, LangSwitch } from "../i18n";
import { Icon, StatusDot } from "../components/Icons";
import { useToast } from "../components/Toast";

interface Props {
  tab: "workflow" | "install" | "fastq";
  env: EnvStatus | null;
  setupLogs: string[];
  setupBusyTarget: string | null;
  onSetSetupBusy: (target: string | null) => void;
  onClearSetupLogs: () => void;
  onRefreshEnv: () => void;
  onNavigate: (p: PageId) => void;
  onRunSmokeTest: () => void;
  onUseSampleFolder: (folder: string) => void;
}

export const GuidePage: React.FC<Props> = ({
  tab,
  env,
  setupLogs,
  setupBusyTarget,
  onSetSetupBusy,
  onClearSetupLogs,
  onRefreshEnv,
  onNavigate,
  onRunSmokeTest,
  onUseSampleFolder,
}) => {
  const { t } = useI18n();
  const { showToast } = useToast();
  const [section, setSection] = useState<"workflow" | "install" | "fastq" | "qc">(tab);
  const [sampleFiles, setSampleFiles] = useState<{ name: string; sizeBytes: number }[]>([]);
  const [savedSampleFolder, setSavedSampleFolder] = useState<string | null>(null);
  const [savingSample, setSavingSample] = useState(false);
  const busy = setupBusyTarget;

  useEffect(() => {
    setSection(tab);
  }, [tab]);

  useEffect(() => {
    api
      .listSampleFastq()
      .then((res) => setSampleFiles(res.files || []))
      .catch(() => {});
  }, []);

  const handleSaveSampleFolder = async () => {
    setSavingSample(true);
    try {
      const desktop = (window as unknown as { tbGuardDesktop?: { pickFolder: () => Promise<string | null> } }).tbGuardDesktop;
      const chosen = desktop?.pickFolder ? await desktop.pickFolder() : "";
      const res = await api.saveSampleFastqFolder(chosen || "");
      if (res.saved) {
        setSavedSampleFolder(res.folder);
        showToast(t(`Saved sample FASTQ pair to ${res.folder}`, `File FASTQ contoh tersimpan di ${res.folder}`), "ok");
      }
    } catch {
      // ignore
    } finally {
      setSavingSample(false);
    }
  };

  const handleInstallNextflow = async () => {
    onClearSetupLogs();
    onSetSetupBusy("nextflow");
    try {
      await api.installNextflow();
    } catch {
      onSetSetupBusy(null);
    }
  };

  const handlePullContainers = async () => {
    onClearSetupLogs();
    onSetSetupBusy("containers");
    try {
      await api.pullContainers(env?.container.engine || "docker");
    } catch {
      onSetSetupBusy(null);
    }
  };

  const handleInstallKraken2 = async () => {
    onClearSetupLogs();
    onSetSetupBusy("kraken2");
    try {
      await api.installKraken2();
    } catch {
      onSetSetupBusy(null);
    }
  };

  const toc = [
    { id: "workflow" as const, label: t("Quick Workflow", "Alur Kerja Singkat") },
    { id: "install" as const, label: t("Tools & Environment Setup", "Instalasi & Komponen Tools") },
    { id: "fastq" as const, label: t("Preparing FASTQ Files", "Menyiapkan File FASTQ") },
    { id: "qc" as const, label: t("Reading QC & Drug Calls", "Membaca Status QC & Obat") },
  ];

  return (
    <div style={{ display: "flex", height: "100vh", background: "var(--bg-white)" }}>
      <aside className="wb-rail" style={{ width: 256 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 9, padding: "2px 8px" }}>
            <span
              className="mono"
              style={{
                width: 24,
                height: 24,
                borderRadius: 5,
                background: "var(--ink)",
                color: "#fff",
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: 11,
                fontWeight: 700,
              }}
            >
              TB
            </span>
            <span style={{ fontSize: 14, fontWeight: 700 }}>{t("TB-Guard Guide", "Panduan TB-Guard")}</span>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <span style={{ fontSize: 10, fontWeight: 600, color: "var(--subtle)", letterSpacing: "0.06em", padding: "0 10px 4px" }}>
              {t("CONTENTS", "DAFTAR ISI")}
            </span>
            {toc.map((item) => (
              <button
                key={item.id}
                className={`nav-item ${section === item.id ? "active" : ""}`}
                onClick={() => setSection(item.id)}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <div style={{ borderTop: "1px solid var(--line)", padding: "12px 8px 4px" }}>
          <button
            onClick={() => onNavigate("welcome")}
            style={{ border: "none", background: "transparent", color: "var(--muted)", fontSize: 12, fontWeight: 600, cursor: "pointer", padding: 0 }}
          >
            {t("‹ Back to Welcome", "‹ Kembali ke Selamat Datang")}
          </button>
        </div>
      </aside>

      <div className="wb-main">
        <header className="wb-topbar">
          <span style={{ fontSize: 13, fontWeight: 600, color: "var(--muted)" }}>
            {t("User Guide", "Panduan Penggunaan")} / {toc.find((x) => x.id === section)?.label}
          </span>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <LangSwitch />
            <button className="btn btn-primary" onClick={() => onNavigate("home")}>
              {t("Start Using TB-Guard →", "Mulai Gunakan TB-Guard →")}
            </button>
          </div>
        </header>

        <main className="wb-content" style={{ display: "flex", justifyContent: "center" }}>
          <div style={{ width: "100%", maxWidth: 800, display: "flex", flexDirection: "column", gap: 22 }}>
            {section === "workflow" && (
              <>
                <div>
                  <h1 style={{ margin: "0 0 6px", fontSize: 26, fontWeight: 700, letterSpacing: "-0.02em" }}>
                    {t("Workflow in 4 Steps", "Alur Kerja dalam 4 Langkah")}
                  </h1>
                  <p style={{ margin: 0, fontSize: 14, color: "var(--muted)", lineHeight: 1.6 }}>
                    {t(
                      "No terminal commands or manual CSV editing required. Follow these steps to run your first TB WGS resistance analysis.",
                      "Anda tidak perlu menghafal perintah terminal atau menyusun file CSV secara manual. Ikuti urutan berikut untuk menjalankan analisis pertama Anda."
                    )}
                  </p>
                </div>

                <div style={{ borderTop: "1px solid var(--line)", borderBottom: "1px solid var(--line)" }}>
                  {[
                    [
                      "01",
                      t("Prepare paired-end FASTQ files (.fastq.gz)", "Siapkan pasangan file FASTQ (.fastq.gz)"),
                      t(
                        "Place paired Illumina reads (_R1 and _R2) in one folder. If you don't have data yet, use the built-in synthetic H37Rv test or the 30-isolate CRyPTIC cohort.",
                        "Kumpulkan file bacaan Illumina (_R1 dan _R2) dalam satu folder. Jika belum punya data, Anda dapat langsung memakai data uji sintetis H37Rv atau kohort publik CRyPTIC."
                      ),
                    ],
                    [
                      "02",
                      t("Select samples and use Standard WHO v3 Mode", "Unggah sampel dan gunakan Mode Standar WHO v3"),
                      t(
                        "Open New Analysis and pick your folder. TB-Guard automatically validates read pairs, builds Samplesheet v1, and enables QC gating, heteroresistance (3–25%), and phylogeny.",
                        "Buka menu Analisis Baru lalu pilih folder Anda. Aplikasi otomatis memvalidasi pasangan file & MD5, serta mengaktifkan kontrol kualitas, skrining heteroresistensi (3–25%), dan filogenetik."
                      ),
                    ],
                    [
                      "03",
                      t("Monitor progress in the Run Queue", "Pantau progres di Antrean Proses"),
                      t(
                        "All stages run inside isolated Docker/Podman BioContainers. You can stop anytime and resume later without repeating completed steps (-resume).",
                        "Seluruh proses berjalan aman di dalam Docker/Podman BioContainers. Jika komputer perlu dimatikan, tekan Jeda — tahap yang sudah selesai tersimpan otomatis (-resume)."
                      ),
                    ],
                    [
                      "04",
                      t("Review resistance calls and export A4 PDF reports", "Tinjau hasil resistensi dan ekspor laporan PDF"),
                      t(
                        "Inspect the 13-drug susceptibility matrix (R/S/U/S*), heteroresistance flags, pDST validation plots, and save monochrome print-ready A4 PDF reports.",
                        "Lihat ringkasan 13 obat (R/S/U/S*), catatan heteroresistensi pada panel kanan, serta grafik validasi pDST. Unduh laporan cetak A4 PDF siap print."
                      ),
                    ],
                  ].map(([num, title, desc], i) => (
                    <div key={num} style={{ display: "flex", gap: 24, padding: "18px 0", borderTop: i > 0 ? "1px solid var(--line-soft)" : "none" }}>
                      <span className="mono" style={{ fontSize: 22, fontWeight: 700, color: "var(--subtle)", width: 38 }}>{num}</span>
                      <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                        <strong style={{ fontSize: 15 }}>{title}</strong>
                        <p style={{ margin: 0, fontSize: 14, color: "var(--body)", lineHeight: 1.6 }}>{desc}</p>
                      </div>
                    </div>
                  ))}
                </div>

                <div className="left-callout">
                  <strong style={{ fontSize: 13 }}>{t("Tip for first-time users", "Saran untuk pengguna baru")}</strong>
                  <p style={{ margin: "3px 0 0", fontSize: 13, color: "var(--body)", lineHeight: 1.55 }}>
                    {t(
                      "Open Tools & Environment Setup to verify Docker and Nextflow, then run the 2-minute H37Rv Smoke Test to confirm everything works smoothly.",
                      "Mulailah dengan menu Instalasi & Komponen Tools untuk memastikan Nextflow dan Docker siap, lalu jalankan Uji Coba Cepat H37Rv (~2 menit)."
                    )}
                  </p>
                </div>

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", paddingTop: 6 }}>
                  <button
                    onClick={() => setSection("install")}
                    style={{ border: "none", background: "none", color: "var(--accent)", fontWeight: 600, fontSize: 13, cursor: "pointer", padding: 0 }}
                  >
                    {t("Next: Tools & Environment Setup →", "Berikutnya: Instalasi & Komponen Tools →")}
                  </button>
                  <button className="btn btn-primary" onClick={() => onNavigate("home")}>
                    {t("Continue to Workspace →", "Lanjut ke Ringkasan Workspace →")}
                  </button>
                </div>
              </>
            )}

            {section === "install" && (
              <>
                <div>
                  <h1 style={{ margin: "0 0 6px", fontSize: 26, fontWeight: 700, letterSpacing: "-0.02em" }}>
                    {t("Pipeline Tools & Environment Setup", "Instalasi & Persiapan Tools Pipeline")}
                  </h1>
                  <p style={{ margin: 0, fontSize: 14, color: "var(--muted)", lineHeight: 1.6 }}>
                    {t(
                      "All bioinformatics software runs inside BioContainers. Make sure Docker or Podman is running, then use the one-click installers below.",
                      "Semua perangkat bioinformatika dijalankan melalui kontainer BioContainers. Pastikan Docker/Podman aktif, lalu klik tombol otomatis di bawah ini."
                    )}
                  </p>
                </div>

                <div style={{ borderTop: "1px solid var(--line)", borderBottom: "1px solid var(--line)" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 20, padding: "16px 0", alignItems: "flex-start" }}>
                    <div style={{ display: "flex", gap: 20 }}>
                      <span className="mono" style={{ fontSize: 20, fontWeight: 700, color: "var(--subtle)", width: 34 }}>01</span>
                      <div>
                        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 4 }}>
                          <strong style={{ fontSize: 15 }}>Docker Engine / Podman ({env?.os.label || "Linux"})</strong>
                          <StatusDot
                            label={env?.container.ok ? env.container.detail : t("Not active", "Belum aktif")}
                            color={env?.container.ok ? "var(--ok)" : "var(--warn)"}
                            textColor={env?.container.ok ? "var(--ok)" : "var(--warn)"}
                          />
                        </div>
                        <p style={{ margin: 0, fontSize: 13, color: "var(--body)", lineHeight: 1.55, maxWidth: 520 }}>
                          {t(
                            "Required by the OS to run isolated containers. On Fedora, run sudo systemctl enable --now docker if Docker is inactive.",
                            "Dibutuhkan OS untuk menjalankan kontainer terisolasi. Di Fedora, jalankan sudo systemctl enable --now docker jika Docker belum aktif."
                          )}
                        </p>
                      </div>
                    </div>
                    <button className="btn btn-outline btn-sm" onClick={onRefreshEnv}>
                      {t("Re-check", "Cek Ulang")}
                    </button>
                  </div>

                  <div style={{ display: "flex", justifyContent: "space-between", gap: 20, padding: "16px 0", borderTop: "1px solid var(--line-soft)", alignItems: "flex-start" }}>
                    <div style={{ display: "flex", gap: 20 }}>
                      <span className="mono" style={{ fontSize: 20, fontWeight: 700, color: "var(--subtle)", width: 34 }}>02</span>
                      <div>
                        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 4 }}>
                          <strong style={{ fontSize: 15 }}>{t("Nextflow & Pipeline Repository", "Nextflow & Repository Pipeline")}</strong>
                          <StatusDot
                            label={env?.nextflow.ok ? t("Installed", "Terpasang") : t("Not installed", "Belum terpasang")}
                            color={env?.nextflow.ok ? "var(--ok)" : "var(--accent)"}
                            textColor={env?.nextflow.ok ? "var(--ok)" : "var(--accent)"}
                          />
                        </div>
                        <p style={{ margin: 0, fontSize: 13, color: "var(--body)", lineHeight: 1.55, maxWidth: 520 }}>
                          {t(
                            "Automatically installs Nextflow into ~/.local/share/tb-guard/bin and syncs mnawawii/tb-drug-resistance-pipeline.",
                            "Mengunduh otomatis binary Nextflow ke ~/.local/share/tb-guard/bin dan menyinkronkan repository tb-drug-resistance-pipeline."
                          )}
                        </p>
                      </div>
                    </div>
                    <button className="btn btn-primary btn-sm" disabled={busy === "nextflow"} onClick={handleInstallNextflow}>
                      <Icon name="download" size={13} color="#fff" />
                      <span>{busy === "nextflow" ? t("Installing...", "Memasang...") : t("Auto Install", "Pasang Otomatis")}</span>
                    </button>
                  </div>

                  <div style={{ display: "flex", justifyContent: "space-between", gap: 20, padding: "16px 0", borderTop: "1px solid var(--line-soft)", alignItems: "flex-start" }}>
                    <div style={{ display: "flex", gap: 20 }}>
                      <span className="mono" style={{ fontSize: 20, fontWeight: 700, color: "var(--subtle)", width: 34 }}>03</span>
                      <div>
                        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 4 }}>
                          <strong style={{ fontSize: 15 }}>BioContainers Pipeline (~3.8 GB)</strong>
                          <StatusDot
                            label={env?.biocontainers.ok ? t("Cached locally", "Tersedia lokal") : t("Ready to pull", "Siap diunduh")}
                            color={env?.biocontainers.ok ? "var(--ok)" : "var(--accent)"}
                            textColor={env?.biocontainers.ok ? "var(--ok)" : "var(--accent)"}
                          />
                        </div>
                        <p style={{ margin: 0, fontSize: 13, color: "var(--body)", lineHeight: 1.55, maxWidth: 520 }}>
                          {t(
                            "Pulls pinned images for FastQC 0.13, fastp 1.4, Kraken2 2.17.2, TB-Profiler 7.0.1 + WHO v3 (618cf0ff), IQ-TREE 3.1.4, and MultiQC 1.35.",
                            "Menarik image resmi FastQC 0.13, fastp 1.4, Kraken2 2.17.2, TB-Profiler 7.0.1 + katalog WHO v3 (618cf0ff), IQ-TREE 3.1.4, dan MultiQC 1.35."
                          )}
                        </p>
                      </div>
                    </div>
                    <button className="btn btn-outline btn-sm" disabled={busy === "containers"} onClick={handlePullContainers}>
                      <Icon name="download" size={13} />
                      <span>{busy === "containers" ? t("Pulling...", "Mengunduh...") : t("Pull Containers", "Unduh Kontainer")}</span>
                    </button>
                  </div>

                  <div style={{ display: "flex", justifyContent: "space-between", gap: 20, padding: "16px 0", borderTop: "1px solid var(--line-soft)", alignItems: "flex-start" }}>
                    <div style={{ display: "flex", gap: 20 }}>
                      <span className="mono" style={{ fontSize: 20, fontWeight: 700, color: "var(--subtle)", width: 34 }}>04</span>
                      <div>
                        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 4 }}>
                          <strong style={{ fontSize: 15 }}>
                            {t("Kraken2 Contamination Database (Optional, ~8 GB)", "Database Kontaminasi Kraken2 (Opsional, ~8 GB)")}
                          </strong>
                          <StatusDot
                            label={env?.kraken2.ok ? t("Installed", "Terpasang") : t("Optional · Not installed", "Opsional · Belum terpasang")}
                            color={env?.kraken2.ok ? "var(--ok)" : "var(--subtle)"}
                            textColor={env?.kraken2.ok ? "var(--ok)" : "var(--muted)"}
                          />
                        </div>
                        <p style={{ margin: 0, fontSize: 13, color: "var(--body)", lineHeight: 1.55, maxWidth: 520 }}>
                          {t(
                            "Downloads Kraken2 Standard-8 DB into ~/.local/share/tb-guard/kraken2_db for taxonomic contamination screening. Completely optional — you can enable or disable it per run in New Analysis.",
                            "Mengunduh Kraken2 Standard-8 DB ke ~/.local/share/tb-guard/kraken2_db untuk skrining kontaminasi taksonomi. Sepenuhnya opsional — dapat diaktifkan atau dinonaktifkan per analisis di halaman Analisis Baru."
                          )}
                        </p>
                      </div>
                    </div>
                    <button className="btn btn-outline btn-sm" disabled={busy === "kraken2"} onClick={handleInstallKraken2}>
                      <Icon name="download" size={13} />
                      <span>{busy === "kraken2" ? t("Downloading...", "Mengunduh...") : env?.kraken2.ok ? t("Re-verify DB", "Cek Ulang DB") : t("Download DB", "Unduh DB")}</span>
                    </button>
                  </div>

                  <div style={{ display: "flex", justifyContent: "space-between", gap: 20, padding: "16px 0", borderTop: "1px solid var(--line-soft)", alignItems: "flex-start" }}>
                    <div style={{ display: "flex", gap: 20 }}>
                      <span className="mono" style={{ fontSize: 20, fontWeight: 700, color: "var(--subtle)", width: 34 }}>05</span>
                      <div>
                        <strong style={{ fontSize: 15, display: "block", marginBottom: 4 }}>
                          {t("Quick Environment Verification (~2 min)", "Verifikasi Cepat Lingkungan (~2 menit)")}
                        </strong>
                        <p style={{ margin: 0, fontSize: 13, color: "var(--body)", lineHeight: 1.55, maxWidth: 520 }}>
                          {t(
                            "Runs the synthetic H37Rv simulation (rpoB p.Ser450Leu) to verify Docker, Nextflow, WHO v3 profiling, and PDF reporting.",
                            "Menjalankan simulasi sintetis H37Rv (rpoB p.Ser450Leu) untuk memastikan seluruh rantai analisis bekerja normal."
                          )}
                        </p>
                      </div>
                    </div>
                    <button className="btn btn-outline btn-sm" onClick={onRunSmokeTest}>
                      <Icon name="flask" size={13} />
                      <span>{t("Run Smoke Test", "Jalankan Uji Coba")}</span>
                    </button>
                  </div>
                </div>

                {setupLogs.length > 0 && (
                  <pre className="mono" style={{ margin: 0, padding: 14, background: "var(--bg-pane)", border: "1px solid var(--line)", borderRadius: 6, fontSize: 11.5, maxHeight: 180, overflowY: "auto", color: "var(--body)" }}>
                    {setupLogs.join("\n")}
                  </pre>
                )}

                <div className="left-callout ok">
                  <strong style={{ fontSize: 13 }}>
                    {t("Download once — works offline afterward", "Cukup unduh sekali — setelah itu bisa berjalan offline")}
                  </strong>
                  <p style={{ margin: "3px 0 0", fontSize: 13, color: "var(--body)" }}>
                    {t(
                      "All BioContainers images are cached locally. Local FASTQ analysis never uploads your sequencing data to the internet.",
                      "Seluruh image BioContainers tersimpan lokal di komputer Anda. Analisis data FASTQ lokal tidak mengirim data riset ke internet."
                    )}
                  </p>
                </div>

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <button
                    onClick={() => setSection("workflow")}
                    style={{ border: "none", background: "none", color: "var(--muted)", fontWeight: 600, fontSize: 13, cursor: "pointer", padding: 0 }}
                  >
                    {t("‹ Previous: Quick Workflow", "‹ Sebelumnya: Alur Kerja Singkat")}
                  </button>
                  <button className="btn btn-primary" onClick={() => onNavigate("home")}>
                    {t("Open Workspace Overview →", "Buka Ringkasan Workspace →")}
                  </button>
                </div>
              </>
            )}

            {section === "fastq" && (
              <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
                <div>
                  <h1 style={{ margin: "0 0 6px", fontSize: 24, fontWeight: 700 }}>
                    {t("Preparing FASTQ Files & Sample Data", "Menyiapkan File FASTQ & Data Contoh")}
                  </h1>
                  <p style={{ margin: 0, color: "var(--body)", lineHeight: 1.65 }}>
                    {t(
                      "Place paired Illumina reads (*_R1.fastq.gz / *_R2.fastq.gz or *_1.fastq.gz / *_2.fastq.gz) in a single folder. In New Analysis, select that folder and TB-Guard automatically pairs every sample into a schema-valid Samplesheet v1 CSV.",
                      "Letakkan pasangan file sekuensing Illumina (*_R1.fastq.gz dan *_R2.fastq.gz atau *_1.fastq.gz / *_2.fastq.gz) di dalam satu folder. Pada halaman Analisis Baru, pilih folder tersebut dan TB-Guard akan memasangkan seluruh sampel ke format Samplesheet v1 secara otomatis."
                    )}
                  </p>
                </div>

                <div
                  style={{
                    border: "1px solid var(--line)",
                    borderRadius: 8,
                    background: "var(--bg-pane)",
                    padding: "20px 22px",
                    display: "flex",
                    flexDirection: "column",
                    gap: 14,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
                    <div>
                      <strong style={{ fontSize: 15, display: "block", marginBottom: 4 }}>
                        {t("Sample FASTQ Files for Testing (Synthetic H37Rv · rpoB S450L)", "File FASTQ Contoh untuk Uji Coba (Sintetis H37Rv · rpoB S450L)")}
                      </strong>
                      <p style={{ margin: 0, fontSize: 13, color: "var(--body)", lineHeight: 1.55 }}>
                        {t(
                          "Download this paired synthetic M. tuberculosis H37Rv sample (with a planted Rifampicin-resistance rpoB p.Ser450Leu mutation, ~650 KB total) to test the full pipeline yourself using tNGS (Targeted / Amplicon) mode.",
                          "Unduh pasangan sampel sintetis M. tuberculosis H37Rv ini (dengan mutasi resistensi Rifampisin rpoB p.Ser450Leu, total ~650 KB) untuk mencoba menjalankan pipeline sendiri menggunakan mode tNGS (Targeted / Amplicon)."
                        )}
                      </p>
                    </div>
                    <button
                      className="btn btn-primary btn-sm"
                      disabled={savingSample || sampleFiles.length === 0}
                      onClick={handleSaveSampleFolder}
                      style={{ whiteSpace: "nowrap" }}
                    >
                      <Icon name="download" size={13} color="#fff" />
                      <span>{savingSample ? t("Saving...", "Menyimpan...") : t("Save Pair to Folder…", "Simpan ke Folder…")}</span>
                    </button>
                  </div>

                  {sampleFiles.length > 0 ? (
                    <div style={{ display: "flex", flexDirection: "column", gap: 8, borderTop: "1px solid var(--line)", paddingTop: 12 }}>
                      {sampleFiles.map((f) => (
                        <div key={f.name} style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                          <div>
                            <code className="mono" style={{ fontSize: 12.5, fontWeight: 600, color: "var(--ink)" }}>{f.name}</code>
                            <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)", marginLeft: 10 }}>
                              {(f.sizeBytes / 1024).toFixed(0)} KB
                            </span>
                          </div>
                          <a
                            href={`/api/sample-fastq/download?file=${encodeURIComponent(f.name)}`}
                            download={f.name}
                            className="btn btn-outline btn-sm"
                            style={{ textDecoration: "none", fontSize: 11.5 }}
                          >
                            {t("Download", "Unduh")}
                          </a>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <span style={{ fontSize: 12.5, color: "var(--muted)" }}>
                      {t("Sample FASTQ archive is bundled in the packaged desktop release.", "Arsip FASTQ contoh dibundel di dalam rilis paket aplikasi desktop.")}
                    </span>
                  )}

                  {savedSampleFolder && (
                    <div className="left-callout ok" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                      <div>
                        <strong style={{ fontSize: 12.5, display: "block" }}>
                          {t("Saved sample FASTQ pair to:", "Pasangan FASTQ contoh tersimpan di:")}
                        </strong>
                        <code className="mono" style={{ fontSize: 11.5, color: "var(--body)" }}>{savedSampleFolder}</code>
                      </div>
                      <button className="btn btn-primary btn-sm" onClick={() => onUseSampleFolder(savedSampleFolder)}>
                        {t("Open in New Analysis →", "Buka di Analisis Baru →")}
                      </button>
                    </div>
                  )}
                </div>
              </div>
            )}

            {section === "qc" && (
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                <h1 style={{ margin: 0, fontSize: 24, fontWeight: 700 }}>
                  {t("Reading QC & Drug Calls", "Membaca Status QC & Obat")}
                </h1>
                <p style={{ margin: 0, color: "var(--body)", lineHeight: 1.65 }}>
                  {t(
                    "Every sample passes a formal WGS QC Gate: median depth ≥ 30×, mapped reads ≥ 90%, genome ≥10× breadth ≥ 95%, and non-MTBC contamination ≤ 5%. FAIL samples automatically bypass resistance profiling. In the 13-drug table: R = Resistant (WHO Group 1/2), S = Susceptible, U = Uncertain (WHO Group 3), and S* = Exploratory heteroresistance flag (3%–25% AF).",
                    "Setiap sampel melewati gerbang kualitas (QC Gate): kedalaman median ≥ 30×, read terpetakan ≥ 90%, cakupan genom 10× ≥ 95%, dan kontaminasi non-MTBC ≤ 5%. Sampel FAIL otomatis dilewati dari prediksi resistensi. Pada tabel 13 obat: R = Resisten (WHO Grup 1/2), S = Sensitif, U = Belum Pasti (WHO Grup 3), dan S* = Tanda heteroresistensi eksploratori (3%–25% AF)."
                  )}
                </p>
              </div>
            )}
          </div>
        </main>
      </div>
    </div>
  );
};
