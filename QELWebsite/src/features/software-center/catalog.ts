import type { ResourceLink, SoftwareResource } from "./types";
import { siteContent } from "../../content/siteContent";

/** The VPN https entrance lives in the NAS website folder (not in the public repository). */
const PLATFORM_HTTPS =
  siteContent().links.platformHttps ?? "http://100.114.33.20:8765/portal";

// Edit authorized resource metadata and empty slots. These paired intranet entries
// were explicitly supplied by the user; authorization stays with the lab network
// and destination server. Never add credentials or private configuration.
const pending = (
  id: string,
  label: string,
  labelEn: string,
  audience: ResourceLink["audience"] = "lab",
): ResourceLink => ({
  id,
  label,
  labelEn,
  url: null,
  audience,
  verification: "pending",
  sourceUrl: null,
});
const official = (
  id: string,
  label: string,
  labelEn: string,
  url: string,
  sourceUrl = url,
): ResourceLink => ({
  id,
  label,
  labelEn,
  url,
  audience: "public",
  verification: "verified",
  sourceUrl,
});
const labEntry = (
  id: string,
  label: string,
  labelEn: string,
  url: string,
  labUrl?: string,
): ResourceLink => ({
  id,
  label,
  labelEn,
  url,
  audience: "lab",
  verification: "provided",
  sourceUrl: null,
  ...(labUrl ? { networkUrls: { vpn: url, lab: labUrl } } : {}),
});
const labAppEntry = (id: string) =>
  labEntry(
    id,
    "Lab App 平台：模塊、數據、專案",
    "Lab App: Modules, Data & Projects",
    "http://100.114.33.20:8765/",
    "http://192.168.50.2:8765/",
  );
