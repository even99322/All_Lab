import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { ZnaCourseGuide } from "./ZnaCourseGuide";
import { vnaLessons, znaGettingStarted } from "./vnaCourse";

afterEach(cleanup);

it("keeps the current task visible and exposes all lessons and manuals on demand", async () => {
  const user = userEvent.setup();
  const onSelect = vi.fn();
  const { container } = render(
    <ZnaCourseGuide
      lesson={0}
      task={0}
      completed={[]}
      zh
      onSelect={onSelect}
    />,
  );
  expect(screen.getByRole("status")).toHaveTextContent(
    vnaLessons[0]!.tasks[0]!.label[0],
  );
  const details = container.querySelector("details")!;
  expect(details.open).toBe(false);
  expect(screen.getByRole("status").closest("details")).toBeNull();
  await user.click(screen.getByText("教學項目、說明與手冊"));
  expect(details.open).toBe(true);
  const lessons = within(screen.getByRole("group", { name: "教學項目" }));
  expect(lessons.getAllByRole("button")).toHaveLength(11);
  await user.click(lessons.getAllByRole("button")[1]!);
  expect(onSelect).toHaveBeenCalledWith(1);
  expect(
    screen.getByRole("link", { name: /你提供的 ZNA 入門說明書/ }),
  ).toHaveAttribute("href", znaGettingStarted);
  await user.click(screen.getByText("教學項目、說明與手冊"));
  expect(details.open).toBe(false);
  expect(screen.getByRole("status")).toHaveTextContent(
    vnaLessons[0]!.tasks[0]!.label[0],
  );
});
