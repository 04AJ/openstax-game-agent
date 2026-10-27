import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { spawn } from "node:child_process";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import os from "node:os";

const root = fileURLToPath(new URL("../", import.meta.url));
const directory = path.resolve(
  root,
  "artifacts",
  `desktop-smoke-${Date.now()}`,
);
await fs.mkdir(directory, { recursive: true });
const manifest = JSON.parse(
  await fs.readFile(path.join(root, "package.json"), "utf8"),
);
const archive = path.join(
  root,
  "release",
  `Little-Alleles-${manifest.version}-Windows.zip`,
);
const tempRoot = await fs.realpath(os.tmpdir());
const extraction = await fs.mkdtemp(
  path.join(tempRoot, "little-alleles-smoke-"),
);
const psQuote = (value) => "'" + value.replaceAll("'", "''") + "'";
const execute = promisify(execFile);
try {
  await execute(
    "powershell.exe",
    [
      "-NoProfile",
      "-NonInteractive",
      "-Command",
      `Add-Type -AssemblyName System.IO.Compression.FileSystem\n[System.IO.Compression.ZipFile]::ExtractToDirectory(${psQuote(archive)}, ${psQuote(extraction)})`,
    ],
    { windowsHide: true },
  );
  const executable = path.join(
    extraction,
    "Little-Alleles-Windows",
    "Little Alleles.exe",
  );
  const env = { ...process.env, LITTLE_ALLELES_SMOKE_DIR: directory };
  delete env.ELECTRON_RUN_AS_NODE;
  delete env.VITE_DEV_SERVER_URL;
  const child = spawn(executable, ["--smoke-test"], {
    cwd: path.dirname(executable),
    env,
    windowsHide: true,
    stdio: "pipe",
  });
  let log = "";
  child.stdout.on("data", (chunk) => {
    log += chunk.toString();
  });
  child.stderr.on("data", (chunk) => {
    log += chunk.toString();
  });
  const timer = setTimeout(() => child.kill(), 22000);
  const code = await new Promise((resolve, reject) => {
    child.on("error", reject);
    child.on("exit", resolve);
  });
  clearTimeout(timer);
  await fs.writeFile(path.join(directory, "runtime.log"), log);
  const result = JSON.parse(
    await fs
      .readFile(path.join(directory, "result.json"), "utf8")
      .catch(() =>
        JSON.stringify({
          ok: false,
          error: "Desktop exited before producing a result",
          exitCode: code,
          runtimeLog: log,
        }),
      ),
  );
  console.log(JSON.stringify(result, null, 2));
  if (code !== 0 || !result.ok || !result.packaged) process.exitCode = 1;
} finally {
  const resolved = await fs.realpath(extraction);
  const relative = path.relative(tempRoot, resolved);
  if (!relative || relative.startsWith("..") || path.isAbsolute(relative))
    throw new Error(
      "Refusing to remove a temporary path outside the test directory.",
    );
  await fs.rm(resolved, { recursive: true, force: true });
}
