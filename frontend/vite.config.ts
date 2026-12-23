import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The page itself is served by the Python app (src/lumi/web/index.html); React fills the places marked
// with data-island. Built files go next to the page's own files under /static/react/.
export default defineConfig(({ command }) => ({
  plugins: [react()],
  base: command === "build" ? "/static/react/" : "/",
  server: { host: "127.0.0.1", port: 5173, strictPort: true, cors: true, origin: "http://127.0.0.1:5173" },
  build: {
    outDir: "../src/lumi/web/react",
    emptyOutDir: true,
    cssCodeSplit: false,
    rollupOptions: {
      input: "src/main.tsx",
      output: {
        entryFileNames: "islands.js",
        chunkFileNames: "chunks/[name]-[hash].js",
        assetFileNames: (asset) => (asset.names.some((name) => name.endsWith(".css")) ? "islands.css" : "assets/[name]-[hash][extname]"),
      },
    },
  },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test-setup.ts"], restoreMocks: true },
}));
