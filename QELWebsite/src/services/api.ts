export interface HealthResponse {
  status: "ok";
  service: "qel-lab-academy";
  api_version: "v1";
}

export class HealthApiError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "HealthApiError";
  }
}

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "/api/v1"
).replace(/\/$/, "");

function isHealthResponse(value: unknown): value is HealthResponse {
  if (typeof value !== "object" || value === null) return false;
  const response = value as Record<string, unknown>;
  return (
    response.status === "ok" &&
    response.service === "qel-lab-academy" &&
    response.api_version === "v1"
  );
}

export async function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/health`, {
      headers: { Accept: "application/json" },
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError")
      throw error;
    throw new HealthApiError("The API request failed.");
  }

  if (!response.ok)
    throw new HealthApiError("The API returned an unsuccessful response.");

  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new HealthApiError("The API response was not valid JSON.");
  }

  if (!isHealthResponse(payload))
    throw new HealthApiError("The API response did not match its schema.");
  return payload;
}
