import { isStaff, type SessionUser } from "../features/auth/session";
import { routePaths } from "./routeDefinitions";

/**
 * Who may open a workspace page (checked again by the NAS gateway for every change):
 * staff → everything; members → all but the staff tools; the shared alumni
 * account → browse, plus the alumni card editor only.
 */
export function workspaceAllowed(
  user: SessionUser | null | undefined,
  path: string,
): boolean {
  if (!user) return true;
  const under = (base: string) => path === base || path.startsWith(base + "/");
  if (under(routePaths.workspaceAlumni))
    return user.role === "alumni" || isStaff(user);
  if (under(routePaths.workspaceAdministration)) return isStaff(user);
  if (user.role === "alumni" && under(routePaths.workspaceSettings))
    return false;
  return true;
}
