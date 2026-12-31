import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { getActivePipelineDir, getAugmentedEnv, IS_WIN, KRAKEN2_DB_DIR, RUNS_DIR, ensureAppDirs, toPosixOrWslPath } from "./env.mjs";

const activeRuns = new Map();

/**
 * Auto-pairs local FASTQ files (_R1/_R2 or _1/_2 .fastq.gz / .fq.gz) in a given folder.
 */
export function scanFastqFolder(folderPath) {
  if (!folderPath || !fs.existsSync(folderPath)) {
    return { error: "Folder not found.", samples: [] };
  }
  const files = fs.readdirSync(folderPath).filter((f) => /\.(fastq|fq)(\.gz)?$/i.test(f)).sort();
  const pairs = new Map();
  for (const f of files) {
    const m = f.match(/^(.+?)(?:_R?([12])(?:\.|_))(.*)$/i);
    if (!m) continue;
    const sampleId = m[1];
    const readNum = m[2];
    if (!pairs.has(sampleId)) pairs.set(sampleId, { sample_id: sampleId, fastq_1: "", fastq_2: "" });
    const entry = pairs.get(sampleId);
    if (readNum === "1") entry.fastq_1 = path.join(folderPath, f);
    if (readNum === "2") entry.fastq_2 = path.join(folderPath, f);
  }
  const samples = Array.from(pairs.values()).filter((p) => p.fastq_1 && p.fastq_2);
  return { samples, totalFiles: files.length };
}

export function buildSamplesheetCsv(batchId, samples, assay = "wgs") {
  const header = "sample_id,fastq_1,fastq_2,platform,assay,batch_id,collection_date,pdst_file,fastq_1_md5,fastq_2_md5";
  const rows = samples.map((s) =>
    [
      s.sample_id,
      toPosixOrWslPath(s.fastq_1),
      toPosixOrWslPath(s.fastq_2),
      "illumina",
      assay,
      batchId,
      "",
      toPosixOrWslPath(s.pdst_file || ""),
      s.fastq_1_md5 || "",
      s.fastq_2_md5 || "",
    ].join(",")
  );
  return [header, ...rows].join("\n") + "\n";
}

/**
 * Stages symlinks for local FASTQ files when their paths contain spaces or special chars
 * that Nextflow's VALIDATE_SAMPLESHEET rejects.
 */
function stageSafeFastqPaths(outDir, samples) {
  const inputsDir = path.join(outDir, "inputs");
  return samples.map((s) => {
    const safeId = String(s.sample_id).replace(/[^A-Za-z0-9._-]/g, "_");
    let f1 = s.fastq_1;
    let f2 = s.fastq_2;
    if (/\s/.test(f1) || /\s/.test(f2)) {
      fs.mkdirSync(inputsDir, { recursive: true });
      const b1 = path.basename(f1).replace(/\s+/g, "_");
      const b2 = path.basename(f2).replace(/\s+/g, "_");
      const l1 = path.join(inputsDir, b1);
      const l2 = path.join(inputsDir, b2);
      if (!fs.existsSync(l1)) fs.symlinkSync(f1, l1);
      if (!fs.existsSync(l2)) fs.symlinkSync(f2, l2);
      f1 = l1;
      f2 = l2;
    }
    return { ...s, sample_id: safeId, fastq_1: f1, fastq_2: f2 };
  });
}

function writeRunMeta(outDir, meta) {
  try {
    fs.mkdirSync(outDir, { recursive: true });
    fs.writeFileSync(path.join(outDir, "run_meta.json"), JSON.stringify(meta, null, 2));
  } catch {
    // ignore write errors
  }
}

function readRunMeta(outDir) {
  try {
    const p = path.join(outDir, "run_meta.json");
    if (fs.existsSync(p)) return JSON.parse(fs.readFileSync(p, "utf8"));
  } catch {
    // ignore corrupt meta
  }
  return null;
}

