import { useEffect, useRef, useState } from "react";
import Papa from "papaparse";
import { Dialog } from "../../components/feedback/Dialog";
import { Button } from "../../components/primitives/Button";
import type { LocalFile, KnowledgeLocation } from "./types";
import { KnowledgeLocationPicker } from "./knowledge-ui";
import { Fields, OperationError, type Field } from "./shared";
import {
  usePrototype,
  useCopy,
  bytes,
  tags,
  download,
  errorCopy,
  categoryNames,
} from "./prototype-data";
import { categories } from "./types";
export function FilePreview({
  file,
  onClose,
}: {
  file: LocalFile;
  onClose: () => void;
}) {
  const { copy, zh } = useCopy(),
    { repository } = usePrototype(),
    [url, setUrl] = useState(""),
    [text, setText] = useState(""),
    [rows, setRows] = useState<string[][]>([]),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true,
      objectUrl = "";
    void (async () => {
      try {
        if (file.url) return;
        const blob = await repository.blob(file.id);
        objectUrl = URL.createObjectURL(blob);
        if (active) setUrl(objectUrl);
        if (file.kind === "text") {
          if (blob.size > 1024 * 1024) {
            if (active)
              setError(
                copy(
                  "Text preview is limited to 1 MiB; download the original.",
                  "文字預覽上限 1 MiB，請下載原檔。",
                ),
              );
            return;
          }
          const raw = await blob.text();
          if (!active) return;
          if (/\.csv$/i.test(file.name)) {
            if (blob.size > 256 * 1024) {
              setError(
                copy(
                  "CSV preview is limited to 256 KiB. The original file is retained.",
                  "CSV 預覽上限 256 KiB，原始檔案保留。",
                ),
              );
              return;
            }
            const result = Papa.parse<string[]>(raw, {
              preview: 101,
              skipEmptyLines: true,
            });
            if (result.errors.length)
              setError(
                copy(
                  "CSV contains parse warnings; showing available cells.",
                  "CSV 有格式提醒，以下顯示可讀取欄位。",
                ),
              );
            setRows(result.data.slice(0, 100).map((r) => r.slice(0, 20)));
          } else setText(raw);
        }
      } catch (e) {
        if (active) setError(errorCopy(e, zh));
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [file, repository, zh, copy]);
  return (
    <Dialog
      open
      title={file.name}
      onClose={onClose}
      closeLabel={copy("Close preview", "關閉預覽")}
      className="wp-dialog wp-preview"
    >
      <p className="wp-muted">
        {file.mime || file.kind} · {bytes(file.size)} ·{" "}
        {copy("Local preview. No cloud copy.", "本機預覽，沒有雲端副本。")}
      </p>
      {error && (
        <p role="alert" className="wp-error">
          {error}
        </p>
      )}
      {loading && !file.url && (
        <p role="status">{copy("Loading file…", "讀取檔案…")}</p>
      )}
      {file.url ? (
        <p>
          <a href={file.url} target="_blank" rel="noreferrer">
            {copy("Open external resource", "開啟外部資源")} ↗
          </a>
        </p>
      ) : file.kind === "image" && url ? (
        <img className="wp-image-preview" src={url} alt={file.name} />
      ) : file.kind === "pdf" && url ? (
        <>
          <iframe
            title={copy("Local PDF preview", "本機 PDF 預覽")}
            src={url}
            className="wp-pdf-preview"
          />
          <p>
            {copy(
              "If this browser cannot display PDFs, download the original.",
              "若瀏覽器不支援 PDF 預覽，請下載原檔。",
            )}
          </p>
        </>
      ) : rows.length ? (
        <>
          <p>
            {copy(
              "First 100 rows / 20 columns maximum. Cells are text, never executed.",
              "最多顯示前 100 列／20 欄。儲存格只作文字顯示，不執行公式。",
            )}
          </p>
          <div className="wp-table-scroll">
            <table>
              <tbody>
                {rows.map((row, i) => (
                  <tr key={i}>
                    {row.map((x, j) => (
                      <td key={j}>{x}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : text ? (
        <pre className="wp-text-preview">{text}</pre>
      ) : !loading && !error && !file.url ? (
        <p>
          {copy(
            "Metadata only. HDF5 / NetCDF and other binary files are not decoded; no spectrum or measured values are generated.",
            "僅顯示中繼資料。HDF5／NetCDF 及其他二進位檔案尚未解析，不會產生虛構頻譜或量測值。",
          )}
        </p>
      ) : null}
      {!file.url && url && (
        <Button
          variant="outline"
          onClick={() =>
            void repository
              .blob(file.id)
              .then((b) => download(b, file.name))
              .catch((e) => setError(errorCopy(e, zh)))
          }
        >
          {copy("Download original", "下載原檔")}
        </Button>
      )}
    </Dialog>
  );
}
export function ResourceUpload({
  onClose,
  onAdded,
  initialLocation,
}: {
  initialLocation?: KnowledgeLocation;
  onClose: () => void;
  onAdded?: (id: string) => void | Promise<void>;
}) {
  const { copy, zh } = useCopy(),
    { repository, run, busy } = usePrototype(),
    [mode, setMode] = useState<"file" | "url" | "video">("file"),
    [file, setFile] = useState<File | null>(null),
    [values, setValues] = useState<Record<string, string | string[]>>({
      name: "",
      url: "",
      category: "instruments",
      tags: "",
      description: "",
      author: "Local author / 本機作者",
    }),
    [location, setLocation] = useState(initialLocation),
    [problem, setProblem] = useState(""),
    input = useRef<HTMLInputElement>(null);
  const fields: Field[] = [
    ...(mode !== "file"
      ? [
          {
            key: "name",
            label: copy("Resource title", "資源名稱"),
            required: true,
          },
          {
            key: "url",
            label: copy("HTTPS / HTTP URL", "HTTPS／HTTP 網址"),
            required: true,
            type: "url" as const,
          },
        ]
      : []),
    {
      key: "description",
      label: copy("Description", "說明"),
      type: "textarea",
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
    { key: "author", label: copy("Author", "作者"), required: true },
  ];
  return (
    <Dialog
      open
      title={copy("Add local resource", "新增本機資源")}
      onClose={onClose}
      closeLabel={copy("Cancel", "取消")}
      className="wp-dialog"
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setProblem("");
          void run(
            async () => {
              const meta = {
                ...(location ? { location } : {}),
                description: String(values.description),
                category: values.category as LocalFile["category"],
                tags: tags(String(values.tags)),
                author: String(values.author),
              };
              let id: string;
              if (mode === "file") {
                if (!file) {
                  setProblem(copy("Select a file first.", "請先選擇檔案。"));
                  return;
                }
                id = await repository.addFile(file, meta);
              } else {
                id = await repository.save("files", undefined, {
                  ...meta,
                  name: String(values.name),
                  kind: mode,
                  mime: mode === "video" ? "video-link" : "external-url",
                  size: 0,
                  hash: "",
                  url: String(values.url),
                });
              }
              await onAdded?.(id);
              onClose();
            },
            copy("Resource saved in this browser.", "資源已儲存於此瀏覽器。"),
          );
        }}
      >
        <label className="wp-field">
          <span>{copy("Resource type", "資源類型")}</span>
          <select
            aria-label={copy("Resource type", "資源類型")}
            value={mode}
            onChange={(e) => setMode(e.target.value as typeof mode)}
          >
            <option value="file">{copy("Local file", "本機檔案")}</option>
            <option value="video">{copy("Video link", "影片連結")}</option>
            <option value="url">{copy("External URL", "外部網址")}</option>
          </select>
        </label>
        {mode === "file" && (
          <div className="wp-file-picker">
            <input
              ref={input}
              aria-label={copy("Select file", "選擇檔案")}
              type="file"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            {file && (
              <p>
                {file.name} · {bytes(file.size)} ·{" "}
                {file.type || copy("Unknown MIME", "未知 MIME")}
              </p>
            )}
            <small>
              {copy(
                "PDF, raster images, text, CSV and binary attachments. 10 MiB per file / 50 MiB total. Files stay in IndexedDB, not MEGA.",
                "支援 PDF、點陣圖片、文字、CSV 與二進位附件。單檔 10 MiB／合計 50 MiB，存入 IndexedDB，不會上傳 MEGA。",
              )}
            </small>
          </div>
        )}
        {location && (
          <KnowledgeLocationPicker
            value={location}
            onChange={setLocation}
            disabled={busy}
          />
        )}
        <Fields fields={fields} values={values} setValues={setValues} />
        {problem && <p role="alert">{problem}</p>}
        <OperationError />
        <div className="wp-dialog-actions">
          <Button variant="outline" onClick={onClose}>
            {copy("Cancel", "取消")}
          </Button>
          <Button type="submit" disabled={busy}>
            {copy("Save local resource", "儲存本機資源")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
