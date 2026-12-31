import { execFile, spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const execFileAsync = promisify(execFile);

export const IS_WIN = process.platform === "win32";
export const APP_HOME = path.join(os.homedir(), ".local", "share", "tb-guard");
export const BIN_DIR = path.join(APP_HOME, "bin");
export const PIPELINE_DIR = path.join(APP_HOME, "pipeline");
export const RUNS_DIR = path.join(APP_HOME, "runs");
export const KRAKEN2_DB_DIR = path.join(APP_HOME, "kraken2_db");
export const KRAKEN2_DB_URL = "https://genome-idx.s3.amazonaws.com/kraken/k2_standard_08gb_20240605.tar.gz";
export const REPO_URL = "https://github.com/mnawawii/tb-drug-resistance-pipeline.git";

// Parent repository root when running from tb-drug-resistance-pipeline/desktop-app
const PARENT_REPO = path.resolve(__dirname, "..", "..");

export function ensureAppDirs() {
  for (const dir of [APP_HOME, BIN_DIR, RUNS_DIR]) {
    fs.mkdirSync(dir, { recursive: true });
  }
}

/**
 * Converts a Windows path (e.g. C:\Users\Lab\data) to a WSL2 path (/mnt/c/Users/Lab/data).
 * Returns POSIX paths unchanged on Linux/macOS.
 */
export function toPosixOrWslPath(inputPath) {
  if (!IS_WIN || !inputPath) return inputPath;
  const normalized = inputPath.replace(/\\/g, "/");
  const match = normalized.match(/^([A-Za-z]):\/(.*)$/);
  if (match) {
    return `/mnt/${match[1].toLowerCase()}/${match[2]}`;
  }
  return normalized;
}

export function getActivePipelineDir() {
  if (fs.existsSync(path.join(PARENT_REPO, "main.nf"))) return PARENT_REPO;
  if (fs.existsSync(path.join(PIPELINE_DIR, "main.nf"))) return PIPELINE_DIR;
  return PIPELINE_DIR;
}

export function getAugmentedEnv() {
  const sep = IS_WIN ? ";" : ":";
  return {
    ...process.env,
    PATH: `${BIN_DIR}${sep}${process.env.PATH || ""}`,
  };
}

async function runCheck(cmd, args = ["--version"]) {
  try {
    const { stdout, stderr } = await execFileAsync(cmd, args, {
      env: getAugmentedEnv(),
      timeout: 6000,
    });
    const lines = (stdout || stderr || "")
      .replace(/\0/g, "")
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean);
    const versionLine = lines.find((l) => /version\s+\d/i.test(l));
    const out = versionLine || lines[0] || "OK";
    return { ok: true, detail: out };
  } catch (err) {
    return {
      ok: false,
      detail: err?.code === "ENOENT" ? "Not found" : (err?.message || "Inactive").split("\n")[0],
    };
  }
}

async function runWslCheck(bashCmd) {
  return runCheck("wsl", ["-e", "bash", "-lc", `export PATH="$HOME/.local/share/tb-guard/bin:$PATH"; ${bashCmd}`]);
}

export async function checkEnvironment() {
  ensureAppDirs();

  const wslInfo = IS_WIN ? await runCheck("wsl", ["--status"]) : { ok: true, detail: "Native POSIX" };

  const [dockerInfo, podmanInfo, javaInfo, nextflowInfo, pythonInfo] = await Promise.all([
    runCheck("docker", ["info", "--format", "{{.ServerVersion}}"]),
    IS_WIN ? Promise.resolve({ ok: false, detail: "N/A" }) : runCheck("podman", ["--version"]),
    IS_WIN && wslInfo.ok ? runWslCheck("java -version 2>&1 | head -n 1") : runCheck("java", ["-version"]),
    IS_WIN && wslInfo.ok ? runWslCheck("nextflow -version 2>&1 | head -n 1") : runCheck("nextflow", ["-version"]),
    runCheck(IS_WIN ? "python" : "python3", ["--version"]),
  ]);

  const containerRuntime = dockerInfo.ok
    ? { ok: true, engine: "docker", detail: `Docker ${dockerInfo.detail}` }
    : podmanInfo.ok
      ? { ok: true, engine: "podman", detail: podmanInfo.detail }
      : { ok: false, engine: null, detail: IS_WIN ? "Docker Desktop (WSL2) inactive" : "Docker / Podman inactive" };

  let containersReady = false;
  if (containerRuntime.ok) {
    try {
      const { stdout } = await execFileAsync(
        containerRuntime.engine,
        ["images", "--format", "{{.Repository}}:{{.Tag}}"],
        { env: getAugmentedEnv(), timeout: 6000 }
      );
      if (stdout && stdout.includes("tb-profiler")) {
        containersReady = true;
      }
    } catch {
      containersReady = false;
    }
  }

  const pipelineDir = getActivePipelineDir();
  const pipelineReady = fs.existsSync(path.join(pipelineDir, "main.nf"));
  const krakenDir = path.join(APP_HOME, "kraken2_db");
  const krakenReady = fs.existsSync(path.join(krakenDir, "hash.k2d"));

  const osLabel =
    process.platform === "linux"
      ? "Linux"
      : process.platform === "darwin"
        ? "macOS"
        : wslInfo.ok
          ? "Windows (WSL2)"
          : "Windows (WSL2 required)";

  return {
    os: {
      platform: process.platform,
      arch: process.arch,
      release: os.release(),
      label: osLabel,
      wsl: wslInfo,
    },
    container: containerRuntime,
    java: javaInfo,
    nextflow: nextflowInfo,
    python: pythonInfo,
    pipeline: { ok: pipelineReady, path: pipelineDir },
    biocontainers: { ok: containersReady, sizeHint: "~3.8 GB" },
    kraken2: { ok: krakenReady, path: krakenDir, sizeHint: "~8 GB (optional)" },
  };
}

