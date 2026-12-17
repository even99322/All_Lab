import {
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../../test/render";
import { ResearchResourcesPage } from "./ResearchResourcesPage";
import { DraftStorageError } from "./repository";
const mocks = vi.hoisted(() => ({
  inspect: vi.fn(),
  compress: vi.fn(),
  list: vi.fn(),
  save: vi.fn(),
}));
vi.mock("./pdf", () => ({
  inspectPdf: mocks.inspect,
  compressPdf: mocks.compress,
}));
vi.mock("./repository", async (importOriginal) => {
  const original = await importOriginal<typeof import("./repository")>();
  return {
    ...original,
    listDrafts: mocks.list,
    saveDraft: mocks.save,
    subscribeDrafts: () => () => {},
    hashPdf: async () => "a".repeat(64),
  };
});
beforeEach(() => {
  mocks.list.mockResolvedValue([]);
  mocks.save.mockResolvedValue(undefined);
  mocks.inspect.mockResolvedValue({
    pageCount: 1,
    titleCandidates: ["Extracted title"],
    titleSource: "cover",
    hasText: true,
    cover: null,
  });
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  localStorage.clear();
});
const page = () => renderAt("/workspace/resources", <ResearchResourcesPage />);
async function choose(
  file = new File(["%PDF-1.7 test"], "thesis.pdf", { type: "application/pdf" }),
) {
  fireEvent.change(screen.getByLabelText("選擇 PDF", { selector: "input" }), {
    target: { files: [file] },
  });
  await screen.findByText("已擷取題目，請確認");
}
describe("research archive UI", () => {
  it("shows honest empty shared storage, degree rules and no invented published paper", async () => {
    page();
    expect(
      screen.getByRole("heading", { name: "研究資源" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/目前 PDF 與資料只保存在此瀏覽器/),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByText("容量規則"));
    for (const value of [30, 35, 50, 55, 100]) {
      expect(screen.getByText(`≤ ${value} MB`)).toBeInTheDocument();
    }
    expect(screen.getByText("不另設壓縮結果上限")).toBeInTheDocument();
    expect(screen.getByText(/博士更高的原檔上限待訂/)).toBeVisible();
    expect(screen.queryByRole("link", { name: /閱讀 PDF/ })).toBeNull();
  });
  it("confirms editable title and real author/date before durable local success", async () => {
    page();
    await choose();
    await userEvent.click(screen.getByRole("button", { name: "確認論文資料" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("論文／專題題目"), {
      target: { value: "Corrected title" },
    });
    fireEvent.change(within(dialog).getByLabelText("作者姓名"), {
      target: { value: "測試作者" },
    });
    fireEvent.change(within(dialog).getByLabelText("完成日期或年度"), {
      target: { value: "2026-06" },
    });
    await userEvent.click(
      within(dialog).getByRole("button", { name: "儲存本機待上架稿" }),
    );
    await waitFor(() => expect(mocks.save).toHaveBeenCalledOnce());
    expect(mocks.save.mock.calls[0]?.[0]).toMatchObject({
      title: "Corrected title",
      author: "測試作者",
      date: "2026-06",
      titleSource: "manual",
      storageStatus: "local-pending",
      sharing: { visibility: "private", consentedAt: null },
    });
    expect(
      await screen.findByRole("heading", { name: "Corrected title" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/已儲存在此瀏覽器，尚未上傳/)).toBeInTheDocument();
  });
  it("does not confirm success when IndexedDB rejects a submission", async () => {
    mocks.save.mockRejectedValueOnce(
      new DraftStorageError("quota", "test storage quota"),
    );
    page();
    await choose();
    await userEvent.click(screen.getByRole("button", { name: "確認論文資料" }));
    fireEvent.change(screen.getByLabelText("作者姓名"), {
      target: { value: "作者" },
    });
    fireEvent.change(screen.getByLabelText("完成日期或年度"), {
      target: { value: "2026" },
    });
    await userEvent.click(
      screen.getByRole("button", { name: "儲存本機待上架稿" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "瀏覽器儲存空間不足",
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.queryByText(/已儲存在此瀏覽器，尚未上傳/)).toBeNull();
  });
  it("requires compression above threshold and blocks oversized compressed output", async () => {
    page();
    const file = new File(["%PDF"], "large.pdf", { type: "application/pdf" });
    Object.defineProperty(file, "size", { value: 36_000_000 });
    await choose(file);
    expect(screen.getByRole("button", { name: "確認論文資料" })).toBeDisabled();
    mocks.compress.mockResolvedValueOnce({
      file,
      report: {
        completed: true,
        originalBytes: file.size,
        outputBytes: file.size,
        imagesOptimized: 0,
        method: "structure",
      },
    });
    await userEvent.click(screen.getByRole("button", { name: "使用內建壓縮" }));
    expect(await screen.findByText(/處理後為 36.00 MB/)).toHaveTextContent(
      "35 MB",
    );
    expect(screen.getByRole("button", { name: "確認論文資料" })).toBeDisabled();
    expect(mocks.compress.mock.calls[0]?.[1]).toMatchObject({
      optimizeImages: false,
    });
  });
  it("uses manual title fallback and switches English labels without changing records", async () => {
    localStorage.setItem("qel-language", "en");
    mocks.inspect.mockResolvedValueOnce({
      pageCount: 1,
      titleCandidates: [],
      titleSource: "none",
      hasText: false,
      cover: null,
    });
    page();
    fireEvent.change(
      screen.getByLabelText("Choose a PDF", { selector: "input" }),
      { target: { files: [new File(["%PDF"], "scan.pdf")] } },
    );
    expect(
      await screen.findByText("Please enter the title"),
    ).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Confirm details" }),
    );
    expect(screen.getByLabelText("Thesis / project title")).toHaveValue("");
  });
  it("accepts a 100 MB doctoral PDF directly and rejects larger originals before reading", async () => {
    page();
    await userEvent.selectOptions(
      within(
        screen.getByRole("region", { name: "論文上傳準備區" }),
      ).getByLabelText("學位分類"),
      "doctorate",
    );
    const file = new File(["%PDF"], "doctoral.pdf", {
      type: "application/pdf",
    });
    Object.defineProperty(file, "size", { value: 100_000_000 });
    await choose(file);
    expect(screen.getByRole("button", { name: "確認論文資料" })).toBeEnabled();
    expect(mocks.compress).not.toHaveBeenCalled();
    mocks.inspect.mockClear();
    const larger = new File(["%PDF"], "larger.pdf", {
      type: "application/pdf",
    });
    Object.defineProperty(larger, "size", { value: 100_000_001 });
    fireEvent.change(screen.getByLabelText("選擇 PDF", { selector: "input" }), {
      target: { files: [larger] },
    });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "原檔超過本機處理上限 100 MB",
    );
    expect(mocks.inspect).not.toHaveBeenCalled();
  });
  it("requires an explicit author choice and keeps public consent separate from actual publication", async () => {
    page();
    await choose();
    await userEvent.click(screen.getByRole("button", { name: "確認論文資料" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("radio", { name: "不公開" })).toBeChecked();
    const pdfConsent = within(dialog).getByRole("checkbox", {
      name: "另外同意公開這一份 PDF 全文",
    });
    expect(pdfConsent).not.toBeChecked();
    expect(pdfConsent).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText("作者姓名"), {
      target: { value: "作者" },
    });
    fireEvent.change(within(dialog).getByLabelText("完成日期或年度"), {
      target: { value: "2026" },
    });
    await userEvent.click(
      within(dialog).getByRole("radio", { name: "我同意在來賓論文頁公開書目" }),
    );
    expect(pdfConsent).toBeEnabled();
    expect(pdfConsent).not.toBeChecked();
    await userEvent.click(pdfConsent);
    await userEvent.click(
      within(dialog).getByRole("button", { name: "儲存本機待上架稿" }),
    );
    await waitFor(() => expect(mocks.save).toHaveBeenCalledOnce());
    expect(mocks.save.mock.calls[0]?.[0].sharing).toMatchObject({
      visibility: "bibliography",
    });
    expect(mocks.save.mock.calls[0]?.[0].sharing.consentedAt).toMatch(/Z$/);
    expect(mocks.save.mock.calls[0]?.[0].sharing.pdfConsent).toMatchObject({
      allowed: true,
    });
    expect(await screen.findByText("書目意願：同意公開")).toBeVisible();
    expect(screen.getByText(/已儲存在此瀏覽器，尚未上傳/)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "公開設定" }));
    const settings = screen.getByRole("dialog");
    await userEvent.click(
      within(settings).getByRole("radio", { name: "不公開" }),
    );
    await userEvent.click(
      within(settings).getByRole("button", { name: "儲存公開設定" }),
    );
    await waitFor(() => expect(mocks.save).toHaveBeenCalledTimes(2));
    expect(mocks.save.mock.calls[1]?.[0].sharing).toEqual({
      visibility: "private",
      consentedAt: null,
    });
    expect(await screen.findByText("書目意願：不公開")).toBeVisible();
    expect(
      screen.getByRole("link", { name: /查看來賓 QEL 畢業論文書目/ }),
    ).toHaveAttribute("href", "/publications?source=theses");
  });
});
