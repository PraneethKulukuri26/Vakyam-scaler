import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: false,
    // Listen on IPv4 and IPv6 (0.0.0.0 + ::). Without this Vite binds only to [::1] on Windows,
    // and tunnels such as ngrok that dial 127.0.0.1 get no / broken responses (ERR_NGROK_3004).
    host: true,
    // Allow sharing the dev server through ngrok tunnels (any *.ngrok-free.app / *.ngrok.app URL).
    allowedHosts: [".ngrok-free.app", ".ngrok.app", ".ngrok.io"],
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 4173,
    allowedHosts: [".ngrok-free.app", ".ngrok.app", ".ngrok.io"],
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
