import type { MediaSlotSpec } from "../../content/schema/content";
import type { ResearchHighlightRecord } from "../../content/schema/research";
import { useI18n } from "../../i18n/useI18n";
import { Badge } from "../primitives/Badge";
import { Icon } from "../primitives/Icon";
import { MediaSlot } from "../media/MediaSlot";
import {
  contentStateIcon,
  contentStateKeys,
  contentStateVariant,
} from "./contentStatus";

type Props = { record: ResearchHighlightRecord };

export function ResearchFeature({ record }: Props) {
  const { locale, t } = useI18n();
  const content = record.content[locale];
  const figure: MediaSlotSpec = {
    id: "research-highlight",
    ratio: "wide",
    image: content.figure,
  };

  return (
    <article className="research-feature" data-reveal>
      <MediaSlot spec={figure} label={t("site.media.highlight")} />
      <div className="research-feature__body">
        <Badge variant={contentStateVariant(record.state)}>
          <Icon name={contentStateIcon(record.state)} />
          {t(contentStateKeys[record.state])}
        </Badge>
        <p className="eyebrow">{t("editorial.highlightsSectionEyebrow")}</p>
        <h2>{content.title}</h2>
        <p>{content.summary}</p>
        {(content.category || content.year) && (
          <div className="research-feature__details">
            {content.category && <span>{content.category}</span>}
            {content.year && (
              <time dateTime={String(content.year)}>{content.year}</time>
            )}
          </div>
        )}
      </div>
    </article>
  );
}
