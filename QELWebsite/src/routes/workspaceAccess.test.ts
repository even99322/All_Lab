import { describe, expect, it } from "vitest";
import { workspaceAllowed } from "./workspaceAccess";

const member = {
  username: "a",
  display_name: "A",
  owner: false,
  role: "member" as const,
};
const staff = { ...member, role: "staff" as const };
const owner = { ...member, owner: true, role: "owner" as const };
const alumni = { ...member, role: "alumni" as const };

describe("who may open a workspace page", () => {
  it("keeps staff tools for staff, the alumni editor for the alumni account", () => {
    expect(workspaceAllowed(member, "/workspace/administration")).toBe(false);
    expect(workspaceAllowed(member, "/workspace/administration/members")).toBe(
      false,
    );
    expect(workspaceAllowed(member, "/workspace/administration/alumni")).toBe(
      false,
    );
    expect(workspaceAllowed(member, "/workspace/settings")).toBe(true);
    expect(workspaceAllowed(staff, "/workspace/administration/members")).toBe(
      true,
    );
    expect(
      workspaceAllowed(owner, "/workspace/administration/alumni-restore"),
    ).toBe(true);
    expect(workspaceAllowed(alumni, "/workspace/administration/alumni")).toBe(
      true,
    );
    expect(
      workspaceAllowed(alumni, "/workspace/administration/alumni-restore"),
    ).toBe(false);
    expect(workspaceAllowed(alumni, "/workspace/administration")).toBe(false);
    expect(workspaceAllowed(alumni, "/workspace/settings")).toBe(false);
    expect(workspaceAllowed(alumni, "/workspace/academy")).toBe(true);
    // No account backend (local preview): unchanged.
    expect(workspaceAllowed(null, "/workspace/administration")).toBe(true);
  });
});
