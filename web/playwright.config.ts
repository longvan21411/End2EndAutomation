import { defineConfig } from "@playwright/test";
export default defineConfig({
    testDir: "./tests",
    timeout: 90000,
    expect: { timeout: 20000 },
    workers: 1,
    use: {
        baseURL: process.env.TEST_ORIGIN,
        launchOptions: { executablePath: process.env.CHROMIUM_PATH },
    },
});
