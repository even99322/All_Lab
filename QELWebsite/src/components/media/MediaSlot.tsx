import { useState } from "react";
import { Icon } from "../primitives/Icon";
import type { MediaSlotSpec } from "../../content/schema/content";
import { useI18n } from "../../i18n/useI18n";
type MediaSlotProps = {
  spec: MediaSlotSpec;
  label: string;
  caption?: string;
  className?: string;
};
export function MediaSlot({
  spec,
  label,
  caption,
  className = "",
}: MediaSlotProps) {
  const { locale, t } = useI18n();
  const [failed, setFailed] = useState(false);
  const image = spec.image;
  const figureCaption = caption ?? spec.caption?.[locale];
  return (
    <figure
      className={
        "media-slot media-slot--" +
        spec.ratio +
        " media-slot--" +
        spec.id +
        " " +
        className
      }
    >
      {image && !failed ? (
        <img
          className="media-slot__image"
          src={image.src}
          alt={image.alt[locale]}
          loading="lazy"
          decoding="async"
          onError={() => setFailed(true)}
          style={{ objectFit: image.fit ?? spec.fit ?? "cover" }}
        />
      ) : (
        <div
          className="media-slot__placeholder"
          role="img"
          aria-label={label + " · " + t("site.media.pending")}
        >
          <div className="media-slot__field" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
          <span className="media-slot__caption">
            <Icon name="spark" />
            {label}
            <small>{t("site.media.pending")}</small>
          </span>
        </div>
      )}
      {figureCaption && (
        <figcaption className="media-slot__figcaption">
          {figureCaption}
        </figcaption>
      )}
    </figure>
  );
}
