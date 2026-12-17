import { useUnsavedLinks } from "./useUnsavedLinks";
import { useFilePreview } from "./useFilePreview";
import { useCallback, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Button } from "../../components/primitives/Button";
import { Dialog } from "../../components/feedback/Dialog";
import {
  PrototypeFrame,
  Label,
  TagList,
  DateLabel,
  DemoBadge,
  Empty,
  CategorySelect,
  Fields,
  OperationError,
  Confirm,
  type Field,
} from "./shared";
import { usePrototype, useCopy, categoryNames, tags } from "./prototype-data";
import { PrototypeProvider } from "./PrototypeProvider";
import { categories, type Article, type DocumentNode } from "./types";
import { searchArticles } from "./repository";
import { emptyDocument, headings } from "./content";
import { ArticleBody, RichEditor } from "./editor";
import { ResourceUpload } from "./files";
import {
  KnowledgeNavigator,
  KnowledgeLocationPicker,
  LocationLabel,
  MoveKnowledge,
} from "./knowledge-ui";
import {
  knowledgeLocation,
  matchesKnowledge,
  scopeLocation,
  type KnowledgeScope,
} from "./knowledge";
import type { KnowledgeLocation, LocalFile } from "./types";
function Academy() {
  const { state, repository, run, busy } = usePrototype(),
    { copy, zh } = useCopy(),
    [params, setParams] = useSearchParams(),
    [upload, setUpload] = useState(false),
    [remove, setRemove] = useState<Article | null>(null),
    [moving, setMoving] = useState<Article | null>(null),
    [unsaved, setUnsaved] = useState(false);
  const preview = useFilePreview();
  const closeMove = useCallback(() => setMoving(null), []);
  const scope: KnowledgeScope = {
    area:
      params.get("area") === "instruments"
        ? "instruments"
        : params.get("area") === "projects"
          ? "projects"
          : "",
    target: params.get("target") ?? "",
  };
  const scopedArticles =
    state?.articles.filter((a) => matchesKnowledge(a, scope)) ?? [];
  const setQuery = (values: Record<string, string | null>) =>
    setParams((old) => {
      const next = new URLSearchParams(old);
      for (const [key, value] of Object.entries(values)) {
        if (value === null || value === "") next.delete(key);
        else next.set(key, value);
      }
      return next;
    });
  const closeUpload = useCallback(() => setUpload(false), []),
    closeRemove = useCallback(() => setRemove(null), []),
    closeUnsaved = useCallback(() => setUnsaved(false), []);
  const articleId = params.get("article"),
    article = state?.articles.find((a) => a.id === articleId);
  const editing = params.get("edit") === "1";
  const goHome = () => setQuery({ article: null, edit: null });
  const heading = editing
    ? copy(
        article ? "Edit article" : "New article",
        article ? "編輯文章" : "新增文章",
      )
    : article
      ? article.title
      : "Live Academy";
  const category = params.get("category") ?? "",
    status = params.get("status") ?? "",
    query = params.get("q") ?? "",
    sort = params.get("sort") ?? "updated",
    tab = params.get("tab") ?? "recent",
    view = params.get("view") ?? "list";
  const matches = state
    ? searchArticles(
        state,
        query,
        category,
        status,
        sort,
        tab === "favorites",
      ).filter((a) => matchesKnowledge(a, scope))
    : [];
  const results = tab === "recent" ? matches.slice(0, 6) : matches;
  return (
    <PrototypeFrame
      module="academy"
      title={heading}
      subtitle={
        editing
          ? copy(
              "Write. Review. Keep the knowledge reproducible.",
              "撰寫、審閱，留下可重現的研究知識。",
            )
          : article
            ? article.subtitle
            : copy(
                "A living library of methods, ideas and laboratory experience.",
                "把方法、觀念與實驗經驗，整理成可持續累積的知識。",
              )
      }
      crumbs={
        articleId ? [{ label: "Live Academy", href: "/workspace/academy" }] : []
      }
      actions={
        !articleId ? (
          <>
            <Button
              variant="outline"
              disabled={!state}
              onClick={() => setUpload(true)}
            >
              {copy("Upload resource", "新增資源")}
            </Button>
            <Button
              disabled={!state}
              onClick={() => setQuery({ article: "new", edit: "1" })}
            >
              {copy("New article", "新增文章")}
            </Button>
          </>
        ) : (
          <Button
            variant="outline"
            onClick={() => (editing ? setUnsaved(true) : goHome())}
          >
            {copy("Back to library", "返回知識庫")}
          </Button>
        )
      }
    >
      {state && editing ? (
        <ArticleEditor
          key={articleId}
          article={article}
          initialLocation={scopeLocation(scope, state)}
          onDone={(id) => setQuery({ article: id, edit: null })}
          onCancel={() => setUnsaved(true)}
        />
      ) : state && article ? (
        <>
          <div className="wp-reader-bar">
            <div className="wp-meta">
              <DemoBadge demo={article.demo} />
              <span>{article.author}</span>
              <span>
                <Label value={article.category} category />
              </span>
              <span>rev {article.revision}</span>
              <LocationLabel row={article} />
            </div>
            <div className="wp-actions">
              <Button
                variant="outline"
                aria-pressed={article.favorite}
                onClick={() => void run(() => repository.favorite(article.id))}
              >
                {article.favorite
                  ? copy("★ Saved", "★ 已收藏")
                  : copy("☆ Favorite", "☆ 收藏")}
              </Button>
              <Button variant="outline" onClick={() => setQuery({ edit: "1" })}>
                {copy("Edit article", "編輯文章")}
              </Button>
              <Button variant="outline" onClick={() => setMoving(article)}>
                {copy("Move", "移動")}
              </Button>
              <Button variant="danger" onClick={() => setRemove(article)}>
                {copy("Delete", "刪除")}
              </Button>
            </div>
          </div>
          <div className="wp-dates">
            <span>
              {copy("Created", "建立")} <DateLabel value={article.createdAt} />
            </span>
            <span>
              {copy("Updated", "更新")} <DateLabel value={article.updatedAt} />
            </span>
            <label>
              {copy("Prototype lifecycle", "Prototype 狀態")}{" "}
              <select
                aria-label={copy("Prototype lifecycle", "Prototype 狀態")}
                disabled={busy}
                value={article.status}
                onChange={(e) =>
                  void run(
                    () =>
                      repository.saveArticle(
                        article.id,
                        { status: e.target.value as Article["status"] },
                        article.revision,
                      ),
                    copy("Local workflow state saved.", "本機流程狀態已儲存。"),
                  )
                }
              >
                {["draft", "review", "published", "archived"].map((s) => (
                  <option key={s} value={s}>
                    {s === "published"
                      ? copy("Published · Prototype", "已發布 · Prototype")
                      : copy(
                          s[0]!.toUpperCase() + s.slice(1),
                          s === "draft"
                            ? "草稿"
                            : s === "review"
                              ? "待審閱"
                              : "封存",
                        )}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <TagList values={article.tags} />
          <div className="wp-reader">
            <nav
              className="wp-toc"
              aria-label={copy("Table of contents", "文章目錄")}
            >
              <strong>{copy("On this page", "本篇目錄")}</strong>
              {headings(article.content).map((h) => (
                <a key={h.id} href={"#" + h.id}>
                  {h.title}
                </a>
              ))}
            </nav>
            <article className="wp-article">
              <ArticleBody doc={article.content} fileIds={article.fileIds} />
              <section className="wp-revision">
                <h3>{copy("Revision history", "修訂資訊")}</h3>
                <p>
                  rev {article.revision} ·{" "}
                  <DateLabel value={article.updatedAt} />
                </p>
                {article.history.length ? (
                  <details>
                    <summary>
                      {copy("Previous local revisions", "先前的本機修訂")} (
                      {article.history.length})
                    </summary>
                    {article.history.map((h) => (
                      <div key={h.revision} className="wp-list-row">
                        <span>
                          rev {h.revision} · {h.title} ·{" "}
                          <DateLabel value={h.at} />
                        </span>
                      </div>
                    ))}
                  </details>
                ) : (
                  <p>{copy("First saved revision.", "第一個已儲存版本。")}</p>
                )}
              </section>
            </article>
            <aside className="wp-related">
              <h3>{copy("Attachments", "附件")}</h3>
              {article.fileIds.length ? (
                article.fileIds.map((id) => {
                  const f = state.files.find((x) => x.id === id)!;
                  return (
                    <button
                      className="wp-link-button"
                      key={id}
                      onClick={() => preview.preview(f)}
                    >
                      {f.name} ↗
                    </button>
                  );
                })
              ) : (
                <p>{copy("No attachments", "尚無附件")}</p>
              )}
              <h3>{copy("Related articles", "相關文章")}</h3>
              {article.relatedIds.length ? (
                article.relatedIds.map((id) => {
                  const a = state.articles.find((x) => x.id === id)!;
                  return (
                    <Link key={id} to={"/workspace/academy?article=" + id}>
                      {a.title}
                    </Link>
                  );
                })
              ) : (
                <p>{copy("No linked articles", "尚未連結文章")}</p>
              )}
              {article.labScene && (
                <>
                  <h3>{copy("Explore the model", "探索模型")}</h3>
                  <Link
                    to={
                      "/workspace/interactive-lab?area=theory&scene=" +
                      article.labScene
                    }
                  >
                    {copy("Open Interactive Lab", "開啟互動實驗室")} ↗
                  </Link>
                </>
              )}
              {knowledgeLocation(article).area === "instruments" && (
                <Link
                  to={
                    "/workspace/equipment" +
                    (article.location?.area === "instruments" &&
                    article.location.instrumentId
                      ? "?instrument=" + article.location.instrumentId
                      : "")
                  }
                >
                  {copy("Instrument & SOP library", "儀器與操作規範")} ↗
                </Link>
              )}
              <h3>{copy("References", "參考資料")}</h3>
              {article.references.map((url, i) => (
                <a key={url} href={url} target="_blank" rel="noreferrer">
                  {copy("Reference", "參考來源")} {i + 1} ↗
                </a>
              ))}
            </aside>
          </div>
        </>
      ) : state && articleId ? (
        <Empty
          title={copy("Article not found", "找不到這篇文章")}
          action={
            <Button onClick={goHome}>
              {copy("Return to library", "返回知識庫")}
            </Button>
          }
        />
      ) : state ? (
        <>
          <KnowledgeNavigator
            scope={scope}
            onChange={(next) =>
              setQuery({
                area: next.area || null,
                target: next.target || null,
                tab: tab === "files" ? "files" : "all",
                q: null,
                category: null,
                status: null,
              })
            }
          />
          <div
            className="wp-tabs"
            role="group"
            aria-label={copy("Library views", "知識庫檢視")}
          >
            {[
              ["recent", copy("Recently updated", "最近更新")],
              ["all", copy("All resources", "全部資源")],
              ["favorites", copy("Favorites", "收藏")],
              ["categories", copy("Categories", "分類索引")],
              ["tags", copy("Tags", "標籤索引")],
              ["files", copy("File library", "檔案資源")],
            ].map(([id, label]) => (
              <button
                aria-pressed={tab === id}
                key={id}
                onClick={() => setQuery({ tab: id! })}
              >
                {label}
              </button>
            ))}
          </div>
          {tab !== "categories" && tab !== "tags" && (
            <div className="wp-toolbar">
              <label className="wp-search">
                <span>
                  {copy("Search prototype knowledge", "搜尋本機知識")}
                </span>
                <input
                  type="search"
                  value={query}
                  placeholder={copy(
                    tab === "files"
                      ? "File name, author, tags or description…"
                      : "Title, author, tags or article text…",
                    tab === "files"
                      ? "檔名、作者、標籤或說明…"
                      : "標題、作者、標籤或文章內文…",
                  )}
                  onChange={(e) => setQuery({ q: e.target.value })}
                />
              </label>
              <CategorySelect
                value={category}
                all
                onChange={(v) => setQuery({ category: v })}
              />
              {tab !== "files" && (
                <select
                  aria-label={copy("Article status", "文章狀態")}
                  value={status}
                  onChange={(e) => setQuery({ status: e.target.value })}
                >
                  <option value="">{copy("All states", "全部狀態")}</option>
                  {["draft", "review", "published", "archived"].map((x) => (
                    <option value={x} key={x}>
                      {copy(
                        x,
                        x === "draft"
                          ? "草稿"
                          : x === "review"
                            ? "待審閱"
                            : x === "published"
                              ? "已發布"
                              : "封存",
                      )}
                    </option>
                  ))}
                </select>
              )}
              <select
                aria-label={copy("Sort resources", "資源排序")}
                value={sort}
                onChange={(e) => setQuery({ sort: e.target.value })}
              >
                <option value="updated">
                  {copy("Updated date", "更新日期")}
                </option>
                <option value="created">
                  {copy("Created date", "建立日期")}
                </option>
                <option value="title">{copy("Title", "標題")}</option>
              </select>
              {tab !== "files" && (
                <div
                  className="wp-view-switch"
                  role="group"
                  aria-label={copy("Layout", "版面")}
                >
                  <button
                    aria-pressed={view === "list"}
                    onClick={() => setQuery({ view: "list" })}
                  >
                    {copy("List", "列表")}
                  </button>
                  <button
                    aria-pressed={view === "grid"}
                    onClick={() => setQuery({ view: "grid" })}
                  >
                    {copy("Grid", "網格")}
                  </button>
                </div>
              )}
              <button
                className="wp-text-button"
                onClick={() =>
                  setQuery({
                    q: null,
                    category: null,
                    status: null,
                    sort: null,
                  })
                }
              >
                {copy("Clear filters", "清除篩選")}
              </button>
            </div>
          )}
          {tab === "categories" ? (
            <div className="wp-index">
              {categories.map((c, i) => (
                <button
                  key={c}
                  onClick={() => setQuery({ category: c, tab: "all" })}
                >
                  <span>0{i + 1}</span>
                  <strong>{categoryNames[c][zh ? 1 : 0]}</strong>
                  <span>
                    {scopedArticles.filter((a) => a.category === c).length}{" "}
                    {copy("articles", "篇文章")}
                  </span>
                </button>
              ))}
            </div>
          ) : tab === "tags" ? (
            <div className="wp-tag-index">
              {[...new Set(scopedArticles.flatMap((a) => a.tags))].map(
                (tag) => (
                  <button
                    key={tag}
                    onClick={() => setQuery({ q: tag, tab: "all" })}
                  >
                    {tag}{" "}
                    <span>
                      {
                        scopedArticles.filter((a) => a.tags.includes(tag))
                          .length
                      }
                    </span>
                  </button>
                ),
              )}
              {!scopedArticles.length && (
                <Empty title={copy("No tags yet", "尚無標籤")} />
              )}
            </div>
          ) : tab === "files" ? (
            <>
              <p className="wp-muted">
                {copy(
                  "Registered local files and external links. Search title, description, category, tags or author.",
                  "已登錄的本機檔案與外部連結；可搜尋檔名、說明、分類、標籤或作者。",
                )}
              </p>
              <FileLibrary
                query={query}
                category={category}
                sort={sort}
                scope={scope}
              />
            </>
          ) : (
            <>
              <div className="wp-section-heading">
                <h2>
                  {tab === "favorites"
                    ? copy("Your saved reading", "你的閱讀收藏")
                    : tab === "recent"
                      ? copy("Fresh in the library", "知識庫的新進展")
                      : copy("Knowledge collection", "知識收藏")}
                </h2>
                <span>
                  {results.length} {copy("articles", "篇文章")}
                </span>
              </div>
              {results.length ? (
                <div
                  className={
                    "wp-resource-list " + (view === "grid" ? "is-grid" : "")
                  }
                >
                  {results.map((a, i) => (
                    <div className="wp-resource-row" key={a.id}>
                      <span className="wp-row-number">
                        {String(i + 1).padStart(2, "0")}
                      </span>
                      <div className="wp-resource-content">
                        <div className="wp-meta">
                          <DemoBadge demo={a.demo} />
                          <Label value={a.category} category />
                          <LocationLabel row={a} />
                          <span>
                            <Label value={a.status} />
                          </span>
                        </div>
                        <h3>
                          <Link
                            to={
                              "?" +
                              new URLSearchParams({
                                ...Object.fromEntries(params),
                                article: a.id,
                                edit: "",
                              })
                            }
                          >
                            {a.title}
                          </Link>
                        </h3>
                        <p>{a.subtitle}</p>
                        <TagList values={a.tags} />
                        <div className="wp-meta">
                          <span>{a.author}</span>
                          <DateLabel value={a.updatedAt} />
                          <span>rev {a.revision}</span>
                        </div>
                      </div>
                      <button
                        className="wp-favorite"
                        aria-label={copy("Favorite ", "收藏 ") + a.title}
                        aria-pressed={a.favorite}
                        onClick={() =>
                          void run(() => repository.favorite(a.id))
                        }
                      >
                        {a.favorite ? "★" : "☆"}
                      </button>
                    </div>
                  ))}
                </div>
              ) : (
                <Empty
                  title={copy("No matching resources", "沒有符合的資源")}
                  description={copy(
                    "Change your search or clear filters. New articles are saved locally.",
                    "請調整搜尋或清除篩選，新文章會儲存於本機。",
                  )}
                  action={
                    <Button
                      variant="outline"
                      onClick={() =>
                        setQuery({
                          q: null,
                          category: null,
                          status: null,
                          tab: "all",
                        })
                      }
                    >
                      {copy("Clear filters", "清除篩選")}
                    </Button>
                  }
                />
              )}
            </>
          )}
        </>
      ) : null}
      {upload && state && (
        <ResourceUpload
          onClose={closeUpload}
          initialLocation={scopeLocation(scope, state)}
        />
      )}{" "}
      {preview.node}
      {moving && (
        <MoveKnowledge
          key={moving.id}
          kind="articles"
          row={moving}
          onClose={closeMove}
        />
      )}
      {remove && (
        <Confirm
          title={copy("Delete article?", "刪除文章？")}
          body={copy(
            "The article and its local revision history will be removed. Related links are cleared; attachments are kept in the file library.",
            "將移除文章與修訂歷史，並解除相關連結；附件仍保留在檔案資源庫。",
          )}
          onClose={closeRemove}
          onConfirm={() =>
            run(
              async () => {
                await repository.remove("articles", remove.id, remove.revision);
                closeRemove();
                goHome();
              },
              copy("Article deleted locally.", "本機文章已刪除。"),
            )
          }
        />
      )}{" "}
      {unsaved && (
        <Dialog
          closeLabel={copy("Close dialog", "關閉對話框")}
          open
          title={copy("Leave editor?", "離開編輯器？")}
          onClose={closeUnsaved}
          className="wp-dialog"
        >
          <p>
            {copy(
              "Changes since the last save will be discarded. Save your draft first if you want to keep them.",
              "最後一次儲存之後的修改將被捨棄，若需保留請先儲存草稿。",
            )}
          </p>
          <div className="wp-actions">
            <Button variant="outline" onClick={closeUnsaved}>
              {copy("Keep editing", "繼續編輯")}
            </Button>
            <Button
              variant="danger"
              onClick={() => {
                closeUnsaved();
                goHome();
              }}
            >
              {copy("Discard and leave", "捨棄並離開")}
            </Button>
          </div>
        </Dialog>
      )}
    </PrototypeFrame>
  );
}
function FileLibrary({
  query,
  category,
  sort,
  scope,
}: {
  scope: KnowledgeScope;
  query: string;
  category: string;
  sort: string;
}) {
  const { copy } = useCopy(),
    { state, repository, run } = usePrototype(),
    preview = useFilePreview(),
    [remove, setRemove] = useState<string | null>(null),
    [moving, setMoving] = useState<LocalFile | null>(null);
  const closeMove = useCallback(() => setMoving(null), []);
  const close = useCallback(() => setRemove(null), []);
  const q = query.toLowerCase(),
    files = state!.files
      .filter(
        (f) =>
          matchesKnowledge(f, scope) &&
          (!category || f.category === category) &&
          [f.name, f.description, f.author, f.category, ...f.tags]
            .join(" ")
            .toLowerCase()
            .includes(q),
      )
      .sort((a, b) =>
        sort === "title"
          ? a.name.localeCompare(b.name)
          : sort === "created"
            ? b.createdAt.localeCompare(a.createdAt)
            : b.updatedAt.localeCompare(a.updatedAt),
      );
  return (
    <>
      {files.length ? (
        <div className="wp-resource-list">
          {files.map((f) => (
            <div className="wp-file-row" key={f.id}>
              <div>
                <button
                  className="wp-link-button"
                  onClick={() => preview.preview(f)}
                >
                  {f.name}
                </button>
                <p>
                  {f.kind.toUpperCase()} ·{" "}
                  {f.size
                    ? Math.ceil(f.size / 1024) + " KiB"
                    : copy("External link", "外部連結")}{" "}
                  · <Label value={f.category} category />
                </p>
                <TagList values={f.tags} />
                <LocationLabel row={f} />
              </div>
              <div className="wp-actions">
                <Button
                  size="small"
                  variant="outline"
                  onClick={() => setMoving(f)}
                >
                  {copy("Move", "移動")}
                </Button>
                <Button
                  variant="danger"
                  size="small"
                  onClick={() => setRemove(f.id)}
                >
                  {copy("Remove", "移除")}
                </Button>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <Empty
          title={copy("No matching files", "沒有符合的檔案")}
          description={copy(
            "Use Upload resource to register a file or link.",
            "使用「新增資源」登錄檔案或連結。",
          )}
        />
      )}{" "}
      {preview.node}
      {moving && (
        <MoveKnowledge
          key={moving.id}
          kind="files"
          row={moving}
          onClose={closeMove}
        />
      )}
      {remove && (
        <Confirm
          title={copy("Remove local file?", "移除本機檔案？")}
          body={copy(
            "Unlinked file bytes will be permanently removed. Linked files are protected until you unlink their references.",
            "將永久移除未被引用的檔案內容，仍有關聯的檔案必須先解除引用。",
          )}
          onClose={close}
          onConfirm={() =>
            run(
              async () => {
                await repository.remove("files", remove);
                close();
              },
              copy("Local file removed.", "本機檔案已移除。"),
            )
          }
        />
      )}
    </>
  );
}
function ArticleEditor({
  article,
  initialLocation,
  onDone,
  onCancel,
}: {
  article?: Article;
  initialLocation: KnowledgeLocation;
  onDone: (id: string) => void;
  onCancel: () => void;
}) {
  const { state, repository, run, busy } = usePrototype(),
    { copy, zh } = useCopy(),
    [openedRevision] = useState(article?.revision),
    [doc, setDoc] = useState<DocumentNode>(article?.content ?? emptyDocument()),
    [fileIds, setFileIds] = useState(article?.fileIds ?? []),
    [location, setLocation] = useState(() =>
      article ? knowledgeLocation(article) : initialLocation,
    ),
    [values, setValues] = useState<Record<string, string | string[]>>({
      title: article?.title ?? "",
      subtitle: article?.subtitle ?? "",
      author: article?.author ?? "Local author / 本機作者",
      category: article?.category ?? "physics",
      tags: article?.tags.join(", ") ?? "",
      status: article?.status ?? "draft",
      relatedIds: article?.relatedIds ?? [],
      references: article?.references.join("\n") ?? "",
      labScene: article?.labScene ?? "",
    }),
    [upload, setUpload] = useState(false);
  const close = useCallback(() => setUpload(false), []);
  const [initialSignature] = useState(() =>
    JSON.stringify({ doc, values, fileIds, location }),
  );
  const dirty =
    JSON.stringify({ doc, values, fileIds, location }) !== initialSignature;
  const guard = useUnsavedLinks(dirty);
  const fields: Field[] = [
    { key: "title", label: copy("Title", "標題"), required: true },
    { key: "author", label: copy("Author", "作者"), required: true },
    {
      key: "subtitle",
      label: copy("Subtitle / description", "副標題／說明"),
      maxLength: 1000,
    },
    {
      key: "category",
      label: copy("Category", "分類"),
      type: "select",
      options: categories.map((c) => ({
        value: c,
        label: categoryNames[c][zh ? 1 : 0],
      })),
    },
    { key: "tags", label: copy("Tags (comma separated)", "標籤（逗號分隔）") },
    {
      key: "status",
      label: copy("Prototype lifecycle", "Prototype 狀態"),
      type: "select",
      options: ["draft", "review", "published", "archived"].map((value) => ({
        value,
        label: copy(
          value,
          value === "draft"
            ? "草稿"
            : value === "review"
              ? "待審閱"
              : value === "published"
                ? "已發布 · Prototype"
                : "封存",
        ),
      })),
    },
    {
      key: "relatedIds",
      label: copy("Related articles", "相關文章"),
      type: "multi",
      options: state!.articles
        .filter((a) => a.id !== article?.id)
        .map((a) => ({ value: a.id, label: a.title })),
    },
    {
      key: "references",
      label: copy("References (one URL per line)", "參考來源（每行一個網址）"),
      type: "textarea",
    },
    {
      key: "labScene",
      label: copy("Related Interactive Lab", "相關互動實驗室"),
      type: "select",
      options: [
        { value: "", label: copy("None", "無") },
        ...[
          "parameters",
          "waveguide",
          "yig",
          "ep",
          "bic",
          "bandgap",
          "gse",
        ].map((v) => ({ value: v, label: v })),
      ],
    },
  ];
  return (
    <form
      className="wp-article-editor"
      onSubmit={(e) => {
        e.preventDefault();
        e.stopPropagation();
        const intent = (e.nativeEvent as SubmitEvent).submitter?.getAttribute(
          "value",
        );
        void run(
          async () => {
            const id = await repository.saveArticle(
              article?.id,
              {
                location,
                title: String(values.title).trim(),
                subtitle: String(values.subtitle),
                author: String(values.author).trim(),
                category: values.category as Article["category"],
                tags: tags(String(values.tags)),
                status: (intent === "draft"
                  ? "draft"
                  : intent === "published"
                    ? "published"
                    : values.status) as Article["status"],
                relatedIds: values.relatedIds as string[],
                references: String(values.references)
                  .split("\n")
                  .map((x) => x.trim())
                  .filter(Boolean),
                labScene: String(values.labScene),
                content: doc,
                fileIds,
                favorite: article?.favorite ?? false,
                history: [],
              },
              openedRevision,
            );
            onDone(id);
          },
          copy("Article saved in this browser.", "文章已儲存於此瀏覽器。"),
        );
      }}
    >
      <KnowledgeLocationPicker
        value={location}
        onChange={setLocation}
        disabled={busy}
      />
      <Fields
        fields={fields.slice(0, 6)}
        values={values}
        setValues={setValues}
      />
      <RichEditor
        doc={doc}
        fileIds={fileIds}
        onChange={setDoc}
        onFiles={setFileIds}
      />
      <div className="wp-section-heading">
        <h2>{copy("Attachments", "附件")}</h2>
        <Button variant="outline" onClick={() => setUpload(true)}>
          {copy("Add resource", "新增資源")}
        </Button>
      </div>
      <div className="wp-checkbox-list">
        {state!.files.map((f) => (
          <label key={f.id}>
            <input
              type="checkbox"
              checked={fileIds.includes(f.id)}
              onChange={(e) =>
                setFileIds(
                  e.target.checked
                    ? [...fileIds, f.id]
                    : fileIds.filter((id) => id !== f.id),
                )
              }
            />
            {f.name}
          </label>
        ))}
      </div>
      <p className="wp-muted">
        {copy(
          "Embedded images remain linked while present in the article. Remove the image in the editor before unlinking it.",
          "內嵌圖片存在文章中時會保留關聯，請先在編輯器移除圖片再解除附件。",
        )}
      </p>
      <Fields fields={fields.slice(6)} values={values} setValues={setValues} />
      <OperationError />
      <div className="wp-save-bar">
        <span>
          {copy(
            "Local draft · not published to the public website",
            "本機草稿 · 不會發布到公開網站",
          )}
        </span>
        <Button variant="outline" onClick={onCancel}>
          {copy("Cancel", "取消")}
        </Button>
        <Button
          variant="outline"
          type="submit"
          name="intent"
          value="draft"
          disabled={busy}
        >
          {copy("Save draft", "儲存草稿")}
        </Button>
        <Button
          variant="outline"
          type="submit"
          name="intent"
          value="published"
          disabled={busy}
        >
          {copy("Publish · Prototype", "發布 · Prototype")}
        </Button>
        <Button type="submit" disabled={busy}>
          {copy("Save article", "儲存文章")}
        </Button>
      </div>
      {!!guard.pending && (
        <Dialog
          open
          title={copy(
            "Discard unsaved article changes?",
            "捨棄未儲存的文章修改？",
          )}
          onClose={guard.cancel}
          closeLabel={copy("Close dialog", "關閉對話框")}
          className="wp-dialog"
        >
          <p>
            {copy(
              "Save your draft before leaving. This link would discard changes since your last save.",
              "請先儲存草稿。繼續前往連結將捨棄最後一次儲存後的修改。",
            )}
          </p>
          <div className="wp-actions">
            <Button variant="outline" onClick={guard.cancel}>
              {copy("Keep editing", "繼續編輯")}
            </Button>
            <Button variant="danger" onClick={guard.leave}>
              {copy("Discard and leave", "捨棄並離開")}
            </Button>
          </div>
        </Dialog>
      )}
      {upload && (
        <ResourceUpload
          onClose={close}
          initialLocation={location}
          onAdded={(id) => setFileIds((old) => [...old, id])}
        />
      )}
    </form>
  );
}
export default function AcademyPage() {
  return (
    <PrototypeProvider>
      <Academy />
    </PrototypeProvider>
  );
}
