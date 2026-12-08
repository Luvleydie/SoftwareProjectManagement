import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const portOffset = Number(process.env.JURIDIA_DEV_PORT_OFFSET ?? 0);

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173 + portOffset,
    strictPort: true,
    proxy: { "/api": `http://127.0.0.1:${8000 + portOffset}` },
  },
});
