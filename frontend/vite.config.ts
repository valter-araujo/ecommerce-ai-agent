import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The screen talks only to the API (/api); in development Vite forwards it to FastAPI.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8000" },
    fs: { allow: [".", "../brand"] }, // logo and color tokens live in brand/ at the repo root
  },
});
