import { memo, useState } from "react";
import { useI18n } from "../../i18n/useI18n";
import { Icon } from "../../components/primitives/Icon";
import { TransmissionDip } from "./TransmissionDip";
import { DiscoveryLab } from "./DiscoveryLab";
import "./physics.css";
function TheoryStudio({ active }: { active: boolean }) {
  const { t } = useI18n();
  const [selected, setSelected] = useState<"dip" | "dynamics">("dip");
  return (
    <div className="phy-lab">
      <p className="phy-intro">{t("physics.intro")}</p>
      <div
        className="phy-model-picker"
        role="group"
        aria-label={t("physics.dipPicker")}
      >
        {(["dip", "dynamics"] as const).map((item, index) => (
          <button
            key={item}
            aria-pressed={selected === item}
            onClick={() => setSelected(item)}
          >
            <span className="phy-picker-icon">
              <Icon name={item === "dip" ? "research" : "spark"} />
            </span>
            <span>
              <small>0{index + 1}</small>
              <strong>
                {t(
                  item === "dip" ? "physics.dipTitle" : "physics.dynamicsTitle",
                )}
              </strong>
              <span>
                {t(
                  item === "dip"
                    ? "physics.dipSubtitle"
                    : "physics.dynamicsSubtitle",
                )}
              </span>
            </span>
            <Icon name="arrow" />
          </button>
        ))}
      </div>
      <div hidden={selected !== "dip"}>
        <TransmissionDip />
      </div>
      <div hidden={selected !== "dynamics"}>
        <DiscoveryLab active={active && selected === "dynamics"} />
      </div>
    </div>
  );
}
export default memo(TheoryStudio);
