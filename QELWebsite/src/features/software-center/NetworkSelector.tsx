import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import type { ResourceNetwork } from "./types";
const networks: ResourceNetwork[] = ["vpn", "lab"];
export function NetworkSelector({
  value,
  onChange,
}: {
  value: ResourceNetwork;
  onChange: (value: ResourceNetwork) => void;
}) {
  const { t } = useI18n();
  return (
    <div className="software-network-selector">
      <span className="software-network-label">
        {t("softwarePage.networkMode")}
      </span>
      <div
        className="software-network-options"
        role="group"
        aria-label={t("softwarePage.networkMode")}
      >
        {networks.map((network, index) => (
          <button
            type="button"
            key={network}
            data-network={network}
            aria-pressed={value === network}
            onClick={() => onChange(network)}
            onKeyDown={(event) => {
              if (
                !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)
              )
                return;
              event.preventDefault();
              const next =
                event.key === "Home"
                  ? networks[0]!
                  : event.key === "End"
                    ? networks[1]!
                    : networks[(index + 1) % networks.length]!;
              onChange(next);
              event.currentTarget.parentElement
                ?.querySelector<HTMLButtonElement>(`[data-network="${next}"]`)
                ?.focus();
            }}
          >
            <Icon name={network === "vpn" ? "shield" : "equipment"} />
            <span>
              {t(
                network === "vpn"
                  ? "softwarePage.networkVpn"
                  : "softwarePage.networkLab",
              )}
            </span>
          </button>
        ))}
      </div>
      <p className="software-network-hint">
        {t(
          value === "lab"
            ? "softwarePage.labNetworkHint"
            : "softwarePage.vpnNetworkHint",
        )}
      </p>
    </div>
  );
}