/**
 * Installs Nextflow locally into ~/.local/share/tb-guard/bin/nextflow
 * and clones tb-drug-resistance-pipeline if missing.
 * On Windows, executes transparently inside WSL2.
 */
export function installNextflowAndPipeline(onLog, onDone) {
  ensureAppDirs();
  const targetBin = IS_WIN ? "$HOME/.local/share/tb-guard/bin" : BIN_DIR;
  const targetPipe = IS_WIN ? toPosixOrWslPath(PIPELINE_DIR) : PIPELINE_DIR;

  const script = [
    `set -e`,
    `mkdir -p "${targetBin}"`,
    `if [ ! -x "${targetBin}/nextflow" ] && ! command -v nextflow >/dev/null 2>&1; then`,
    `  echo "[1/2] Downloading Nextflow to ${targetBin}/nextflow ..."`,
    `  curl -sSL https://get.nextflow.io -o "${targetBin}/nextflow"`,
    `  chmod +x "${targetBin}/nextflow"`,
    `  "${targetBin}/nextflow" -version || true`,
    `else`,
    `  echo "[1/2] Nextflow is already available."`,
    `fi`,
    `if [ ! -f "${targetPipe}/main.nf" ]; then`,
    `  echo "[2/2] Cloning tb-drug-resistance-pipeline ..."`,
    `  git clone --depth 1 "${REPO_URL}" "${targetPipe}"`,
    `else`,
    `  echo "[2/2] Pipeline repository already exists at ${targetPipe}."`,
    `fi`,
    `echo "DONE: Nextflow & pipeline are ready."`,
  ].join("\n");

  const child = IS_WIN
    ? spawn("wsl", ["-e", "bash", "-lc", script], { env: getAugmentedEnv() })
    : spawn("bash", ["-c", script], { env: getAugmentedEnv() });

  child.stdout.on("data", (d) => onLog(d.toString()));
  child.stderr.on("data", (d) => onLog(d.toString()));
  child.on("error", (err) => onDone(false, `Failed to start setup: ${err.message}`));
  child.on("close", (code) => onDone(code === 0, code === 0 ? "Completed" : `Failed (exit ${code})`));
}

const BIOCONTAINER_IMAGES = [
  "quay.io/biocontainers/fastqc:0.13.0--hdfd78af_0",
  "quay.io/biocontainers/fastp:1.4.0--h43da1c4_0",
  "quay.io/biocontainers/kraken2:2.17.2--pl5321h3be2455_0",
  "quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0",
  "quay.io/biocontainers/iqtree:3.1.4--h8471819_0",
  "quay.io/biocontainers/multiqc:1.35--pyhdfd78af_2",
];

export function installKraken2Db(onLog, onDone) {
  ensureAppDirs();
  const targetDir = IS_WIN ? toPosixOrWslPath(KRAKEN2_DB_DIR) : KRAKEN2_DB_DIR;
  const script = [
    `set -e`,
    `mkdir -p "${targetDir}"`,
    `if [ -f "${targetDir}/hash.k2d" ]; then`,
    `  echo "Kraken2 Standard-8 database is already installed at ${targetDir}."`,
    `  exit 0`,
    `fi`,
    `echo "[1/2] Downloading Kraken2 Standard-8 DB (~8 GB) into ${targetDir} ..."`,
    `curl -L --progress-bar "${KRAKEN2_DB_URL}" -o "${targetDir}/k2_standard_08gb.tar.gz"`,
    `echo "[2/2] Extracting database archive ..."`,
    `tar -xzf "${targetDir}/k2_standard_08gb.tar.gz" -C "${targetDir}"`,
    `rm -f "${targetDir}/k2_standard_08gb.tar.gz"`,
    `echo "DONE: Kraken2 Standard-8 database is ready."`,
  ].join("\n");

  const child = IS_WIN
    ? spawn("wsl", ["-e", "bash", "-lc", script], { env: getAugmentedEnv() })
    : spawn("bash", ["-c", script], { env: getAugmentedEnv() });

  child.stdout.on("data", (d) => onLog(d.toString()));
  child.stderr.on("data", (d) => onLog(d.toString()));
  child.on("error", (err) => onDone(false, `Failed to start Kraken2 DB download: ${err.message}`));
  child.on("close", (code) => onDone(code === 0, code === 0 ? "Kraken2 DB ready" : `Failed (exit ${code})`));
}

export function pullBioContainers(engine = "docker", onLog, onDone) {
  let idx = 0;
  const pullNext = () => {
    if (idx >= BIOCONTAINER_IMAGES.length) {
      onDone(true, "All BioContainers ready");
      return;
    }
    const img = BIOCONTAINER_IMAGES[idx++];
    onLog(`[${idx}/${BIOCONTAINER_IMAGES.length}] Pulling ${img} ...`);
    const child = spawn(engine, ["pull", img], { env: getAugmentedEnv() });
    child.stdout.on("data", (d) => onLog(d.toString()));
    child.stderr.on("data", (d) => onLog(d.toString()));
    child.on("error", (err) => onDone(false, `Failed to run ${engine}: ${err.message}`));
    child.on("close", (code) => {
      if (code !== 0) onDone(false, `Pull failed for ${img} (exit ${code})`);
      else pullNext();
    });
  };
  pullNext();
}
