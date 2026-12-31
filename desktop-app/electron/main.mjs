import { app, BrowserWindow, dialog, ipcMain } from "electron";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { startServer } from "../server/index.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_DIST = path.join(__dirname, "..", "web", "dist");
const ICON_PATH = path.join(__dirname, "..", "build", "icon.png");
const PREFS_PATH = path.join(os.homedir(), ".local", "share", "tb-guard", "prefs.json");

function loadPrefs() {
  try {
    if (fs.existsSync(PREFS_PATH)) return JSON.parse(fs.readFileSync(PREFS_PATH, "utf8"));
  } catch {
    // ignore corrupt prefs
  }
  return {};
}

function savePrefs(patch) {
  try {
    const next = { ...loadPrefs(), ...patch };
    fs.mkdirSync(path.dirname(PREFS_PATH), { recursive: true });
    fs.writeFileSync(PREFS_PATH, JSON.stringify(next, null, 2));
  } catch {
    // ignore write errors
  }
}

let mainWindow = null;
let backendHandle = null;

async function createWindow() {
  backendHandle = await startServer(0, WEB_DIST);

  mainWindow = new BrowserWindow({
    width: 1380,
    height: 880,
    minWidth: 1080,
    minHeight: 700,
    title: "TB-Guard — Workbench Analisis Resistensi TB (WGS)",
    backgroundColor: "#FFFFFF",
    icon: fs.existsSync(ICON_PATH) ? ICON_PATH : undefined,
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  await mainWindow.loadURL(backendHandle.url);
  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

ipcMain.handle("tb-guard:pick-folder", async () => {
  if (!mainWindow) return null;
  const prefs = loadPrefs();
  const defaultPath = prefs.lastFolder && fs.existsSync(prefs.lastFolder) ? prefs.lastFolder : undefined;
  const res = await dialog.showOpenDialog(mainWindow, {
    title: "Select Folder",
    defaultPath,
    properties: ["openDirectory"],
  });
  if (res.canceled || !res.filePaths[0]) return null;
  const chosen = res.filePaths[0];
  savePrefs({ lastFolder: chosen });
  return chosen;
});

ipcMain.handle("tb-guard:pick-file", async (_event, opts = {}) => {
  if (!mainWindow) return null;
  const prefs = loadPrefs();
  const defaultPath = prefs.lastFileDir && fs.existsSync(prefs.lastFileDir) ? prefs.lastFileDir : prefs.lastFolder;
  const res = await dialog.showOpenDialog(mainWindow, {
    title: opts.title || "Select File",
    defaultPath: defaultPath && fs.existsSync(defaultPath) ? defaultPath : undefined,
    filters: Array.isArray(opts.filters) ? opts.filters : [{ name: "CSV / TSV Files", extensions: ["csv", "tsv", "txt"] }],
    properties: ["openFile"],
  });
  if (res.canceled || !res.filePaths[0]) return null;
  const chosen = res.filePaths[0];
  savePrefs({ lastFileDir: path.dirname(chosen) });
  return chosen;
});

ipcMain.handle("tb-guard:save-pdf", async (_event, defaultName = "tb-guard-report.pdf") => {
  if (!mainWindow) return { saved: false };
  const prefs = loadPrefs();
  const baseDir = prefs.lastSaveDir && fs.existsSync(prefs.lastSaveDir) ? prefs.lastSaveDir : undefined;
  const { canceled, filePath } = await dialog.showSaveDialog(mainWindow, {
    title: "Save A4 PDF Report",
    defaultPath: baseDir ? path.join(baseDir, defaultName) : defaultName,
    filters: [{ name: "PDF Document", extensions: ["pdf"] }],
  });
  if (canceled || !filePath) return { saved: false };
  savePrefs({ lastSaveDir: path.dirname(filePath) });
  const pdfBuffer = await mainWindow.webContents.printToPDF({
    pageSize: "A4",
    printBackground: true,
    margins: { top: 0, bottom: 0, left: 0, right: 0 },
  });
  fs.writeFileSync(filePath, pdfBuffer);
  return { saved: true, path: filePath };
});

app.whenReady().then(createWindow);

app.on("window-all-closed", () => {
  if (backendHandle?.server) backendHandle.server.close();
  if (process.platform !== "darwin") app.quit();
});

app.on("activate", () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow();
});
