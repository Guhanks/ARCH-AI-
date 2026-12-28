import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const target = process.env.API_TARGET ?? "http://127.0.0.1:8000";

export default defineConfig({
  test: { include: ["src/**/*.test.ts"] },
  plugins: [react(), tailwindcss()],
  server: { port: 5173, proxy: { "/api": target, "/health": target } },
  build: { chunkSizeWarningLimit: 1200 },
});
