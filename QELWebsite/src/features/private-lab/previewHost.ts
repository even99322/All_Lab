/** Exact loopback names only. Host detection alone never enables preview in a build. */
export function isLoopbackHost(hostname: string) {
  return ["localhost", "127.0.0.1", "::1", "[::1]"].includes(hostname);
}
