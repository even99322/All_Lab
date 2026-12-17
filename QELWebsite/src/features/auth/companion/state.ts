export type CompanionFocus = "none" | "account" | "password";
export type AuthFeedback = "idle" | "waiting" | "success" | "failure";
export type CompanionState =
  | "entering"
  | "idle"
  | "account"
  | "password"
  | "private"
  | "waiting"
  | "success"
  | "failure"
  | "locked";

export interface CompanionSignals {
  focus: CompanionFocus;
  visiblePassword: boolean;
  feedback: AuthFeedback;
  /** device cool-down after repeated wrong attempts */
  locked?: boolean;
}

/** Derive the current pose from UI events. Privacy supersedes every other pose. */
export function resolveCompanionState(
  { focus, visiblePassword, feedback, locked }: CompanionSignals,
  entered: boolean,
): CompanionState {
  if (visiblePassword) return "private";
  if (locked) return "locked";
  if (feedback !== "idle") return feedback;
  if (!entered && focus === "none") return "entering";
  return focus === "none" ? "idle" : focus;
}
