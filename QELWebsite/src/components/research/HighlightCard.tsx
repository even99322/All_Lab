import type { MediaSlotSpec } from "../../content/schema/content";
import type { ResearchHighlightRecord } from "../../content/schema/research";
import { useI18n } from "../../i18n/useI18n";
import { Badge } from "../primitives/Badge";
import { Card } from "../primitives/Card";
import { Icon } from "../primitives/Icon";
import { MediaSlot } from "../media/MediaSlot";
import {
  contentStateIcon,
  contentStateKeys,
  contentStateVariant,
} from "./contentStatus";

type Props = { record: ResearchHighlightRecord };

export function HighlightCard({ record }: Props) {
  const { locale, t } = useI18n();
  const content = record.content[locale];
  const figure: MediaSlotSpec = {
    id: "research-highlight",
    ratio: "landscape",
    image: content.figure,
  };

  return (
    <Card as="article" className="highlight-card" data-reveal padding="compact">
      <MediaSlot spec={figure} label={t("site.media.highlight")} />
      <div className="highlight-card__body">
        <Badge variant={contentStateVariant(record.state)}>
          <Icon name={contentStateIcon(record.state)} />
          {t(contentStateKeys[record.state])}
        </Badge>
        <h3>{content.title}</h3>
        <p>{content.summary}</p>
      </div>
    </Card>
  );
}
