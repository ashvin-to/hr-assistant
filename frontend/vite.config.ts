import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const backendTarget = process.env.VITE_DEV_PROXY_TARGET ?? "http://127.0.0.1:8000";

// Dev proxy keeps the browser same-origin with Vite (http://localhost:5173),
// which the backend's trusted-Origin allow-list already accepts, and avoids
// any permissive-CORS configuration.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": path.resolve(__dirname, "./src") },
  },
  server: {
    port: 5173,
    proxy: {
      "/auth": backendTarget,
      "/chat": backendTarget,
      "/health": backendTarget,
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
