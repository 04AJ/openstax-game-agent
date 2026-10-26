import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, the FastAPI server runs on :8000 (uvicorn server.main:app).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
