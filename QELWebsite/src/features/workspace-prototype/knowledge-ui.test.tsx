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
import { renderAt } from "../../test/render";
import AcademyPage from "./AcademyPage";
import { prototypeRepository } from "./repository";

beforeEach(() => {
  vi.stubGlobal("indexedDB", new IDBFactory());
  vi.stubGlobal("crypto", webcrypto);
  localStorage.clear();
  localStorage.setItem("qel-language", "en");
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});

it.each(["en", "zh-TW"] as const)(
  "browses instrument and project locations, retaining global search: %s",
  async (locale) => {
    localStorage.setItem("qel-language", locale);
    renderAt("/workspace/academy", <AcademyPage />);
    await screen.findByRole("link", { name: "VNA Calibration SOP" });
    const group = screen.getByRole("group", {
      name: locale === "en" ? "Knowledge area" : "知識區域",
    });
    await userEvent.click(
      within(group).getByRole("button", {
        name: locale === "en" ? /Instruments/ : /儀器/,
      }),
    );
    expect(
      screen.queryByRole("link", { name: "YIG / Cavity Magnonics" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "VNA Calibration SOP" }),
    ).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: /GS200/ }));
    expect(
      await screen.findByText(
        locale === "en" ? "No matching resources" : "沒有符合的資源",
      ),
    ).toBeVisible();
    await userEvent.click(
      screen.getByRole("button", {
        name: locale === "en" ? "Library overview" : "知識庫總覽",
      }),
    );
    fireEvent.change(screen.getByRole("searchbox"), {
      target: { value: "YIG" },
    });
    expect(
      screen.getByRole("link", { name: "YIG / Cavity Magnonics" }),
    ).toBeVisible();
  },
);
it("moves an existing article into a project through the reader and retains its content on reopen", async () => {
  const folderId = await prototypeRepository.saveKnowledgeFolder(
    undefined,
    "Interference notes",
  );
  renderAt("/workspace/academy?article=demo-vna-sop", <AcademyPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Move" }));
  const dialog = within(screen.getByRole("dialog"));
  fireEvent.change(dialog.getByLabelText("Knowledge area"), {
    target: { value: "projects" },
  });
  fireEvent.change(dialog.getByLabelText("Topic folder", { exact: true }), {
    target: { value: folderId },
  });
  await userEvent.click(dialog.getByRole("button", { name: "Save location" }));
  await waitFor(() =>
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
  );
  expect((await prototypeRepository.load()).articles[0]?.location).toEqual({
    area: "projects",
    folderId: folderId,
  });
  expect(screen.getByText(/S 參數表示/)).toBeVisible();
  cleanup();
  renderAt(
    `/workspace/academy?area=projects&target=${folderId}&tab=all`,
    <AcademyPage />,
  );
  expect(
    await screen.findByRole("link", { name: "VNA Calibration SOP" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("link", { name: "YIG / Cavity Magnonics" }),
  ).not.toBeInTheDocument();
});
it("a new article and resource start at the selected instrument location", async () => {
  renderAt("/workspace/academy?area=instruments&target=dc", <AcademyPage />);
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "New article" })).toBeEnabled(),
  );
  await userEvent.click(screen.getByRole("button", { name: "New article" }));
  expect(screen.getByLabelText("Knowledge area")).toHaveValue("instruments");
  expect(screen.getByLabelText("Instrument", { exact: true })).toHaveValue(
    "dc",
  );
  fireEvent.change(screen.getByLabelText("Title", { exact: true }), {
    target: { value: "DC operating notes" },
  });
  await userEvent.click(screen.getByRole("button", { name: "Save article" }));
  await screen.findByRole("button", { name: "Move" });
  expect(
    (await prototypeRepository.load()).articles.find(
      (a) => a.title === "DC operating notes",
    )?.location,
  ).toEqual({ area: "instruments", instrumentId: "dc" });
  await userEvent.click(
    screen.getByRole("button", { name: "Back to library" }),
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Upload resource" }),
  );
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByLabelText("Instrument", { exact: true })).toHaveValue(
    "dc",
  );
  fireEvent.change(dialog.getByLabelText("Resource type"), {
    target: { value: "url" },
  });
  fireEvent.change(dialog.getByLabelText("Resource title"), {
    target: { value: "Reviewed DC reference" },
  });
  fireEvent.change(dialog.getByLabelText("HTTPS / HTTP URL"), {
    target: { value: "https://example.org/manual" },
  });
  await userEvent.click(
    dialog.getByRole("button", { name: "Save local resource" }),
  );
  await waitFor(() =>
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
  );
  expect((await prototypeRepository.load()).files[0]?.location).toEqual({
    area: "instruments",
    instrumentId: "dc",
  });
});
it("a resource can be moved independently without disappearing from the library overview", async () => {
  const folderId = await prototypeRepository.saveKnowledgeFolder(
    undefined,
    "Shared references",
  );
  await prototypeRepository.save("files", undefined, {
    name: "Reference",
    description: "Resource",
    author: "Author",
    category: "papers",
    tags: [],
    kind: "url",
    mime: "external-url",
    size: 0,
    hash: "",
    url: "https://example.org",
    location: { area: "instruments", instrumentId: "vna" },
  });
  renderAt(
    "/workspace/academy?area=instruments&target=vna&tab=files",
    <AcademyPage />,
  );
  await userEvent.click(await screen.findByRole("button", { name: "Move" }));
  const dialog = within(screen.getByRole("dialog"));
  fireEvent.change(dialog.getByLabelText("Knowledge area"), {
    target: { value: "projects" },
  });
  fireEvent.change(dialog.getByLabelText("Topic folder", { exact: true }), {
    target: { value: folderId },
  });
  await userEvent.click(dialog.getByRole("button", { name: "Save location" }));
  await screen.findByText("No matching files");
  await userEvent.click(
    screen.getByRole("button", { name: "Library overview" }),
  );
  expect(
    await screen.findByRole("button", { name: "Reference" }),
  ).toBeVisible();
});
it("creates, renames and deletes an independent topic folder from the Academy UI", async () => {
  renderAt("/workspace/academy?area=projects", <AcademyPage />);
  await userEvent.click(
    await screen.findByRole("button", { name: "New folder" }),
  );
  let dialog = within(screen.getByRole("dialog"));
  fireEvent.change(dialog.getByLabelText("Folder name"), {
    target: { value: "Magnon reading" },
  });
  await userEvent.click(dialog.getByRole("button", { name: "Save folder" }));
  await screen.findByRole("button", { name: "Rename folder" });
  expect((await prototypeRepository.load()).knowledgeFolders![0]?.name).toBe(
    "Magnon reading",
  );
  await userEvent.click(screen.getByRole("button", { name: "Rename folder" }));
  dialog = within(screen.getByRole("dialog"));
  fireEvent.change(dialog.getByLabelText("Folder name"), {
    target: { value: "YIG methods" },
  });
  await userEvent.click(dialog.getByRole("button", { name: "Save folder" }));
  await waitFor(() =>
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
  );
  expect(
    await screen.findByRole("button", { name: /YIG methods Topic folder/ }),
  ).toBeVisible();
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Delete folder" })).toBeEnabled(),
  );
  await userEvent.click(screen.getByRole("button", { name: "Delete folder" }));
  dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByText(/Only the folder is removed/)).toBeVisible();
  await userEvent.click(dialog.getByRole("button", { name: "Confirm delete" }));
  await waitFor(() =>
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
  );
  expect((await prototypeRepository.load()).knowledgeFolders).toEqual([]);
  expect((await prototypeRepository.load()).projects).toHaveLength(3);
  expect(
    screen.getByRole("link", { name: "YIG / Cavity Magnonics" }),
  ).toBeVisible();
});
