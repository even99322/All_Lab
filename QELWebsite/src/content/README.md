# Public content and media

Records distinguish pending, draft, verified and published states. `visibility.ts` allows labeled pending/draft records in development previews; production builds receive only visible verified/published records. Keep editorial preview labels with example records so they cannot be mistaken for confirmed lab claims.

To replace a placeholder, edit a typed record under placeholders/, preserve its stable id, supply both locales, set its review state to `verified` or `published`, and connect the approved record to its page. UI copy remains in locale files; page layout receives data through props.

People profiles use `schema/people.ts` with groups for the principal investigator, researchers, students, and alumni. The directory and PI page both read `placeholders/people.ts`; it intentionally contains no identities until QEL approves them. Publications use `schema/publication.ts` and `placeholders/publications.ts`; the public list filters localized title/abstract plus author, venue, DOI, and category fields. `components/publications/publicationFilters.ts` is pure local filtering/sorting logic, covered with clearly test-only fixture citations. The publication route does not call an external database. Add only source-verified entries and use HTTPS links or a validated DOI.

News uses `schema/news.ts` and `placeholders/news.ts`. Each story includes a stable slug, Traditional Chinese and English title/summary/body blocks, category, publication date, optional author and approved media, tags, related story IDs, editorial state, visibility, featured flag, and optional localized SEO text. Article bodies are structured paragraphs, headings, lists, and quotations rendered as React text; do not add raw HTML. `newsFilters.ts` contains testable local keyword/category/year/sort/pagination behavior. The public dataset is intentionally empty; add only QEL-approved announcements with confirmed dates, translations, and image permissions.

Store approved optimized assets in frontend/public/media/ and reference them with a root-relative src and localized descriptive alt text. Include attribution when required. Media slots preserve their ratio during loading and failure. Do not present abstract previews as QEL photographs or factual equipment imagery.

Public resources use `schema/resource.ts` and `placeholders/resources.ts`. Each record contains bilingual titles/descriptions, category/type, optional verified destination or file metadata, version/update date, tags, visibility, and editorial state. Keep the production collection empty until the source and redistribution rights are confirmed. `resourceFilters.ts` contains pure local filters and accepts only public records; active links require HTTPS with no embedded credentials. An unavailable destination stays disabled and must never be presented as a download. Never place internal laboratory files or network paths in this model.

Contact and recruitment content lives in the localized `contactPage` resource. Do not add email addresses, phone numbers, physical location, map destinations, open positions, or application actions until QEL verifies them. The page deliberately has no submission form.

## All_Lab：內容放在 NAS

成員、校友、照片、老師的資料與聯絡方式、領域論文書目、VPN 的 https 入口，都放在 NAS 網站資料夾的 `site/content.json`（格式見 `siteContent.ts`），不放進公開的 repo。`members.ts`、`professor.ts`、`features/literature-index/catalog.ts` 都從 `siteContent()` 讀；`main.tsx` 會先載入內容，再載入其他程式。repo 裡只有假的 `exampleContent.ts`（測試和本機開發用）。照片和說明 PDF 放在 NAS 的 `site/public/`，路徑跟原本的 `public/` 一樣（例如 `site/public/people/alumni/alumni-photo-01.png` → 網址 `/people/alumni/alumni-photo-01.png`）。

## overview1 integration

The current visitor Home/About and workspace Dashboard reuse the verified professor/member records and existing software/video catalog metadata. See features/site-overview/catalog.ts and docs/site-overview.md. Older empty-people descriptions above are historical; placeholders/people.ts now combines the approved PI/current/alumni data. Do not duplicate these records to fill landing pages. Homepage research topics come from the verified professor profile. Empty news/publication/highlight sections are omitted from the homepage, without adding records or deleting their standalone routes. The supplied setup-preview JPEGs are labeled3D illustrations. Public PDFs remain governed by the existing software allowlist; no new private entrance is created.
