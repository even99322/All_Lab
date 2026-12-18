import { cleanup, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../../test/render";
import { LoginPage } from "./LoginPage";
import { NoAccessPage } from "./NoAccessPage";
import { pendingAuth, type AuthConnector } from "./authConnector";

afterEach(() => {
  cleanup();
  localStorage.clear();
});

const withRoutes = (auth: AuthConnector) => (
  <Routes>
    <Route path="/login" element={<LoginPage auth={auth} />} />
    <Route path="/no-access" element={<NoAccessPage />} />
    <Route path="/workspace" element={<h1>workspace</h1>} />
  </Routes>
);

async function fill(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("帳號或 Email"), "someone@example.org");
  await user.type(screen.getByLabelText("密碼"), "pw");
}

describe("sign-in screens", () => {
  it("shows both methods and reports the service is not connected yet", async () => {
    const user = userEvent.setup();
    renderAt("/login", withRoutes(pendingAuth));
    const submit = screen.getByRole("button", { name: "登入" });
    expect(submit).toBeDisabled();
    expect(
      screen.getByRole("button", { name: /使用 Google 帳號登入/ }),
    ).toBeEnabled();
    await fill(user);
    await user.click(submit);
    expect(screen.getByRole("alert")).toHaveTextContent("尚未接上");
  });
  it("toggles password visibility and explains password help", async () => {
    const user = userEvent.setup();
    renderAt("/login", withRoutes(pendingAuth));
    const pw = screen.getByLabelText("密碼");
    expect(pw).toHaveAttribute("type", "password");
    await user.click(screen.getByRole("button", { name: "顯示密碼" }));
    expect(pw).toHaveAttribute("type", "text");
    await user.click(screen.getByRole("button", { name: "忘記密碼？" }));
    expect(screen.getByText(/ccuqel_alumnus/)).toBeVisible();
  });
  it("keeps the same companion private during verification and shows a failure only after a reply", async () => {
    const user = userEvent.setup();
    let respond!: (value: Awaited<ReturnType<AuthConnector["signIn"]>>) => void;
    const pending = new Promise<Awaited<ReturnType<AuthConnector["signIn"]>>>(
      (resolve) => {
        respond = resolve;
      },
    );
    renderAt(
      "/login",
      withRoutes({
        ...pendingAuth,
        signIn: () => pending,
      }),
    );
    const stage = screen
      .getByRole("heading", { name: "登入實驗室工作區" })
      .closest("[data-companion]");
    const companion = stage?.getAttribute("data-companion");
    expect(companion).toMatch(/^(qubi|pola|spin|enti)$/);
    await fill(user);
    expect(stage).toHaveAttribute("data-companion-state", "password");
    await user.click(screen.getByRole("button", { name: "顯示密碼" }));
    await user.click(screen.getByRole("button", { name: "登入" }));
    expect(stage).toHaveAttribute("data-companion-state", "private");
    expect(screen.getByRole("button", { name: "登入中…" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "顯示密碼" }));
    expect(stage).toHaveAttribute("data-companion-state", "waiting");
    respond({ ok: false, reason: "invalid" });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "帳號或密碼不正確",
    );
    expect(stage).toHaveAttribute("data-companion-state", "failure");
    expect(stage).toHaveAttribute("data-companion", companion);
  });

  it("routes by the backend's answer", async () => {
    const user = userEvent.setup();
    const auth: AuthConnector = {
      methods: { password: true, google: false },
      signIn: vi
        .fn()
        .mockResolvedValueOnce({ ok: false, reason: "invalid" })
        .mockResolvedValueOnce({ ok: false, reason: "not-allowed" }),
      signInWithGoogle: vi.fn(),
    };
    renderAt("/login", withRoutes(auth));
    expect(screen.queryByRole("button", { name: /Google/ })).toBeNull();
    await fill(user);
    await user.click(screen.getByRole("button", { name: "登入" }));
    expect(screen.getByRole("alert")).toHaveTextContent("帳號或密碼不正確");
    expect(auth.signIn).toHaveBeenCalledWith("someone@example.org", "pw");
    await user.click(screen.getByRole("button", { name: "登入" }));
    expect(
      await screen.findByRole("heading", { name: "這個帳號沒有使用權限" }),
    ).toBeVisible();
    expect(
      screen.getByRole("link", { name: "換一個帳號登入" }),
    ).toHaveAttribute("href", "/login");
  });
  it.each(["qubi", "pola", "spin", "enti"])(
    "opens the workspace when sign-in succeeds with %s",
    async (name) => {
      const user = userEvent.setup();
      const auth: AuthConnector = {
        ...pendingAuth,
        signIn: async () => ({ ok: true }),
      };
      const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(false);
      const { container } = renderAt(
        `/login?companion=${name}`,
        withRoutes(auth),
      );
      await waitFor(() =>
        expect(
          container.querySelector(".companion-layer--back svg"),
        ).not.toBeNull(),
      );
      const art = container.querySelector(".companion-layer--back");
      if (!art) throw new Error("Companion artwork did not load");
      vi.spyOn(art, "getBoundingClientRect").mockReturnValue(
        new DOMRect(20, 20, 120, 120),
      );
      const stage = container.querySelector(".login-perch");
      if (!stage) throw new Error("Companion stage did not load");
      vi.spyOn(stage, "getBoundingClientRect").mockReturnValue(
        new DOMRect(200, 220, 500, 600),
      );
      window.dispatchEvent(new Event("resize"));
      await waitFor(() =>
        expect(stage).toHaveAttribute("data-perch-placement", "visible"),
      );
      await fill(user);
      await user.click(screen.getByRole("button", { name: "登入" }));
      expect(
        await screen.findByRole("heading", { name: "workspace" }),
      ).toBeVisible();
      const exit = document.querySelector(".companion-exit");
      expect(exit).toHaveAttribute("data-companion", name);
      expect(exit).toHaveAttribute("data-companion-state", "success");
      expect(exit?.querySelectorAll("svg")).toHaveLength(2);
      expect(exit?.querySelector("input, form")).toBeNull();
      await waitFor(() =>
        expect(document.querySelector(".companion-exit")).toBeNull(),
      );
      hidden.mockRestore();
    },
  );
  it("pauses this device after five wrong attempts and the companion binds the card", async () => {
    const user = userEvent.setup();
    const auth: AuthConnector = {
      methods: { password: true, google: true },
      signIn: vi.fn().mockResolvedValue({ ok: false, reason: "invalid" }),
      signInWithGoogle: vi.fn(),
    };
    const { container } = renderAt(
      "/login?companion=enti",
      <Routes>
        <Route path="/login" element={<LoginPage auth={auth} />} />
      </Routes>,
    );
    await fill(user);
    const submit = screen.getByRole("button", { name: "登入" });
    for (let i = 1; i <= 4; i++) {
      await user.click(submit);
      expect(await screen.findByRole("alert")).toHaveTextContent(
        `再錯 ${5 - i} 次`,
      );
    }
    await user.click(submit);
    expect(await screen.findByText("暫停登入")).toBeVisible();
    expect(screen.getAllByText("00:30").length).toBeGreaterThan(0);
    expect(screen.getByLabelText("帳號或 Email")).toBeDisabled();
    expect(screen.getByRole("button", { name: "暫停中" })).toBeDisabled();
    expect(
      screen.getByRole("button", { name: /使用 Google 帳號登入/ }),
    ).toBeDisabled();
    const stage = container.querySelector("[data-companion]");
    expect(stage).toHaveAttribute("data-companion", "enti");
    expect(stage).toHaveAttribute("data-companion-state", "locked");
    expect(container.querySelector('[data-lock-scene="enti"]')).not.toBeNull();
    expect(auth.signIn).toHaveBeenCalledTimes(5);
    expect(
      JSON.parse(localStorage.getItem("qel-login-guard-v1")!),
    ).toMatchObject({ failures: 0, strikes: 1 });
  });
});
