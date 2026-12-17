import {
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";

export type DropdownMenuItem = {
  label: string;
  onSelect: () => void;
  disabled?: boolean;
};
type DropdownMenuProps = {
  label: string;
  items: DropdownMenuItem[];
  children?: ReactNode;
};

export function DropdownMenu({ label, items, children }: DropdownMenuProps) {
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const firstItem = menuRef.current?.querySelector<HTMLButtonElement>(
      "[role='menuitem']:not(:disabled)",
    );
    firstItem?.focus();
    const onPointerDown = (event: PointerEvent) => {
      if (
        event.target instanceof Node &&
        !rootRef.current?.contains(event.target)
      )
        setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  const focusItem = (direction: "first" | "last") => {
    const menuItems = Array.from(
      menuRef.current?.querySelectorAll<HTMLButtonElement>(
        "[role='menuitem']:not(:disabled)",
      ) ?? [],
    );
    (direction === "first" ? menuItems[0] : menuItems.at(-1))?.focus();
  };
  const onMenuKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    const menuItems = Array.from(
      menuRef.current?.querySelectorAll<HTMLButtonElement>(
        "[role='menuitem']:not(:disabled)",
      ) ?? [],
    );
    const index = menuItems.indexOf(event.target as HTMLButtonElement);
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
      triggerRef.current?.focus();
      return;
    }
    if (event.key === "Home") {
      event.preventDefault();
      focusItem("first");
    }
    if (event.key === "End") {
      event.preventDefault();
      focusItem("last");
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (menuItems.length === 0) return;
      const next =
        event.key === "ArrowDown"
          ? (index + 1) % menuItems.length
          : (index - 1 + menuItems.length) % menuItems.length;
      menuItems[next]?.focus();
    }
  };

  return (
    <div className="ui-dropdown" ref={rootRef}>
      <button
        aria-controls={menuId}
        aria-expanded={open}
        aria-haspopup="menu"
        className="ui-dropdown__trigger"
        onClick={() => setOpen((current) => !current)}
        onKeyDown={(event) => {
          if ((event.key === "ArrowDown" || event.key === "ArrowUp") && !open) {
            event.preventDefault();
            setOpen(true);
            requestAnimationFrame(() =>
              focusItem(event.key === "ArrowDown" ? "first" : "last"),
            );
          }
        }}
        ref={triggerRef}
        type="button"
      >
        {children ?? label}
      </button>
      {open && (
        <div
          aria-label={label}
          className="ui-dropdown__menu"
          id={menuId}
          onKeyDown={onMenuKeyDown}
          ref={menuRef}
          role="menu"
        >
          {items.map((item) => (
            <button
              className="ui-dropdown__item"
              disabled={item.disabled}
              key={item.label}
              onClick={() => {
                item.onSelect();
                setOpen(false);
                triggerRef.current?.focus();
              }}
              onKeyDown={onMenuKeyDown}
              role="menuitem"
              type="button"
            >
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
