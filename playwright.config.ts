import "./e2e/network-guard.js";
import { defineConfig } from "@playwright/test";
import { tmpdir } from "node:os";
import { join } from "node:path";

process.env.UNDERCOVER_E2E_DB ??= join(
  tmpdir(),
  `undercover-e2e-${String(process.pid)}.sqlite3`,
);

export default defineConfig({
  testDir: "e2e",
  globalTeardown: "./e2e/teardown.ts",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:5173",
    launchOptions: {
      proxy: {
        server: "http://127.0.0.1:5188",
        bypass: "<-loopback>,127.0.0.1:8000,127.0.0.1:5173",
      },
      args: [
        "--disable-quic",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
      ],
    },
    serviceWorkers: "block",
  },
  webServer: [
    {
      command: "node --import ./e2e/network-guard.js ./e2e/network-proxy.js",
      url: "http://127.0.0.1:5188/health",
      reuseExistingServer: false,
    },
    {
      command: "uv run -m e2e.test_server",
      url: "http://127.0.0.1:8000/api/health",
      reuseExistingServer: false,
    },
    {
      command:
        "node --import ./e2e/network-guard.js ./node_modules/vite/bin/vite.js dashboard --host 127.0.0.1 --port 5173 --strictPort",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: false,
    },
  ],
});
