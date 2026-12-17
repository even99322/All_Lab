import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { IDBFactory } from "fake-indexeddb";
import { webcrypto } from "node:crypto";
import { File as NodeFile, Blob as NodeBlob } from "node:buffer";
import { renderAt } from "../../test/render";
import AcademyPage from "./AcademyPage";
import WorkstationPage from "./WorkstationPage";
import { RichEditor, MarkdownBody, ArticleBody } from "./editor";
import { FilePreview } from "./files";
import { PrototypeProvider } from "./PrototypeProvider";
import { IndexedPrototypeRepository } from "./repository";
let repo: IndexedPrototypeRepository;
const create = vi.fn(),
  revoke = vi.fn();
beforeEach(() => {
  vi.stubGlobal("indexedDB", new IDBFactory());
  vi.stubGlobal("crypto", webcrypto);
  vi.stubGlobal("File", NodeFile);
  vi.stubGlobal("Blob", NodeBlob);
  const BaseURL = URL;
  class TestURL extends BaseURL {
    static createObjectURL = create.mockImplementation(
      () => "blob:p1-" + create.mock.calls.length,
    );
    static revokeObjectURL = revoke;
  }
  vi.stubGlobal("URL", TestURL);
  localStorage.clear();
  repo = new IndexedPrototypeRepository("ui-fixture", false);
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  create.mockClear();
  revoke.mockClear();
  localStorage.clear();
});
it.each(["en", "zh-TW"] as const)(
  "renders the local Academy disclosure and combinable category/search filters: %s",
  async (locale) => {
    localStorage.setItem("qel-language", locale);
    renderAt("/workspace/academy", <AcademyPage />);
    expect(
      await screen.findByRole("link", { name: "VNA Calibration SOP" }),
    ).toBeVisible();
    expect(screen.getByText(/LOCAL PROTOTYPE/)).toBeVisible();
    fireEvent.change(screen.getByRole("searchbox"), {
      target: { value: "YIG" },
    });
    await waitFor(() =>
      expect(document.querySelectorAll(".wp-resource-row")).toHaveLength(1),
    );
    expect(
      screen.getByRole("link", { name: "YIG / Cavity Magnonics" }),
    ).toBeVisible();
    fireEvent.change(
      screen.getByRole("combobox", {
        name: locale === "en" ? "Category" : "分類",
      }),
      { target: { value: "software" } },
    );
    expect(
      await screen.findByText(
        locale === "en" ? "No matching resources" : "沒有符合的資源",
      ),
    ).toBeVisible();
  },
);
it("uses real favorite state in the Academy list and reader", async () => {
  localStorage.setItem("qel-language", "en");
  renderAt("/workspace/academy", <AcademyPage />);
  const favorite = await screen.findByRole("button", {
    name: "Favorite VNA Calibration SOP",
  });
  await userEvent.click(favorite);
  await waitFor(() => expect(favorite).toHaveAttribute("aria-pressed", "true"));
  await userEvent.click(screen.getByRole("button", { name: "Favorites" }));
  expect(
    screen.getByRole("link", { name: "VNA Calibration SOP" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("link", { name: "HFSS Simulation Tutorial" }),
  ).toBeNull();
});
it("creates a real local project through the existing Workstation route", async () => {
  localStorage.setItem("qel-language", "en");
  renderAt("/workspace/workstations", <WorkstationPage />);
  await screen.findByRole("button", {
    name: "Open project Giant Spin Ensemble",
  });
  await userEvent.click(screen.getByRole("button", { name: "Create project" }));
  const dialog = screen.getByRole("dialog");
  await userEvent.type(
    within(dialog).getByLabelText("Project name", { exact: true }),
    "A real prototype project",
  );
  await userEvent.click(
    within(dialog).getByRole("button", { name: "Save project" }),
  );
  expect(
    await screen.findByRole("heading", {
      level: 1,
      name: "A real prototype project",
    }),
  ).toBeVisible();
  expect(
    screen.getByRole("navigation", { name: "Project sections" }),
  ).toBeVisible();
  expect(
    screen.getByText(/not grant access to real laboratory data/),
  ).toBeVisible();
});
it("renders Markdown and LaTeX safely without executing HTML or unsafe links", async () => {
  localStorage.setItem("qel-language", "en");
  renderAt(
    "/workspace/workstations",
    <PrototypeProvider repository={repo}>
      <MarkdownBody
        value={
          "# Method\n\n<script>window.hacked=true</script>\n\n[bad](javascript:alert(1))\n\n$$g=0$$"
        }
      />
    </PrototypeProvider>,
  );
  expect(screen.getByRole("heading", { name: "Method" })).toBeVisible();
  expect(document.querySelector("script")).toBeNull();
  expect(document.querySelector('a[href^="javascript:"]')).toBeNull();
  expect(document.querySelector(".katex")).not.toBeNull();
});
it("renders the real article math extension without permitting trusted HTML links", async () => {
  renderAt(
    "/workspace/academy",
    <PrototypeProvider repository={repo}>
      <ArticleBody
        doc={{
          type: "doc",
          content: [
            {
              type: "paragraph",
              content: [{ type: "text", text: "A method" }],
            },
            {
              type: "blockMath",
              attrs: { latex: "\\href{javascript:alert(1)}{bad}" },
            },
          ],
        }}
        fileIds={[]}
      />
    </PrototypeProvider>,
  );
  await screen.findByText("A method");
  expect(document.querySelector('a[href^="javascript:"]')).toBeNull();
});
it("previews actual CSV cells as text and releases its object URL on unmount", async () => {
  localStorage.setItem("qel-language", "en");
  const id = await repo.addFile(
    new File(["name,value\nDemo,=1+1\n<script>,unexecuted"], "local.csv"),
    { category: "physics", tags: [], author: "Local", description: "" },
  );
  const file = (await repo.load()).files[0]!;
  const result = renderAt(
    "/workspace/academy",
    <PrototypeProvider repository={repo}>
      <FilePreview file={file} onClose={() => {}} />
    </PrototypeProvider>,
  );
  expect(await screen.findByRole("cell", { name: "=1+1" })).toBeVisible();
  expect(screen.getByRole("cell", { name: "<script>" })).toBeVisible();
  expect(document.querySelector("script")).toBeNull();
  expect(create).toHaveBeenCalled();
  result.unmount();
  expect(revoke).toHaveBeenCalledWith(expect.stringMatching(/^blob:p1-/));
  expect(id).toBe(file.id);
});

it("keeps an invalid equation dialog from submitting the enclosing article form", async () => {
  localStorage.setItem("qel-language", "en");
  const outerSave = vi.fn((event: React.FormEvent) => event.preventDefault());
  renderAt(
    "/workspace/academy",
    <PrototypeProvider repository={repo}>
      <form onSubmit={outerSave}>
        <RichEditor
          doc={{ type: "doc", content: [{ type: "paragraph" }] }}
          fileIds={[]}
          onChange={() => {}}
          onFiles={() => {}}
        />
      </form>
    </PrototypeProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "LaTeX equation" }));
  const d = screen.getByRole("dialog");
  fireEvent.change(within(d).getByRole("textbox", { name: "LaTeX" }), {
    target: { value: "\\frac{" },
  });
  await userEvent.click(
    within(d).getByRole("button", { name: "Insert / apply" }),
  );
  expect(outerSave).not.toHaveBeenCalled();
  expect(screen.getByRole("dialog")).toBeVisible();
  expect(within(d).getByRole("alert")).toHaveTextContent(/KaTeX parse error/i);
});

