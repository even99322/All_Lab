import { describe, expect, it } from "vitest";
import { selectCompanion } from "./manager";
import { placeCompanion } from "./placement";
import { resolveCompanionState, type CompanionSignals } from "./state";

describe("companion selection", () => {
  it("assigns one equally sized interval to each of the four groups", () => {
    const ids = [0, 0.24999, 0.25, 0.49999, 0.5, 0.74999, 0.75, 0.99999].map(
      (value) => selectCompanion({ random: () => value }),
    );
    expect(ids).toEqual([
      "qubi",
      "qubi",
      "pola",
      "pola",
      "spin",
      "spin",
      "enti",
      "enti",
    ]);
  });

  it("supports an explicit character or a weighted set with disabled characters", () => {
    expect(selectCompanion({ preferred: "enti" })).toBe("enti");
    expect(
      selectCompanion({
        weights: { qubi: 0, pola: 5, spin: 0, enti: 0 },
        random: () => 0.9999,
      }),
    ).toBe("pola");
  });
});

describe("companion states", () => {
  it("keeps eyes covered throughout a visible password, including cooldown", () => {
    for (const feedback of ["idle", "waiting", "failure", "success"] as const) {
      for (const locked of [true, false]) {
        expect(
          resolveCompanionState(
            { focus: "none", feedback, locked, visiblePassword: true },
            true,
          ),
        ).toBe("private");
      }
    }
    expect(
      resolveCompanionState(
        {
          focus: "none",
          feedback: "idle",
          locked: true,
          visiblePassword: false,
        },
        true,
      ),
    ).toBe("locked");
  });

  it("prioritizes visible passwords even after blur or during a request", () => {
    const signals: CompanionSignals = {
      focus: "password",
      visiblePassword: false,
      feedback: "idle",
    };
    expect(resolveCompanionState(signals, false)).toBe("password");
    expect(
      resolveCompanionState({ ...signals, visiblePassword: true }, true),
    ).toBe("private");
    expect(
      resolveCompanionState(
        {
          ...signals,
          focus: "none",
          visiblePassword: true,
          feedback: "waiting",
        },
        true,
      ),
    ).toBe("private");
    expect(
      resolveCompanionState(
        { ...signals, focus: "none", feedback: "waiting" },
        true,
      ),
    ).toBe("waiting");
    expect(
      resolveCompanionState(
        { ...signals, focus: "none", feedback: "failure" },
        true,
      ),
    ).toBe("failure");
    expect(
      resolveCompanionState(
        { ...signals, focus: "none", feedback: "success" },
        true,
      ),
    ).toBe("success");
  });
});

describe("companion placement", () => {
  it("keeps every character inside a mobile viewport and clips in front of the heading", () => {
    const panel = { left: 16, top: 160, width: 288, contentTop: 220 };
    const view = {
      left: 0,
      top: 0,
      width: 320,
      height: 740,
      keyboardOpen: false,
    };
    for (const id of ["qubi", "pola", "spin", "enti"] as const) {
      const { size, x, y, frontLimit, tucked } = placeCompanion(
        id,
        panel,
        view,
      );
      expect(size + x + panel.left).toBeLessThanOrEqual(312);
      expect(panel.left + x).toBeGreaterThan(panel.width / 2);
      expect(y).toBeLessThan(0);
      expect(frontLimit).toBe(53);
      expect(tucked).toBe(false);
    }
  });

  it("tucks away when the visual viewport contracts for a keyboard", () => {
    expect(
      placeCompanion(
        "spin",
        { left: 16, top: 150, width: 358, contentTop: 204 },
        { left: 0, top: 110, width: 390, height: 385, keyboardOpen: true },
      ).tucked,
    ).toBe(true);
  });
});
