// The only desktop features a game page can reach (see main.cjs). Everything else goes through the game SDK.
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("desktop", {
  saveFile: (name, content) => ipcRenderer.invoke("save-file", name, content),
});
