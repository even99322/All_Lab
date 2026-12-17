import type { MediaSlotSpec } from "../../content/schema/content";
import type { ResearchAreaRecord } from "../../content/schema/research";
import { useI18n } from "../../i18n/useI18n";
import { Badge } from "../primitives/Badge";
import { Card } from "../primitives/Card";
import { Icon } from "../primitives/Icon";
import { MediaSlot } from "../media/MediaSlot";
import { contentStateKeys, contentStateVariant } from "./contentStatus";

type Props = { record: ResearchAreaRecord; index: number };

function mediaSpec(
  cover: ResearchAreaRecord["content"]["en"]["cover"],
): MediaSlotSpec {
  return { id: "research-area", ratio: "landscape", image: cover };
}

export function ResearchAreaCard({ record, index }: Props) {
  const { locale, t } = useI18n();
  const content = record.content[locale];
  const published = record.state === "verified" || record.state === "published";

  return (
    <Card
      as="article"
      className="research-area-card"
      data-reveal
      padding="compact"
    >
      <MediaSlot
        spec={mediaSpec(content.cover)}
        label={t("site.media.research")}
      />
      <div className="research-area-card__body">
        <div className="research-area-card__meta">
          <span className="research-area-card__index">
            {String(index + 1).padStart(2, "0")}
          </span>
          <Badge variant={contentStateVariant(record.state)}>
            <Icon name={published ? "check" : "clock"} />
            {t(contentStateKeys[record.state])}
          </Badge>
        </div>
        <h3>{content.title}</h3>
        <p>{published ? content.summary : t("editorial.areaPending")}</p>
        {published && content.interests.length > 0 && (
          <ul className="research-area-card__interests">
            {content.interests.map((interest) => (
              <li key={interest}>{interest}</li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}
