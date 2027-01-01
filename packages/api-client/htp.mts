// Generated sandbox v1 SDK. Supply a trusted asynchronous transport.
type Transport = (
  path: string,
  headers: Record<string, string>,
) => Promise<[number, Record<string, unknown>]>;
type Status = { environment: "sandbox"; version: "v1" };
type Usage = Status & { used: number; limit: number; profile?: string };
type Organization = Status & { profile: string };
export function sandbox(key: string, send: Transport) {
  if (typeof key !== "string" || !key.startsWith("htp_test_")) throw new Error("Sandbox credential required");
  async function read(path: string) {
    const [code, body] = await send(path, { Authorization: `Bearer ${key}` });
    if (code !== 200) throw new Error(`Request rejected (${code})`);
    if (body?.environment !== "sandbox" || body.version !== "v1") throw new Error("Invalid sandbox response");
    return body;
  }
  return {
    organization: () => read("/v1/organization") as Promise<Organization>,
    status: () => read("/v1/status") as Promise<Status>,
    usage: () => read("/v1/usage") as Promise<Usage>,
  };
}
