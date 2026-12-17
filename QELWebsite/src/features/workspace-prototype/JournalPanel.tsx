import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "../../components/primitives/Button";
import { routePaths } from "../../routes/routeDefinitions";
import { useCopy } from "./prototype-data";
import {
  JOURNAL_LIMITS,
  JournalError,
  addEntry,
  articleDraft,
  can,
  canReopen,
  canRestore,
  closeProject,
  imageCount,
  purgeExpired,
  removeEntry,
  reopenProject,
  restoreEntries,
  setRawLocation,
  type ClosingSummary,
  type EntryKind,
  type Journal,
  type JournalImage,
  type JournalRole,
} from "./journal";
import { compressImage, loadJournal, saveJournal } from "./journalStore";
import "./journal.css";

const KINDS: { id: EntryKind; zh: string; en: string }[] = [
  { id: "problem", zh: "遇到的問題", en: "Problem" },
  { id: "discussion", zh: "討論後的結果", en: "Discussion result" },
  { id: "finding", zh: "重要發現", en: "Finding" },
];
const ROLES: { id: JournalRole; zh: string; en: string }[] = [
  { id: "owner", zh: "專題負責人", en: "Project owner" },
  { id: "staff", zh: "工作人員", en: "Staff" },
  { id: "member", zh: "專題成員", en: "Member" },
  { id: "alumni", zh: "校友帳號", en: "Alumni account" },
];
const EMPTY_SUMMARY: ClosingSummary = {
  problems: "",
  conclusions: "",
  findings: "",
  conditions: "",
  outcomes: "",
};

