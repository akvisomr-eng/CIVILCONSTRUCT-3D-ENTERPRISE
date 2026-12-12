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
  build: {
    outDir: "dist",
    sourcemap: false,
    // The 3D viewport pulls in three.js (~900 kB). It is imported lazily in
    // App.tsx, so Rollup emits it as a separate on-demand chunk and the app
    // shell stays at ~245 kB.
    //
    // Deliberately NO manualChunks here. Naming a "three" chunk makes it a
    // dependency of the entry, which causes Vite to emit
    // <link rel="modulepreload"> for it — i.e. it would be fetched on first
    // paint again, silently undoing the lazy import.
  },
});
