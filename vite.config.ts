import { defineConfig, loadEnv } from "vite";
import tailwindcss from "@tailwindcss/vite";
import { tanstackStart } from "@tanstack/react-start/plugin/vite";
import react from "@vitejs/plugin-react";
import { nitro } from "nitro/vite";
import tsconfigPaths from "vite-tsconfig-paths";

export default defineConfig(({ command, mode }) => ({
  envPrefix: [],
  define: {
    "import.meta.env.VITE_API_BASE_URL": JSON.stringify(
      loadEnv(mode, process.cwd(), "VITE_API_BASE_URL")["VITE_API_BASE_URL"] ?? "",
    ),
  },
  plugins: [
    tsconfigPaths(),
    tailwindcss(),
    tanstackStart({ server: { entry: "server" } }),
    react(),
    command === "build" && nitro({ preset: process.env["VERCEL"] ? "vercel" : "node-server" }),
  ],
}));
