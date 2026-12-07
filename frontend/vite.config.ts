import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Templates are read from the backend's sample files (../app/samples), the single source of truth.
  server: { port: 5173, strictPort: true, fs: { allow: [".."] } },
});