export function listRuns() {
  ensureAppDirs();

  // Scan ALL persisted runs from ~/.local/share/tb-guard/runs/
  const diskRuns = [];
  if (fs.existsSync(RUNS_DIR)) {
    const dirs = fs.readdirSync(RUNS_DIR, { withFileTypes: true }).filter((d) => d.isDirectory());
    for (const d of dirs) {
      if (activeRuns.has(d.name)) continue;
      const runDir = path.join(RUNS_DIR, d.name);
      const stat = fs.statSync(runDir);
      const meta = readRunMeta(runDir);
      const manifestsDir = path.join(runDir, "results", "manifests");
      const hasWorkCache = fs.existsSync(path.join(runDir, "work"));
      const batchFile = fs.existsSync(manifestsDir)
        ? fs.readdirSync(manifestsDir).find((f) => f.startsWith("batch_") && f.endsWith(".manifest.v1.json"))
        : null;

      let manifest = null;
      if (batchFile) {
        try {
          manifest = JSON.parse(fs.readFileSync(path.join(manifestsDir, batchFile), "utf8"));
        } catch {
          manifest = null;
        }
      }

      if (manifest) {
        const s = manifest.summary || {};
        const passed = (s.qc_pass ?? 0) + (s.qc_warn ?? 0);
        const failed = s.qc_fail ?? 0;
        diskRuns.push({
          id: d.name,
          batchId: manifest.batch_id || meta?.batchId || d.name,
          sampleCount: s.total_samples ?? (manifest.samples?.length || meta?.sampleCount || 0),
          qcSummary: `${passed} PASS, ${failed} FAIL`,
          resultSummary: passed > 0 ? "Manifest v1 ready" : "All samples failed QC Gate",
          status: "completed",
          duration: meta?.duration || "Saved",
          startedAt: meta?.startedAt || stat.mtimeMs,
          hasManifest: true,
          hasWorkCache,
          source: "disk",
        });
      } else if (meta || fs.existsSync(path.join(runDir, ".nextflow.log")) || fs.existsSync(path.join(runDir, "samplesheet.v1.csv"))) {
        const st = meta?.status === "running" ? "stopped" : (meta?.status || "failed");
        diskRuns.push({
          id: d.name,
          batchId: meta?.batchId || d.name,
          sampleCount: meta?.sampleCount || 0,
          qcSummary: meta?.qcSummary || "No manifest yet",
          resultSummary: meta?.stageLabel || (st === "stopped" ? "Stopped (-resume safe)" : "Incomplete / Failed"),
          status: st,
          duration: meta?.duration || "Saved",
          startedAt: meta?.startedAt || stat.mtimeMs,
          hasManifest: false,
          hasWorkCache,
          source: "disk",
        });
      }
    }
  }

  const live = Array.from(activeRuns.values()).map((r) => ({
    id: r.id,
    batchId: r.batchId,
    sampleCount: r.sampleCount,
    qcSummary: r.qcSummary,
    resultSummary: r.stageLabel,
    status: r.status,
    duration: formatElapsed(r.startedAt, r.endedAt),
    startedAt: r.startedAt,
    hasManifest: r.status === "completed",
    source: "live",
  }));

  return [...live, ...diskRuns].sort((a, b) => (b.startedAt || 0) - (a.startedAt || 0));
}

export function deleteRun(runId) {
  if (!runId) return { ok: false, error: "Invalid run ID." };
  const safeId = path.basename(String(runId));
  if (!safeId || safeId === "." || safeId === "..") {
    return { ok: false, error: "Invalid run ID." };
  }
  const active = activeRuns.get(safeId);
  if (active) {
    if (active.child) {
      try {
        active.child.kill("SIGINT");
      } catch {
        // ignore
      }
    }
    activeRuns.delete(safeId);
  }
  const targetDir = path.join(RUNS_DIR, safeId);
  const resolvedRuns = path.resolve(RUNS_DIR);
  const resolvedTarget = path.resolve(targetDir);
  if (!resolvedTarget.startsWith(resolvedRuns + path.sep)) {
    return { ok: false, error: "Refused to delete path outside runs directory." };
  }
  if (!fs.existsSync(resolvedTarget)) {
    return { ok: true, deleted: safeId };
  }

  // Move to hidden .trash immediately (<1ms) so UI never hangs even on large or root-owned Docker work/ trees
  const trashRoot = path.join(path.dirname(resolvedRuns), ".trash");
  const trashName = `${safeId}-${Date.now()}`;
  const trashPath = path.join(trashRoot, trashName);
  try {
    fs.mkdirSync(trashRoot, { recursive: true });
    fs.renameSync(resolvedTarget, trashPath);
  } catch (err) {
    return { ok: false, error: `Failed to remove run folder: ${err.message}` };
  }

  // Asynchronous background cleanup: try native rm first, then fallback to any cached Docker image for root-owned files
  setImmediate(() => {
    try {
      fs.rmSync(trashPath, { recursive: true, force: true });
    } catch {
      const cleanupScript = [
        `IMG=$(docker images --format '{{.Repository}}:{{.Tag}}' 2>/dev/null | grep -v '<none>' | head -n 1)`,
        `if [ -n "$IMG" ]; then docker run --rm --entrypoint /bin/sh -v "${trashRoot}:/cleanup" "$IMG" -c 'rm -rf "/cleanup/${trashName}"' >/dev/null 2>&1 || true; fi`,
      ].join("; ");
      const child = spawn("bash", ["-c", cleanupScript], { detached: true, stdio: "ignore", env: getAugmentedEnv() });
      child.unref();
    }
  });

  return { ok: true, deleted: safeId };
}

