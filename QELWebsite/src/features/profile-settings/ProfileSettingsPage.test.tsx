import { afterEach, expect, it, vi } from "vitest";
import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ProfileSettingsPage from "./ProfileSettingsPage";
import { renderAt } from "../../test/render";
import { PROFILE_KEY, readProfile } from "./profile";
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.restoreAllMocks();
});
it.each(["en", "zh-TW"] as const)(
  "edits, previews, saves and reloads a profile in %s",
  async (locale) => {
    localStorage.setItem("qel-language", locale);
    const zh = locale === "zh-TW",
      u = userEvent.setup();
    const r = renderAt("/workspace/settings", <ProfileSettingsPage />);
    await u.type(
      screen.getByLabelText(zh ? "顯示姓名 *" : "Display name *"),
      "Draft Member",
    );
    await u.type(
      screen.getByRole("textbox", {
        name: zh ? "個人簡介" : "Short biography",
      }),
      "My local profile",
    );
    await u.type(
      screen.getByRole("textbox", { name: zh ? "聯絡信箱" : "Contact email" }),
      "member@example.org",
    );
    const preview = screen.getByRole("complementary", {
      name: zh ? "公開成員卡片預覽" : "Public member card preview",
    });
    expect(within(preview).queryByText("member@example.org")).toBeNull();
    await u.click(
      screen.getByRole("checkbox", {
        name: zh ? "顯示聯絡信箱" : "Show Contact email",
      }),
    );
    await u.click(
      within(preview).getByRole("button", {
        name: zh ? "查看Draft Member的簡介" : "Read Draft Member's profile",
      }),
    );
    expect(within(preview).getByText("member@example.org")).toBeVisible();
    await u.click(
      screen.getByRole("button", {
        name: zh ? "儲存本機草稿" : "Save local draft",
      }),
    );
    expect(readProfile().data.name).toBe("Draft Member");
    expect(screen.getByRole("status")).toBeVisible();
    r.unmount();
    renderAt("/workspace/settings", <ProfileSettingsPage />);
    expect(
      screen.getByLabelText(zh ? "顯示姓名 *" : "Display name *"),
    ).toHaveValue("Draft Member");
  },
);
it("restores a saved draft only after confirmation", async () => {
  localStorage.setItem("qel-language", "en");
  renderAt("/workspace/settings", <ProfileSettingsPage />);
  const u = userEvent.setup();
  await u.type(screen.getByLabelText("Display name *"), "Saved Name");
  await u.click(screen.getByRole("button", { name: "Save local draft" }));
  await u.type(screen.getByLabelText("Display name *"), " changed");
  await u.click(screen.getByRole("button", { name: "Restore saved" }));
  await u.click(
    within(screen.getByRole("dialog")).getByRole("button", { name: "Confirm" }),
  );
  expect(screen.getByLabelText("Display name *")).toHaveValue("Saved Name");
});
it("preserves corrupt storage and clears only the profile after explicit confirmation", async () => {
  localStorage.setItem("qel-language", "en");
  localStorage.setItem(PROFILE_KEY, "invalid");
  localStorage.setItem("qel-course-progress", "keep");
  renderAt("/workspace/settings", <ProfileSettingsPage />);
  expect(screen.getByRole("alert")).toHaveTextContent(
    "has not been overwritten",
  );
  expect(
    screen.getByRole("button", { name: "Save local draft" }),
  ).toBeDisabled();
  const u = userEvent.setup();
  await u.click(
    screen.getByRole("button", { name: "Clear this profile draft" }),
  );
  expect(localStorage.getItem(PROFILE_KEY)).toBe("invalid");
  await u.click(
    within(screen.getByRole("dialog")).getByRole("button", { name: "Confirm" }),
  );
  expect(localStorage.getItem(PROFILE_KEY)).toBeNull();
  expect(localStorage.getItem("qel-course-progress")).toBe("keep");
});