/** P01 work journal for one project (browser-local preview). */
export function JournalPanel({
  projectId,
  projectName,
}: {
  projectId: string;
  projectName: string;
}) {
  const { copy, zh } = useCopy();
  const [journal, setJournal] = useState<Journal | null>(null);
  const [role, setRole] = useState<JournalRole>("owner");
  const [kind, setKind] = useState<EntryKind>("problem");
  const [filter, setFilter] = useState<EntryKind | "all">("all");
  const [text, setText] = useState("");
  const [images, setImages] = useState<JournalImage[]>([]);
  const [raw, setRaw] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [closing, setClosing] = useState(false);
  const [summary, setSummary] = useState<ClosingSummary>(EMPTY_SUMMARY);
  const [articleDone, setArticleDone] = useState(false);
  const now = new Date().toISOString();

  useEffect(() => {
    let live = true;
    void loadJournal(projectId).then((j) => {
      if (!live) return;
      const fresh = purgeExpired(j, new Date().toISOString());
      setJournal(fresh);
      setRaw(fresh.rawLocation);
      if (fresh !== j) void saveJournal(fresh);
    });
    return () => {
      live = false;
    };
  }, [projectId]);

  const errorText = (e: unknown) => {
    const code = e instanceof JournalError ? e.code : "storage";
    const map: Record<string, [string, string]> = {
      empty: ["Write something first.", "請先輸入內容。"],
      "too-long": [
        `Keep it under ${JOURNAL_LIMITS.textLength} characters.`,
        `請控制在 ${JOURNAL_LIMITS.textLength} 字以內。`,
      ],
      images: [
        `A project journal holds at most ${JOURNAL_LIMITS.images} images.`,
        `每個專題日誌最多 ${JOURNAL_LIMITS.images} 張圖片。`,
      ],
      closed: ["The project is closed.", "專題已結案。"],
      forbidden: ["This role cannot do that.", "目前身分不能進行這個操作。"],
      summary: [
        "Write at least the conclusions.",
        "結案摘要至少要填「討論後的結論」。",
      ],
      article: [
        "Confirm the knowledge-base step first.",
        "請先確認已整理成知識庫文章（或不需要）。",
      ],
      window: ["The time window has passed.", "已超過可操作的期限。"],
      storage: [
        "Could not save; your text is kept here.",
        "儲存失敗，文字仍保留在這裡。",
      ],
    };
    const [en, tw] = map[code] ?? map.storage!;
    return zh ? tw : en;
  };
  const commit = async (next: Journal, ok?: string) => {
    setError(null);
    try {
      await saveJournal(next);
      setJournal(next);
      if (ok) setNotice(ok);
      return true;
    } catch (e) {
      setError(errorText(e));
      return false;
    }
  };
  const attempt = async (make: () => Journal, ok?: string) => {
    setNotice(null);
    try {
      return await commit(make(), ok);
    } catch (e) {
      setError(errorText(e));
      return false;
    }
  };

  const shown = useMemo(
    () =>
      (journal?.entries ?? []).filter(
        (e) => filter === "all" || e.kind === filter,
      ),
    [journal, filter],
  );
  if (!journal)
    return <p role="status">{copy("Loading the journal…", "載入工作日誌…")}</p>;
  const used = imageCount(journal) + images.length;
  const kindName = (k: EntryKind) => {
    const x = KINDS.find((y) => y.id === k)!;
    return zh ? x.zh : x.en;
  };
  const date = (iso?: string) =>
    iso ? new Date(iso).toLocaleDateString(zh ? "zh-TW" : "en") : "—";

  const onFiles = async (files: FileList | null) => {
    if (!files?.length) return;
    const room = JOURNAL_LIMITS.images - used;
    if (room <= 0) {
      setError(errorText(new JournalError("images")));
      return;
    }
    const picked = [...files].slice(0, room);
    const out: JournalImage[] = [];
    for (const f of picked) {
      const { dataUrl, bytes } = await compressImage(f);
      out.push({ id: crypto.randomUUID(), name: f.name, dataUrl, bytes });
    }
    setImages((prev) => [...prev, ...out]);
    if (picked.length < files.length)
      setError(errorText(new JournalError("images")));
  };

  return (
    <section className="wj" aria-labelledby="wj-title">
      <div className="wj-head">
        <div>
          <h2 id="wj-title">{copy("Work journal", "工作日誌")}</h2>
          <p className="wj-lead">
            {copy(
              "Record only problems, discussion results and important findings. Plain text first; raw data stays on the NAS.",
              "只記錄遇到的問題、討論後的結果與重要發現。以純文字為主；原始數據不上傳，只記存放位置。",
            )}
          </p>
        </div>
        <label className="wj-role">
          <span>{copy("Preview as", "預覽身分")}</span>
          <select
            value={role}
            onChange={(e) => setRole(e.target.value as JournalRole)}
          >
            {ROLES.map((r) => (
              <option key={r.id} value={r.id}>
                {zh ? r.zh : r.en}
              </option>
            ))}
          </select>
          <small>
            {copy(
              "Real permissions come from the login backend.",
              "正式權限由登入後端決定。",
            )}
          </small>
        </label>
      </div>
      {error && (
        <p className="wj-error" role="alert">
          {error}
        </p>
      )}
      {notice && (
        <p className="wj-notice" role="status">
          {notice}
        </p>
      )}

      {journal.state === "open" ? (
        <>
          {can.write(role) ? (
            <form
              className="wj-composer"
              onSubmit={(e) => {
                e.preventDefault();
                void attempt(
                  () =>
                    addEntry(
                      journal,
                      { kind, text, images },
                      role,
                      new Date().toISOString(),
                      crypto.randomUUID(),
                    ),
                  copy("Entry added.", "已新增一筆紀錄。"),
                ).then((ok) => {
                  if (ok) {
                    setText("");
                    setImages([]);
                  }
                });
              }}
            >
              <div
                className="wj-kinds"
                role="group"
                aria-label={copy("Entry type", "紀錄類型")}
              >
                {KINDS.map((k) => (
                  <button
                    type="button"
                    key={k.id}
                    aria-pressed={kind === k.id}
                    onClick={() => setKind(k.id)}
                  >
                    {zh ? k.zh : k.en}
                  </button>
                ))}
              </div>
              <label className="wj-field">
                <span>{kindName(kind)}</span>
                <textarea
                  rows={4}
                  value={text}
                  maxLength={JOURNAL_LIMITS.textLength}
                  onChange={(e) => setText(e.target.value)}
                  placeholder={copy(
                    "Plain text. Describe it briefly.",
                    "純文字，簡短描述即可。",
                  )}
                />
              </label>
              <div className="wj-composer-foot">
                <label className="wj-attach">
                  <input
                    type="file"
                    accept="image/*"
                    multiple
                    onChange={(e) => void onFiles(e.target.files)}
                  />
                  <span>
                    {copy(
                      "Attach images (only when needed)",
                      "附圖片（必要時）",
                    )}{" "}
                    · {used}/{JOURNAL_LIMITS.images}
                  </span>
                </label>
                <Button type="submit">{copy("Add entry", "新增紀錄")}</Button>
              </div>
              {images.length > 0 && (
                <div className="wj-thumbs">
                  {images.map((img) => (
                    <figure key={img.id}>
                      <img src={img.dataUrl} alt={img.name} />
                      <button
                        type="button"
                        onClick={() =>
                          setImages((p) => p.filter((x) => x.id !== img.id))
                        }
                      >
                        {copy("Remove", "移除")}
                      </button>
                    </figure>
                  ))}
                </div>
              )}
            </form>
          ) : (
            <p className="wj-muted">
              {copy(
                "This role can only read the journal.",
                "目前身分只能瀏覽工作日誌。",
              )}
            </p>
          )}

          <div
            className="wj-filter"
            role="group"
            aria-label={copy("Show", "顯示")}
          >
            <button
              aria-pressed={filter === "all"}
              onClick={() => setFilter("all")}
            >
              {copy("All", "全部")} · {journal.entries.length}
            </button>
            {KINDS.map((k) => (
              <button
                key={k.id}
                aria-pressed={filter === k.id}
                onClick={() => setFilter(k.id)}
              >
                {zh ? k.zh : k.en} ·{" "}
                {journal.entries.filter((e) => e.kind === k.id).length}
              </button>
            ))}
          </div>
          {shown.length ? (
            <ol className="wj-entries">
              {shown.map((e) => (
                <li key={e.id} data-kind={e.kind}>
                  <div className="wj-entry-meta">
                    <b>{kindName(e.kind)}</b>
                    <span>{date(e.createdAt)}</span>
                    {can.write(role) && (
                      <button
                        onClick={() => {
                          if (
                            window.confirm(
                              copy("Delete this entry?", "刪除這筆紀錄？"),
                            )
                          )
                            void attempt(() =>
                              removeEntry(journal, e.id, role),
                            );
                        }}
                      >
                        {copy("Delete", "刪除")}
                      </button>
                    )}
                  </div>
                  <p className="wj-text">{e.text}</p>
                  {e.images.length > 0 && (
                    <div className="wj-thumbs">
                      {e.images.map((img) => (
                        <figure key={img.id}>
                          <img src={img.dataUrl} alt={img.name} />
                        </figure>
                      ))}
                    </div>
                  )}
                </li>
              ))}
            </ol>
          ) : (
            <p className="wj-muted">
              {copy("No entries yet.", "還沒有紀錄。")}
            </p>
          )}

          <RawLocation
            value={raw}
            saved={journal.rawLocation}
            editable={can.write(role)}
            onChange={setRaw}
            onSave={() =>
              void attempt(
                () => setRawLocation(journal, raw, role),
                copy("Location saved.", "已儲存原始數據位置。"),
              )
            }
          />

          {can.close(role) && (
            <section className="wj-close" aria-labelledby="wj-close-title">
              <h3 id="wj-close-title">{copy("Close the project", "結案")}</h3>
              {!closing ? (
                <>
                  <p className="wj-muted">
                    {copy(
                      `After closing, only the summary and raw data location remain. The process journal can be restored by staff for ${JOURNAL_LIMITS.restoreMonths} months; the project can be reopened within ${JOURNAL_LIMITS.reopenMonths} month.`,
                      `結案後只保留結案摘要與原始數據位置。過程日誌 ${JOURNAL_LIMITS.restoreMonths} 個月內可由工作人員復原，之後永久刪除；結案後 ${JOURNAL_LIMITS.reopenMonths} 個月內可重開專題。`,
                    )}
                  </p>
                  <Button variant="outline" onClick={() => setClosing(true)}>
                    {copy("Start closing", "開始結案")}
                  </Button>
                </>
              ) : (
                <form
                  className="wj-close-form"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void attempt(
                      () =>
                        closeProject(
                          journal,
                          summary,
                          articleDone,
                          role,
                          new Date().toISOString(),
                        ),
                      copy("Project closed.", "專題已結案。"),
                    ).then((ok) => ok && setClosing(false));
                  }}
                >
                  {(
                    [
                      ["problems", "Key problems", "重要問題"],
                      [
                        "conclusions",
                        "Conclusions (required)",
                        "討論後的結論（必填）",
                      ],
                      ["findings", "Findings", "重要發現"],
                      ["conditions", "Key conditions", "關鍵條件"],
                      ["outcomes", "Outcomes", "成果"],
                    ] as const
                  ).map(([k, en, tw]) => (
                    <label key={k} className="wj-field">
                      <span>{zh ? tw : en}</span>
                      <textarea
                        rows={2}
                        value={summary[k]}
                        onChange={(e) =>
                          setSummary({ ...summary, [k]: e.target.value })
                        }
                      />
                    </label>
                  ))}
                  <div className="wj-article">
                    <p>
                      {copy(
                        "Step 1: move what is worth keeping into a knowledge-base article. Copy the draft below, then create the article in Academy.",
                        "第一步：把值得留下的內容整理成知識庫文章。可以複製下方草稿，再到知識庫新增文章。",
                      )}
                    </p>
                    <div className="wj-actions">
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => {
                          void navigator.clipboard
                            ?.writeText(articleDraft(projectName, summary, raw))
                            .then(() =>
                              setNotice(
                                copy("Draft copied.", "已複製文章草稿。"),
                              ),
                            );
                        }}
                      >
                        {copy("Copy article draft", "複製文章草稿")}
                      </Button>
                      <Link
                        className="wj-link"
                        to={routePaths.workspaceAcademy}
                      >
                        {copy("Open knowledge base", "前往知識庫")} →
                      </Link>
                    </div>
                    <label className="wj-check">
                      <input
                        type="checkbox"
                        checked={articleDone}
                        onChange={(e) => setArticleDone(e.target.checked)}
                      />
                      <span>
                        {copy(
                          "I have moved what should be kept into a knowledge-base article (or nothing needs keeping).",
                          "我已把要保留的內容整理成知識庫文章（或確認不需要保留）。",
                        )}
                      </span>
                    </label>
                  </div>
                  <div className="wj-actions">
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => setClosing(false)}
                    >
                      {copy("Cancel", "取消")}
                    </Button>
                    <Button type="submit" variant="danger">
                      {copy(
                        "Close and clear the journal",
                        "結案並清理過程日誌",
                      )}
                    </Button>
                  </div>
                </form>
              )}
            </section>
          )}
        </>
      ) : (
        <ClosedView
          journal={journal}
          role={role}
          now={now}
          date={date}
          kindName={kindName}
          onReopen={() =>
            void attempt(
              () => reopenProject(journal, role, new Date().toISOString()),
              copy("Project reopened.", "專題已重開。"),
            )
          }
          onRestore={() =>
            void attempt(
              () => restoreEntries(journal, role, new Date().toISOString()),
              copy("Journal restored for reading.", "已復原過程日誌（唯讀）。"),
            )
          }
        />
      )}
    </section>
  );
}