export function cleanRunWorkCache(runId) {
  if (!runId) return { ok: false, error: "Invalid run ID." };
  const safeId = path.basename(String(runId));
  if (!safeId || safeId === "." || safeId === "..") {
    return { ok: false, error: "Invalid run ID." };
  }
  const active = activeRuns.get(safeId);
  if (active && active.status === "running") {
    return { ok: false, error: "Cannot clean work cache while run is active." };
  }
  const resolvedRuns = path.resolve(RUNS_DIR);
  const workDir = path.resolve(path.join(RUNS_DIR, safeId, "work"));
  if (!workDir.startsWith(resolvedRuns + path.sep)) {
    return { ok: false, error: "Refused to clean path outside runs directory." };
  }
  if (!fs.existsSync(workDir)) {
    return { ok: true, cleaned: false, message: "Work cache already clean." };
  }

  const trashRoot = path.join(path.dirname(resolvedRuns), ".trash");
  const trashName = `${safeId}-work-${Date.now()}`;
  const trashPath = path.join(trashRoot, trashName);
  try {
    fs.mkdirSync(trashRoot, { recursive: true });
    fs.renameSync(workDir, trashPath);
  } catch (err) {
    return { ok: false, error: `Failed to clear work cache: ${err.message}` };
  }

  setImmediate(() => {
    try {
      fs.rmSync(trashPath, { recursive: true, force: true });
    } catch {
      const cleanupScript = [
        `IMG=$(docker images --format '{{.Repository}}:{{.Tag}}' 2>/dev/null | grep -v '<none>' | head -n 1)`,
        `if [ -n "$IMG" ]; then docker run --rm --entrypoint /bin/sh -v "${trashRoot}:/cleanup" "$IMG" -c 'rm -rf "/cleanup/${trashName}"' >/dev/null 2>&1 || true; fi`,
      ].join("; ");
      const child = spawn("bash", ["-c", cleanupScript], { detached: true, stdio: "ignore", env: getAugmentedEnv() });
      child.unref();
    }
  });

  return { ok: true, cleaned: true, runId: safeId };
}

export function openRunFolder(runId) {
  const safeId = path.basename(String(runId || ""));
  const runDir = path.join(RUNS_DIR, safeId);
  const resultsDir = path.join(runDir, "results");
  const target = fs.existsSync(resultsDir) ? resultsDir : fs.existsSync(runDir) ? runDir : null;
  if (!target) return { ok: false, error: "Run folder not found." };
  const cmd = process.platform === "darwin" ? "open" : process.platform === "win32" ? "explorer" : "xdg-open";
  const child = spawn(cmd, [target], { detached: true, stdio: "ignore" });
  child.unref();
  return { ok: true, path: target };
}

