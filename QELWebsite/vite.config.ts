import { defineConfig } from "vitest/config";
import { loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { labBuildPolicy } from "./config/labBuildPolicy.ts";

export default defineConfig(({ mode, command, isPreview }) => {
  const policy = labBuildPolicy({ mode, command, isPreview });
  const env = loadEnv(mode, process.cwd(), "VITE_");
  const proxyTarget = env.VITE_BACKEND_PROXY_TARGET || "http://127.0.0.1:8000";

  return {
    plugins: [react()],
    define: {
      __QEL_PRIVATE_LAB_BUILD__: JSON.stringify(policy.privateLab),
      __QEL_LOCAL_LAB_PREVIEW__: JSON.stringify(policy.localPreview),
      __QEL_SITE_REVIEW_BUILD__: JSON.stringify(policy.siteReview),
    },
    build: {
      outDir:
        mode === "review"
          ? "dist-review"
          : mode === "private"
            ? "dist-member"
            : "dist",
    },
    server: {
      host: "127.0.0.1",
      proxy: {
        "/api": {
          target: proxyTarget,
          changeOrigin: false,
        },
      },
    },
    preview: { host: "127.0.0.1" },
    test: {
      environment: "jsdom",
      setupFiles: "./src/test/setup.ts",
      restoreMocks: true,
      clearMocks: true,
    },
  };
});
