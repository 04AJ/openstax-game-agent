import { createServer } from "vite";
import { spawn } from "node:child_process";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
process.env.electron_config_cache ??= fileURLToPath(
  new URL("../.cache/electron", import.meta.url),
);
const require = createRequire(import.meta.url);
const server = await createServer();
await server.listen();
const child = spawn(require("electron"), ["."], {
  stdio: "inherit",
  env: { ...process.env, VITE_DEV_SERVER_URL: "http://127.0.0.1:5173" },
});
child.on("exit", async (code) => {
  await server.close();
  process.exit(code ?? 0);
});
process.on("SIGINT", () => child.kill());
