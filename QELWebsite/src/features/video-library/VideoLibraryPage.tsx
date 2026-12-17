import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import type { TranslationKey } from "../../i18n/resources";
import { routePaths } from "../../routes/routeDefinitions";
import { videoCatalog } from "./catalog";
import {
  displayableOfficialSources,
  playlistCollections,
  filterPlaylistCollections,
  filterOfficialSources,
  displayableVideos,
  filterVideos,
  topicsForCategory,
  youtubePlaylist,
} from "./filtering";
import { PlaylistCollectionCard } from "./PlaylistCollectionCard";
import { OfficialVideoSourceCard } from "./OfficialVideoSourceCard";
import { VideoCard } from "./VideoCard";
import type { VideoCatalog, VideoFilter } from "./types";
import "./video-library.css";

const categories: VideoFilter[] = [
  "all",
  "software",
  "equipment",
  "lectures",
  "official",
];
const categoryKeys: Record<VideoFilter, TranslationKey> = {
  all: "videoPage.all",
  software: "videoPage.software",
  equipment: "videoPage.equipment",
  lectures: "videoPage.lectures",
  official: "videoPage.official",
};
export function VideoLibraryPage({
  catalog = videoCatalog,
}: {
  catalog?: VideoCatalog;
}) {
  const { t, locale } = useI18n();
  const zh = locale === "zh-TW";
  const [params] = useSearchParams();
  const [category, setCategory] = useState<VideoFilter>(() =>
    categories.includes(params.get("category") as VideoFilter)
      ? (params.get("category") as VideoFilter)
      : "all",
  );
  const [topicId, setTopicId] = useState(() =>
    catalog.topics.some((t) => t.id === params.get("topic"))
      ? params.get("topic")!
      : "all",
  );
  const [query, setQuery] = useState("");
  const availableTopics = useMemo(
    () => topicsForCategory(catalog, category),
    [catalog, category],
  );
  const effectiveTopic = availableTopics.some((t) => t.id === topicId)
    ? topicId
    : "all";
  const selectedTopic = availableTopics.find((t) => t.id === effectiveTopic);
  const results = useMemo(
    () => filterVideos(catalog, category, effectiveTopic, query),
    [catalog, category, effectiveTopic, query],
  );
  const officialResults = useMemo(
    () => filterOfficialSources(catalog, category, effectiveTopic, query),
    [catalog, category, effectiveTopic, query],
  );
  const collectionResults = useMemo(
    () => filterPlaylistCollections(catalog, category, effectiveTopic, query),
    [catalog, category, effectiveTopic, query],
  );
  const collections = useMemo(() => playlistCollections(catalog), [catalog]);
  const publishedSources = useMemo(
    () => displayableOfficialSources(catalog),
    [catalog],
  );
  const published = useMemo(() => displayableVideos(catalog), [catalog]);
  const topics = new Map(catalog.topics.map((t) => [t.id, t]));
  const filtered =
    category !== "all" || effectiveTopic !== "all" || Boolean(query.trim());
  const collectionOnly =
    selectedTopic &&
    collections.some((list) => list.topicId === selectedTopic.id);
  const legacyPlaylist = collectionOnly
    ? null
    : youtubePlaylist(selectedTopic?.playlistUrl ?? null);
  const playlists = [
    ...(legacyPlaylist
      ? [
          {
            id: "legacy",
            title: t("videoPage.playlist"),
            titleEn: t("videoPage.playlist"),
            url: legacyPlaylist,
          },
        ]
      : []),
    ...(collectionOnly ? [] : (selectedTopic?.playlists ?? [])),
  ].flatMap((playlist) => {
    const url = youtubePlaylist(playlist.url);
    return url ? [{ ...playlist, url }] : [];
  });
  const chooseCategory = (value: VideoFilter) => {
    setCategory(value);
    setTopicId("all");
  };
  const reset = () => {
    setCategory("all");
    setTopicId("all");
    setQuery("");
  };
  return (
    <main className="page-main workspace-page video-library">
      <Breadcrumb
        items={[
          {
            label: t("workspace.page.dashboard.title"),
            href: routePaths.workspaceDashboard,
          },
          { label: t("workspace.page.video.title") },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header className="vl-hero">
        <div className="vl-hero-copy">
          <p className="vl-eyebrow">
            <span className="vl-status-dot" /> QEL /{" "}
            {t("workspace.page.video.title")}
          </p>
          <h1 aria-label={t("videoPage.headline")}>
            <span>Explore.</span> <span className="vl-accent">Learn.</span>{" "}
            <span>Experiment.</span>
          </h1>
          <p className="vl-hero-description">{t("videoPage.summary")}</p>
          <span className="vl-hero-caption">
            <Icon name="play" />
            {t("videoPage.youtubeOnly")}
          </span>
        </div>
        <div className="vl-hero-art" aria-hidden="true">
          <div className="vl-orbit vl-orbit--one" />
          <div className="vl-orbit vl-orbit--two" />
          <div className="vl-hero-play">
            <Icon name="play" />
          </div>
          <span className="vl-art-index">QEL / LEARNING ARCHIVE</span>
          <span className="vl-art-count">
            04 <small>{t("videoPage.categories")}</small>
          </span>
          <span className="vl-art-corner">↗</span>
        </div>
      </header>
      <section className="vl-discovery" aria-labelledby="video-browse-title">
        <div className="vl-discovery-top">
          <h2 id="video-browse-title">{t("videoPage.browse")}</h2>
          <span>{t("videoPage.singlePage")}</span>
        </div>
        <label className="vl-search" htmlFor="video-search">
          <Icon name="search" />
          <span className="vl-sr-only">{t("videoPage.searchLabel")}</span>
          <input
            id="video-search"
            type="search"
            autoComplete="off"
            placeholder={t("videoPage.searchPlaceholder")}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          {query && (
            <button
              type="button"
              onClick={() => setQuery("")}
              aria-label={t("videoPage.clearSearch")}
            >
              <Icon name="close" />
            </button>
          )}
          <kbd aria-hidden="true">QEL</kbd>
        </label>
        <div className="vl-mobile-filters">
          <label>
            <span>{t("videoPage.categoryLabel")}</span>
            <select
              aria-label={t("videoPage.categoryLabel")}
              value={category}
              onChange={(event) =>
                chooseCategory(event.target.value as VideoFilter)
              }
            >
              {categories.map((value) => (
                <option key={value} value={value}>
                  {t(categoryKeys[value])}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>{t("videoPage.topicLabel")}</span>
            <select
              aria-label={t("videoPage.topicLabel")}
              value={effectiveTopic}
              onChange={(event) => setTopicId(event.target.value)}
            >
              <option value="all">{t("videoPage.allTopics")}</option>
              {availableTopics.map((topic) => (
                <option key={topic.id} value={topic.id}>
                  {zh ? topic.title : topic.titleEn}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div
          className="vl-category-control"
          role="group"
          aria-label={t("videoPage.categoryLabel")}
        >
          {categories.map((c, i) => (
            <button
              type="button"
              key={c}
              data-video-category={c}
              aria-pressed={category === c}
              onClick={() => chooseCategory(c)}
              onKeyDown={(e) => {
                if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key))
                  return;
                e.preventDefault();
                const index =
                  e.key === "Home"
                    ? 0
                    : e.key === "End"
                      ? categories.length - 1
                      : (i +
                          (e.key === "ArrowRight" ? 1 : -1) +
                          categories.length) %
                        categories.length;
                const next = categories[index]!;
                chooseCategory(next);
                e.currentTarget.parentElement
                  ?.querySelector<HTMLButtonElement>(
                    `[data-video-category="${next}"]`,
                  )
                  ?.focus();
              }}
            >
              <span>{t(categoryKeys[c])}</span>
              <small>
                {(
                  published.filter(
                    (v) => c === "all" || topics.get(v.topicId)?.category === c,
                  ).length +
                  (c === "all" || c === "official"
                    ? publishedSources.length
                    : 0) +
                  collections.filter(
                    (list) => c === "all" || list.category === c,
                  ).length
                )
                  .toString()
                  .padStart(2, "0")}
              </small>
            </button>
          ))}
        </div>
        <div className="vl-topic-row">
          <span className="vl-topic-label">{t("videoPage.topicLabel")}</span>
          <div
            className="vl-topics"
            role="group"
            aria-label={t("videoPage.topicLabel")}
          >
            <button
              type="button"
              aria-pressed={effectiveTopic === "all"}
              data-video-topic="all"
              onClick={() => setTopicId("all")}
            >
              {t("videoPage.allTopics")}
            </button>
            {availableTopics.map((topic) => (
              <button
                type="button"
                key={topic.id}
                data-video-topic={topic.id}
                aria-pressed={effectiveTopic === topic.id}
                onClick={() => setTopicId(topic.id)}
              >
                {zh ? topic.title : topic.titleEn}
              </button>
            ))}
          </div>
        </div>
      </section>
      {category === "official" && (
        <p className="vl-official-note">{t("videoPage.officialHint")}</p>
      )}
      <section className="vl-results" aria-labelledby="video-results-title">
        <header className="vl-results-heading">
          <div>
            <p className="vl-eyebrow">
              {selectedTopic
                ? zh
                  ? selectedTopic.description
                  : selectedTopic.descriptionEn
                : t("videoPage.collection")}
            </p>
            <h2 id="video-results-title">
              {selectedTopic
                ? zh
                  ? selectedTopic.title
                  : selectedTopic.titleEn
                : t(categoryKeys[category])}
            </h2>
          </div>
          <div className="vl-results-meta">
            <span role="status" aria-live="polite" aria-atomic="true">
              {t("videoPage.resultCount", { count: results.length })}
              {collectionResults.length > 0 && (
                <>
                  {" "}
                  {" · "}
                  {t("videoPage.playlistCount", {
                    count: collectionResults.length,
                  })}
                </>
              )}
              {officialResults.length > 0 && (
                <>
                  {" · "}
                  {t("videoPage.sourceCount", {
                    count: officialResults.length,
                  })}
                </>
              )}
            </span>
            {filtered && (
              <button type="button" className="vl-reset" onClick={reset}>
                <Icon name="reset" />
                {t("videoPage.reset")}
              </button>
            )}
          </div>
        </header>
        {playlists.length > 0 && (
          <nav className="vl-playlists" aria-label={t("videoPage.playlists")}>
            {playlists.map((playlist) => (
              <a
                className="vl-playlist-link"
                key={playlist.id}
                href={playlist.url}
                target="_blank"
                rel="noopener noreferrer"
              >
                <Icon name="video" />
                <span>{zh ? playlist.title : playlist.titleEn}</span>
                <span aria-hidden="true">↗</span>
                <span className="vl-sr-only">{t("videoPage.external")}</span>
              </a>
            ))}
          </nav>
        )}
        {results.length ||
        officialResults.length ||
        collectionResults.length ? (
          <div className="vl-video-grid">
            {collectionResults.map((collection) => (
              <PlaylistCollectionCard
                key={collection.id}
                collection={collection}
              />
            ))}
            {officialResults.map((source) => (
              <OfficialVideoSourceCard key={source.id} source={source} />
            ))}
            {results.map((video) => (
              <VideoCard
                key={video.id}
                video={video}
                topic={topics.get(video.topicId)!}
              />
            ))}
          </div>
        ) : (
          <div className="vl-empty">
            <span className="vl-empty-icon">
              <Icon name={query.trim() ? "search" : "video"} />
            </span>
            <p className="vl-eyebrow">
              {query.trim() ? "NO MATCHES" : "QEL / CURATION IN PROGRESS"}
            </p>
            <h3>
              {t(query.trim() ? "videoPage.noResults" : "videoPage.emptyTitle")}
            </h3>
            <p>
              {t(
                query.trim()
                  ? "videoPage.noResultsHint"
                  : "videoPage.emptyHint",
              )}
            </p>
            {filtered && (
              <button type="button" className="vl-empty-reset" onClick={reset}>
                {t("videoPage.reset")} <Icon name="arrow" />
              </button>
            )}
          </div>
        )}
      </section>
      <footer className="vl-footer">
        <span>QEL / VIDEO LIBRARY</span>
        <p>{t("videoPage.footer")}</p>
      </footer>
    </main>
  );
}
