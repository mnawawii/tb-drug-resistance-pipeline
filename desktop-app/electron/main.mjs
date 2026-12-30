import { app, BrowserWindow, dialog, ipcMain } from "electron";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { startServer } from "../server/index.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_DIST = path.join(__dirname, "..", "web", "dist");
const ICON_PATH = path.join(__dirname, "..", "build", "icon.png");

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
  const res = await dialog.showOpenDialog(mainWindow, {
    title: "Pilih Folder Berisi File FASTQ (.fastq.gz)",
    properties: ["openDirectory"],
  });
  return res.canceled ? null : res.filePaths[0] || null;
});

ipcMain.handle("tb-guard:save-pdf", async (_event, defaultName = "tb-guard-report.pdf") => {
  if (!mainWindow) return { saved: false };
  const { canceled, filePath } = await dialog.showSaveDialog(mainWindow, {
    title: "Simpan Laporan PDF (A4)",
    defaultPath: defaultName,
    filters: [{ name: "PDF Document", extensions: ["pdf"] }],
  });
  if (canceled || !filePath) return { saved: false };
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
