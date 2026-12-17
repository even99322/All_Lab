import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useState } from "react";
import {
  Alert,
  Badge,
  Breadcrumb,
  Button,
  Card,
  Checkbox,
  Dialog,
  Divider,
  DropdownMenu,
  EmptyState,
  ErrorState,
  FormField,
  IconButton,
  Input,
  LoadingSpinner,
  Pagination,
  Radio,
  Select,
  Skeleton,
  Switch,
  Table,
  Tabs,
  Textarea,
  Toast,
  Tooltip,
  Typography,
} from "./index";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("typed component library", () => {
  it("renders action variants, loading, and disabled states", () => {
    render(
      <>
        <Button>Primary</Button>
        <Button variant="outline">Outline</Button>
        <Button disabled>Disabled</Button>
        <Button loading>Saving</Button>
        <IconButton aria-label="Add">+</IconButton>
      </>,
    );
    expect(screen.getByRole("button", { name: "Primary" })).toHaveClass(
      "ui-button--primary",
    );
    expect(screen.getByRole("button", { name: "Outline" })).toHaveClass(
      "ui-button--outline",
    );
    expect(screen.getByRole("button", { name: "Disabled" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Saving" })).toHaveAttribute(
      "aria-busy",
      "true",
    );
    expect(screen.getByRole("button", { name: "Add" })).toBeVisible();
  });

  it("uses semantic card, typography, divider, and badge variants", () => {
    render(
      <>
        <Card aria-label="Research summary">
          <Typography as="h2" variant="h2">
            Research summary
          </Typography>
        </Card>
        <Badge variant="success">Ready</Badge>
        <Divider />
        <Divider orientation="vertical" />
      </>,
    );
    expect(
      screen.getByRole("article", { name: "Research summary" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2 })).toHaveClass(
      "ui-type--h2",
    );
    expect(screen.getByText("Ready")).toHaveClass("ui-badge--success");
    expect(screen.getAllByRole("separator")).toHaveLength(2);
  });

  it("associates form fields, hints, and errors with native controls", () => {
    render(
      <>
        <FormField
          error="Enter a valid email"
          hint="Institutional address"
          id="email"
          label="Email"
          required
        >
          <Input type="email" />
        </FormField>
        <FormField id="message" label="Message">
          <Textarea />
        </FormField>
        <label htmlFor="choice">Choice</label>
        <Select id="choice">
          <option>One</option>
        </Select>
        <Checkbox>Updates</Checkbox>
        <Radio name="radio" value="one">
          First
        </Radio>
        <Switch>Active</Switch>
      </>,
    );
    const email = screen.getByRole("textbox", { name: "Email" });
    expect(email).toHaveAttribute("aria-describedby", "email-hint email-error");
    expect(email).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a valid email");
    expect(
      screen.getByRole("textbox", { name: "Message" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Choice" })).toBeEnabled();
    expect(screen.getByRole("checkbox", { name: "Updates" })).toBeEnabled();
    expect(screen.getByRole("radio", { name: "First" })).toBeEnabled();
    expect(screen.getByRole("switch", { name: "Active" })).toBeEnabled();
  });

  it("supports keyboard selection and disabled tabs", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <Tabs
        items={[
          { id: "first", label: "First", content: "First panel" },
          {
            id: "disabled",
            label: "Unavailable",
            content: "Hidden",
            disabled: true,
          },
          { id: "last", label: "Last", content: "Last panel" },
        ]}
        label="Sections"
        onChange={onChange}
        value="first"
      />,
    );
    const first = screen.getByRole("tab", { name: "First" });
    first.focus();
    await user.keyboard("{ArrowRight}");
    expect(onChange).toHaveBeenCalledWith("last");
    expect(screen.getByRole("tab", { name: "Last" })).toHaveFocus();
    expect(screen.getByRole("tab", { name: "Unavailable" })).toBeDisabled();
  });

  it("opens a dropdown from the keyboard and restores focus after Escape", async () => {
    const user = userEvent.setup();
    render(
      <DropdownMenu
        label="Actions"
        items={[
          { label: "First", onSelect: vi.fn() },
          { label: "Second", onSelect: vi.fn() },
        ]}
      />,
    );
    const trigger = screen.getByRole("button", { name: "Actions" });
    trigger.focus();
    await user.keyboard("{ArrowDown}");
    const first = screen.getByRole("menuitem", { name: "First" });
    expect(first).toHaveFocus();
    await new Promise((resolve) =>
      window.requestAnimationFrame(() => resolve(undefined)),
    );
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("menuitem", { name: "Second" })).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it("connects a tooltip description to its keyboard-focusable control", () => {
    render(
      <Tooltip content="More context">
        <button type="button">Details</button>
      </Tooltip>,
    );
    const trigger = screen.getByRole("button", { name: "Details" });
    expect(trigger).toHaveAttribute("aria-describedby");
    expect(screen.getByRole("tooltip")).toHaveTextContent("More context");
  });

  it("traps dialog focus, closes with Escape, and returns focus", async () => {
    const user = userEvent.setup();
    function DialogHarness() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <Button onClick={() => setOpen(true)}>Open</Button>
          <Dialog
            onClose={() => setOpen(false)}
            open={open}
            title="Preferences"
          >
            <button type="button">Inside action</button>
          </Dialog>
        </>
      );
    }
    render(<DialogHarness />);
    const opener = screen.getByRole("button", { name: "Open" });
    await user.click(opener);
    const dialog = screen.getByRole("dialog", { name: "Preferences" });
    const close = within(dialog).getByRole("button", { name: "Close dialog" });
    expect(close).toHaveFocus();
    close.focus();
    await user.tab({ shift: true });
    expect(
      within(dialog).getByRole("button", { name: "Inside action" }),
    ).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it("renders accessible feedback, loading, and empty states", () => {
    render(
      <>
        <Alert title="Notice">Status</Alert>
        <Alert variant="error">Failure</Alert>
        <Toast title="Saved" variant="success" />
        <EmptyState title="No items" />
        <ErrorState description="Try again later." title="Unavailable" />
        <LoadingSpinner label="Loading users" />
        <Skeleton />
        <Breadcrumb
          items={[{ label: "Home", href: "/" }, { label: "Current" }]}
          label="Breadcrumb"
        />
      </>,
    );
    expect(screen.getByRole("status", { name: /Notice/ })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Failure");
    expect(screen.getByRole("status", { name: /Saved/ })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "No items" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("status", { name: "Loading users" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("navigation", { name: "Breadcrumb" }),
    ).toBeInTheDocument();
  });

  it("renders accessible table headers, pagination state, and callbacks", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    const rows = [{ code: "QEL", state: "Preview" }];
    render(
      <>
        <Table
          caption="Module status"
          columns={[
            { key: "code", header: "Code" },
            { key: "state", header: "Status" },
          ]}
          rowKey={(row) => row.code}
          rows={rows}
        />
        <Pagination onPageChange={onPageChange} page={2} pageCount={5} />
      </>,
    );
    const table = screen.getByRole("table", { name: "Module status" });
    expect(
      within(table).getByRole("columnheader", { name: "Code" }),
    ).toBeInTheDocument();
    expect(
      within(table).getByRole("cell", { name: "QEL" }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Page 3" }));
    expect(onPageChange).toHaveBeenCalledWith(3);
  });
});
