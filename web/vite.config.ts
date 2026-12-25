import { defineConfig } from "vite";
export default defineConfig({
    base: "/ai/",
    server: { proxy: { "/api/ai-agent": "http://127.0.0.1:5000" } },
});
