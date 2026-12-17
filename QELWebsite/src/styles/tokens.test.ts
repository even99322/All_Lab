import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const tokenCss = readFileSync("src/styles/tokens.css", "utf8");

function getPalette(mode: "light" | "dark"): Record<string, string> {
  const selector =
    mode === "light"
      ? /:root,\s*\[data-theme="light"\]\s*\{([^}]+)\}/
      : /\[data-theme="dark"\]\s*\{([^}]+)\}/;
  const block = tokenCss.match(selector)?.[1];
  if (!block) throw new Error(`Missing ${mode} theme token block.`);

  const entries = Array.from(
    block.matchAll(/--color-([a-z-]+):\s*(#[0-9a-f]{6})/gi),
    (match) => [match[1], match[2]],
  );
  return Object.fromEntries(entries);
}

function relativeLuminance(hex: string): number {
  const toLinear = (index: number) => {
    const channel = Number.parseInt(hex.slice(index, index + 2), 16) / 255;
    return channel <= 0.04045
      ? channel / 12.92
      : ((channel + 0.055) / 1.055) ** 2.4;
  };
  const red = toLinear(1);
  const green = toLinear(3);
  const blue = toLinear(5);
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

function contrastRatio(foreground: string, background: string): number {
  const foregroundLuminance = relativeLuminance(foreground);
  const backgroundLuminance = relativeLuminance(background);
  return (
    (Math.max(foregroundLuminance, backgroundLuminance) + 0.05) /
    (Math.min(foregroundLuminance, backgroundLuminance) + 0.05)
  );
}

describe.each(["light", "dark"] as const)("%s theme token contrast", (mode) => {
  const palette = getPalette(mode);
  const token = (name: string) => {
    const value = palette[name];
    if (!value) throw new Error(`Missing ${mode} color token: ${name}`);
    return value;
  };
  const baseSurfaces = [token("bg"), token("surface"), token("surface-subtle")];

  it("keeps the editorial inverse panel and button colors readable", () => {
    expect(
      contrastRatio(token("brand-panel-text"), token("brand-panel")),
    ).toBeGreaterThanOrEqual(4.5);
    expect(
      contrastRatio(token("brand-panel-muted"), token("brand-panel-strong")),
    ).toBeGreaterThanOrEqual(4.5);
    expect(
      contrastRatio(token("brand-panel-accent"), token("brand-panel")),
    ).toBeGreaterThanOrEqual(4.5);
    expect(
      contrastRatio(token("inverse-foreground"), token("inverse-surface")),
    ).toBeGreaterThanOrEqual(4.5);
  });

  it("keeps non-token color values out of editorial component styles", () => {
    const editorialCss = readFileSync("src/styles/editorial.css", "utf8");
    expect(editorialCss).not.toMatch(/#[0-9a-f]{3,8}\b/i);
  });

  it("keeps normal text at or above WCAG AA contrast", () => {
    const textTokens = [
      token("text-primary"),
      token("text-secondary"),
      token("text-muted"),
    ];
    for (const foreground of textTokens) {
      for (const background of baseSurfaces) {
        expect(contrastRatio(foreground, background)).toBeGreaterThanOrEqual(
          4.5,
        );
      }
    }
  });

  it("keeps semantic and focus colors distinguishable", () => {
    for (const tokenName of ["accent", "accent-hover"]) {
      for (const background of [...baseSurfaces, token("accent-soft")]) {
        expect(
          contrastRatio(token(tokenName), background),
        ).toBeGreaterThanOrEqual(4.5);
      }
    }

    for (const status of ["success", "warning", "error", "info"]) {
      const foreground = token(status);
      for (const background of [...baseSurfaces, token(`${status}-soft`)]) {
        expect(contrastRatio(foreground, background)).toBeGreaterThanOrEqual(
          4.5,
        );
      }
    }

    for (const background of [token("surface"), token("surface-subtle")]) {
      expect(
        contrastRatio(token("border-strong"), background),
      ).toBeGreaterThanOrEqual(3);
      expect(contrastRatio(token("focus"), background)).toBeGreaterThanOrEqual(
        3,
      );
    }
  });
});
