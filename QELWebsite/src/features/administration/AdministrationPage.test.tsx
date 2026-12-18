import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { renderAt } from "../../test/render";
import { AdministrationPage } from "./AdministrationPage";
import policy from "./policy-summary.json";
import { readinessItems } from "./readiness";

afterEach(() => {
  cleanup();
  localStorage.clear();
});
describe("public administration readiness", () => {
  it("collects every admin tool in one place", () => {
    renderAt("/workspace/administration", <AdministrationPage />);
    const tools = screen.getByRole("region", { name: "管理工具" });
    expect(
      within(tools).getByRole("link", { name: /儲存位置/ }),
    ).toHaveAttribute("href", "/workspace/administration/storage");
    expect(
      within(tools).getByRole("link", { name: /^校友卡片/ }),
    ).toHaveAttribute("href", "/workspace/administration/alumni");
    expect(
      within(tools).getByRole("link", { name: /成員與白名單/ }),
    ).toHaveAttribute("href", "/workspace/administration/members");
    expect(
      within(tools).getByRole("link", { name: /畢業轉校友/ }),
    ).toHaveAttribute("href", "/workspace/administration/graduation");
    expect(
      within(tools).getByRole("link", { name: /還原校友卡片/ }),
    ).toHaveAttribute("href", "/workspace/administration/alumni-restore");
    expect(within(tools).getAllByRole("link")).toHaveLength(5);
    // Not signed in as staff (tests): the tools say they are a local preview.
    expect(
      within(tools).getAllByText("本機預覽・登入工作人員後接上 NAS"),
    ).toHaveLength(4);
    expect(within(tools).getByText("本機預覽（尚未接上）")).toBeVisible();
  });
  it("states what is connected, labels limits honestly and offers no fake account actions", () => {
    renderAt("/workspace/administration", <AdministrationPage />);
    expect(
      screen.getByRole("heading", { level: 1, name: "管理功能" }),
    ).toBeVisible();
    expect(
      screen.getByText(
        /已接上 NAS.*公告寄信、從網站上傳論文、線上編輯網站內容與儲存位置尚未啟用/,
      ),
    ).toBeVisible();
    expect(screen.getByText("以下為席次上限，非目前人數")).toBeVisible();
    expect(screen.getByText("30")).toBeVisible();
    expect(screen.getByText("可交接工作人員")).toBeVisible();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(
      screen.queryByRole("button", { name: /建立帳號|交接席次|發布/ }),
    ).toBeNull();
    expect(policy.authenticationEnabled).toBe(true);
    expect(policy.cloudStorageEnabled).toBe(false);
    expect(screen.getByRole("link", { name: /準備論文稿件/ })).toHaveAttribute(
      "href",
      "/workspace/resources",
    );
  });
  it("filters the audited backlog and opens handover details", async () => {
    renderAt("/workspace/administration", <AdministrationPage />);
    const tasks = screen.getByRole("region", { name: "功能完成度" });
    const done = readinessItems.filter((i) => i.status === "done").length;
    expect(within(tasks).getByRole("status")).toHaveTextContent(
      `已完成 ${done}`,
    );
    expect(within(tasks).getAllByText("已完成")).toHaveLength(done);
    expect(within(tasks).getAllByRole("listitem")).toHaveLength(
      readinessItems.length,
    );
    const filter = within(tasks).getByRole("button", {
      name: "待服務串接",
    });
    await userEvent.click(filter);
    expect(filter).toHaveAttribute("aria-pressed", "true");
    expect(within(tasks).getAllByRole("listitem")).toHaveLength(
      readinessItems.filter((i) => i.kind === "service").length,
    );
    expect(within(tasks).queryByText("公開消息")).toBeNull();
    await userEvent.click(within(tasks).getByRole("button", { name: "全部" }));
    expect(within(tasks).getAllByRole("listitem")).toHaveLength(
      readinessItems.length,
    );
    const summary = screen.getByText("工作人員如何交接？");
    await userEvent.click(summary);
    expect(summary.closest("details")).toHaveAttribute("open");
  });
  it("uses English without changing inventory or implying a signed-in role", async () => {
    localStorage.setItem("qel-language", "en");
    renderAt("/workspace/administration", <AdministrationPage />);
    expect(
      screen.getByRole("heading", { name: "Membership rules" }),
    ).toBeVisible();
    expect(screen.getByText(/no private accounts/)).toBeVisible();
    const tasks = screen.getByRole("region", { name: "Feature status" });
    await userEvent.click(
      within(tasks).getByRole("button", {
        name: "Approved content",
      }),
    );
    expect(within(tasks).getAllByRole("listitem")).toHaveLength(
      readinessItems.filter((i) => i.kind === "content").length,
    );
    expect(screen.getByText("Permanent administrator")).toBeVisible();
    expect(
      screen.getByRole("link", { name: /Public bibliography/ }),
    ).toHaveAttribute("href", "/publications");
  });
});
