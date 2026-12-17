import { useRef, type KeyboardEvent, type ReactNode } from "react";

export type TabItem = {
  id: string;
  label: string;
  content: ReactNode;
  disabled?: boolean;
};
type TabsProps = {
  label: string;
  items: TabItem[];
  value: string;
  onChange: (value: string) => void;
};

export function Tabs({ label, items, value, onChange }: TabsProps) {
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const onKeyDown = (
    event: KeyboardEvent<HTMLButtonElement>,
    index: number,
  ) => {
    const available = items
      .map((item, itemIndex) => (!item.disabled ? itemIndex : -1))
      .filter((itemIndex) => itemIndex >= 0);
    const current = available.indexOf(index);
    let target = -1;
    if (event.key === "ArrowRight" || event.key === "ArrowDown")
      target = available[(current + 1) % available.length] ?? -1;
    if (event.key === "ArrowLeft" || event.key === "ArrowUp")
      target =
        available[(current - 1 + available.length) % available.length] ?? -1;
    if (event.key === "Home") target = available[0] ?? -1;
    if (event.key === "End") target = available.at(-1) ?? -1;
    if (target >= 0) {
      event.preventDefault();
      onChange(items[target]!.id);
      tabRefs.current[target]?.focus();
    }
  };
  const active =
    items.find((item) => item.id === value && !item.disabled) ??
    items.find((item) => !item.disabled) ??
    items[0];
  if (!active) return null;

  return (
    <div className="ui-tabs">
      <div aria-label={label} className="ui-tabs__list" role="tablist">
        {items.map((item, index) => (
          <button
            ref={(element) => {
              tabRefs.current[index] = element;
            }}
            aria-controls={`${item.id}-panel`}
            aria-selected={item.id === active.id}
            className="ui-tabs__tab"
            disabled={item.disabled}
            id={`${item.id}-tab`}
            key={item.id}
            onClick={() => onChange(item.id)}
            onKeyDown={(event) => onKeyDown(event, index)}
            role="tab"
            tabIndex={item.id === active.id ? 0 : -1}
            type="button"
          >
            {item.label}
          </button>
        ))}
      </div>
      <div
        aria-labelledby={`${active.id}-tab`}
        className="ui-tabs__panel"
        id={`${active.id}-panel`}
        role="tabpanel"
        tabIndex={0}
      >
        {active.content}
      </div>
    </div>
  );
}
