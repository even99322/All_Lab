import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ZnaFileGuide } from "./ZnaFileGuide";
afterEach(cleanup);
it("explains instrument saving and recall without a computer file picker or download", () => {
  const onContinue = vi.fn();
  const { container } = render(
    <ZnaFileGuide
      zh
      topic="save"
      canContinue
      locked={false}
      onContinue={onContinue}
    />,
  );
  expect(screen.getByText(/需要保留校正資料時/)).toBeInTheDocument();
  expect(screen.getByText(/Phase Delay 顯示格式/)).toBeInTheDocument();
  expect(container.querySelector('input[type="file"],a[download]')).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: /我了解/ }));
  expect(onContinue).toHaveBeenCalledOnce();
});
it("supports English, the read-only state and the instrument lock", () => {
  const onContinue = vi.fn();
  const { rerender } = render(
    <ZnaFileGuide
      zh={false}
      topic="recall"
      canContinue
      locked
      onContinue={onContinue}
    />,
  );
  expect(screen.getByRole("button", { name: /Understood/ })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: /Understood/ }));
  expect(onContinue).not.toHaveBeenCalled();
  rerender(
    <ZnaFileGuide
      zh={false}
      topic="overview"
      canContinue={false}
      locked={false}
      onContinue={onContinue}
    />,
  );
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.getByText(/No computer file needs/)).toBeInTheDocument();
});
