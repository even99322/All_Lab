/**
 * Feature readiness as of the NAS backend (Hub 1.0.71 / qel-web).
 * `status` is what works on the live site today; `kind` is what the rest needs.
 * Keep this list honest: update it in the same change that connects a feature.
 */
export type ReadinessFilter = "all" | "implementation" | "content" | "service";
export type ReadinessStatus = "done" | "partial" | "todo";
export const readinessItems = [
  {
    id: "login",
    kind: "service",
    status: "done",
    zh: "實驗室帳號登入",
    en: "Lab account sign-in",
    bodyZh:
      "已完成：用實驗室帳號（跟論文庫、平台同一組）登入，經 NAS 驗證，網站不存密碼。不開放自行註冊，帳號由站長在論文庫建立；停權或已轉校友的帳號不能登入網站。",
    bodyEn:
      "Done: sign in with the lab account (the same as the paper library and platform), checked by the NAS; the site stores no passwords. No self-registration — the owner creates accounts in the paper library. Suspended or graduated accounts cannot sign in.",
  },
  {
    id: "profiles",
    kind: "service",
    status: "done",
    zh: "個人資料與成員卡片",
    en: "Profiles and member cards",
    bodyZh:
      "已完成：成員登入後編輯自己的卡片、上傳頭像，存在 NAS 並更新公開成員頁。第一次登入依名字自動對到卡片；對不到的由工作人員在「成員與白名單」填帳號；新成員第一次儲存會自動建立卡片。",
    bodyEn:
      "Done: members edit their own card and upload a photo after signing in; it is stored on the NAS and updates the public People page. Accounts match their card by name at first sign-in; staff fill in unmatched accounts; a new member's first save creates a card.",
  },
  {
    id: "alumni-account",
    kind: "service",
    status: "done",
    zh: "校友共用帳號",
    en: "Shared alumni account",
    bodyZh:
      "已完成：共用帳號 ccuqel_alumnus（站長在論文庫建立、設密碼）只能編輯校友卡片，其他內容只能瀏覽；修改先送出待核准，站長或工作人員在「校友卡片核准與還原」核准後才公開，每次公開保留舊版（最多 10 版）可還原。",
    bodyEn:
      "Done: the shared account ccuqel_alumnus (created by the owner in the paper library) edits alumni cards only and browses everything else; changes wait for the owner or staff to approve them before going public, and every published change keeps the previous version (up to 10) to restore.",
  },
  {
    id: "graduation",
    kind: "service",
    status: "done",
    zh: "畢業轉校友",
    en: "Graduation to alumni",
    bodyZh:
      "已完成：工作人員一次把成員改為校友——個人帳號不能再登入網站、標記不寄公告信、卡片移到校友區、釋出名額；論文與紀錄保留。",
    bodyEn:
      "Done: staff switch a member to alumni in one step — the personal account can no longer sign in to the site, announcement email is turned off, the card moves to Alumni and the seat is released; theses and records stay.",
  },
  {
    id: "staff-seats",
    kind: "implementation",
    status: "partial",
    zh: "工作人員席次交接",
    en: "Staff seat handover",
    bodyZh:
      "部分完成：站長可以在「成員與白名單」指定或取消工作人員（最多 2 位）；工作人員自己把席次交給別人尚未開放。",
    bodyEn:
      "Partly done: the owner assigns or removes staff (at most two) on Members; staff handing their own seat to someone else is not open yet.",
  },
  {
    id: "theses",
    kind: "service",
    status: "partial",
    zh: "論文與壁報",
    en: "Theses and posters",
    bodyZh:
      "部分完成：放進 NAS 網站資料夾的論文與壁報會自動上架（書目公開、檔案要登入）。從網站上傳論文稿、填公開意願尚未接上（本機 PDF 處理可用）。",
    bodyEn:
      "Partly done: theses and posters placed in the NAS website folder are listed automatically (public bibliography, files after sign-in). Uploading a thesis and consent choices from the site are not connected yet (local PDF preparation works).",
  },
  {
    id: "announcements",
    kind: "service",
    status: "todo",
    zh: "實驗室內部公告與寄信",
    en: "Internal announcements and email",
    bodyZh:
      "尚未完成：公告目前只存在同一個瀏覽器；跨裝置共用、發布後寄信給在學成員（校友不寄）待後端。",
    bodyEn:
      "Not done: announcements stay in one browser. Sharing across devices and emailing current members (not alumni) await the backend.",
  },
  {
    id: "storage",
    kind: "service",
    status: "done",
    zh: "儲存位置",
    en: "Storage locations",
    bodyZh:
      "已完成：所有檔案存在實驗室 NAS 的「實驗室網站」資料夾（site、library、edits）；「儲存位置」顯示 NAS 回報的容量、各類檔案的資料夾與大小，規劃存在 NAS。雲端硬碟尚未接上（需要時再加）。",
    bodyEn:
      "Done: every file is kept in the lab NAS website folder (site, library, edits). Storage locations shows the NAS-reported capacity and each kind's folder and size; the plan is stored on the NAS. Cloud drives are not connected (add one when needed).",
  },
  {
    id: "editor",
    kind: "implementation",
    status: "todo",
    zh: "網站內容與版面編輯",
    en: "Content and layout editing",
    bodyZh:
      "尚未完成：老師、領域論文、連結等內容改 NAS 上的 site/content.json；工作人員的線上編輯、審核及發布工具尚未做。",
    bodyEn:
      "Not done: teacher, bibliography and link content is edited in site/content.json on the NAS; staff online editing, review and publishing are not implemented.",
  },
  {
    id: "academy",
    kind: "implementation",
    status: "partial",
    zh: "Lab Academy 課程總覽",
    en: "Lab Academy course overview",
    bodyZh:
      "部分完成：DC 與 VNA 課程已在儀器頁；Academy 首頁仍待整併既有課程入口。",
    bodyEn:
      "Partly done: DC and VNA lessons work in Instrument Studio. Academy still needs those course entrances.",
  },
  {
    id: "workstations",
    kind: "content",
    status: "todo",
    zh: "工作站頁",
    en: "Workstations",
    bodyZh:
      "尚未完成：只有頁框；需要核准的工作站名稱、用途與使用說明，不會連入實際設備。",
    bodyEn:
      "Not done: only the page shell exists. Approved workstation names, purposes and instructions are needed; no real equipment connection.",
  },
  {
    id: "research",
    kind: "content",
    status: "partial",
    zh: "研究領域與成果",
    en: "Research and highlights",
    bodyZh:
      "部分完成：實驗裝置展示已可使用；研究主題詳細文字與成果故事仍待正式內容。",
    bodyEn:
      "Partly done: the apparatus presentation works. Detailed topic copy and research stories await approved content.",
  },
  {
    id: "news",
    kind: "content",
    status: "todo",
    zh: "公開消息",
    en: "Public news",
    bodyZh:
      "尚未完成：列表與文章頁已有版面，目前沒有已上架文章；需要正式消息、日期與圖片。",
    bodyEn:
      "Not done: list and article layouts exist with no published articles. Approved news, dates and images are needed.",
  },
  {
    id: "public-resources",
    kind: "implementation",
    status: "todo",
    zh: "來賓公開資源頁",
    en: "Public resources",
    bodyZh: "尚未完成：搜尋與分類版面已完成；尚未把現有核准公開連結整併進來。",
    bodyEn:
      "Not done: search and category layouts work. Existing approved public links still need integration.",
  },
] as const satisfies readonly {
  id: string;
  kind: Exclude<ReadinessFilter, "all">;
  status: ReadinessStatus;
  zh: string;
  en: string;
  bodyZh: string;
  bodyEn: string;
}[];
