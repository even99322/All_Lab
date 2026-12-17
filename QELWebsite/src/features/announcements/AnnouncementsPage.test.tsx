import { act, cleanup, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { IDBFactory } from "fake-indexeddb";
import { renderAt } from "../../test/render";
import { announcementRepository } from "./repository";
import { newAnnouncement, type Announcement } from "./model";
beforeEach(() => {
  vi.stubGlobal("indexedDB", new IDBFactory());
  localStorage.clear();
});
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
const row = (
  id: string,
  audience: Announcement["audience"],
  status: Announcement["status"] = "published",
): Announcement => ({
  ...newAnnouncement(),
  id,
  title: { en: id, "zh-TW": id },
  body: { en: "Content " + id, "zh-TW": "內容 " + id },
  audience,
  status,
});
async function seed() {
  let s = await announcementRepository.save(row("internal-one", "internal"), 0);
  s = await announcementRepository.save(
    row("public-one", "public"),
    s.revision,
  );
  await announcementRepository.save(
    row("public-draft", "public", "draft"),
    s.revision,
  );
}
it("shows both scopes in workspace, with real search and audience filters", async () => {
  await seed();
  renderAt("/workspace/announcements");
  await screen.findByRole("heading", { name: "internal-one" });
  expect(screen.getAllByRole("article")).toHaveLength(3);
  const filters = screen.getByRole("group", { name: "公告範圍篩選" });
  const user = userEvent.setup();
  await user.click(within(filters).getByRole("button", { name: "對外公開" }));
  expect(screen.getAllByRole("article")).toHaveLength(2);
  expect(
    screen.queryByRole("heading", { name: "internal-one" }),
  ).not.toBeInTheDocument();
  await user.click(within(filters).getByRole("button", { name: "實驗室內部" }));
  expect(screen.getAllByRole("article")).toHaveLength(1);
  await user.type(
    screen.getByRole("searchbox", { name: "搜尋公告" }),
    "not found",
  );
  expect(screen.getByText("沒有符合條件的公告")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "清除篩選" }));
  expect(screen.getAllByRole("article")).toHaveLength(3);
});
it("creates a real entered announcement; no sample is seeded and save updates guest news", async () => {
  renderAt("/workspace/announcements");
  const user = userEvent.setup();
  await screen.findByText("尚無公告");
  await user.click(screen.getByRole("button", { name: "新增公告" }));
  const dialog = screen.getByRole("dialog");
  await user.type(within(dialog).getByLabelText("標題 *"), "新的活動");
  await user.type(within(dialog).getByLabelText("公告內容 *"), "活動說明");
  await user.click(within(dialog).getByRole("radio", { name: "對外公開" }));
  await user.selectOptions(
    within(dialog).getByLabelText("發布狀態"),
    "published",
  );
  await user.click(
    within(dialog).getByRole("button", { name: "儲存並更新來賓預覽" }),
  );
  await waitFor(() =>
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
  );
  await user.click(screen.getByRole("link", { name: "預覽來賓消息" }));
  await screen.findByRole("heading", { name: "新的活動", level: 1 });
  expect(screen.getAllByText("活動說明").length).toBeGreaterThan(0);
  expect(screen.getByText(/本機公告預覽/)).toBeVisible();
  await waitFor(() => expect(document.title).toBe("新的活動 | QEL"));
});
it("guest index and deep links never read workspace records or show drafts/internal content", async () => {
  await seed();
  const spy = vi.spyOn(announcementRepository, "read");
  const mounted = renderAt("/news");
  await screen.findByRole("heading", { name: "public-one" });
  expect(screen.queryByText("internal-one")).not.toBeInTheDocument();
  expect(screen.queryByText("public-draft")).not.toBeInTheDocument();
  expect(spy.mock.calls.every(([scope]) => scope === "public")).toBe(true);
  mounted.unmount();
  renderAt("/news/lab-internal-one");
  await screen.findByRole("heading", { name: "目前無法顯示此文章" });
  expect(screen.queryByText("內容 internal-one")).not.toBeInTheDocument();
});
it("withdraws a public article, body and article metadata from an already-open guest view", async () => {
  const a = row("changing", "public");
  await announcementRepository.save(a, 0);
  renderAt("/news/lab-changing");
  await screen.findByRole("heading", { name: "changing", level: 1 });
  await waitFor(() => expect(document.title).toBe("changing | QEL"));
  await act(async () => {
    await announcementRepository.save({ ...a, audience: "internal" }, 1);
  });
  await screen.findByRole("heading", { name: "目前無法顯示此文章" });
  await waitFor(() => expect(document.title).toBe("目前無法顯示此文章 | QEL"));
  expect(screen.queryByText("內容 changing")).not.toBeInTheDocument();
  expect(document.querySelector('meta[property="og:type"]')).toHaveAttribute(
    "content",
    "website",
  );
});
it("changes the same workspace announcement between public/internal without duplicating it", async () => {
  await announcementRepository.save(row("same-id", "public"), 0);
  renderAt("/workspace/announcements");
  const user = userEvent.setup();
  await user.click(
    await screen.findByRole("button", { name: "編輯公告: same-id" }),
  );
  const dialog = screen.getByRole("dialog");
  await user.click(within(dialog).getByRole("radio", { name: "實驗室內部" }));
  await user.click(within(dialog).getByRole("button", { name: "儲存公告" }));
  await waitFor(() =>
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
  );
  expect(screen.getAllByRole("article")).toHaveLength(1);
  expect((await announcementRepository.read("public")).items).toHaveLength(0);
});
it("requires discard confirmation on Escape and preserves unsaved input when continuing", async () => {
  renderAt("/workspace/announcements");
  await screen.findByText("尚無公告");
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "新增公告" }));
  await user.type(screen.getByLabelText("標題 *"), "未儲存");
  await user.keyboard("{Escape}");
  expect(
    screen.getByRole("dialog", { name: "放棄尚未儲存的變更？" }),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "繼續編輯" }));
  expect(screen.getByLabelText("標題 *")).toHaveValue("未儲存");
  await user.keyboard("{Escape}");
  await user.click(screen.getByRole("button", { name: "放棄變更" }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect((await announcementRepository.read("workspace")).items).toEqual([]);
});
it("keeps edits after invalid input or storage failure, without pretending they were saved", async () => {
  renderAt("/workspace/announcements");
  await screen.findByText("尚無公告");
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "新增公告" }));
  await user.click(screen.getByRole("button", { name: "儲存公告" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("請完整填寫");
  await user.type(screen.getByLabelText("標題 *"), "保留編輯");
  await user.type(screen.getByLabelText("公告內容 *"), "內容");
  vi.spyOn(announcementRepository, "save").mockRejectedValueOnce(
    new DOMException("Full", "QuotaExceededError"),
  );
  await user.click(screen.getByRole("button", { name: "儲存公告" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("尚未儲存成功");
  expect(screen.getByLabelText("標題 *")).toHaveValue("保留編輯");
  expect((await announcementRepository.read("workspace")).items).toEqual([]);
});
it("supports English and native Enter-to-submit without a custom key trap", async () => {
  localStorage.setItem("qel-language", "en");
  await announcementRepository.save(row("english", "internal"), 0);
  renderAt("/workspace/announcements");
  const user = userEvent.setup();
  await user.click(
    await screen.findByRole("button", { name: "Edit announcement: english" }),
  );
  const title = screen.getByLabelText("Title *");
  await user.clear(title);
  await user.type(title, "Edited with Enter{Enter}");
  await waitFor(() =>
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
  );
  expect(
    (await announcementRepository.read("workspace")).items[0]?.title.en,
  ).toBe("Edited with Enter");
});
