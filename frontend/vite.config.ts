/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Backend manzili (dev). Frontend /api ga murojaat qiladi — Vite uni backendga uzatadi (proxy).
// Nega proxy, CORS emas: brauzer uchun frontend va API BITTA manzilda bo'ladi →
//   - refresh cookie (SameSite=strict, path=/api/v1/auth) muammosiz ishlaydi;
//   - serverda ham xuddi shunday bo'ladi (nginx: sayt + /api) — dev va prod bir xil.
const API_TARGET = process.env.VITE_API_TARGET ?? "http://127.0.0.1:8001";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": new URL("./src", import.meta.url).pathname } },
  server: {
    port: 5173,
    proxy: {
      "/api": { target: API_TARGET, changeOrigin: false },
      "/health": { target: API_TARGET },
    },
  },
  build: {
    sourcemap: false, // prod'da manba kodi ochiq ko'rinmasin
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
