import { useCallback, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Dialog } from "../../components/feedback/Dialog";
import { Button } from "../../components/primitives/Button";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { LoadingSpinner } from "../../components/feedback/LoadingSpinner";
import { categories, type Category } from "./types";
import {
  useCopy,
  usePrototype,
  errorCopy,
  categoryNames,
  statusNames,
  download,
} from "./prototype-data";
import "./prototype.css";
export function Label({
  value,
  category = false,
}: {
  value: string;
  category?: boolean;
}) {
  const { zh } = useCopy();
  return (
    <span>
      {(category
        ? categoryNames[value as Category]
        : (statusNames[value] ?? categoryNames[value as Category]))?.[
        zh ? 1 : 0
      ] ?? value}
    </span>
  );
}
export function DateLabel({ value }: { value: string }) {
  const { zh } = useCopy();
  return (
    <time dateTime={value}>
      {new Intl.DateTimeFormat(zh ? "zh-TW" : "en", {
        dateStyle: "medium",
        timeZone: "Asia/Taipei",
      }).format(new Date(value))}
    </time>
  );
}
export function PrototypeFrame({
  module,
  title,
  subtitle,
  actions,
  children,
  crumbs = [],
}: {
  module: string;
  title: string;
  subtitle: string;
  actions?: ReactNode;
  children: ReactNode;
  crumbs?: { label: string; href?: string }[];
}) {
  const { copy, zh } = useCopy(),
    { state, error, notice, refresh } = usePrototype();
  return (
    <main className="page-main wp-prototype" data-prototype-module={module}>
      <Breadcrumb
        items={[
          { label: copy("Workspace", "工作區"), href: "/workspace" },
          ...crumbs,
          { label: title },
        ]}
        label={copy("Breadcrumb", "麵包屑導覽")}
        renderLink={(href, content) => <Link to={href}>{content}</Link>}
      />
      <div className="wp-prototype-notice">
        <span>LOCAL PROTOTYPE</span>
        <p>
          {copy(
            "Saved in this browser only. No cloud upload or team synchronization. Use non-sensitive sample files. Roles, visibility and publishing are a workflow preview, not access control.",
            "僅儲存於這個瀏覽器，沒有雲端上傳或跨成員同步，請使用非敏感示範檔案。角色、可見性與發布只是流程雛形，不代表正式權限。",
          )}
        </p>
        <PrototypeSettings />
      </div>
      <header className="wp-header">
        <div>
          <p className="wp-kicker">
            QEL /{" "}
            {module === "academy"
              ? "KNOWLEDGE LIBRARY"
              : "RESEARCH PROJECT HUB"}
          </p>
          <h1>{title}</h1>
          <p className="wp-subtitle">{subtitle}</p>
        </div>
        <div className="wp-actions">{actions}</div>
      </header>
      {notice && (
        <p role="status" className="wp-success">
          {notice}
        </p>
      )}
      {error != null && (
        <div role="alert" className="wp-error">
          <p>{errorCopy(error, zh)}</p>
          <Button variant="outline" size="small" onClick={() => void refresh()}>
            {copy("Reload local data", "重新讀取本機資料")}
          </Button>
        </div>
      )}
      {!state && !error ? (
        <LoadingSpinner
          label={copy("Reading local prototype…", "讀取本機雛形資料…")}
        />
      ) : (
        children
      )}
      <footer className="wp-footnote">
        {copy(
          "Prototype data • this browser / origin • no production authorization",
          "Prototype 資料 · 限此瀏覽器／網域 · 未提供正式授權",
        )}{" "}
        · {state ? `rev ${state.revision}` : ""}
      </footer>
    </main>
  );
}
function PrototypeSettings() {
  const { copy, zh } = useCopy(),
    { repository, run, busy } = usePrototype(),
    [open, setOpen] = useState(false),
    [mode, setMode] = useState<"menu" | "empty" | "demo">("menu"),
    [exportError, setExportError] = useState("");
  const close = useCallback(() => {
    setOpen(false);
    setMode("menu");
    setExportError("");
  }, []);
  return (
    <>
      <button className="wp-text-button" onClick={() => setOpen(true)}>
        {copy("Local data", "本機資料")}
      </button>
      <Dialog
        open={open}
        onClose={close}
        title={copy("Prototype storage", "雛形儲存")}
        closeLabel={copy("Close", "關閉")}
        className="wp-dialog"
      >
        <p>
          {copy(
            "Attachments: 10 MiB per file, 50 MiB total. Text and metadata: 2 MiB, up to 500 records per collection. Only the latest 10 article revisions and 250 activity entries are retained. Browser cleanup removes these records. Export metadata and download original attachments before resetting.",
            "單檔 10 MiB、附件合計 50 MiB、文字與中繼資料 2 MiB、每種資料最多 500 筆；保留最近 10 版文章及 250 筆活動紀錄。清理瀏覽器會移除這些資料；重設前請匯出中繼資料並下載原始附件。",
          )}
        </p>
        {mode === "menu" ? (
          <div className="wp-dialog-actions">
            <Button
              variant="outline"
              onClick={() =>
                void repository
                  .raw()
                  .then((raw) =>
                    download(
                      new Blob([JSON.stringify(raw, null, 2)], {
                        type: "application/json",
                      }),
                      "qel-prototype-metadata.json",
                    ),
                  )
                  .catch((e) => setExportError(errorCopy(e, zh)))
              }
            >
              {copy(
                "Export metadata (without files)",
                "匯出中繼資料（不含附件）",
              )}
            </Button>
            <Button variant="outline" onClick={() => setMode("demo")}>
              {copy("Reset to demo library", "重設為示範資料")}
            </Button>
            <Button variant="danger" onClick={() => setMode("empty")}>
              {copy("Clear all local prototype data", "清空本機雛形資料")}
            </Button>
          </div>
        ) : (
          <>
            <p>
              {copy(
                "This permanently removes ALL prototype articles, projects and attachment bytes in this browser. Other QEL data is unaffected.",
                "將永久移除本機雛形的全部文章、專案及附件；其他 QEL 資料不受影響。",
              )}
            </p>
            <div className="wp-actions">
              <Button variant="outline" onClick={() => setMode("menu")}>
                {copy("Back", "返回")}
              </Button>
              <Button
                variant="danger"
                disabled={busy}
                onClick={() =>
                  void run(
                    async () => {
                      await repository.reset(mode === "demo");
                      close();
                    },
                    copy("Local prototype reset.", "本機雛形已重設。"),
                  )
                }
              >
                {copy("Confirm reset", "確認重設")}
              </Button>
            </div>
          </>
        )}
        {exportError && <p role="alert">{exportError}</p>}
      </Dialog>
    </>
  );
}
export function Empty({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="wp-empty">
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}
export function DemoBadge({ demo }: { demo: boolean }) {
  const { copy } = useCopy();
  return (
    <span className="wp-badge">{demo ? "DEMO" : copy("Local", "本機")}</span>
  );
}
export function CategorySelect({
  value,
  onChange,
  all = false,
}: {
  value: string;
  onChange: (s: string) => void;
  all?: boolean;
}) {
  const { copy, zh } = useCopy();
  return (
    <select
      aria-label={copy("Category", "分類")}
      value={value}
      onChange={(e) => onChange(e.target.value)}
    >
      {all && <option value="">{copy("All categories", "全部分類")}</option>}
      {categories.map((c) => (
        <option key={c} value={c}>
          {categoryNames[c][zh ? 1 : 0]}
        </option>
      ))}
    </select>
  );
}
export type Field = {
  key: string;
  label: string;
  type?: "textarea" | "select" | "multi" | "date" | "url";
  required?: boolean;
  options?: { value: string; label: string }[];
  hint?: string;
  maxLength?: number;
};
export function Fields({
  fields,
  values,
  setValues,
}: {
  fields: Field[];
  values: Record<string, string | string[]>;
  setValues: (v: Record<string, string | string[]>) => void;
}) {
  return (
    <div className="wp-form-grid">
      {fields.map((f) => (
        <label
          key={f.key}
          className={
            f.type === "textarea" || f.type === "multi"
              ? "wp-field wp-field-wide"
              : "wp-field"
          }
        >
          <span>
            {f.label}
            {f.required ? " *" : ""}
          </span>
          {f.type === "multi" ? (
            <select
              aria-label={f.label}
              multiple
              value={(values[f.key] as string[]) ?? []}
              onChange={(e) =>
                setValues({
                  ...values,
                  [f.key]: [...e.target.selectedOptions].map((o) => o.value),
                })
              }
            >
              {f.options?.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          ) : f.type === "select" ? (
            <select
              aria-label={f.label}
              required={f.required}
              value={String(values[f.key] ?? "")}
              onChange={(e) =>
                setValues({ ...values, [f.key]: e.target.value })
              }
            >
              {f.options?.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          ) : f.type === "textarea" ? (
            <textarea
              aria-label={f.label}
              required={f.required}
              maxLength={f.maxLength ?? 20000}
              rows={5}
              value={String(values[f.key] ?? "")}
              onChange={(e) =>
                setValues({ ...values, [f.key]: e.target.value })
              }
            />
          ) : (
            <input
              aria-label={f.label}
              required={f.required}
              type={f.type ?? "text"}
              maxLength={f.maxLength ?? 200}
              value={String(values[f.key] ?? "")}
              onChange={(e) =>
                setValues({ ...values, [f.key]: e.target.value })
              }
            />
          )}{" "}
          {f.hint && <small>{f.hint}</small>}
        </label>
      ))}
    </div>
  );
}
export function Confirm({
  title,
  body,
  onClose,
  onConfirm,
}: {
  title: string;
  body: string;
  onClose: () => void;
  onConfirm: () => Promise<unknown>;
}) {
  const { copy } = useCopy(),
    { busy } = usePrototype();
  return (
    <Dialog
      open
      title={title}
      onClose={onClose}
      closeLabel={copy("Close dialog", "關閉對話框")}
      className="wp-dialog"
    >
      <p>{body}</p>
      <OperationError />
      <div className="wp-dialog-actions">
        <Button variant="outline" onClick={onClose}>
          {copy("Cancel", "取消")}
        </Button>
        <Button
          variant="danger"
          disabled={busy}
          onClick={() => void onConfirm()}
        >
          {copy("Confirm delete", "確認刪除")}
        </Button>
      </div>
    </Dialog>
  );
}
export function TagList({ values }: { values: string[] }) {
  return (
    <span className="wp-tags">
      {values.map((x) => (
        <span key={x}>{x}</span>
      ))}
    </span>
  );
}

export function OperationError() {
  const { error } = usePrototype();
  const { zh } = useCopy();
  return error ? (
    <p className="wp-error" role="alert">
      {errorCopy(error, zh)}
    </p>
  ) : null;
}
