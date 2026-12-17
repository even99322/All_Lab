import { afterEach, expect, it, vi } from "vitest";
import { cleanup, screen } from "@testing-library/react";
import { renderAt } from "../../test/render";
import { checkLabAccess } from "./access";
import { PrivateLabEntry } from "./PrivateLabEntry";
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});
it.each([401, 403, 500])("rejects server status %s", async (status) => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response("{}", { status })),
  );
  expect(await checkLabAccess(new AbortController().signal)).toBe(
    status === 401
      ? "unauthenticated"
      : status === 403
        ? "forbidden"
        : "unavailable",
  );
});
it.each([
  "<html>SPA fallback</html>",
  "{}",
  '{"authorized":true}',
  '{"schemaVersion":1,"authorized":true,"permission":"owner"}',
])("rejects incomplete or HTML response %s", async (body) => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(body, {
        headers: {
          "content-type": body[0] === "<" ? "text/html" : "application/json",
        },
      }),
    ),
  );
  expect(await checkLabAccess(new AbortController().signal)).toBe(
    "unavailable",
  );
});
it("requires the exact server capability and disables cached/redirected authorization", async () => {
  const fetcher = vi.fn().mockResolvedValue(
    new Response(
      JSON.stringify({
        schemaVersion: 1,
        authorized: true,
        permission: "interactive-lab:use",
      }),
      { headers: { "content-type": "application/json" } },
    ),
  );
  vi.stubGlobal("fetch", fetcher);
  expect(await checkLabAccess(new AbortController().signal)).toBe("authorized");
  expect(fetcher).toHaveBeenCalledWith(
    "/api/v1/interactive-lab/access",
    expect.objectContaining({
      cache: "no-store",
      credentials: "same-origin",
      redirect: "error",
    }),
  );
});
it("network failure stays closed", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  expect(await checkLabAccess(new AbortController().signal)).toBe(
    "unavailable",
  );
});
it("local owner flags and learned lessons do not bypass the server", async () => {
  localStorage.setItem("role", "owner");
  localStorage.setItem("authorized", "true");
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response("{}", { status: 401 })),
  );
  renderAt("/workspace/interactive-lab?role=owner", <PrivateLabEntry />);
  expect(await screen.findByText("需要授權成員身分")).toBeVisible();
  expect(screen.queryByText("When waves agree.")).not.toBeInTheDocument();
});
it("public build never mounts internal modules even with a successful capability response", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          schemaVersion: 1,
          authorized: true,
          permission: "interactive-lab:use",
        }),
        { headers: { "content-type": "application/json" } },
      ),
    ),
  );
  renderAt("/workspace/interactive-lab", <PrivateLabEntry />);
  expect(await screen.findByText(/此公開版本不包含內部互動內容/)).toBeVisible();
  expect(document.querySelector("#cpa-experience")).toBeNull();
});
