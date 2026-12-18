import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { renderAt } from "../../test/render";
import { AlumniEditorPage } from "./AlumniEditorPage";
import {
  ALUMNI_KEY,
  MAX_VERSIONS,
  emptyFields,
  loadStore,
  saveCard,
  validate,
} from "./alumniCards";

afterEach(() => {
  cleanup();
  localStorage.clear();
});

describe("alumni card rules", () => {
  it("validates only the few alumni fields", () => {
    expect(validate(emptyFields())).toEqual([]);
    expect(validate({ ...emptyFields(), tag: "字".repeat(31) })).toContain(
      "tag",
    );
    expect(
      validate({ ...emptyFields(), graduatedYear: "1999" }, 2026),
    ).toContain("year");
    expect(
      validate({
        ...emptyFields(),
        links: [{ label: "x", url: "javascript:alert(1)" }],
      }),
    ).toContain("link");
    expect(
      validate({
        ...emptyFields(),
        links: [{ label: "Site", url: "https://example.org" }],
      }),
    ).toEqual([]);
  });
  it("keeps the previous version on every save, capped", () => {
    const base = emptyFields("/p.png");
    let store = {};
    for (let i = 0; i < MAX_VERSIONS + 3; i++)
      store = saveCard(store, "a", base, { ...base, tag: "v" + i }, `t${i}`);
    const entry = (store as ReturnType<typeof loadStore>)["a"]!;
    expect(entry.current.tag).toBe("v" + (MAX_VERSIONS + 2));
    expect(entry.versions).toHaveLength(MAX_VERSIONS);
    expect(entry.versions[0]!.fields.tag).toBe("v" + (MAX_VERSIONS + 1));
    expect(saveCard(store, "a", base, entry.current)).toBe(store);
  });
});

describe("alumni editor page", () => {
  it("shows the shared account scope and no staff-only controls", () => {
    renderAt("/workspace/administration/alumni", <AlumniEditorPage />);
    expect(screen.getByText(/ccuqel_alumnus/)).toBeVisible();
    expect(screen.getByText("可編輯：校友卡片")).toBeVisible();
    expect(screen.getByText(/只能瀏覽/)).toBeVisible();
    expect(
      screen.queryByRole("button", { name: /還原|刪除|建立帳號|發布/ }),
    ).toBeNull();
  });
  it("edits a card, saves locally and lists the kept version", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/administration/alumni", <AlumniEditorPage />);
    const list = screen.getByRole("region", { name: "校友名單" });
    await user.type(within(list).getByRole("searchbox"), "校友甲");
    await user.click(within(list).getByRole("button", { name: /校友甲/ }));
    const editor = screen.getByRole("region", { name: "校友甲" });
    expect(within(editor).queryByRole("textbox", { name: /姓名/ })).toBeNull();
    const save = within(editor).getByRole("button", { name: "儲存" });
    expect(save).toBeDisabled();
    await user.type(
      within(editor).getByRole("textbox", { name: /個性標註/ }),
      "射頻工程師",
    );
    await user.click(within(editor).getByRole("button", { name: /新增連結/ }));
    await user.type(
      within(editor).getByRole("textbox", { name: "連結 1 網址" }),
      "notaurl",
    );
    expect(save).toBeDisabled();
    expect(within(editor).getByRole("alert")).toHaveTextContent("https://");
    await user.clear(
      within(editor).getByRole("textbox", { name: "連結 1 網址" }),
    );
    await user.type(
      within(editor).getByRole("textbox", { name: "連結 1 網址" }),
      "https://example.org",
    );
    await user.click(save);
    expect(within(editor).getByRole("status")).toHaveTextContent("已儲存");
    expect(
      within(screen.getByRole("complementary", { name: "卡片預覽" })).getByText(
        "射頻工程師",
      ),
    ).toBeVisible();
    expect(screen.getByText("修改紀錄 (1)")).toBeInTheDocument();
    const stored = JSON.parse(localStorage.getItem(ALUMNI_KEY)!);
    const entry = Object.values(stored)[0] as ReturnType<
      typeof loadStore
    >[string];
    expect(entry.current.tag).toBe("射頻工程師");
    expect(entry.current.links).toEqual([
      { label: "", url: "https://example.org" },
    ]);
    expect(entry.versions).toHaveLength(1);
  });
});
