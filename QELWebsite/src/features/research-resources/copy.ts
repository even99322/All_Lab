const en = {
  publicationHelp:
    "Choose separately whether your bibliography and PDF may be public. Export the request for site staff; current local saving does not publish it.",
  publicationView: "View public QEL thesis bibliographies",
  publicationExport: "Export publication request",
  publicationExported:
    "Publication request exported. Send it to site staff for publishing or withdrawal; the live page has not changed. This JSON contains no PDF or private notes.",
  sharingPublic: "Bibliography: publication requested",
  sharingPrivate: "Bibliography: keep private",
  sharingSettings: "Publication settings",
  sharingSave: "Save publication preference",
  sharingSaved:
    "Preference saved locally. Export the updated request and give it to site staff. A previously published entry stays visible until a withdrawal is processed.",
  subtitle: "Theses and projects. A starting point for the next researcher.",
  localBadge: "Cloud storage pending",
  localNotice:
    "For now, PDFs and their details are saved only in this browser. They are not publicly uploaded or available on another device. Export a backup before clearing browser data.",
  published: "Published library",
  drafts: "Local submissions",
  all: "All degrees",
  undergraduate: "Undergraduate",
  master: "Master’s",
  doctorate: "Doctoral",
  search: "Search titles, authors or notes",
  searchPlaceholder: "A title, author or keyword…",
  year: "Completion year",
  allYears: "All years",
  results: "results",
  emptyTitle: "The shared library is waiting for its first thesis.",
  emptyBody:
    "Author-approved bibliographies appear after staff publication. PDF sharing still needs cloud storage. You can prepare a submission locally.",
  noDrafts: "No local submissions yet.",
  noDraftsBody:
    "Choose a PDF to prepare its title and details. Your saved submissions will stay in this browser.",
  noResults: "No matching theses.",
  noResultsBody: "Try another title, author, degree or completion year.",
  reset: "Reset filters",
  prepare: "Prepare a submission",
  uploadTitle: "Prepare your thesis",
  uploadBody:
    "Choose a degree, then a PDF. Only its cover and opening pages are checked for a title; the research content is not analysed.",
  degree: "Degree category",
  choose: "Choose a PDF",
  drop: "or drop a PDF here",
  limitsTitle: "File rules",
  direct: "Direct",
  compressed: "After compression",
  noTarget: "No extra compressed-output limit",
  maxInput:
    "Original PDFs are currently limited to 100 MB. A higher doctoral original-file limit is pending. 1 MB = 1,000,000 bytes.",
  externalTitle: "External compression",
  externalBody:
    "For originals over 100 MB, or an unsuccessful size reduction, use an external tool and then select the resulting PDF here. Opening a link does not send your file anywhere; an external service may ask you to upload it separately.",
  externalLink: "Open PDF24 compression",
  externalSite: "External website ↗",
  file: "Selected PDF",
  original: "Original",
  processed: "Processed",
  pages: "pages",
  reading: "Reading the cover…",
  compressing: "Optimising the PDF…",
  cancel: "Cancel",
  compress: "Compress locally",
  retry: "Try compression again",
  review: "Confirm details",
  readTitle: "Title extracted for your review",
  manualTitle: "Please enter the title",
  manualBody:
    "No reliable title was found. You can type it in the confirmation window. Scanned covers are not sent to an AI service.",
  needsCompression:
    "This PDF exceeds the direct-upload threshold. Complete local compression before submitting.",
  compressedOK: "Compression completed. The file meets this category’s rules.",
  noSavings:
    "Optimisation completed without a smaller result; the original PDF is retained. Submission still follows the category’s size rules.",
  tooLarge:
    "Compression failed the size rule: the result is {size} MB; this category allows at most {limit} MB after compression.",
  tooBigInput:
    "This original exceeds the 100 MB local-processing limit. Please use external compression first.",
  invalidFile: "Choose a valid, non-empty PDF.",
  pdfFailed:
    "The PDF could not be processed. Keep the original and try again or use an external tool.",
  encrypted:
    "This PDF is encrypted or password protected. Choose an unlocked copy.",
  signed:
    "This PDF contains a digital signature. Compression would change the signed file; use an appropriate unsigned reading copy.",
  unsupported:
    "This PDF has unsupported content and could not be processed safely.",
  cancelled: "Processing cancelled. The original file is unchanged.",
  downloadResult: "Download processed PDF",
  coverAlt: "First-page preview of the selected PDF",
  dialogTitle: "Confirm your thesis details",
  dialogIntro:
    "Check the extracted title, correct any field and submit. This creates a local submission while cloud storage is unconnected.",
  title: "Thesis / project title",
  author: "Author name",
  date: "Completion date or year",
  dateHint:
    "Use YYYY, YYYY-MM or YYYY-MM-DD. This is the thesis date, not the upload date.",
  notes: "Notes (optional)",
  candidates: "Other title candidates",
  submit: "Save local submission",
  saving: "Saving…",
  validation:
    "Check the title, author and completion date. Required fields cannot be blank.",
  saved:
    "Saved in this browser. Not yet uploaded to cloud storage or published. Export a backup to keep a separate copy.",
  storageUnavailable:
    "Browser storage is unavailable. Nothing was saved. Keep your PDF and try a browser with local storage enabled.",
  quota:
    "Browser storage is full. Nothing was saved. Export existing submissions, then remove copies you no longer need locally.",
  duplicate:
    "This PDF is already in your local submissions. Find the existing entry before submitting again.",
  storageFailed:
    "Saving failed. Your submission was not confirmed; keep the PDF and try again.",
  loadFailed:
    "Local submissions could not be loaded. Do not clear browser data; try again in the same browser.",
  read: "Read PDF",
  backup: "Export backup",
  importBackup: "Restore a submission backup",
  backupHelp:
    "Each backup includes one PDF and its confirmed details. Keep it outside this browser.",
  exported: "Backup prepared: PDF and confirmed details are included.",
  restored:
    "Backup restored to this browser. It is still a local submission, not a public upload.",
  importFailed:
    "This backup could not be restored. It may be damaged, too large or have inconsistent PDF details.",
  remove: "Remove local copy",
  removeTitle: "Remove this local submission?",
  removeBody:
    "This removes its PDF and details from this browser. Export a backup first if you need to keep them.",
  removed: "Local submission removed.",
  local: "Local · awaiting cloud storage",
  completion: "Completed",
  submitted: "Submitted locally",
  close: "Close",
  busy: "Processing",
  optimizeImages:
    "Optimise photos too (may change raster image quality; inspect the result)",
  policyNote:
    "Text, formulas and vector charts stay as document content. Supported large photos may be optimised; preview the result before saving. A smaller file is not guaranteed.",
  categoryNote:
    "Undergraduate projects and theses, master’s theses, and doctoral dissertations have separate browsing categories.",
};
type Copy = Record<keyof typeof en, string>;
const zh: Copy = {
  publicationHelp:
    "可以分別選擇是否公開畢業論文書目與 PDF。匯出公開設定後交由網站人員發布；目前儲存本機稿件不會直接公開。",
  publicationView: "查看來賓 QEL 畢業論文書目",
  publicationExport: "匯出公開設定",
  publicationExported:
    "已匯出公開設定，請交由網站人員處理發布或撤回；線上頁面尚未變更。此 JSON 不含 PDF 與私人備註。",
  sharingPublic: "書目意願：同意公開",
  sharingPrivate: "書目意願：不公開",
  sharingSettings: "公開設定",
  sharingSave: "儲存公開設定",
  sharingSaved:
    "公開意願已存於本機，請匯出最新設定交由網站人員處理。先前已發布的書目，需完成撤回發布後才會移除。",
  subtitle: "歷屆論文與專題，留給下一位研究者的起點。",
  localBadge: "雲端儲存待串接",
  localNotice:
    "目前 PDF 與資料只保存在此瀏覽器，尚未公開上傳，也無法跨裝置共用。清除瀏覽資料前，請先匯出備份。",
  published: "已上架論文",
  drafts: "本機待上架",
  all: "全部學位",
  undergraduate: "大學部",
  master: "碩士",
  doctorate: "博士",
  search: "搜尋題目、作者或備註",
  searchPlaceholder: "輸入論文題目、作者或關鍵字…",
  year: "完成年度",
  allYears: "全部年度",
  results: "筆結果",
  emptyTitle: "等待第一份共享論文。",
  emptyBody:
    "經作者同意的書目會在網站人員發布後顯示；PDF 仍待雲端儲存串接。目前已可準備稿件與公開意願。",
  noDrafts: "尚無本機待上架稿。",
  noDraftsBody: "選擇 PDF，準備題目與作者資料。儲存後可在同一瀏覽器繼續查看。",
  noResults: "找不到符合的論文。",
  noResultsBody: "試試其他題目、作者、學位或完成年度。",
  reset: "重設篩選",
  prepare: "準備上傳論文",
  uploadTitle: "論文上傳準備區",
  uploadBody:
    "先選擇學位與 PDF。只讀取封面及前幾頁以擷取題目，不分析研究內容。",
  degree: "學位分類",
  choose: "選擇 PDF",
  drop: "或將 PDF 拖放至此",
  limitsTitle: "容量規則",
  direct: "直接上傳",
  compressed: "壓縮後",
  noTarget: "不另設壓縮結果上限",
  maxInput:
    "原始 PDF 目前上限為 100 MB；博士更高的原檔上限待訂。1 MB = 1,000,000 bytes。",
  externalTitle: "外部壓縮工具",
  externalBody:
    "原檔超過 100 MB，或內建壓縮未達限制時，可到外部工具處理，再選擇處理後的 PDF。開啟連結不會自動傳送檔案；外部服務可能需要你另外上傳。",
  externalLink: "開啟 PDF24 壓縮工具",
  externalSite: "外部網站 ↗",
  file: "已選擇的 PDF",
  original: "原始",
  processed: "處理後",
  pages: "頁",
  reading: "正在讀取封面…",
  compressing: "正在最佳化 PDF…",
  cancel: "取消",
  compress: "使用內建壓縮",
  retry: "重新嘗試壓縮",
  review: "確認論文資料",
  readTitle: "已擷取題目，請確認",
  manualTitle: "請手動填寫題目",
  manualBody:
    "沒有找到可靠的題目，可在確認視窗自行輸入。掃描封面不會傳送至 AI 服務。",
  needsCompression: "檔案超過免壓縮門檻，請先完成內建壓縮再提交。",
  compressedOK: "壓縮完成，檔案符合這個分類的規則。",
  noSavings:
    "已完成最佳化，但未得到更小的檔案，因此保留原檔。能否提交仍依該分類的容量規則判斷。",
  tooLarge:
    "壓縮未達限制：處理後為 {size} MB，超過這個分類壓縮後 {limit} MB 的上限。",
  tooBigInput: "原檔超過本機處理上限 100 MB，請先使用外部壓縮工具。",
  invalidFile: "請選擇有效且非空白的 PDF。",
  pdfFailed: "PDF 處理失敗。請保留原檔，重新嘗試或使用外部工具。",
  encrypted: "這份 PDF 已加密或有密碼保護，請選擇未加密的副本。",
  signed:
    "這份 PDF 含有數位簽章，壓縮會改變簽署檔案；請使用適合分享的未簽署閱讀副本。",
  unsupported: "這份 PDF 含有目前無法安全處理的內容。",
  cancelled: "已取消處理，原檔保持不變。",
  downloadResult: "下載處理後的 PDF",
  coverAlt: "已選擇 PDF 的第一頁預覽",
  dialogTitle: "確認論文資料",
  dialogIntro:
    "請確認題目並更正資料。雲端儲存尚未串接，提交後會儲存為本機待上架稿。",
  title: "論文／專題題目",
  author: "作者姓名",
  date: "完成日期或年度",
  dateHint: "可填 YYYY、YYYY-MM 或 YYYY-MM-DD。這是論文日期，不是上傳日期。",
  notes: "備註（選填）",
  candidates: "其他候選題目",
  submit: "儲存本機待上架稿",
  saving: "儲存中…",
  validation: "請檢查題目、作者與完成日期；必填欄位不可空白。",
  saved: "已儲存在此瀏覽器，尚未上傳雲端或公開。請匯出備份另行保存。",
  storageUnavailable:
    "此瀏覽器無法使用本機儲存，資料尚未保存。請保留 PDF，改用允許本機儲存的瀏覽器。",
  quota:
    "瀏覽器儲存空間不足，資料尚未保存。請先匯出既有稿件備份，再移除不需要的本機副本。",
  duplicate: "這份 PDF 已存在本機待上架稿中，請先查看既有紀錄。",
  storageFailed: "儲存失敗，尚未確認提交成功。請保留 PDF 後重試。",
  loadFailed: "無法讀取本機稿件。請勿清除瀏覽資料，可在同一瀏覽器重新嘗試。",
  read: "閱讀 PDF",
  backup: "匯出備份",
  importBackup: "還原稿件備份",
  backupHelp: "每份備份包含一份 PDF 與已確認資料，請保存至瀏覽器以外的位置。",
  exported: "備份已準備完成，包含 PDF 與已確認資料。",
  restored: "備份已還原至此瀏覽器，仍屬本機待上架稿，尚未公開上傳。",
  importFailed:
    "無法還原這份備份，可能已損毀、超過大小限制，或 PDF 與紀錄不一致。",
  remove: "移除本機副本",
  removeTitle: "移除這份本機待上架稿？",
  removeBody: "這會從此瀏覽器移除 PDF 與資料。若需保留，請先匯出備份。",
  removed: "已移除本機待上架稿。",
  local: "本機保存 · 等待雲端串接",
  completion: "論文日期",
  submitted: "本機提交時間",
  close: "關閉",
  busy: "處理中",
  optimizeImages: "同時最佳化照片（可能改變點陣圖品質，請檢查結果）",
  policyNote:
    "文字、公式與向量圖保留為文件內容；支援的大型照片可能最佳化。請先檢查處理結果再儲存，不保證每份都能縮小。",
  categoryNote: "大學部專題／論文、碩士論文與博士論文，分別提供分類入口。",
};
export const thesisCopy = { en, "zh-TW": zh };
