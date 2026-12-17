export type LabAccess =
  "authorized" | "unauthenticated" | "forbidden" | "unavailable";
/** Server response is necessary for routing, never sufficient to protect static assets. */
export async function checkLabAccess(signal: AbortSignal): Promise<LabAccess> {
  try {
    const response = await fetch("/api/v1/interactive-lab/access", {
      credentials: "same-origin",
      cache: "no-store",
      redirect: "error",
      signal,
    });
    if (response.status === 401) return "unauthenticated";
    if (response.status === 403) return "forbidden";
    if (
      !response.ok ||
      !response.headers.get("content-type")?.includes("application/json")
    )
      return "unavailable";
    const data: unknown = await response.json();
    if (
      typeof data === "object" &&
      data !== null &&
      "schemaVersion" in data &&
      data.schemaVersion === 1 &&
      "authorized" in data &&
      data.authorized === true &&
      "permission" in data &&
      data.permission === "interactive-lab:use"
    )
      return "authorized";
    return "unavailable";
  } catch {
    return "unavailable";
  }
}
