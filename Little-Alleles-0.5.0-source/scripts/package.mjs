import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";
import { execFile } from "node:child_process";
import { promisify } from "node:util";

const root = fileURLToPath(new URL("../", import.meta.url));
const require = createRequire(import.meta.url);
const execute = promisify(execFile);
const manifest = JSON.parse(
  await fs.readFile(path.join(root, "package.json"), "utf8"),
);
function workspacePath(relative) {
  const target = path.resolve(root, relative);
  const rel = path.relative(root, target);
  if (rel.startsWith("..") || path.isAbsolute(rel))
    throw new Error("Packaging target must stay inside this project.");
  return target;
}
if (process.platform !== "win32" || process.arch !== "x64")
  throw new Error("This packaging script currently targets Windows x64.");
const output = workspacePath("release/Little-Alleles-Windows");
const archive = workspacePath(
  `release/Little-Alleles-${manifest.version}-Windows.zip`,
);
process.env.electron_config_cache ??= workspacePath(".cache/electron");
const runtime = path.dirname(require("electron"));
await fs.access(path.join(root, "dist/index.html"));
await fs.mkdir(output, { recursive: true });
await fs.cp(runtime, output, {
  recursive: true,
  filter: (source) =>
    path.resolve(source) !== path.join(runtime, "electron.exe"),
});
await fs.copyFile(
  path.join(runtime, "electron.exe"),
  workspacePath("release/Little-Alleles-Windows/Little Alleles.exe"),
);
const appDirectory = workspacePath(
  "release/Little-Alleles-Windows/resources/app",
);
await fs.mkdir(appDirectory, { recursive: true });
await fs.cp(path.join(root, "dist"), path.join(appDirectory, "dist"), {
  recursive: true,
});
await fs.cp(path.join(root, "electron"), path.join(appDirectory, "electron"), {
  recursive: true,
});
await fs.writeFile(
  path.join(appDirectory, "package.json"),
  JSON.stringify(
    {
      name: manifest.name,
      productName: "Little Alleles",
      version: manifest.version,
      description: manifest.description,
      main: "electron/main.cjs",
    },
    null,
    2,
  ),
);
await fs.writeFile(
  path.join(output, "START-HERE.txt"),
  `Little Alleles ${manifest.version} — Windows x64 prototype\r\n\r\nDouble-click Little Alleles.exe. Keep all files in this folder together.\r\nIf using the ZIP, extract it first. No Node.js, npm, installation, or internet connection is required to play.\r\nProgress saves on this device. Export a field journal from inside the app to share your results.\r\nTextbook links require an internet connection.\r\n\r\nThis is a classroom prototype. The complete play-session timing still needs student playtesting.\r\n`,
);
for (const dependency of ["react", "react-dom"]) {
  await fs.copyFile(
    path.join(root, "node_modules", dependency, "LICENSE"),
    path.join(output, `LICENSE-${dependency}.txt`),
  );
}
console.log(`Windows application: ${path.join(output, "Little Alleles.exe")}`);
if (!process.argv.includes("--dir")) {
  const psQuote = (value) => "'" + value.replaceAll("'", "''") + "'";
  await fs.unlink(archive).catch((error) => {
    if (error.code !== "ENOENT") throw error;
  });
  await execute(
    "powershell.exe",
    [
      "-NoProfile",
      "-NonInteractive",
      "-Command",
      `Add-Type -AssemblyName System.IO.Compression.FileSystem\n[System.IO.Compression.ZipFile]::CreateFromDirectory(${psQuote(output)}, ${psQuote(archive)}, [System.IO.Compression.CompressionLevel]::Optimal, $true)`,
    ],
    { windowsHide: true, maxBuffer: 1024 * 1024 },
  );
  console.log(`Shareable ZIP: ${archive}`);
}
