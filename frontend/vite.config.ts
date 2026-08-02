import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "path";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  optimizeDeps: {
    // react-map-gl exposes its MapLibre build via a subpath package.json rather
    // than an `exports` map; pre-bundle it explicitly so the dev dep-optimizer
    // resolves it deterministically instead of dead-locking on first load.
    include: ["react-map-gl/maplibre", "maplibre-gl"],
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
