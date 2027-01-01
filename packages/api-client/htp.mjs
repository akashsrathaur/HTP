// Generated sandbox v1 SDK. Supply a trusted asynchronous transport.
export function sandbox(key, send) {
  if (typeof key !== "string" || !key.startsWith("htp_test_")) throw new Error("Sandbox credential required");
  async function read(path) {
    const [code, body] = await send(path, { Authorization: `Bearer ${key}` });
    if (code !== 200) throw new Error(`Request rejected (${code})`);
    if (body?.environment !== "sandbox" || body.version !== "v1") throw new Error("Invalid sandbox response");
    return body;
  }
  return {
    organization: () => read("/v1/organization"),
    status: () => read("/v1/status"),
    usage: () => read("/v1/usage"),
  };
}
