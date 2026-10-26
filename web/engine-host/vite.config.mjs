// Builds one generated engine's UI (core/sandbox/ui_build.py copies this folder, plus the
// engine's ui/*.tsx, into web/.engine-builds/<id>/ and sets ENGINE_UI_OUT).
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL(".", import.meta.url));

export default defineConfig({
  root,
  base: "./",
  logLevel: "error",
  plugins: [react()],
  build: {
    outDir: process.env.ENGINE_UI_OUT,
    emptyOutDir: true,
    modulePreload: false,
    chunkSizeWarningLimit: 2000,
  },
});