it("deletes a project text file using the collection name rather than its MIME kind", async () => {
  localStorage.setItem("qel-language", "en");
  const storage = new IndexedPrototypeRepository(
    "qel-workspace-prototype-v1",
    false,
  );
  const fileId = await storage.addFile(
    new File(["local text"], "removable.txt"),
    { category: "physics", tags: [], author: "Local", description: "" },
  );
  const projectId = await storage.save("projects", undefined, {
    name: "Deletion regression",
    description: "",
    type: "research",
    category: "physics",
    status: "active",
    visibility: "assigned",
    members: [{ memberId: "local-author", role: "owner" }],
    tags: [],
    fileIds: [fileId],
    sopIds: [],
  });
  renderAt(
    `/workspace/workstations?project=${projectId}&section=files`,
    <WorkstationPage />,
  );
  await userEvent.click(
    await screen.findByRole("button", { name: "Delete local file" }),
  );
  const d = screen.getByRole("dialog");
  expect(
    within(d).getByRole("heading", { name: "Delete file?" }),
  ).toBeVisible();
  await userEvent.click(
    within(d).getByRole("button", { name: "Confirm delete" }),
  );
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect((await storage.load()).files).toEqual([]);
  expect((await storage.load()).projects[0]?.fileIds).toEqual([]);
});
