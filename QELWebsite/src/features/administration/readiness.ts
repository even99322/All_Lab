/** Public delivery inventory, not live authorization or a service probe. */
export type ReadinessFilter = "all" | "implementation" | "content" | "service";
export const readinessItems = [
  {
    id: "login",
    kind: "service",
    zh: "白名單登入",
    en: "Allowlist sign-in",
    bodyZh:
      "已決定：工作人員先把 email 加入白名單才能登入，不開放自行註冊。白名單與帳號密碼的後端由學長負責；本網站只做登入介面並預留接口。",
    bodyEn:
      "Decided: staff add an email to the allowlist before anyone can sign in; no self-registration. A senior lab member handles the allowlist and credential backend; this site provides the sign-in screens and a connection point.",
  },
  {
    id: "alumni-account",
    kind: "service",
    zh: "校友共用帳號",
    en: "Shared alumni account",
    bodyZh:
      "已決定：一個共用帳號 qelgradduated，只能編輯校友卡片，其他內容只能瀏覽；不提供忘記密碼，由工作人員重設；每次修改保留舊版供工作人員還原。編輯畫面已有本機預覽，待接登入與資料庫。",
    bodyEn:
      "Decided: one shared account, qelgradduated, may edit alumni cards only and browse everything else; no password recovery (staff reset it); every edit keeps the previous version for staff to restore. The editor exists as a local preview, awaiting sign-in and a database.",
  },
  {
    id: "graduation",
    kind: "service",
    zh: "畢業轉校友",
    en: "Graduation to alumni",
    bodyZh:
      "已決定：工作人員一次把成員改為校友——停用個人帳號、停止公告信、卡片移到校友區、釋出名額；論文與紀錄保留。待後端。",
    bodyEn:
      "Decided: staff switch a member to alumni in one step — personal sign-in stops, announcement email stops, the card moves to Alumni and the seat is released; theses and records stay. Awaiting backend.",
  },
  {
    id: "profiles",
    kind: "service",
    zh: "個人資料與成員／校友同步",
    en: "Profiles, members and alumni",
    bodyZh:
      "目前沿用已核准的靜態名單；尚無成員自填資料、頭像上傳及帳號狀態同步。",
    bodyEn:
      "The approved directory is static. Member editing, avatar uploads and account-status synchronization are not connected.",
  },
  {
    id: "theses",
    kind: "service",
    zh: "共享論文上傳與自動發布",
    en: "Shared thesis upload and publication",
    bodyZh:
      "本機 PDF 處理、備份和分開的公開意願已可使用；共享登入、雲端檔案與自動發布待串接。",
    bodyEn:
      "Local PDF preparation, backups and separate consent choices work. Shared authentication, cloud files and automatic publication remain unconnected.",
  },
  {
    id: "editor",
    kind: "implementation",
    zh: "網站內容與版面編輯",
    en: "Content and layout editing",
    bodyZh:
      "目前透過專案資料設定更新；尚無工作人員的線上編輯、審核及發布工具。",
    bodyEn:
      "Updates use project source settings. Staff editing, review and publishing tools are not implemented.",
  },
  {
    id: "academy",
    kind: "implementation",
    zh: "Lab Academy 課程總覽",
    en: "Lab Academy course overview",
    bodyZh: "DC 與 VNA 課程已在儀器頁；Academy 首頁仍待整併既有課程入口。",
    bodyEn:
      "DC and VNA lessons already work in Instrument Studio. Academy still needs those course entrances.",
  },
  {
    id: "workstations",
    kind: "content",
    zh: "工作站頁",
    en: "Workstations",
    bodyZh:
      "目前只有頁框；需要核准的工作站名稱、用途與使用說明，不會連入實際設備。",
    bodyEn:
      "Only the page shell exists. Approved workstation names, purposes and instructions are needed; no real equipment connection is enabled.",
  },
  {
    id: "announcements",
    kind: "service",
    zh: "實驗室內部公告與寄信",
    en: "Internal announcements and email",
    bodyZh:
      "同一瀏覽器內的公告雛形已有；跨裝置共用、內部讀取權限，以及發布後自動寄信給在學成員（校友不寄）仍待後端。",
    bodyEn:
      "A same-browser announcement prototype exists. Cross-device sharing, internal read access and automatic email to current members (not alumni) await the backend.",
  },
  {
    id: "research",
    kind: "content",
    zh: "研究領域與成果",
    en: "Research and highlights",
    bodyZh:
      "實驗裝置展示已可使用；研究主題詳細文字與成果故事仍待正式內容確認。",
    bodyEn:
      "The apparatus presentation works. Detailed topic copy and research stories still await approved content.",
  },
  {
    id: "news",
    kind: "content",
    zh: "公開消息",
    en: "Public news",
    bodyZh:
      "列表與文章頁已有版面，目前沒有已上架文章；需要正式消息、日期與圖片。",
    bodyEn:
      "List and article layouts exist, with no published articles. Approved news, dates and images are needed.",
  },
  {
    id: "public-resources",
    kind: "implementation",
    zh: "來賓公開資源頁",
    en: "Public resources",
    bodyZh: "搜尋與分類版面已完成；尚未將現有核准公開連結整併到這個目錄。",
    bodyEn:
      "Search and category layouts work. Existing approved public links still need integration into this catalog.",
  },
] as const;
