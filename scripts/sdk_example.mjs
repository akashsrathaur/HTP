import assert from "node:assert/strict";
import { createInterface } from "node:readline";

const { sandbox } = await import(process.argv[2]);
const input = createInterface({ input: process.stdin })[Symbol.asyncIterator]();
const key = (await input.next()).value;
const client = sandbox(key, async (path, headers) => {
  if (headers.Authorization !== `Bearer ${key}`) throw Error("Authorization missing");
  if (!["/v1/status", "/v1/usage", "/v1/organization"].includes(path)) throw Error("Unexpected path");
  process.stdout.write(`${path}\n`);
  return JSON.parse((await input.next()).value);
});
assert.equal((await client.status()).environment, "sandbox");
assert.equal((await client.usage()).used, 2);
await assert.rejects(client.organization(), /403/);
await assert.rejects(sandbox(key, async () => [200, { environment: "production", version: "v1" }]).status());
