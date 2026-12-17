import { enabledSoftTabs } from "./znaSofttools";
import type { SoftLayout } from "./znaSofttools";
export function ZnaSofttoolPanel({
  layout,
  locked,
  cue,
  onPress,
}: {
  layout: SoftLayout;
  locked: boolean;
  cue: string | null;
  onPress: (id: string) => void;
}) {
  return (
    <div className="zna-replica" data-softtool={layout.menu}>
      <div className="zna-replica__body">
        {layout.rows.map((row, i) => (
          <div className="zna-replica__row" key={i}>
            {row.map((c, j) =>
              c.heading ? (
                <span className="zna-replica__heading" key={j}>
                  {c.label}
                </span>
              ) : (
                <button
                  key={j}
                  type="button"
                  data-zna-option={c.id}
                  data-vna-cue={cue === c.id || undefined}
                  disabled={locked || c.disabled}
                  aria-pressed={c.active}
                  className={c.value ? "has-value" : undefined}
                  onClick={() => onPress(c.id)}
                >
                  <span>{c.label}</span>
                  {c.value && <strong>{c.value}</strong>}
                </button>
              ),
            )}
          </div>
        ))}
      </div>
      <div
        className="zna-replica__tabs"
        role="group"
        aria-label={`${layout.menu} tabs`}
      >
        {layout.tabs.map((tab) => (
          <button
            key={tab}
            type="button"
            disabled={locked || !enabledSoftTabs[layout.menu]?.includes(tab)}
            aria-pressed={tab === layout.tab}
            data-vna-cue={cue === `tab:${layout.menu}:${tab}` || undefined}
            onClick={() => onPress(`tab:${layout.menu}:${tab}`)}
          >
            {tab}
          </button>
        ))}
      </div>
    </div>
  );
}
