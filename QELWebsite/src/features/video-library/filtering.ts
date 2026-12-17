import { publicResourceUrl } from "../software-center/resources";
import type {
  OfficialVideoSource,
  PlaylistCollection,
  TutorialVideo,
  VideoCatalog,
  VideoFilter,
  VideoTopic,
} from "./types";
const videoIdPattern = /^[A-Za-z0-9_-]{11}$/;
const playlistIdPattern = /^[A-Za-z0-9_-]{10,100}$/;
const youtubeHosts = new Set([
  "youtube.com",
  "www.youtube.com",
  "m.youtube.com",
  "music.youtube.com",
]);

function parseYouTubeUrl(value: string | null): URL | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" &&
      !url.username &&
      !url.password &&
      !url.port &&
      (youtubeHosts.has(url.hostname) || url.hostname === "youtu.be")
      ? url
      : null;
  } catch {
    return null;
  }
}
export function youtubeVideo(
  value: string | null,
): { id: string; href: string } | null {
  const url = parseYouTubeUrl(value);
  if (!url) return null;
  const id =
    url.hostname === "youtu.be"
      ? url.pathname.slice(1)
      : url.pathname === "/watch"
        ? url.searchParams.get("v")
        : /^\/(shorts|embed)\//.test(url.pathname)
          ? url.pathname.split("/")[2]
          : null;
  if (!id || !videoIdPattern.test(id)) return null;
  const destination = new URL("https://www.youtube.com/watch");
  destination.searchParams.set("v", id);
  const list = url.searchParams.get("list");
  if (list && playlistIdPattern.test(list)) {
    destination.searchParams.set("list", list);
    const index = url.searchParams.get("index");
    if (index && /^[1-9][0-9]{0,3}$/.test(index))
      destination.searchParams.set("index", index);
  }
  return { id, href: destination.href };
}
export function youtubePlaylist(value: string | null): string | null {
  const url = parseYouTubeUrl(value);
  const id = url?.searchParams.get("list");
  return url &&
    youtubeHosts.has(url.hostname) &&
    ["/playlist", "/watch"].includes(url.pathname) &&
    id &&
    playlistIdPattern.test(id)
    ? `https://www.youtube.com/playlist?list=${id}`
    : null;
}
export function videoThumbnail(value: string | null, videoId: string): string {
  if (value) {
    try {
      const url = new URL(value);
      if (
        url.protocol === "https:" &&
        !url.username &&
        !url.password &&
        !url.port &&
        ["i.ytimg.com", "img.youtube.com"].includes(url.hostname) &&
        /^\/vi(_webp)?\/[A-Za-z0-9_-]{11}\/[A-Za-z0-9_.-]+$/.test(url.pathname)
      )
        return url.href;
    } catch {
      /* Use YouTube's standard thumbnail when the optional URL is invalid. */
    }
  }
  return `https://i.ytimg.com/vi/${videoId}/hqdefault.jpg`;
}
export function topicsForCategory(
  catalog: VideoCatalog,
  category: VideoFilter,
): VideoTopic[] {
  return catalog.topics
    .filter((t) => category === "all" || t.category === category)
    .sort((a, b) => a.displayOrder - b.displayOrder);
}
export function displayableVideos(catalog: VideoCatalog): TutorialVideo[] {
  const known = new Set(catalog.topics.map((t) => t.id));
  return catalog.videos
    .filter(
      (v) =>
        v.status === "published" &&
        v.title.trim() &&
        v.titleEn.trim() &&
        known.has(v.topicId) &&
        youtubeVideo(v.youtubeUrl),
    )
    .sort((a, b) => a.displayOrder - b.displayOrder);
}
export function filterVideos(
  catalog: VideoCatalog,
  category: VideoFilter,
  topicId: string,
  query: string,
): TutorialVideo[] {
  const topics = new Map(catalog.topics.map((t) => [t.id, t]));
  const terms = query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  return displayableVideos(catalog).filter((v) => {
    const t = topics.get(v.topicId)!;
    if (
      (category !== "all" && t.category !== category) ||
      (topicId !== "all" && t.id !== topicId)
    )
      return false;
    const searchable = [
      v.title,
      v.titleEn,
      v.description,
      v.descriptionEn,
      v.part,
      v.partEn,
      t.title,
      t.titleEn,
      t.description,
      t.descriptionEn,
    ]
      .join(" ")
      .toLocaleLowerCase();
    return terms.every((term) => searchable.includes(term));
  });
}

export function displayableOfficialSources(
  catalog: VideoCatalog,
): OfficialVideoSource[] {
  const topics = new Map(catalog.topics.map((topic) => [topic.id, topic]));
  return (catalog.officialSources ?? [])
    .filter(
      (source) =>
        topics.get(source.topicId)?.category === "official" &&
        source.link.audience === "public" &&
        publicResourceUrl(source.link, "official")?.startsWith("https://"),
    )
    .sort((a, b) => a.displayOrder - b.displayOrder);
}
export function filterOfficialSources(
  catalog: VideoCatalog,
  category: VideoFilter,
  topicId: string,
  query: string,
): OfficialVideoSource[] {
  if (category !== "all" && category !== "official") return [];
  const terms = query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  return displayableOfficialSources(catalog).filter((source) => {
    if (topicId !== "all" && source.topicId !== topicId) return false;
    const searchable = [
      source.title,
      source.titleEn,
      source.provider,
      source.providerEn,
      source.description,
      source.descriptionEn,
      "官方下載與教學入口 Official download and tutorial resources",
    ]
      .join(" ")
      .toLocaleLowerCase();
    return terms.every((term) => searchable.includes(term));
  });
}

export function audioHelperUrl(value: string | null): string | null {
  try {
    const url = new URL(value ?? "");
    if (
      url.protocol === "https:" &&
      url.hostname === "chromewebstore.google.com" &&
      !url.username &&
      !url.password &&
      !url.port &&
      url.pathname === "/detail/volume-master/jghecgabfgfdldnmbfkhmffcabddioke"
    )
      return "https://chromewebstore.google.com" + url.pathname;
  } catch {
    /* No action for invalid auxiliary URLs. */
  }
  return null;
}

export function playlistCollections(
  catalog: VideoCatalog,
): PlaylistCollection[] {
  const populatedTopics = new Set(
    displayableVideos(catalog).map((video) => video.topicId),
  );
  return catalog.topics
    .filter((topic) => !populatedTopics.has(topic.id))
    .flatMap((topic) => {
      const legacy = youtubePlaylist(topic.playlistUrl);
      const lists = [
        ...(legacy
          ? [
              {
                id: "collection",
                title: topic.title,
                titleEn: topic.titleEn,
                url: legacy,
              },
            ]
          : []),
        ...(topic.playlists ?? []),
      ];
      return lists.flatMap((playlist) => {
        const url = youtubePlaylist(playlist.url);
        return url
          ? [
              {
                ...playlist,
                id: topic.id + "-" + playlist.id,
                topicId: topic.id,
                category: topic.category,
                url,
              },
            ]
          : [];
      });
    });
}
export function filterPlaylistCollections(
  catalog: VideoCatalog,
  category: VideoFilter,
  topicId: string,
  query: string,
): PlaylistCollection[] {
  const terms = query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  return playlistCollections(catalog).filter(
    (list) =>
      (category === "all" || list.category === category) &&
      (topicId === "all" || list.topicId === topicId) &&
      terms.every((term) =>
        [list.title, list.titleEn, "YouTube 播放清單 playlist"]
          .join(" ")
          .toLocaleLowerCase()
          .includes(term),
      ),
  );
}
