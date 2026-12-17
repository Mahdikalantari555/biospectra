import { defineConfig } from "vite";

const BACKEND = process.env.BIOSPECTRA_API ?? "http://127.0.0.1:8765";

export default defineConfig({
  server: {
    host: true, // reachable through the preview proxy (0.0.0.0)
    port: 5173,
    strictPort: true,
    allowedHosts: true,
    proxy: {
      // The browser only ever talks to this origin; /api is proxied to Python.
      "/api": { target: BACKEND, changeOrigin: true },
    },
  },
  preview: {
    host: true,
    port: 4173,
    strictPort: true,
    allowedHosts: true,
    proxy: {
      "/api": { target: BACKEND, changeOrigin: true },
    },
  },
});
