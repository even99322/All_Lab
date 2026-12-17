import { cleanup, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { renderAt } from "../../test/render";
import { useI18n } from "../../i18n/useI18n";
import { videoCatalog } from "./catalog";
import { VideoLibraryPage } from "./VideoLibraryPage";
import type { TutorialVideo, VideoCatalog } from "./types";
const video: TutorialVideo = {
  id: "test-hfss-1",
  topicId: "hfss",
  title: "HFSS 入門",
  titleEn: "HFSS introduction",
  description: "建立模型與網格",
  descriptionEn: "Build a model and mesh",
  part: "Part 1",
  partEn: "Part 1",
  youtubeUrl: "https://youtu.be/oOH6hVP6vcA",
  thumbnailUrl: null,
  status: "published",
  sourceUrl: null,
  displayOrder: 1,
};
const catalog: VideoCatalog = {
  ...videoCatalog,
  officialSources: [],
  topics: videoCatalog.topics.map((t) =>
    t.id === "hfss"
      ? {
          ...t,
          playlists: [],
          playlistUrl:
            "https://www.youtube.com/playlist?list=PLQMtm0_chcLwSrQxxyxTqMsDlQJrGVb7m",
        }
      : { ...t, playlistUrl: null, playlists: [] },
  ),
  videos: [
    video,
    {
      ...video,
      id: "test-hfss-2",
      title: "HFSS 網格",
      titleEn: "HFSS mesh",
      part: "Part 2",
      partEn: "Part 2",
      displayOrder: 2,
    },
    {
      ...video,
      id: "test-vna",
      topicId: "vna",
      title: "VNA 校正",
      titleEn: "VNA calibration",
      part: null,
      partEn: null,
      description: null,
      descriptionEn: null,
      displayOrder: 3,
    },
  ],
};
const topic = (id: string) =>
  document.querySelector<HTMLButtonElement>(`[data-video-topic="${id}"]`)!;
const category = (id: string) =>
  document.querySelector<HTMLButtonElement>(`[data-video-category="${id}"]`)!;
afterEach(() => {
  cleanup();
  localStorage.clear();
});
describe("video library interactions", () => {
  it("integrates supplied videos, the professor playlist and both official sources", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/videos", <VideoLibraryPage />);
    expect(screen.getByRole("status")).toHaveTextContent(
      "11 部影片 · 1 個播放清單 · 2 個官方教學入口",
    );
    expect(document.querySelectorAll("[data-video-id]")).toHaveLength(11);
    await user.click(category("official"));
    expect(document.querySelectorAll("[data-official-source]")).toHaveLength(2);
    expect(document.querySelector(".vl-official-card .vl-play")).toBeNull();
    expect(screen.queryByTestId("hfss-software-access")).toBeNull();
    await user.click(topic("official-tailscale"));
    expect(document.querySelectorAll("[data-official-source]")).toHaveLength(1);
    const source = within(
      document.querySelector<HTMLElement>("[data-official-source]")!,
    );
    expect(source.getByRole("link")).toHaveAttribute(
      "href",
      "https://tailscale.com/docs/how-to/quickstart",
    );
    expect(source.getByRole("link")).toHaveAttribute("target", "_blank");
    expect(source.getByText("官方教學頁")).toBeInTheDocument();
    await user.type(screen.getByRole("searchbox"), "PING");
    expect(document.querySelectorAll("[data-official-source]")).toHaveLength(0);
    await user.click(topic("all"));
    expect(document.querySelectorAll("[data-official-source]")).toHaveLength(1);
  });
  it("combines category/topic/search, preserves search on category switches, and resets topic", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/videos", <VideoLibraryPage catalog={catalog} />);
    expect(screen.getByRole("status")).toHaveTextContent("3 部影片");
    await user.click(category("software"));
    await user.click(topic("hfss"));
    await user.type(screen.getByRole("searchbox"), "Part 2");
    expect(document.querySelectorAll("[data-video-id]")).toHaveLength(1);
    expect(screen.getByRole("status")).toHaveTextContent("1 部影片");
    await user.click(category("equipment"));
    expect(screen.getByRole("searchbox")).toHaveValue("Part 2");
    expect(topic("hfss")).toBeNull();
    expect(topic("all")).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByTestId("hfss-software-access")).toBeNull();
    expect(
      screen.getByRole("heading", { name: "找不到符合的影片" }),
    ).toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: /重設篩選/ })[0]!);
    expect(screen.getByRole("searchbox")).toHaveValue("");
    expect(screen.getByRole("status")).toHaveTextContent("3 部影片");
  });
  it("keeps compact selectors and desktop filters in sync while preserving search", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/videos", <VideoLibraryPage catalog={catalog} />);
    const categories = screen.getByRole("combobox", { name: "影片分類" });
    const topics = screen.getByRole("combobox", { name: "主題" });
    await user.selectOptions(categories, "software");
    await user.selectOptions(topics, "hfss");
    await user.type(screen.getByRole("searchbox"), "Part 2");
    expect(category("software")).toHaveAttribute("aria-pressed", "true");
    expect(topic("hfss")).toHaveAttribute("aria-pressed", "true");
    expect(document.querySelectorAll("[data-video-id]")).toHaveLength(1);
    await user.selectOptions(categories, "equipment");
    expect(topics).toHaveValue("all");
    expect(within(topics).queryByRole("option", { name: "HFSS" })).toBeNull();
    expect(screen.getByRole("searchbox")).toHaveValue("Part 2");
    expect(screen.getByRole("status")).toHaveTextContent("0 部影片");
    await user.click(category("software"));
    expect(categories).toHaveValue("software");
    await user.click(topic("hfss"));
    expect(topics).toHaveValue("hfss");
  });
  it("keeps access information on Software & Code rather than any video topic", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/videos", <VideoLibraryPage />);
    await user.click(category("software"));
    await user.click(topic("hfss"));
    expect(document.querySelectorAll("[data-video-id]")).toHaveLength(4);
    expect(screen.queryByTestId("hfss-software-access")).toBeNull();
    await user.type(screen.getByRole("searchbox"), "不存在的影片");
    expect(screen.queryByTestId("hfss-software-access")).toBeNull();
  });
  it("provides a standalone professor playlist and the two PING series links", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/videos", <VideoLibraryPage />);
    await user.click(category("lectures"));
    expect(screen.getByRole("status")).toHaveTextContent(
      "0 部影片 · 1 個播放清單",
    );
    const collection = within(
      document.querySelector<HTMLElement>("[data-playlist-id]")!,
    );
    expect(collection.getByRole("link")).toHaveAttribute(
      "href",
      "https://www.youtube.com/playlist?list=PLyJNIBpbTTO4lwDzbwgijmQGdQ-zPjw-e",
    );
    expect(collection.getByRole("link")).toHaveAttribute("target", "_blank");
    await user.click(category("official"));
    await user.click(topic("official-ping-slicer"));
    expect(document.querySelectorAll("[data-video-id]")).toHaveLength(2);
    expect(document.querySelectorAll(".vl-playlists a")).toHaveLength(2);
    expect(
      document.querySelector("[data-video-id='ping-slicer21-guide'] a"),
    ).toHaveAttribute(
      "href",
      "https://www.youtube.com/watch?v=jZnKwA951S4&list=PLPTBQho-JDETQPQyKcPShw1hqtpUDeAiy&index=1",
    );
  });
  it("reveals optional low-volume help on the selected video while keeping its direct YouTube action", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/videos", <VideoLibraryPage />);
    const scope = within(
      document.querySelector<HTMLElement>(
        "[data-video-id='hfss-complete-updated']",
      )!,
    );
    expect(scope.getByText("影片音量較低")).toBeInTheDocument();
    expect(scope.queryByRole("link", { name: /Volume Master/ })).toBeNull();
    const watch = scope.getByRole("link", {
      name: /觀看「HFSS 新版完整教學」/,
    });
    expect(watch).toHaveAttribute("target", "_blank");
    expect(watch).toHaveAttribute(
      "href",
      "https://www.youtube.com/watch?v=Ei64uEF_KAQ",
    );
    fireEvent.click(watch);
    expect(scope.getByRole("button", { name: /選用音量/ })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(scope.getByRole("link", { name: /Volume Master/ })).toHaveAttribute(
      "href",
      "https://chromewebstore.google.com/detail/volume-master/jghecgabfgfdldnmbfkhmffcabddioke?hl=zh-TW",
    );
    expect(document.querySelectorAll(".vl-audio-help")).toHaveLength(1);
    await user.click(scope.getByRole("button", { name: /選用音量/ }));
    expect(scope.queryByRole("link", { name: /Volume Master/ })).toBeNull();
  });
  it("opens validated YouTube cards/playlists externally without an embedded player", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/videos", <VideoLibraryPage catalog={catalog} />);
    await user.click(topic("hfss"));
    const link = screen.getByRole("link", { name: /觀看「HFSS 入門」/ });
    expect(link).toHaveAttribute(
      "href",
      "https://www.youtube.com/watch?v=oOH6hVP6vcA",
    );
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(
      screen.getByRole("link", { name: /開啟 YouTube 播放清單/ }),
    ).toHaveAttribute(
      "href",
      "https://www.youtube.com/playlist?list=PLQMtm0_chcLwSrQxxyxTqMsDlQJrGVb7m",
    );
    expect(document.querySelector("iframe,video")).toBeNull();
    const image = link.querySelector("img")!;
    expect(image).toHaveAttribute("loading", "lazy");
    fireEvent.error(image);
    expect(within(link).getByText("縮圖暫時無法載入")).toBeInTheDocument();
    expect(link).toHaveAttribute(
      "href",
      "https://www.youtube.com/watch?v=oOH6hVP6vcA",
    );
  });
  it("handles an empty catalog and invalid supplied links with no ineffective video actions", () => {
    renderAt(
      "/workspace/videos",
      <VideoLibraryPage
        catalog={{
          ...catalog,
          topics: catalog.topics.map((t) => ({
            ...t,
            playlistUrl: null,
            playlists: [],
          })),
          videos: [
            { ...video, youtubeUrl: null },
            { ...video, id: "bad", youtubeUrl: "javascript:alert(1)" },
          ],
        }}
      />,
    );
    expect(screen.getByRole("status")).toHaveTextContent("0 部影片");
    expect(
      screen.getByRole("heading", { name: "教學影片準備中" }),
    ).toBeInTheDocument();
    expect(document.querySelectorAll("[data-video-id]")).toHaveLength(0);
  });
  it("supports keyboard category controls, new dynamic topics and native focus", async () => {
    const user = userEvent.setup();
    renderAt(
      "/workspace/videos",
      <VideoLibraryPage
        catalog={{
          ...catalog,
          topics: [
            ...catalog.topics,
            {
              ...catalog.topics[0]!,
              id: "new",
              title: "新主題",
              titleEn: "New topic",
              displayOrder: 7,
            },
          ],
        }}
      />,
    );
    category("all").focus();
    await user.keyboard("{ArrowRight}");
    expect(category("software")).toHaveFocus();
    expect(category("software")).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "新主題" })).toBeInTheDocument();
    await user.keyboard("{End}");
    expect(category("official")).toHaveFocus();
    expect(topic("hfss")).toBeNull();
    await user.keyboard("{Home}");
    expect(category("all")).toHaveFocus();
  });
  it("uses the existing locale provider without software-access text in the video page", async () => {
    function LocalePage() {
      const { setLocale } = useI18n();
      return (
        <>
          <button onClick={() => setLocale("en")}>English</button>
          <VideoLibraryPage catalog={catalog} />
        </>
      );
    }
    const user = userEvent.setup();
    renderAt("/workspace/videos", <LocalePage />);
    await user.click(topic("hfss"));
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Explore. Learn. Experiment.",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Software Tutorials/ }),
    ).toBeInTheDocument();
    expect(screen.queryByTestId("hfss-software-access")).toBeNull();
    expect(screen.getByRole("status")).toHaveTextContent("2 videos");
  });
});

it("opens the existing VNA calibration topic from course query parameters", () => {
  renderAt(
    "/workspace/videos?category=equipment&topic=vna",
    <VideoLibraryPage catalog={catalog} />,
  );
  expect(screen.getByRole("button", { name: "VNA" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(screen.getByRole("link", { name: /VNA 校正/ })).toBeInTheDocument();
  expect(
    screen.queryByRole("link", { name: /HFSS 入門/ }),
  ).not.toBeInTheDocument();
});
