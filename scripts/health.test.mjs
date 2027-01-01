import assert from "node:assert/strict";
import { test } from "node:test";
import { parseHealth } from "../packages/api-client/health.ts";

test("recognizes only development preview status and discards extra fields", () => {
  const expected = { status: "ok", mode: "preview" };
  assert.deepEqual(parseHealth({ ...expected, extra: true }), expected);
  for (const value of [
    null,
    {},
    false,
    { status: "ok", mode: "production" },
    { mode: "preview", status: "failed" },
  ]) {
    assert.throws(() => parseHealth(value));
  }
});