function RawLocation({
  value,
  saved,
  editable,
  onChange,
  onSave,
}: {
  value: string;
  saved: string;
  editable: boolean;
  onChange: (v: string) => void;
  onSave: () => void;
}) {
  const { copy } = useCopy();
  const [copied, setCopied] = useState(false);
  return (
    <section className="wj-raw" aria-labelledby="wj-raw-title">
      <h3 id="wj-raw-title">{copy("Raw data location", "原始數據存放位置")}</h3>
      <p className="wj-muted">
        {copy(
          "Plain text only (file names, NAS folders). It is never opened or checked.",
          "純文字（檔名、NAS 資料夾、位置說明）。不會變成連結，也不會連線或檢查檔案。",
        )}
      </p>
      {editable ? (
        <>
          <textarea
            rows={3}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            aria-label={copy("Raw data location", "原始數據存放位置")}
          />
          <div className="wj-actions">
            <Button
              variant="outline"
              onClick={onSave}
              disabled={value === saved}
            >
              {copy("Save location", "儲存位置")}
            </Button>
            <Button
              variant="outline"
              disabled={!saved}
              onClick={() =>
                void navigator.clipboard
                  ?.writeText(saved)
                  .then(() => setCopied(true))
              }
            >
              {copied
                ? copy("Copied", "已複製")
                : copy("Copy as text", "複製文字")}
            </Button>
          </div>
        </>
      ) : (
        <pre className="wj-pre">{saved || "—"}</pre>
      )}
    </section>
  );
}