function formatElapsed(start, end) {
  const sec = Math.max(0, Math.floor(((end || Date.now()) - start) / 1000));
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}m ${String(s).padStart(2, "0")}s`;
}

export function getRunDetail(runId) {
  return activeRuns.get(runId) || null;
}

function sanitizeBatchId(raw) {
  const cleaned = String(raw || "")
    .trim()
    .replace(/[^A-Za-z0-9._-]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return cleaned || `RUN-${Date.now()}`;
}

export function startPipelineRun(opts, broadcast) {
  ensureAppDirs();
  const runId = sanitizeBatchId(opts.batchId);
  const outDir = path.join(RUNS_DIR, runId);
  fs.mkdirSync(outDir, { recursive: true });

  const pipelineDir = getActivePipelineDir();
  const mainNf = toPosixOrWslPath(path.join(pipelineDir, "main.nf"));
  const args = ["run", mainNf];

  if (opts.mode === "smoke_test") {
    args.push("-profile", "test,docker");
  } else {
    args.push("-profile", opts.engine === "podman" ? "podman" : "docker");
    if (opts.samples && opts.samples.length > 0) {
      const staged = stageSafeFastqPaths(outDir, opts.samples);
      const ssPath = path.join(outDir, "samplesheet.v1.csv");
      const assay = opts.assay === "tngs" ? "tngs_amplicon" : "wgs";
      fs.writeFileSync(ssPath, buildSamplesheetCsv(runId, staged, assay));
      args.push("--input", toPosixOrWslPath(ssPath));
    }
    if (opts.pdstFile) args.push("--pdst_file", toPosixOrWslPath(opts.pdstFile));
    if (opts.assay === "tngs" || opts.runPhylogeny === false) {
      args.push("--run_phylogeny", "false");
    }
    if (opts.assay === "tngs" || opts.strictQc === false) {
      // Vendor-agnostic tNGS (Deeplex Myc-TB, custom amplicon, hybrid-capture, direct sputum):
      // targeted panels cover a subset of who_v3/genes.bed and direct sputum often contains host/oral flora.
      // Gate on target loci without blocking on whole-genome breadth or sputum flora contamination.
      args.push(
        "--qc_depth_metric", "target",
        "--min_mean_depth", "0",
        "--min_genome_cov_10x", "0",
        "--min_pct_mapped", "10",
        "--max_contamination_pct", "95",
        "--warn_contamination_pct", "5"
      );
    }
    if (opts.useKraken2 === true) {
      const dbPath = (opts.kraken2DbPath || "").trim() || KRAKEN2_DB_DIR;
      if (fs.existsSync(path.join(dbPath, "hash.k2d"))) {
        args.push("--kraken2_db", toPosixOrWslPath(dbPath));
      }
    }
    args.push("-resume");
  }
  args.push("--outdir", toPosixOrWslPath(path.join(outDir, "results")), "--batch_id", runId);

  const runState = {
    id: runId,
    batchId: runId,
    mode: opts.mode || "local",
    assay: opts.assay || "wgs",
    sampleCount: opts.mode === "smoke_test" ? 3 : (opts.samples?.length || 0),
    status: "running",
    progress: 5,
    stageIndex: 0,
    stageLabel: "Validate Input",
    qcSummary: "Waiting for QC results...",
    startedAt: Date.now(),
    endedAt: null,
    outDir,
    command: `nextflow ${args.join(" ")}`,
    logs: [],
    child: null,
  };

  activeRuns.set(runId, runState);
  writeRunMeta(outDir, {
    id: runState.id,
    batchId: runState.batchId,
    mode: runState.mode,
    assay: runState.assay,
    sampleCount: runState.sampleCount,
    status: runState.status,
    stageLabel: runState.stageLabel,
    qcSummary: runState.qcSummary,
    startedAt: runState.startedAt,
    endedAt: null,
    duration: "0m 00s",
  });

  const pushLog = (line) => {
    // Strip ANSI & OSC terminal hyperlink escape sequences for clean log output
    const clean = line
      .replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)/g, "")
      .replace(/\x1b\[[0-9;?]*[a-zA-Z]/g, "")
      .trim();
    if (!clean) return;
    runState.logs.push(clean);
    if (runState.logs.length > 200) runState.logs.shift();

    // Only advance stage progress on actual submitted/running tasks ([ab/12cd34] ...), NOT idle "[- ]" summary rows
    const isTaskLine = /^\[[0-9a-f]{2}\/[0-9a-f]{6}\]/i.test(clean);
    if (isTaskLine) {
      if (/VALIDATE_SAMPLESHEET|GENERATE_TEST_READS/i.test(clean) && runState.stageIndex < 1) {
        runState.stageIndex = 0; runState.progress = 15; runState.stageLabel = "Validate Input";
      } else if (/FASTP|FASTQC/i.test(clean) && runState.stageIndex < 2) {
        runState.stageIndex = 1; runState.progress = 32; runState.stageLabel = "Read Trimming (fastp)";
      } else if (/QC_GATE|H37RV_QC|KRAKEN2/i.test(clean) && runState.stageIndex < 3) {
        runState.stageIndex = 2; runState.progress = 48; runState.stageLabel = "Quality Gate";
      } else if (/TBPROFILER|INTERPRET_RESISTANCE/i.test(clean) && runState.stageIndex < 4) {
        runState.stageIndex = 3; runState.progress = 68; runState.stageLabel = "WHO v3 Resistance Profiling";
      } else if (/HETERORESISTANCE/i.test(clean) && runState.stageIndex < 5) {
        runState.stageIndex = 4; runState.progress = 82; runState.stageLabel = "Heteroresistance Screening";
      } else if (/PHYLOGENY|IQTREE|GENERATE_REPORTS|BUILD_MANIFESTS/i.test(clean)) {
        runState.stageIndex = 5; runState.progress = 94; runState.stageLabel = "Phylogeny & PDF Reports";
      }
    }
    broadcast({ type: "run_update", run: serializeRun(runState) });
  };

  const child = IS_WIN
    ? spawn(
        "wsl",
        [
          "-e",
          "bash",
          "-lc",
          `export PATH="$HOME/.local/share/tb-guard/bin:$PATH"; cd "${toPosixOrWslPath(outDir)}" && nextflow ${args.map((a) => `"${a}"`).join(" ")}`,
        ],
        { env: getAugmentedEnv() }
      )
    : spawn("nextflow", args, { cwd: outDir, env: getAugmentedEnv() });
  runState.child = child;
  pushLog(`Running: ${runState.command}`);

  child.stdout.on("data", (d) => d.toString().split(/\r?\n/).forEach(pushLog));
  child.stderr.on("data", (d) => d.toString().split(/\r?\n/).forEach(pushLog));
  child.on("error", (err) => {
    runState.status = "failed";
    runState.endedAt = Date.now();
    runState.stageLabel = `Failed to start Nextflow: ${err.message}`;
    writeRunMeta(outDir, {
      id: runState.id,
      batchId: runState.batchId,
      mode: runState.mode,
      assay: runState.assay,
      sampleCount: runState.sampleCount,
      status: runState.status,
      stageLabel: runState.stageLabel,
      qcSummary: runState.qcSummary,
      startedAt: runState.startedAt,
      endedAt: runState.endedAt,
      duration: formatElapsed(runState.startedAt, runState.endedAt),
    });
    pushLog(`Failed to start Nextflow: ${err.message}. Install Nextflow in User Guide -> Tools & Environment Setup.`);
    broadcast({ type: "run_update", run: serializeRun(runState) });
  });
  child.on("close", (code) => {
    runState.endedAt = Date.now();
    if (runState.status === "running") {
      runState.status = code === 0 ? "completed" : "failed";
      runState.progress = code === 0 ? 100 : runState.progress;
      runState.stageLabel = code === 0 ? "Completed — Reports ready" : `Exited with code ${code}`;
      writeRunMeta(outDir, {
        id: runState.id,
        batchId: runState.batchId,
        mode: runState.mode,
        assay: runState.assay,
        sampleCount: runState.sampleCount,
        status: runState.status,
        stageLabel: runState.stageLabel,
        qcSummary: runState.qcSummary,
        startedAt: runState.startedAt,
        endedAt: runState.endedAt,
        duration: formatElapsed(runState.startedAt, runState.endedAt),
      });
      broadcast({ type: "run_update", run: serializeRun(runState) });
    }
  });

  return serializeRun(runState);
}

export function stopPipelineRun(runId, broadcast) {
  const r = activeRuns.get(runId);
  if (!r || !r.child) return false;
  r.status = "stopped";
  r.endedAt = Date.now();
  r.stageLabel = "Stopped by user (resumable with -resume)";
  if (r.outDir) {
    writeRunMeta(r.outDir, {
      id: r.id,
      batchId: r.batchId,
      mode: r.mode,
      assay: r.assay,
      sampleCount: r.sampleCount,
      status: r.status,
      stageLabel: r.stageLabel,
      qcSummary: r.qcSummary,
      startedAt: r.startedAt,
      endedAt: r.endedAt,
      duration: formatElapsed(r.startedAt, r.endedAt),
    });
  }
  r.child.kill("SIGINT");
  broadcast({ type: "run_update", run: serializeRun(r) });
  return true;
}

export function serializeRun(r) {
  const { child, ...safe } = r;
  return { ...safe, duration: formatElapsed(r.startedAt, r.endedAt) };
}
