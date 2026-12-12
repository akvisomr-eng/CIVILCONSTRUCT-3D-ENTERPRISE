import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The API runs on :8000. The client always calls relative "/api/..." URLs so it
// works both behind the Vite proxy in dev and served statically by FastAPI in prod.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    strictPort: true,
    // Allow the Arena live-preview host (https://<port>-<sandbox>.e2b.app).
    allowedHosts: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  preview: { host: "0.0.0.0", port: 4173, allowedHosts: true },
  build: { outDir: "dist", sourcemap: false },
});
