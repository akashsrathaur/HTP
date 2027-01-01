import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { setTimeout as delay } from "node:timers/promises";

const base = "http://127.0.0.1:8197";
const metro = spawn(
  process.execPath,
  ["node_modules/expo/bin/cli", "start", "--localhost", "--port", "8197"],
  {
    cwd: "apps/mobile",
    stdio: "inherit",
    env: { ...process.env, CI: "1", EXPO_NO_DOTENV: "1", EXPO_NO_TELEMETRY: "1" },
  },
);
try {
  for (let attempt = 0; attempt < 60; attempt++) {
    await delay(500);
    assert.equal(metro.exitCode, null);
    try {
      const response = await fetch(`${base}/status`, { signal: AbortSignal.timeout(3000) });
      assert.equal(await response.text(), "packager-status:running");
      break;
    } catch (error) {
      if (error.cause?.code !== "ECONNREFUSED" || attempt === 59) throw error;
    }
  }
  for (const platform of ["ios", "android"]) {
    const response = await fetch(base, {
      headers: { "expo-platform": platform },
      signal: AbortSignal.timeout(30000),
    });
    assert.ok(response.ok);
    const manifest = await response.json();
    const url = new URL(manifest.launchAsset.url);
    assert.ok([base, "http://localhost:8197"].includes(url.origin));
    assert.equal(url.searchParams.get("platform"), platform);
    assert.ok(url.pathname.endsWith(".bundle"));
    const bundle = await fetch(url, { redirect: "error", signal: AbortSignal.timeout(90000) });
    assert.ok(bundle.ok);
    const bytes = (await bundle.arrayBuffer()).byteLength;
    assert.ok(bytes > 10000);
    console.log(platform, bytes, "bytes");
  }
} finally {
  metro.kill();
}
