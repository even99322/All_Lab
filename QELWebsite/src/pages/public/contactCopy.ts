import { siteContent } from "../../content/siteContent";

const PI = siteContent().pi;
const en = {
  title: "Contact & Opportunities",
  headlineFirst: "Discover.",
  headlineSecond: "Research. Create.",
  subtitle: "Join the next generation of quantum research.",
  intro:
    "We welcome motivated postdoctoral researchers, doctoral students, master's students, and undergraduate students to explore research opportunities in quantum physics, microwave engineering, and magnonics.",
  identity: "QEL / National Chung Cheng University",
  contact: "Get in Touch",
  opportunities: "Research opportunities",
  opportunitiesNote:
    "We welcome inquiries from the following researchers and students. These categories do not guarantee an available position.",
  postdoc: "Postdoctoral Researchers",
  doctoral: "Doctoral Students",
  master: "Master's Students",
  undergraduate: "Undergraduate Students",
  professor: PI.en,
  department: "Department of Physics",
  university: "National Chung Cheng University",
  piNote: `For research opportunities at QEL, please contact ${PI.en} directly.`,
  email: "Email",
  direct: "Direct contact",
  locationTitle: "Contact & location",
  location: "Office & laboratory",
  office: "Office",
  lab: "Laboratory",
  officeValue: "Physics Building, Room 415",
  labValue: "Physics Building, Rooms 328 & 330",
  officePhone: "Office telephone",
  labPhone: "Lab telephone",
  fax: "Fax",
  extension: "ext.",
  address: "University address",
  addressValue:
    "No. 168, Section 1, University Road, Minxiong, Chiayi County 621301, Taiwan",
  map: "View on Google Maps",
  copy: "Copy email",
  copied: "Email copied",
  copyFailed: "Please select and copy the email address above.",
  illustration: "Original illustration of QEL microwave research apparatus",
  illustrationDescription:
    "A laboratory-inspired drawing with a microwave analyzer, DC sources, opposing electromagnet poles, a planar waveguide and one small YIG on an independent support. No theory equations or measured readouts.",
  illustrationNote:
    "A glimpse of microwave research at QEL. Illustrative proportions.",
};
const zh: Record<keyof typeof en, string> = {
  title: "聯絡與招生",
  headlineFirst: "探索新知。",
  headlineSecond: "共創量子未來。",
  subtitle: "加入 QEL，一起探索量子研究的下一步。",
  intro:
    "歡迎對量子物理、微波工程與磁振子學懷抱研究熱忱的博士後研究員、博士班、碩士班與大學部學生，與我們交流研究機會。",
  identity: "QEL / 國立中正大學",
  contact: "聯絡教授",
  opportunities: "研究機會",
  opportunitiesNote:
    "歡迎下列階段的研究人員與學生來信洽詢；招募對象不代表目前保證有正式開缺。",
  postdoc: "博士後研究員",
  doctoral: "博士班學生",
  master: "碩士班學生",
  undergraduate: "大學部學生",
  professor: `${PI.zh}教授`,
  department: "物理學系",
  university: "國立中正大學",
  piNote: `對 QEL 的研究機會有興趣，歡迎直接聯絡${PI.zh}教授。`,
  email: "電子郵件",
  direct: "直接聯絡",
  locationTitle: "聯絡與地點",
  location: "辦公室與實驗室",
  office: "辦公室",
  lab: "實驗室",
  officeValue: "物理館 415 室",
  labValue: "物理館 328、330 室",
  officePhone: "辦公室電話",
  labPhone: "實驗室電話",
  fax: "傳真",
  extension: "分機",
  address: "學校地址",
  addressValue: "621301 嘉義縣民雄鄉大學路一段 168 號",
  map: "在 Google 地圖查看",
  copy: "複製信箱",
  copied: "已複製信箱",
  copyFailed: "請選取上方信箱後手動複製。",
  illustration: "QEL 微波實驗裝置的原創研究插圖",
  illustrationDescription:
    "實驗室研究插圖：微波分析儀、DC 電源、相向磁極、平面波導，以及獨立固定座上的單顆小型 YIG；不呈現理論方程或量測讀值。",
  illustrationNote:
    "走近 QEL 的微波研究；為追求可視化，相對比例與實際有大偏差。",
};
export const contactCopy = { en, "zh-TW": zh };
export const contactDetails = {
  email: PI.email,
  mailto: `mailto:${PI.email}?subject=QEL%20Research%20Opportunity`,
  maps: "https://www.google.com/maps/search/?api=1&query=Department%20of%20Physics%20National%20Chung%20Cheng%20University",
};
