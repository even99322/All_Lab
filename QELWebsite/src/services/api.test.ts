import { afterEach, describe, expect, it, vi } from "vitest";
import { getHealth, HealthApiError } from "./api";

afterEach(() => vi.unstubAllGlobals());

describe("health API client", () => {
  it("returns a typed successful health payload", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          status: "ok",
          service: "qel-lab-academy",
          api_version: "v1",
        }),
      }),
    );

    await expect(getHealth()).resolves.toEqual({
      status: "ok",
      service: "qel-lab-academy",
      api_version: "v1",
    });
    expect(fetch).toHaveBeenCalledWith("/api/v1/health", {
      headers: { Accept: "application/json" },
      signal: undefined,
    });
  });

  it("rejects a non-success HTTP status without showing response details", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, status: 503 }),
    );
    await expect(getHealth()).rejects.toBeInstanceOf(HealthApiError);
  });

  it("rejects malformed payloads", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue({ ok: true, json: async () => ({ status: "ok" }) }),
    );
    await expect(getHealth()).rejects.toThrow("schema");
  });
});
