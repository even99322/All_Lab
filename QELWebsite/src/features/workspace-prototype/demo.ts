import type { PrototypeState, Article, Category, Project } from "./types";
import { LOCAL_MEMBER } from "./types";
import { paragraph } from "./content";
import { teachingArticles } from "./teachingArticles";
export function createInitialState(
  demo = true,
  at = new Date().toISOString(),
): PrototypeState {
  const base = { createdAt: at, updatedAt: at, revision: 1, demo: true };
  const items: [string, string, Category, string, string][] = [
    [
      "vna-sop",
      "VNA Calibration SOP",
      "instruments",
      "校正前先確認參考平面、校正套件與連接器狀態。此為文章格式示例，不是核准的實機 SOP。",
      "Before calibration, identify reference planes, calibration kit and connector condition. This is a writing example, not an approved operating SOP.",
    ],
    [
      "non-hermitian",
      "Introduction to Non-Hermitian Physics",
      "physics",
      "被動開放模態的有效頻率可包含虛部；必須明示時間相依與振幅衰減慣例。",
      "A passive open mode can have a complex effective frequency. State the time and amplitude-decay convention explicitly.",
    ],
    [
      "yig-cavity",
      "YIG / Cavity Magnonics",
      "physics",
      "宏自旋進動與正規化模態振幅是不同的物理量。請使用互動實驗室中的已驗證教學模型。",
      "Macrospin precession and a normalized modal amplitude represent different quantities. Explore the validated teaching models in the Interactive Lab.",
    ],
    [
      "log-guide",
      "LabLogViewer Guide",
      "software",
      "本範例整理軟體教學的結構：輸入格式、操作步驟、輸出與限制。桌面程式必須另外安裝。",
      "Organize a software guide around input formats, steps, outputs and limitations. Desktop software must be installed separately.",
    ],
    [
      "hfss-guide",
      "HFSS Simulation Tutorial",
      "software",
      "先記錄幾何、材料、邊界、埠與收斂條件，再記錄模擬結果。本範例不包含真實計算資料。",
      "Record geometry, materials, boundaries, ports and convergence criteria before simulation results. No calculated or measured dataset is included.",
    ],
  ];
  const articles: Article[] = demo
    ? items.map(([id, title, category, zh, en], i) => {
        const teaching = teachingArticles[id];
        return {
          ...base,
          id: "demo-" + id,
          title: teaching?.title ?? title,
          subtitle:
            teaching?.subtitle ??
            "Demo · 示範知識文章 / Example knowledge article",
          author: "Demo editor / 示範編輯者",
          category,
          location:
            i === 0
              ? { area: "instruments", instrumentId: "vna" }
              : { area: "projects", folderId: "" },
          tags: ["Demo", i < 3 ? "Physics" : "Guide"],
          status: "published",
          content: teaching
            ? { type: "doc", content: teaching.body }
            : {
                type: "doc",
                content: [
                  {
                    type: "heading",
                    attrs: { level: 2 },
                    content: [{ type: "text", text: "Overview / 概念" }],
                  },
                  paragraph(zh),
                  paragraph(en),
                  ...(i === 1
                    ? [
                        {
                          type: "blockMath",
                          attrs: {
                            latex: "a(t)=a(0)e^{-i\\omega t-\\gamma t/2}",
                          },
                        },
                      ]
                    : []),
                  {
                    type: "heading",
                    attrs: { level: 2 },
                    content: [{ type: "text", text: "Next steps / 下一步" }],
                  },
                  paragraph(
                    "Demo only. Replace this text with an author-reviewed article. / 僅供示範，請由作者撰寫並審閱正式內容。",
                  ),
                ],
              },
          fileIds: [],
          relatedIds: [],
          references: teaching?.references ?? [],
          labScene: teaching?.labScene ?? "",
          favorite: false,
          history: [],
        };
      })
    : [];
  const projects: Project[] = demo
    ? [
        "Giant Spin Ensemble",
        "CPA / Reflectionless States",
        "Cavity Magnonics",
      ].map((name, i) => ({
        ...base,
        id: "demo-project-" + i,
        name,
        description:
          "Demo · 專案結構示範，沒有真實量測資料。 / Example project structure, without real measurements.",
        type: "research",
        category: "physics",
        status: "active",
        visibility: i === 1 ? "assigned" : "lab",
        members: [
          { memberId: i === 1 ? "demo-member-a" : LOCAL_MEMBER, role: "owner" },
        ],
        tags: ["Demo"],
        fileIds: [],
        sopIds: [articles[i === 0 ? 2 : i === 1 ? 1 : 2]!.id],
      }))
    : [];
  return {
    knowledgeFolders: [],
    schemaVersion: 1,
    revision: 1,
    articles,
    files: [],
    members: [
      { id: LOCAL_MEMBER, name: "Local author / 本機作者", demo: false },
      ...(demo
        ? [
            { id: "demo-member-a", name: "Demo Researcher A", demo: true },
            { id: "demo-member-b", name: "Demo Researcher B", demo: true },
          ]
        : []),
    ],
    projects,
    experiments: [],
    datasets: [],
    notes: [],
    tasks: [],
    activity: demo
      ? [
          {
            id: "demo-initialized",
            at,
            projectId: "",
            action: "demo.loaded",
            label: "Demo data initialized / 示範資料已初始化",
            demo: true,
          },
        ]
      : [],
  };
}
