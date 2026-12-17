import { useId, useState } from "react";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { audioHelperUrl, videoThumbnail, youtubeVideo } from "./filtering";
import type { TutorialVideo, VideoTopic } from "./types";
export function VideoCard({
  video,
  topic,
}: {
  video: TutorialVideo;
  topic: VideoTopic;
}) {
  const { locale, t } = useI18n();
  const zh = locale === "zh-TW";
  const parsed = youtubeVideo(video.youtubeUrl);
  const [failedSource, setFailedSource] = useState<string | null>(null);
  const [audioOpen, setAudioOpen] = useState(false);
  const audioId = useId();
  const helper = audioHelperUrl(video.audioHelp?.url ?? null);
  if (!parsed || video.status !== "published") return null;
  const title = zh ? video.title : video.titleEn;
  const description = zh ? video.description : video.descriptionEn;
  const part = zh ? video.part : video.partEn;
  const thumbnail = videoThumbnail(video.thumbnailUrl, parsed.id);
  return (
    <article className="vl-video-card" data-video-id={video.id}>
      <a
        className="vl-video-link"
        onClick={() => {
          if (helper) setAudioOpen(true);
        }}
        onAuxClick={(event) => {
          if (event.button === 1 && helper) setAudioOpen(true);
        }}
        href={parsed.href}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={t("videoPage.openVideo", { title })}
      >
        <div className="vl-thumbnail">
          {failedSource !== thumbnail ? (
            <img
              src={thumbnail}
              alt=""
              loading="lazy"
              decoding="async"
              referrerPolicy="no-referrer"
              onError={() => setFailedSource(thumbnail)}
              onLoad={(e) => {
                if (e.currentTarget.naturalWidth <= 120)
                  setFailedSource(thumbnail);
              }}
            />
          ) : (
            <div className="vl-thumbnail-fallback">
              <Icon name="video" />
              <span>{t("videoPage.thumbnailUnavailable")}</span>
            </div>
          )}
          <span className="vl-thumbnail-shade" />
          <span className="vl-light-sweep" />
          <span className="vl-topic-badge">
            {zh ? topic.title : topic.titleEn}
          </span>
          <span className="vl-play">
            <Icon name="play" />
          </span>
          <span className="vl-youtube-label">
            YouTube <span aria-hidden="true">↗</span>
          </span>
          {part && <span className="vl-part">{part}</span>}
          {helper && (
            <span className="vl-low-volume">{t("videoPage.lowVolume")}</span>
          )}
        </div>
        <div className="vl-video-copy">
          <h3>{title}</h3>
          {description && <p>{description}</p>}
          <span className="vl-watch-label">
            {t("videoPage.watch")} <Icon name="arrow" />
          </span>
        </div>
      </a>
      {helper && (
        <section
          className="vl-audio-help"
          aria-label={t("videoPage.audioTools")}
        >
          <button
            type="button"
            aria-expanded={audioOpen}
            aria-controls={audioId}
            onClick={() => setAudioOpen((open) => !open)}
          >
            <Icon name="video" />
            <span>{t("videoPage.audioTools")}</span>
            <span aria-hidden="true">{audioOpen ? "−" : "+"}</span>
          </button>
          <div id={audioId} hidden={!audioOpen}>
            <p>{t("videoPage.audioHelperHint")}</p>
            <a
              href={helper + (zh ? "?hl=zh-TW" : "?hl=en")}
              target="_blank"
              rel="noopener noreferrer"
            >
              {zh ? video.audioHelp!.title : video.audioHelp!.titleEn} ↗{" "}
              <span className="vl-sr-only">{t("videoPage.external")}</span>
            </a>
            <small>{t("videoPage.audioHelperLabel")}</small>
          </div>
        </section>
      )}
    </article>
  );
}
