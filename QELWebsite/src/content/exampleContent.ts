import type { PersonProfile, PersonRecord } from "./schema/people";
import type { SiteContent } from "./siteContent";

/**
 * Clearly fake content for tests and local development. The real names,
 * portraits, contact details and bibliography live on the NAS
 * (`site/content.json` in the website folder) and are never committed.
 */
const piProfile: PersonProfile = {
  name: { "zh-TW": "示範教授", en: "Dr. Example Professor" },
  role: { "zh-TW": "助理教授", en: "Assistant Professor" },
  affiliation: {
    "zh-TW": "國立中正大學物理學系",
    en: "Department of Physics, National Chung Cheng University",
  },
  biography: {
    "zh-TW": "這是示範資料。正式網站的老師簡介放在 NAS 的網站資料夾。",
    en: "Example data. The real biography lives in the website folder on the NAS.",
  },
  researchInterests: [
    { "zh-TW": "超導量子位元", en: "Superconducting qubits" },
    { "zh-TW": "磁振子", en: "Magnonics" },
  ],
  career: [
    {
      period: { "zh-TW": "2020 — 至今", en: "2020 — Present" },
      description: {
        "zh-TW": "示範大學物理學系助理教授",
        en: "Assistant Professor, Example University",
      },
    },
  ],
  contact: {
    email: "professor@example.edu",
    office: { "zh-TW": "示範館 101 室", en: "Example Building, Room 101" },
    laboratory: { "zh-TW": "示範館 102 室", en: "Example Building, Room 102" },
    officePhone: "00-0000000 #00001",
    labPhone: "00-0000000 #00002",
  },
  links: [
    {
      label: { "zh-TW": "中正大學師資頁", en: "CCU faculty profile" },
      href: "https://physics.ccu.edu.tw/p/404-1077-17082.php?Lang=zh-tw",
    },
  ],
};

const roleText: Record<string, [string, string]> = {
  alumni: ["校友", "Alumni"],
  postdoc: ["博士後研究員", "Postdoctoral researcher"],
  "phd-student": ["博士生", "PhD student"],
  "master-student": ["碩士生", "Master’s student"],
  undergraduate: ["大學生", "Undergraduate"],
};
const person = (
  name: string,
  group: PersonRecord["group"],
  displayOrder: number,
  extra: Partial<PersonProfile> = {},
): PersonRecord => {
  const [zh, en] = roleText[group] ?? ["", ""];
  const profile: PersonProfile = {
    name: { "zh-TW": name, en: name },
    role: { "zh-TW": zh, en },
    ...extra,
  };
  return {
    id: `member-${name}`,
    group,
    state: "verified",
    visible: true,
    displayOrder,
    content: { "zh-TW": profile, en: profile },
  };
};
/** Mirrors the real roster's shapes: one member with a supplied bilingual name, portrait and pending links. */
const suppliedProfile: PersonProfile = {
  name: { "zh-TW": "範例甲", en: "Example Member" },
  secondaryName: { "zh-TW": "Example Member", en: "範例甲" },
  role: { "zh-TW": "大學生", en: "Undergraduate" },
  portrait: {
    src: "/people/example-member.png",
    alt: { "zh-TW": "範例甲", en: "Example Member" },
    fit: "cover",
  },
  other: [
    { label: { "zh-TW": "GitHub", en: "GitHub" }, platform: "github" },
    { label: { "zh-TW": "遊戲", en: "Gaming" }, platform: "game" },
  ],
};
const portrait = (name: string, file: string, stillSrc?: string) => ({
  portrait: {
    src: `/people/alumni/${file}`,
    alt: { "zh-TW": name, en: name },
    fit: "cover" as const,
    ...(stillSrc ? { stillSrc: `/people/alumni/${stillSrc}` } : {}),
  },
});
const previous = (program: string) => ({
  otherDetails: [
    { "zh-TW": `舊頁紀錄：${program}`, en: `Previous listing: ${program}` },
  ],
});

/** Fourteen fake Crossref-format articles across the five research areas (enough to page). */
function exampleArticles() {
  const topics = [
    "magnonics",
    "non-hermitian",
    "scattering",
    "waveguide-qed",
    "superconducting",
  ];
  return Array.from({ length: 14 }, (_, i) => ({
    title: `Example article ${i + 1} on ${topics[i % 5]}`,
    authors: [{ name: `A. Example${i + 1}` }, { name: "B. Sample" }],
    venue: i % 2 ? "Example Letters" : "Example Journal",
    year: 2020 + (i % 6),
    publishedDate: {
      dateParts: [2020 + (i % 6), (i % 12) + 1],
      sourceField: "published-online",
    },
    type: "journal-article",
    doi: `https://doi.org/10.0000/example.${i + 1}`,
    source: "Crossref",
    categoryIds: [topics[i % 5]],
  }));
}

export const exampleContent: SiteContent = {
  format: "qel-site-content",
  version: 1,
  example: true,
  pi: {
    zh: "示範教授",
    en: "Dr. Example Professor",
    enName: "Example Professor",
    email: "professor@example.edu",
  },
  principalInvestigator: {
    id: "example-pi",
    group: "principal-investigator",
    state: "verified",
    visible: true,
    displayOrder: 0,
    content: { "zh-TW": piProfile, en: piProfile },
  },
  currentMembers: [
    {
      id: "example-undergraduate",
      group: "undergraduate",
      state: "verified",
      visible: true,
      displayOrder: 0,
      content: { "zh-TW": suppliedProfile, en: suppliedProfile },
    },
    person("範例乙", "postdoc", 1),
    person("範例丙", "phd-student", 2),
    person("範例丁", "master-student", 3),
    person("範例戊", "master-student", 4),
    person("範例己", "undergraduate", 5),
  ],
  alumniMembers: [
    person("校友甲", "alumni", 12, portrait("校友甲", "alumni-photo-01.png")),
    person("校友乙", "alumni", 13),
    person("校友丙", "alumni", 28, {
      ...portrait("校友丙", "alumni-photo-02.gif", "alumni-photo-02.png"),
      ...previous("示範大學物理碩士班"),
    }),
    person("校友丁", "alumni", 29, previous("示範大學數學博士班")),
  ],
  literature: {
    schemaVersion: 1,
    generatedAt: "2026-01-01T00:00:00Z",
    source: "Crossref",
    articles: exampleArticles(),
  },
  links: {
    platformHttps: "https://platform.example.invalid:8443/portal",
    professorPage: "https://physics.ccu.edu.tw/p/404-1077-17082.php?Lang=zh-tw",
  },
  library: {
    format: "qel-approved-thesis-bibliography",
    version: 1,
    records: [],
    posters: [],
    files: {},
  },
};
