import { rolldown } from "../../web/node_modules/rolldown/dist/index.mjs";
const bundle = await rolldown({
    input: "tests/browser/Chat.tsx",
    resolve: { modules: ["web/node_modules", "node_modules"] },
    transform: {
        define: { "process.env.NODE_ENV": JSON.stringify("production") },
    },
});
await bundle.write({
    format: "iife",
    file: process.argv[2],
    sourcemap: true,
    sourcemapExcludeSources: true,
    sourcemapPathTransform: (source) =>
        source.endsWith("/Chat.tsx") ? "apps/Chat.tsx" : "dependency",
});
await bundle.close();
