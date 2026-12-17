import { describe, expect, it } from "vitest";
import { videoCatalog } from "./catalog";
import {
  displayableOfficialSources,
  playlistCollections,
  filterPlaylistCollections,
  audioHelperUrl,
  filterOfficialSources,
  displayableVideos,
  filterVideos,
  topicsForCategory,
  videoThumbnail,
  youtubePlaylist,
  youtubeVideo,
} from "./filtering";
import type { TutorialVideo, VideoCatalog } from "./types";
const sample: TutorialVideo = {
  id: "test-one",
  topicId: "hfss",
  title: "電磁場基礎",
  titleEn: "Fields introduction",
  description: "模型與求解",
  descriptionEn: "Modeling and solving",
  part: "Part 1",
  partEn: "Part 1",
  youtubeUrl: "https://www.youtube.com/watch?v=oOH6hVP6vcA",
  thumbnailUrl: null,
  status: "published",
  sourceUrl: null,
  displayOrder: 1,
};
const catalog: VideoCatalog = {
  ...videoCatalog,
  officialSources: [],
  videos: [
    sample,
    {
      ...sample,
      id: "test-two",
      title: "電磁場進階",
      titleEn: "Advanced fields",
      part: "Part 2",
      partEn: "Part 2",
      displayOrder: 2,
    },
    {
      ...sample,
      id: "test-vna",
      topicId: "vna",
      title: "量測校正",
      titleEn: "Measurement calibration",
      displayOrder: 3,
    },
  ],
};
describe("video library data and filtering", () => {
  it("shares existing official tutorial URLs, separates page sources from video counts, and filters them", () => {
    const sources = displayableOfficialSources(videoCatalog);
    expect(sources.map((source) => source.providerEn)).toEqual([
      "PING Slicer",
      "Tailscale VPN",
    ]);
    expect(displayableVideos(videoCatalog)).toHaveLength(11);
    expect(
      filterOfficialSources(videoCatalog, "official", "all", "PING"),
    ).toHaveLength(1);
    expect(filterOfficialSources(videoCatalog, "software", "all", "")).toEqual(
      [],
    );
    expect(filterOfficialSources(videoCatalog, "all", "hfss", "")).toEqual([]);
    expect(
      displayableOfficialSources({
        ...videoCatalog,
        officialSources: [
          {
            ...sources[0]!,
            link: { ...sources[0]!.link, url: "javascript:alert(1)" },
          },
          {
            ...sources[1]!,
            link: { ...sources[1]!.link, verification: "pending" },
          },
        ],
      }),
    ).toEqual([]);
  });
  it("publishes exactly the supplied videos and three functional playlists without inventing lecture videos", () => {
    expect(displayableVideos(videoCatalog)).toHaveLength(11);
    expect(filterVideos(videoCatalog, "software", "all", "")).toHaveLength(6);
    expect(filterVideos(videoCatalog, "equipment", "all", "")).toHaveLength(3);
    expect(filterVideos(videoCatalog, "official", "all", "")).toHaveLength(2);
    expect(filterVideos(videoCatalog, "lectures", "all", "")).toHaveLength(0);
    expect(
      videoCatalog.videos.every((v) => v.part === null && v.partEn === null),
    ).toBe(true);
    const professor = playlistCollections(videoCatalog);
    expect(professor).toHaveLength(1);
    expect(professor[0]?.url).toBe(
      "https://www.youtube.com/playlist?list=PLyJNIBpbTTO4lwDzbwgijmQGdQ-zPjw-e",
    );
    expect(
      filterPlaylistCollections(videoCatalog, "lectures", "all", "教授"),
    ).toHaveLength(1);
    expect(
      filterPlaylistCollections(videoCatalog, "software", "all", ""),
    ).toHaveLength(0);
    expect(
      filterPlaylistCollections(videoCatalog, "lectures", "vna", ""),
    ).toHaveLength(0);
    expect(
      videoCatalog.topics.find((t) => t.id === "official-ping-slicer")
        ?.playlists,
    ).toHaveLength(2);
  });
  it("canonicalizes supported YouTube video links without carrying tracking parameters", () => {
    for (const url of [
      "https://www.youtube.com/watch?v=oOH6hVP6vcA&t=3",
      "https://youtu.be/oOH6hVP6vcA?si=track",
      "https://www.youtube.com/embed/oOH6hVP6vcA",
      "https://www.youtube.com/shorts/oOH6hVP6vcA",
    ]) {
      expect(youtubeVideo(url)).toEqual({
        id: "oOH6hVP6vcA",
        href: "https://www.youtube.com/watch?v=oOH6hVP6vcA",
      });
    }
  });
  it("preserves valid series list and index while dropping tracking and invalid indices", () => {
    const base =
      "https://www.youtube.com/watch?v=jZnKwA951S4&list=PLPTBQho-JDETQPQyKcPShw1hqtpUDeAiy";
    expect(youtubeVideo(base + "&index=1&si=tracking")?.href).toBe(
      base + "&index=1",
    );
    for (const index of ["0", "-1", "word", "10000"])
      expect(youtubeVideo(base + "&index=" + index)?.href).toBe(base);
    expect(
      youtubeVideo("https://youtu.be/jZnKwA951S4?list=bad&index=1")?.href,
    ).toBe("https://www.youtube.com/watch?v=jZnKwA951S4");
  });
  it("offers only the supplied optional extension store destination", () => {
    const good =
      "https://chromewebstore.google.com/detail/volume-master/jghecgabfgfdldnmbfkhmffcabddioke";
    expect(audioHelperUrl(good + "?hl=zh-TW&pli=1")).toBe(good);
    for (const bad of [
      null,
      "#",
      "javascript:alert(1)",
      good.replace("https:", "http:"),
      good.replace("chromewebstore.google.com", "example.com"),
      good.replace("https://", "https://secret@"),
    ])
      expect(audioHelperUrl(bad)).toBeNull();
  });
  it("rejects missing, malformed and unsafe destinations", () => {
    for (const url of [
      null,
      "",
      "#",
      "javascript:alert(1)",
      "http://www.youtube.com/watch?v=oOH6hVP6vcA",
      "https://youtube.com.example.com/watch?v=oOH6hVP6vcA",
      "https://user:secret@www.youtube.com/watch?v=oOH6hVP6vcA",
      "https://www.youtube.com:444/watch?v=oOH6hVP6vcA",
      "https://www.youtube.com/watch?v=short",
      "https://youtu.be/oOH6hVP6vcA/evil",
    ]) {
      expect(youtubeVideo(url)).toBeNull();
    }
  });
  it("validates optional playlists separately from individual videos", () => {
    const list =
      "https://www.youtube.com/playlist?list=PLQMtm0_chcLwSrQxxyxTqMsDlQJrGVb7m";
    expect(youtubePlaylist(list)).toBe(list);
    expect(youtubeVideo(list)).toBeNull();
    for (const url of [
      null,
      "https://example.com/playlist?list=PLQMtm0_chcLwSrQxxyxTqMsDlQJrGVb7m",
      "https://www.youtube.com/playlist?list=bad",
    ]) {
      expect(youtubePlaylist(url)).toBeNull();
    }
  });
  it("derives a thumbnail for missing/unsafe optional image data", () => {
    const fallback = "https://i.ytimg.com/vi/oOH6hVP6vcA/hqdefault.jpg";
    expect(videoThumbnail(null, "oOH6hVP6vcA")).toBe(fallback);
    expect(
      videoThumbnail("https://private.local/image.jpg", "oOH6hVP6vcA"),
    ).toBe(fallback);
    expect(
      videoThumbnail(
        "https://i.ytimg.com/vi/oOH6hVP6vcA/mqdefault.jpg",
        "oOH6hVP6vcA",
      ),
    ).toBe("https://i.ytimg.com/vi/oOH6hVP6vcA/mqdefault.jpg");
  });
  it("combines category, topic and bilingual multi-word search without an implicit reset", () => {
    expect(
      filterVideos(catalog, "software", "hfss", "fields Part 2").map(
        (v) => v.id,
      ),
    ).toEqual(["test-two"]);
    expect(filterVideos(catalog, "all", "all", "模型")).toHaveLength(3);
    expect(filterVideos(catalog, "equipment", "all", "HFSS")).toEqual([]);
    expect(filterVideos(catalog, "software", "vna", "")).toEqual([]);
    expect(filterVideos(catalog, "all", "all", "missing")).toEqual([]);
  });
  it("keeps multiple parts per topic and derives dynamic topics from the catalog", () => {
    expect(filterVideos(catalog, "all", "hfss", "").map((v) => v.id)).toEqual([
      "test-one",
      "test-two",
    ]);
    expect(topicsForCategory(catalog, "equipment").map((t) => t.id)).toEqual([
      "vna",
      "time-domain",
    ]);
    expect(
      topicsForCategory(
        {
          ...catalog,
          topics: [
            ...catalog.topics,
            {
              ...catalog.topics[0]!,
              id: "extra",
              title: "Extra",
              titleEn: "Extra",
              displayOrder: 6,
            },
          ],
        },
        "software",
      ).map((t) => t.id),
    ).toContain("extra");
  });
  it("excludes unprovided, pending, malformed and unknown-topic data from playable counts", () => {
    expect(
      displayableVideos({
        ...catalog,
        videos: [
          { ...sample, status: "pending" },
          { ...sample, youtubeUrl: null },
          { ...sample, youtubeUrl: "invalid" },
          { ...sample, topicId: "unknown" },
          { ...sample, title: " " },
        ],
      }),
    ).toEqual([]);
    expect(displayableVideos({ topics: [], videos: [] })).toEqual([]);
  });
});
