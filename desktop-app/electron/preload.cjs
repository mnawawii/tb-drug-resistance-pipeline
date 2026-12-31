const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("tbGuardDesktop", {
  isDesktop: true,
  pickFolder: () => ipcRenderer.invoke("tb-guard:pick-folder"),
  pickFile: (opts) => ipcRenderer.invoke("tb-guard:pick-file", opts),
  savePdf: (defaultName) => ipcRenderer.invoke("tb-guard:save-pdf", defaultName),
});
