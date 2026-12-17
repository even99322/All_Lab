import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { publicResourceUrl } from "../software-center/resources";
import type { OfficialVideoSource } from "./types";
export function OfficialVideoSourceCard({
  source,
}: {
  source: OfficialVideoSource;
}) {
  const { locale, t } = useI18n();
  const zh = locale === "zh-TW";
  const href = publicResourceUrl(source.link, "official");
  if (
    !href ||
    !href.startsWith("https://") ||
    source.link.audience !== "public"
  )
    return null;
  const title = zh ? source.title : source.titleEn;
  return (
    <article
      className="vl-video-card vl-official-card"
      data-official-source={source.id}
    >
      <a
        className="vl-video-link"
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={t("videoPage.openOfficial", { title })}
      >
        <div className="vl-thumbnail vl-official-preview">
          <span className="vl-official-grid" />
          {source.logo ? (
            <span
              className={"vl-source-logo vl-source-logo--" + source.logo.plate}
            >
              <img
                src={source.logo.src}
                alt={source.logo.alt}
                loading="lazy"
                decoding="async"
              />
            </span>
          ) : (
            <Icon name="video" />
          )}
          <span className="vl-topic-badge">
            {zh ? source.provider : source.providerEn}
          </span>
          <span className="vl-official-page-label">
            {t("videoPage.officialPage")} <span aria-hidden="true">↗</span>
          </span>
          <span className="vl-light-sweep" />
        </div>
        <div className="vl-video-copy">
          <h3>{title}</h3>
          <p>{zh ? source.description : source.descriptionEn}</p>
          <span className="vl-watch-label">
            {t("videoPage.watchOfficial")} <Icon name="arrow" />
          </span>
        </div>
      </a>
    </article>
  );
}
