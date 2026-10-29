// Electron wrapper for a generated game (platform "desktop").
// Copied unchanged into games/<id>/desktop/ by game-builder; validate-pack checks the copy.
// It starts the pipeline's local server, which serves the game and backs the game SDK,
// then shows the game in a window. The game files are the same as for the web platform.

const { app, BrowserWindow, dialog, ipcMain, shell } = require("electron");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");

const GAME_DIR = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(GAME_DIR, "..", "..");
const GAME = JSON.parse(fs.readFileSync(path.join(GAME_DIR, "game.json"), "utf8"));
const PORT = Number(process.env.GAME_PORT || 8765);
const PYTHON = process.env.GAME_PYTHON || (process.platform === "win32" ? "python" : "python3");
const URL = `http://127.0.0.1:${PORT}/games/${GAME.id}/${GAME.entry}`;

let server = null;

function startServer() {
  server = spawn(PYTHON, ["-m", "uvicorn", "server.main:app", "--port", String(PORT)], {
    cwd: REPO_ROOT,
    stdio: "ignore",
    windowsHide: true,
  });
  server.on("error", (error) => {
    dialog.showErrorBox("Could not start the game server", `${PYTHON}: ${error.message}`);
    app.quit();
  });
}

function waitForServer(tries = 50) {
  return new Promise((resolve, reject) => {
    const attempt = (left) => {
      http
        .get(URL, (response) => {
          response.resume();
          resolve();
        })
        .on("error", () => (left > 0 ? setTimeout(() => attempt(left - 1), 200) : reject(new Error(`no server at ${URL}`))));
    };
    attempt(tries);
  });
}

async function createWindow() {
  const window = new BrowserWindow({
    width: 1100,
    height: 800,
    title: GAME.title,
    webPreferences: { preload: path.join(__dirname, "preload.cjs"), contextIsolation: true, sandbox: true, nodeIntegration: false },
  });
  window.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url); // textbook links open in the student's browser
    return { action: "deny" };
  });
  await window.loadURL(URL);
}

ipcMain.handle("save-file", async (_event, name, content) => {
  const result = await dialog.showSaveDialog({ defaultPath: name });
  if (result.canceled || !result.filePath) return false;
  fs.writeFileSync(result.filePath, content, "utf8");
  return true;
});

app.whenReady().then(async () => {
  startServer();
  try {
    await waitForServer();
    await createWindow();
  } catch (error) {
    dialog.showErrorBox("The game could not start", error.message);
    app.quit();
  }
});

app.on("window-all-closed", () => app.quit());
app.on("quit", () => server?.kill());
