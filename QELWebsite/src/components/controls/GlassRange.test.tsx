import { useState } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { GlassRange } from "./GlassRange";
afterEach(cleanup);
function Controlled() {
  const [value, setValue] = useState(4);
  return (
    <GlassRange
      aria-label="Coupling"
      min={0}
      max={10}
      step={0.1}
      value={value}
      onChange={(event) => setValue(Number(event.target.value))}
    />
  );
}
describe("held glass range", () => {
  it("retains the controlled value when an active pointer is cancelled or released outside", async () => {
    const user = userEvent.setup();
    render(<Controlled />);
    const slider = screen.getByRole("slider", { name: "Coupling" });
    await user.pointer({ keys: "[MouseLeft>]", target: slider });
    expect(slider.parentElement).toHaveAttribute("data-held", "true");
    fireEvent.change(slider, { target: { value: "6.3" } });
    fireEvent.pointerCancel(window);
    expect(slider.parentElement).toHaveAttribute("data-held", "false");
    expect(slider).toHaveValue("6.3");
    await user.pointer({ keys: "[/MouseLeft]", target: document.body });
    expect(slider).toHaveValue("6.3");
  });
  it("restores its resting presentation on keyboard release and focus loss without changing the value", () => {
    render(<Controlled />);
    const slider = screen.getByRole("slider");
    fireEvent.keyDown(slider, { key: "ArrowRight" });
    expect(slider.parentElement).toHaveAttribute("data-held", "true");
    fireEvent.keyUp(slider, { key: "ArrowRight" });
    expect(slider.parentElement).toHaveAttribute("data-held", "false");
    fireEvent.keyDown(slider, { key: "End" });
    fireEvent.blur(slider);
    expect(slider.parentElement).toHaveAttribute("data-held", "false");
    expect(slider).toHaveValue("4");
  });
});
