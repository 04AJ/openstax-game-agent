const { contextBridge, ipcRenderer } = require("electron");
contextBridge.exposeInMainWorld("desktop", {
  exportJournal: (content) => ipcRenderer.invoke("export-journal", content),
  openTextbook: (url) => ipcRenderer.invoke("open-textbook", url),
});
