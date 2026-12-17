/** Display clock only. Inputs name their units; this never integrates a physics state. */
export function advancePlayback(
  progress: number,
  deltaMilliseconds: number,
  speed: number,
  durationSeconds: number,
) {
  if (
    !Number.isFinite(progress) ||
    progress < 0 ||
    progress > 1 ||
    !Number.isFinite(deltaMilliseconds) ||
    deltaMilliseconds < 0 ||
    !Number.isFinite(speed) ||
    speed <= 0 ||
    !Number.isFinite(durationSeconds) ||
    durationSeconds <= 0
  )
    throw Error("Invalid visual clock parameters");
  return Math.min(
    1,
    progress +
      (Math.min(deltaMilliseconds / 1000, 0.1) * speed) / durationSeconds,
  );
}
