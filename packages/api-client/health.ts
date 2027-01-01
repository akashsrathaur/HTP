import type { PreviewHealth } from "../shared-types/health.ts";

export function parseHealth(value: unknown): PreviewHealth {
  if (
    typeof value !== "object" ||
    value === null ||
    !("mode" in value) ||
    value.mode !== "preview" ||
    !("status" in value) ||
    value.status !== "ok"
  ) {
    throw new Error("Unexpected preview response");
  }
  return { status: value.status, mode: value.mode };
}