function ClosedView({
  journal,
  role,
  now,
  date,
  kindName,
  onReopen,
  onRestore,
}: {
  journal: Journal;
  role: JournalRole;
  now: string;
  date: (iso?: string) => string;
  kindName: (k: EntryKind) => string;
  onReopen: () => void;
  onRestore: () => void;
}) {
  const { copy, zh } = useCopy();
  const s = journal.summary ?? EMPTY_SUMMARY;
  const rows: [string, string, string][] = [
    ["Key problems", "重要問題", s.problems],
    ["Conclusions", "討論後的結論", s.conclusions],
    ["Findings", "重要發現", s.findings],
    ["Key conditions", "關鍵條件", s.conditions],
    ["Outcomes", "成果", s.outcomes],
  ];
  return (
    <div className="wj-closed">
      <p className="wj-badge">
        {copy("Closed", "已結案")} · {date(journal.closedAt)}
      </p>
      <dl className="wj-summary">
        {rows
          .filter(([, , v]) => v.trim())
          .map(([en, tw, v]) => (
            <div key={en}>
              <dt>{zh ? tw : en}</dt>
              <dd>{v}</dd>
            </div>
          ))}
      </dl>
      <section className="wj-raw">
        <h3>{copy("Raw data location", "原始數據存放位置")}</h3>
        <pre className="wj-pre">{journal.rawLocation || "—"}</pre>
      </section>
      <ul className="wj-windows">
        <li>
          {copy("Can be reopened until", "可重開期限")}：
          {date(journal.reopenUntil)}
        </li>
        <li>
          {journal.cleared
            ? `${copy("Process journal kept until", "過程日誌保留至")}：${date(journal.purgeAfter)}`
            : copy(
                "The process journal has been deleted for good.",
                "過程日誌已永久刪除。",
              )}
        </li>
      </ul>
      <div className="wj-actions">
        {canReopen(journal, role, now) && (
          <Button onClick={onReopen}>
            {copy("Reopen project", "重開專題")}
          </Button>
        )}
        {canRestore(journal, role, now) && (
          <Button variant="outline" onClick={onRestore}>
            {copy("Restore journal (staff)", "復原過程日誌（工作人員）")}
          </Button>
        )}
      </div>
      {journal.restored && journal.cleared && (
        <section aria-label={copy("Restored journal", "已復原的過程日誌")}>
          <h3>
            {copy(
              "Restored process journal (read only)",
              "已復原的過程日誌（唯讀）",
            )}
          </h3>
          <ol className="wj-entries">
            {journal.cleared.map((e) => (
              <li key={e.id} data-kind={e.kind}>
                <div className="wj-entry-meta">
                  <b>{kindName(e.kind)}</b>
                  <span>{date(e.createdAt)}</span>
                </div>
                <p className="wj-text">{e.text}</p>
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  );
}
