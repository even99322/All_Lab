import { act, cleanup, fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../../test/render";
import { TransmissionDip } from "./TransmissionDip";
import { DiscoveryLab } from "./DiscoveryLab";
import { defaultDynamics, evolve, populations } from "./dynamics";
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
describe("physics teaching interface", () => {
  it("switches scattering centers, preserves an immutable reference and represents zero separation honestly", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/interactive-lab", <TransmissionDip />);
    expect(document.querySelectorAll("[data-scatterer]")).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "保留參考曲線" }));
    const reference = document
      .querySelector('[data-curve="reference"]')!
      .getAttribute("d");
    await user.click(screen.getByRole("button", { name: "雙顆 YIG" }));
    expect(document.querySelectorAll("[data-scatterer]")).toHaveLength(2);
    fireEvent.change(screen.getByRole("slider", { name: "兩顆間距" }), {
      target: { value: "0" },
    });
    expect(document.querySelector('[data-scatterer="1"]')).toHaveAttribute(
      "data-position",
      "0",
    );
    fireEvent.change(screen.getByRole("slider", { name: "YIG 1 · κₑ/2π" }), {
      target: { value: "9" },
    });
    expect(document.querySelector('[data-curve="reference"]')).toHaveAttribute(
      "d",
      reference,
    );
    expect(
      document.querySelector('[data-curve="transmission"]')!.getAttribute("d"),
    ).not.toBe(reference);
    await user.click(screen.getByRole("button", { name: "清除參考曲線" }));
    expect(document.querySelector('[data-curve="reference"]')).toBeNull();
  });
  it("seeks the exact trajectory, changes the passive model and exposes complex eigenfrequencies", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/interactive-lab", <DiscoveryLab active />);
    const time = screen.getByRole("slider", { name: "時間游標" });
    fireEvent.change(time, { target: { value: "3" } });
    expect(
      Number(
        document
          .querySelector("[data-modal-norm]")!
          .getAttribute("data-modal-norm"),
      ),
    ).toBeCloseTo(1, 12);
    await user.click(screen.getByRole("button", { name: "Non-Hermitian" }));
    expect(time).toHaveValue("0");
    fireEvent.change(time, { target: { value: "3" } });
    const expected = populations(evolve(defaultDynamics(), 3)).total;
    expect(
      Number(
        document
          .querySelector("[data-modal-norm]")!
          .getAttribute("data-modal-norm"),
      ),
    ).toBeCloseTo(expected, 12);
    await user.selectOptions(
      screen.getByRole("combobox", { name: "初始狀態" }),
      "b",
    );
    expect(time).toHaveValue("0");
    expect(screen.getByRole("img", { name: /圓盤與箭頭/ })).toHaveTextContent(
      "|b|² = 1.0000",
    );
    const details = screen.getByText("複數本徵頻率").closest("details")!;
    details.open = true;
    fireEvent(details, new Event("toggle"));
    expect(
      await screen.findByRole("img", { name: "複數本徵頻率平面" }),
    ).toBeInTheDocument();
    expect(
      Number(
        document
          .querySelector('[data-eigen="plus"]')!
          .getAttribute("data-imag"),
      ),
    ).toBeLessThanOrEqual(0);
  });
  it("play and pause choose absolute time without changing the physical state, and reset returns to the initial state", async () => {
    const user = userEvent.setup(),
      frames = new Map<number, FrameRequestCallback>();
    let next = 1;
    vi.spyOn(document, "hidden", "get").mockReturnValue(false);
    vi.spyOn(performance, "now").mockReturnValue(0);
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
      const id = next++;
      frames.set(id, callback);
      return id;
    });
    vi.stubGlobal("cancelAnimationFrame", (id: number) => frames.delete(id));
    renderAt("/workspace/interactive-lab", <DiscoveryLab active />);
    await user.click(screen.getByRole("button", { name: "播放" }));
    act(() => {
      const [id, callback] = [...frames][0]!;
      frames.delete(id);
      callback(1000);
    });
    const time = screen.getByRole("slider", { name: "時間游標" });
    expect(Number((time as HTMLInputElement).value)).toBeCloseTo(1.4, 12);
    const before = document
      .querySelector("[data-modal-norm]")!
      .getAttribute("data-modal-norm");
    await user.click(screen.getByRole("button", { name: "暫停" }));
    expect(frames.size).toBe(0);
    expect(document.querySelector("[data-modal-norm]")).toHaveAttribute(
      "data-modal-norm",
      before,
    );
    await user.click(screen.getByRole("button", { name: "時間歸零" }));
    expect(time).toHaveValue("0");
    expect(document.querySelector("[data-modal-norm]")).toHaveAttribute(
      "data-modal-norm",
      "1",
    );
  });
  it("honors reduced motion while retaining manual scientific exploration", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: query.includes("reduced-motion"),
      addEventListener: () => {},
      removeEventListener: () => {},
    }));
    renderAt("/workspace/interactive-lab", <DiscoveryLab active />);
    expect(screen.getByRole("button", { name: "播放" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "前進 +0.1" }));
    expect(screen.getByRole("slider", { name: "時間游標" })).toHaveValue("0.1");
  });
});
