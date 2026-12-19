import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Relative base: the same build works at the site root and under /<repo>/ on GitHub Pages.
export default defineConfig({ base: "./", plugins: [react()] });
