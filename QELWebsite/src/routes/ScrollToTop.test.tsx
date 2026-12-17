import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link, MemoryRouter, useNavigate } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ScrollToTop } from "./ScrollToTop";

function Controls() {
  const navigate = useNavigate();
  return (
    <>
      <Link to="/b">page b</Link>
      <Link to="/b?section=files">tab</Link>
      <button type="button" onClick={() => navigate(-1)}>
        back
      </button>
    </>
  );
}

afterEach(() => vi.restoreAllMocks());

describe("ScrollToTop", () => {
  it("starts a newly opened page at the top but keeps query-only changes and back navigation", async () => {
    const user = userEvent.setup();
    const scroll = vi.spyOn(window, "scrollTo").mockImplementation(() => {});
    render(
      <MemoryRouter initialEntries={["/a"]}>
        <ScrollToTop />
        <Controls />
      </MemoryRouter>,
    );
    scroll.mockClear();
    await user.click(screen.getByRole("link", { name: "page b" }));
    expect(scroll).toHaveBeenCalledWith({
      top: 0,
      left: 0,
      behavior: "instant",
    });
    scroll.mockClear();
    await user.click(screen.getByRole("link", { name: "tab" }));
    await user.click(screen.getByRole("button", { name: "back" }));
    expect(scroll).not.toHaveBeenCalled();
  });
});
