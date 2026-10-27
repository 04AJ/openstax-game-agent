const {
  app,
  BrowserWindow,
  ipcMain,
  dialog,
  shell,
  Menu,
} = require("electron");
const path = require("node:path");
const fs = require("node:fs/promises");

const smokeDirectory = process.argv.includes("--smoke-test")
  ? process.env.LITTLE_ALLELES_SMOKE_DIR
  : null;
if (smokeDirectory) {
  app.setPath("userData", path.join(smokeDirectory, "user-data"));
  app.setPath("sessionData", path.join(smokeDirectory, "session-data"));
}
app.setName("Little Alleles");
app.setAppUserModelId("edu.littlealleles.game");
let smokeFinished = false;
async function finishSmoke(result) {
  if (!smokeDirectory || smokeFinished) return;
  smokeFinished = true;
  await fs.writeFile(
    path.join(smokeDirectory, "result.json"),
    JSON.stringify(result, null, 2),
  );
  app.exit(result.ok ? 0 : 1);
}
let mainWindow;
function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 1000,
    minWidth: 1050,
    minHeight: 760,
    title: "Little Alleles — The Meadow Lab",
    backgroundColor: "#f6f5ef",
    autoHideMenuBar: true,
    show: !smokeDirectory,
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });
  if (smokeDirectory) {
    mainWindow.webContents.once("did-finish-load", async () => {
      try {
        const result = await mainWindow.webContents
          .executeJavaScript(`new Promise((resolve, reject) => {
          const inspect = () => {
            const heading = document.querySelector('h1');
            if (!heading) return false;
            resolve({ heading: heading.textContent, title: document.title,
              bridge: Object.keys(window.desktop || {}), nodeRequire: typeof window.require,
              styleSheets: document.styleSheets.length, protocol: location.protocol,
              populationCards: document.querySelectorAll('.mouse-card').length });
            return true;
          };
          if (inspect()) return;
          const observer = new MutationObserver(() => { if (inspect()) observer.disconnect(); });
          observer.observe(document.body, { childList: true, subtree: true });
          setTimeout(() => { observer.disconnect(); reject(new Error('Renderer did not mount')); }, 8000);
        })`);
        const ok =
          result.heading === "The meadow is yours to explore." &&
          result.protocol === "file:" &&
          result.nodeRequire === "undefined" &&
          result.styleSheets > 0 &&
          result.populationCards === 2 &&
          result.bridge.includes("exportJournal") &&
          result.bridge.includes("openTextbook");
        await finishSmoke({
          ok,
          packaged: app.isPackaged,
          appPath: app.getAppPath(),
          electronVersion: process.versions.electron,
          ...result,
        });
      } catch (error) {
        await finishSmoke({ ok: false, error: String(error) });
      }
    });
    mainWindow.webContents.once(
      "did-fail-load",
      (_event, code, description) =>
        void finishSmoke({ ok: false, code, error: description }),
    );
    setTimeout(
      () => void finishSmoke({ ok: false, error: "Desktop startup timed out" }),
      15000,
    );
  }
  const devUrl = !app.isPackaged && process.env.VITE_DEV_SERVER_URL;
  if (devUrl) mainWindow.loadURL(devUrl);
  else mainWindow.loadFile(path.join(__dirname, "../dist/index.html"));
  mainWindow.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  mainWindow.webContents.on("will-navigate", (event, url) => {
    if (url !== mainWindow.webContents.getURL()) event.preventDefault();
  });
  Menu.setApplicationMenu(null);
}

app.whenReady().then(() => {
  ipcMain.handle("export-journal", async (event, content) => {
    if (
      event.sender !== mainWindow.webContents ||
      typeof content !== "string" ||
      content.length > 10_000_000
    )
      return false;
    const result = await dialog.showSaveDialog(mainWindow, {
      title: "Save your field journal",
      defaultPath: "little-alleles-journal.json",
      filters: [{ name: "Field journal (JSON)", extensions: ["json"] }],
    });
    if (result.canceled || !result.filePath) return false;
    await fs.writeFile(result.filePath, content, "utf8");
    return true;
  });
  ipcMain.handle("open-textbook", async (event, url) => {
    if (event.sender !== mainWindow.webContents || typeof url !== "string")
      return;
    const parsed = new URL(url);
    if (parsed.protocol === "https:" && parsed.hostname === "openstax.org")
      await shell.openExternal(url);
  });
  createWindow();
});
app.on("window-all-closed", () => app.quit());
