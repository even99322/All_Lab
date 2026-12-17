import type { ResourceLink, SoftwareResource } from "../software-center/types";
export type VideoCategory = "software" | "equipment" | "lectures" | "official";
export type VideoFilter = VideoCategory | "all";
export type VideoPlaylist = {
  id: string;
  title: string;
  titleEn: string;
  url: string;
};
export type VideoAudioHelp = { title: string; titleEn: string; url: string };
export type VideoTopic = {
  id: string;
  category: VideoCategory;
  title: string;
  titleEn: string;
  description: string;
  descriptionEn: string;
  playlistUrl: string | null;
  playlistSourceUrl: string | null;
  playlists?: readonly VideoPlaylist[];
  displayOrder: number;
};
export type TutorialVideo = {
  id: string;
  topicId: string;
  title: string;
  titleEn: string;
  description: string | null;
  descriptionEn: string | null;
  part: string | null;
  partEn: string | null;
  audioHelp?: VideoAudioHelp;
  youtubeUrl: string | null;
  thumbnailUrl: string | null;
  status: "published" | "pending";
  sourceUrl: string | null;
  displayOrder: number;
};
export type OfficialVideoSource = {
  id: string;
  topicId: string;
  title: string;
  titleEn: string;
  provider: string;
  providerEn: string;
  description: string;
  descriptionEn: string;
  link: ResourceLink;
  logo?: SoftwareResource["logo"];
  displayOrder: number;
};
export type VideoCatalog = {
  topics: readonly VideoTopic[];
  videos: readonly TutorialVideo[];
  officialSources?: readonly OfficialVideoSource[];
};

export type PlaylistCollection = {
  id: string;
  topicId: string;
  category: VideoCategory;
  title: string;
  titleEn: string;
  url: string;
};