const guide = (
  id: string,
  label: string,
  labelEn: string,
  filename: string,
): ResourceLink => ({
  id,
  label,
  labelEn,
  url: "/software-guides/" + filename,
  audience: "public",
  verification: "provided",
  sourceUrl: null,
});
const blank = {
  versions: [],
  downloadLinks: [],
  websiteLinks: [],
  videoLinks: [],
  pdfGuides: [],
  additionalTools: [],
  requiresVpn: false,
  noteLinks: [],
  notes: [],
  notesEn: [],
};
const ping36 = "https://ping3dp.com/software_and_tools/ping-slicer-3-6/";
export const softwareResources: SoftwareResource[] = [
  {
    ...blank,
    id: "autocad",
    logo: {
      src: "/software-logos/autodesk.svg",
      alt: "Autodesk",
      plate: "light",
      sourceUrl:
        "https://damassets.autodesk.com/content/dam/autodesk/logos/autodesk-symbol-32x32.svg",
    },
    title: "AutoCAD 教育版",
    titleEn: "AutoCAD Education",
    description: "2D / 3D CAD 設計。依官方流程驗證教育資格並取得授權。",
    descriptionEn:
      "2D / 3D CAD design. Verify education eligibility and obtain a license through Autodesk.",
    category: "official",
    icon: "research",
    platforms: ["Windows", "macOS"],
    status: "official",
    displayOrder: 1,
    tags: ["CAD", "教育授權", "設計"],
    tagsEn: ["CAD", "Education license", "Design"],
    downloadLinks: [
      official(
        "education",
        "教育版申請與下載",
        "Education access & download",
        "https://www.autodesk.com/education/edu-software/overview",
      ),
    ],
    websiteLinks: [
      official(
        "install",
        "官方教育版安裝說明",
        "Official education installation guide",
        "https://help.autodesk.com/view/ACD/2027/ENU/?caas=caas%2Fsfdcarticles%2Fsfdcarticles%2FHow-to-download-and-install-education-products.html",
      ),
    ],
    videoLinks: [],
    notes: [
      "符合資格的學生與教育工作者可申請；須依 Autodesk 流程驗證教育資格。",
      "安裝檔由 Autodesk 提供，QEL 不自行託管。",
    ],
    notesEn: [
      "Eligible students and educators may apply; Autodesk verifies education eligibility.",
      "Installers are provided by Autodesk and are not hosted by QEL.",
    ],
  },
  {
    ...blank,
    id: "hfss",
    logo: {
      src: "/software-logos/ansys.svg",
      alt: "Ansys",
      plate: "dark",
      sourceUrl: "https://www.ansys.com/products/electronics/ansys-hfss",
    },
    title: "Ansys HFSS",
    titleEn: "Ansys HFSS",
    description: "高頻電磁場模擬與分析。",
    descriptionEn: "High-frequency electromagnetic simulation and analysis.",
    category: "official",
    icon: "spark",
    platforms: ["Windows"],
    status: "usb-only",
    displayOrder: 2,
    tags: ["電磁模擬", "USB 安裝"],
    tagsEn: ["Electromagnetic simulation", "USB Installation Only"],
    websiteLinks: [
      official(
        "hfss-website",
        "HFSS 官方產品資訊",
        "Official HFSS product information",
        "https://www.ansys.com/products/electronics/ansys-hfss",
      ),
    ],
    videoLinks: [],
    additionalTools: [
      {
        id: "hfss-automation",
        title: "HFSS 自動化腳本",
        titleEn: "HFSS Automation Scripts",
        description: "請在nas下載Lab App後開啟下載，詳細問題請問實驗室學長姐",
        descriptionEn:
          "Download Lab App from the NAS, open it to download the automation scripts, and ask senior laboratory members if you need help.",
        requiresVpn: true,
        downloadLinks: [],
        websiteLinks: [labAppEntry("hfss-lab-app")],
      },
    ],
    notes: [
      "請向實驗室管理人員取得安裝 USB。",
      "本頁不提供 HFSS 主程式下載；安裝版本與授權請向學長姐確認。",
    ],
    notesEn: [
      "Ask the laboratory administrator for the installation USB.",
      "The HFSS application is not downloadable here; confirm the installation version and licensing with senior lab members.",
    ],
  },
  {
    ...blank,
    id: "ping-slicer",
    logo: {
      src: "/software-logos/ping.webp",
      alt: "PING",
      plate: "light",
      sourceUrl: "https://ping3dp.com/",
    },
    title: "PING Slicer",
    titleEn: "PING Slicer",
    description:
      "3D 列印模型切片。2.1 為實驗室推薦版本；3.6 提供不同平台選擇。",
    descriptionEn:
      "Slice models for 3D printing. The lab recommends 2.1; 3.6 offers additional platform support.",
    category: "official",
    icon: "grid",
    platforms: [],
    status: "official",
    displayOrder: 3,
    tags: ["3D 列印", "切片", "實驗室推薦"],
    tagsEn: ["3D printing", "Slicing", "Lab Recommended"],
    versions: [
      {
        id: "2.1",
        label: "PING Slicer 2.1",
        platforms: ["Windows"],
        status: "recommended",
        description: "Windows Only · 實驗室推薦版本。",
        descriptionEn: "Windows Only · Lab Recommended.",
        downloadLinks: [
          official(
            "ping21-windows",
            "下載 Windows 版",
            "Download for Windows",
            "https://bit.ly/3Bg0qIx",
            "https://ping3dp.com/ping-slicer-software-v2-1-version-update/",
          ),
        ],
      },
      {
        id: "3.6",
        label: "PING Slicer 3.6",
        platforms: ["Windows", "macOS"],
        status: "alternative",
        description: "其他版本。官方頁面目前提供 3.6.3 Beta，請依平台選擇。",
        descriptionEn:
          "Alternative version. The official page currently provides 3.6.3 Beta; choose your platform.",
        downloadLinks: [
          official(
            "ping36-windows",
            "下載 Windows 版",
            "Download for Windows",
            "https://drive.usercontent.google.com/download?confirm=t&export=download&id=1s4r7klBkOThC9c9WntZa5BtaQVcrf6fF",
            ping36,
          ),
          official(
            "ping36-macos",
            "下載 macOS 版",
            "Download for macOS",
            "https://drive.usercontent.google.com/download?confirm=t&export=download&id=1pULtl8L7fqnn_QvrCGyt4B_TTPQUFxFW",
            ping36,
          ),
        ],
      },
    ],
    websiteLinks: [
      official(
        "ping-home",
        "PING 官方網站",
        "PING official website",
        "https://ping3dp.com/",
      ),
      official(
        "ping21-release",
        "2.1 官方版本說明",
        "Official 2.1 release notes",
        "https://ping3dp.com/ping-slicer-software-v2-1-version-update/",
      ),
      official(
        "ping36-release",
        "3.6 官方版本與平台資訊",
        "Official 3.6 version & platform information",
        ping36,
      ),
    ],
    videoLinks: [
      official(
        "ping-videos",
        "PING 官方教學頁（目前為 FD300 操作教學）",
        "PING Official Tutorials (currently FD300 Operation)",
        "https://ping3dp.com/tutorial/ping-slicer-v2-1-%e5%88%87%e7%89%87%e8%bb%9f%e9%ab%94/",
      ),
    ],
  },
  {
    ...blank,
    id: "tailscale",
    logo: {
      src: "/software-logos/tailscale.svg",
      alt: "Tailscale",
      plate: "light",
      sourceUrl: "https://tailscale.com/download",
    },
    title: "Tailscale VPN",
    titleEn: "Tailscale VPN",
    description: "連接實驗室私人網路，使用內網服務及下載資源。",
    descriptionEn:
      "Connect to the laboratory private network to access intranet services and resources.",
    category: "official",
    icon: "shield",
    platforms: ["Windows", "macOS", "Linux", "iOS", "Android"],
    status: "official",
    displayOrder: 4,
    tags: ["VPN", "私人網路"],
    tagsEn: ["VPN", "Private network"],
    downloadLinks: [
      official(
        "tailscale-download",
        "下載 Tailscale",
        "Download Tailscale",
        "https://tailscale.com/download",
      ),
    ],
    websiteLinks: [
      official(
        "tailscale-install",
        "官方安裝文件",
        "Official installation documentation",
        "https://tailscale.com/docs/install",
      ),
    ],
    videoLinks: [
      official(
        "tailscale-quickstart",
        "官方快速入門與影片",
        "Official quickstart & video",
        "https://tailscale.com/docs/how-to/quickstart",
      ),
    ],
    pdfGuides: [
      guide(
        "tailscale-lab-pdf",
        "實驗室 VPN 連線 PDF 教學",
        "Laboratory VPN connection PDF guide",
        "lab-vpn-guide.pdf",
      ),
    ],
    notes: [
      "官方快速入門介紹一般 Tailscale 設定；實驗室連線流程請使用實驗室專用 PDF。",
      "加入實驗室網路仍需管理人員授權；安裝 Tailscale 不等於取得內網權限。",
    ],
    notesEn: [
      "The official quickstart covers general Tailscale setup; use the laboratory PDF for lab-specific connection instructions.",
      "Joining the lab network requires administrator authorization; installing Tailscale does not grant intranet access.",
    ],
  },
  {
    ...blank,
    id: "paper-library",
    logo: {
      src: "/software-logos/lab-paper-library.png",
      alt: "實驗室論文庫",
      plate: "dark",
      sourceUrl: null,
    },
    title: "實驗室論文庫",
    titleEn: "Laboratory Paper Library",
    description: "實驗室自行架設的論文資料庫網站。",
    descriptionEn: "A paper database website hosted by the laboratory.",
    category: "lab",
    icon: "book",
    platforms: ["Web"],
    status: "lab",
    requiresVpn: true,
    displayOrder: 5,
    tags: ["論文", "資料庫", "VPN Required"],
    tagsEn: ["Papers", "Database", "VPN Required"],
    websiteLinks: [
      labEntry(
        "paper-entry",
        "論文庫內網入口",
        "Paper library intranet entrance",
        "http://100.114.33.20:8080/",
        "http://192.168.50.2:8080/",
      ),
    ],
    pdfGuides: [
      guide(
        "paper-pdf",
        "論文庫 PDF 操作教學",
        "Paper library PDF guide",
        "paper-library-guide.pdf",
      ),
    ],
  },
  {
    ...blank,
    id: "quantum-platform",
    logo: {
      src: "/software-logos/lab-quantum-platform.png",
      alt: "Quantum Engineering Platform",
      plate: "dark",
      sourceUrl: null,
    },
    title: "量子工程平台",
    titleEn: "Quantum Engineering Platform",
    description:
      "整合模組下載、數據查看、量測查看與設置，以及論文庫入口的實驗室平台。",
    descriptionEn:
      "A laboratory portal for module downloads, data viewing, measurement viewing and setup, and access to the paper library.",
    category: "lab",
    icon: "grid",
    platforms: ["Web"],
    status: "lab",
    requiresVpn: true,
    displayOrder: 6,
    tags: [
      "量子工程",
      "平台",
      "模組下載",
      "量測設置",
      "Tailscale",
      "VPN Required",
    ],
    tagsEn: [
      "Quantum engineering",
      "Portal",
      "Module downloads",
      "Measurement setup",
      "Tailscale",
      "VPN Required",
    ],
    websiteLinks: [
      labEntry(
        "quantum-platform-entry",
        "開啟量子工程平台",
        "Open Quantum Engineering Platform",
        PLATFORM_HTTPS,
      ),
    ],
    notes: [
      "模組下載：取得量測、讀檔等實驗室工具。",
      "數據與量測：查看數據、量測狀態，並進行量測設置。",
      "論文庫：從平台前往實驗室論文庫。",
      "可將平台安裝為 App，從桌面或主畫面開啟。",
    ],
    notesEn: [
      "Module downloads: access laboratory tools for measurement and data reading.",
      "Data and measurements: view data and measurement status, and configure measurements.",
      "Paper library: open the laboratory paper library from the portal.",
      "The portal can be installed as an app and opened from the desktop or home screen.",
    ],
  },
  {
    ...blank,
    id: "measurement",
    logo: {
      src: "/software-logos/lab-measurement.png",
      alt: "量測軟體",
      plate: "light",
      sourceUrl: null,
    },
    title: "量測軟體",
    titleEn: "Measurement Software",
    description: "實驗室自行開發的量測軟體。",
    descriptionEn: "Measurement software developed by the laboratory.",
    category: "developed",
    icon: "equipment",
    platforms: ["macOS", "Windows"],
    status: "lab",
    requiresVpn: true,
    displayOrder: 7,
    tags: ["量測", "實驗室開發", "VPN Required"],
    tagsEn: ["Measurement", "Lab-developed", "VPN Required"],
    downloadLinks: [
      labEntry(
        "measurement-download",
        "內網下載",
        "Intranet download",
        "http://100.114.33.20:8765/get",
        "http://192.168.50.2:8765/get",
      ),
    ],
    websiteLinks: [labAppEntry("measurement-platform")],
    pdfGuides: [
      guide(
        "measurement-pdf",
        "PDF 操作教學",
        "PDF user guide",
        "measurement-guide.pdf",
      ),
    ],
    noteLinks: [
      labEntry(
        "measurement-mobile",
        "手機即時量測：用手機瀏覽器查看",
        "Live Measurements on Your Phone",
        "http://100.114.33.20:8765/m",
        "http://192.168.50.2:8765/m",
      ),
    ],
  },
  {
    ...blank,
    id: "log-viewer",
    logo: {
      src: "/software-logos/lab-log-viewer.png",
      alt: "LabLogViewer",
      plate: "dark",
      sourceUrl: null,
    },
    title: "LabLogViewer / 讀檔軟體",
    titleEn: "LabLogViewer",
    description: "實驗室自行開發，用於實驗數據讀取與分析。",
    descriptionEn:
      "Developed by the laboratory for reading and analyzing experimental data.",
    category: "developed",
    icon: "code",
    platforms: ["macOS", "Windows"],
    status: "lab",
    requiresVpn: true,
    displayOrder: 8,
    tags: ["數據分析", "讀檔", "VPN Required"],
    tagsEn: ["Data analysis", "Log viewer", "VPN Required"],
    downloadLinks: [
      labEntry(
        "log-download",
        "內網下載",
        "Intranet download",
        "http://100.114.33.20:8765/get",
        "http://192.168.50.2:8765/get",
      ),
    ],
    websiteLinks: [labAppEntry("log-viewer-platform")],
    pdfGuides: [
      guide(
        "log-pdf",
        "讀檔簡易版 PDF 教學",
        "Simplified log viewer PDF guide",
        "log-viewer-guide.pdf",
      ),
    ],
  },
  {
    ...blank,
    id: "time-domain",
    title: "Time Domain",
    titleEn: "Time Domain",
    description: "實驗室自行開發的 Time Domain 工具，目前開發中。",
    descriptionEn:
      "A Time Domain tool developed by the laboratory, currently in development.",
    category: "developed",
    icon: "clock",
    platforms: ["macOS", "Windows"],
    status: "development",
    displayOrder: 9,
    tags: ["開發中", "實驗室開發"],
    tagsEn: ["In Development", "Lab-developed"],
    downloadLinks: [pending("time-download", "未來下載", "Future download")],
    pdfGuides: [pending("time-pdf", "未來使用文件", "Future documentation")],
    videoLinks: [
      pending("time-video", "未來教學影片", "Future tutorial video"),
    ],
  },
  {
    ...blank,
    id: "document-processor",
    title: "科學文書處理工具",
    titleEn: "Scientific Document Processor",
    description: "實驗室自行開發，用於科學文書及 LaTeX 處理，目前開發中。",
    descriptionEn:
      "Developed by the laboratory for scientific documents and LaTeX processing; in development.",
    category: "developed",
    icon: "book",
    platforms: ["macOS", "Windows"],
    status: "development",
    displayOrder: 10,
    tags: ["LaTeX", "科學文書", "開發中"],
    tagsEn: ["LaTeX", "Scientific documents", "In Development"],
    downloadLinks: [
      pending("document-download", "未來下載", "Future download"),
    ],
    pdfGuides: [
      pending("document-pdf", "未來使用文件", "Future documentation"),
    ],
    videoLinks: [
      pending("document-video", "未來教學影片", "Future tutorial video"),
    ],
  },
];
