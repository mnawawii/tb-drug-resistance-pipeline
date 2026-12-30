const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("tbGuardDesktop", {
  isDesktop: true,
  pickFolder: () => ipcRenderer.invoke("tb-guard:pick-folder"),
  savePdf: (defaultName) => ipcRenderer.invoke("tb-guard:save-pdf", defaultName),
});
