import { cleanup, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../../test/render";
import { InteractiveLabPage } from "../../features/interactive-lab/InteractiveLabPage";
import { EquipmentStudioPage } from "../../features/instrument-studio/EquipmentStudioPage";

vi.mock("../../features/interactive-lab/LabScene", () => ({
  LabScene: () => <div data-testid="lab-scene" />,
}));

afterEach(() => {
  cleanup();
  localStorage.clear();
});

const notice = /為追求可視化，相對比例與實際有大偏差/;

describe("instrument proportion notice", () => {
  it("appears with the interactive lab apparatus", () => {
    renderAt("/workspace/interactive-lab", <InteractiveLabPage />);
    expect(screen.getByText(notice)).toBeInTheDocument();
  });

  it("appears with the instrument trainer models", () => {
    renderAt("/workspace/equipment", <EquipmentStudioPage />);
    expect(screen.getByText(notice)).toBeInTheDocument();
  });

  it("appears on the 3D experimental setup and the contact illustration", async () => {
    renderAt("/research/experimental-setup");
    expect((await screen.findAllByText(notice)).length).toBeGreaterThan(0);
    cleanup();
    renderAt("/contact");
    expect(await screen.findByText(notice)).toBeInTheDocument();
  });

  it("appears beside the apparatus tour on the home page", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    renderAt("/");
    expect(await screen.findByText(notice)).toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});
