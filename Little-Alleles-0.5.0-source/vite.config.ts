import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ command }) => ({
  plugins: [
    react(),
    {
      name: "offline-production-policy",
      transformIndexHtml(html) {
        return html.replace(
          "<!-- CSP -->",
          command === "build"
            ? `<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'" />`
            : "",
        );
      },
    },
  ],
  base: "./",
  server: {
    port: 5173,
    strictPort: true,
    host: "127.0.0.1",
    watch: { ignored: ["**/release/**", "**/artifacts/**", "**/.cache/**"] },
  },
}));
