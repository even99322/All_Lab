import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import type { PlaylistCollection } from "./types";
export function PlaylistCollectionCard({
  collection,
}: {
  collection: PlaylistCollection;
}) {
  const { t, locale } = useI18n();
  const title = locale === "zh-TW" ? collection.title : collection.titleEn;
  return (
    <article
      className="vl-video-card vl-collection-card"
      data-playlist-id={collection.id}
    >
      <a
        className="vl-video-link"
        href={collection.url}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={title + " · " + t("videoPage.playlist")}
      >
        <div className="vl-thumbnail vl-collection-preview">
          <span className="vl-official-grid" />
          <Icon name="school" />
          <span className="vl-topic-badge">{t("videoPage.lectures")}</span>
          <span className="vl-play">
            <Icon name="play" />
          </span>
          <span className="vl-youtube-label">
            YouTube Playlist <span aria-hidden="true">↗</span>
          </span>
          <span className="vl-light-sweep" />
        </div>
        <div className="vl-video-copy">
          <h3>{title}</h3>
          <p>{t("videoPage.lectureCollection")}</p>
          <span className="vl-watch-label">
            {t("videoPage.playlist")} <Icon name="arrow" />
          </span>
        </div>
      </a>
    </article>
  );
}
