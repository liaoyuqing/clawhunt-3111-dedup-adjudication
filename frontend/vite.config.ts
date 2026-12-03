import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Test configuration lives in vitest.config.ts to keep the app build surface minimal.
export default defineConfig({
  plugins: [react()],
});
