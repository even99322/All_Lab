import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Button } from "../../components/primitives/Button";
import { Icon } from "../../components/primitives/Icon";
import { Dialog } from "../../components/feedback/Dialog";
import { useI18n } from "../../i18n";
import { routePaths } from "../../routes/routeDefinitions";
import { thesisCopy } from "./copy";
import { publishedTheses } from "./catalog";
import { DEGREE_POLICY, evaluateUpload, MAX_LOCAL_BYTES, MB } from "./policy";
import {
  deleteDraft,
  hashPdf,
  listDrafts,
  saveDraft,
  subscribeDrafts,
  validateMetadata,
  DraftStorageError,
} from "./repository";
import { exportDraftPackage, importDraftPackage } from "./backup";
import { SharingChoice } from "./SharingChoice";
import { privateSharing, sharingOf, publicationRequest } from "./sharing";
import type {
  PdfCompressionResult,
  PdfInspection,
  ThesisDegree,
  ThesisDraft,
  ThesisMetadata,
} from "./types";
import "./research-resources.css";

const degrees: ThesisDegree[] = ["undergraduate", "master", "doctorate"];
const blank: ThesisMetadata = {
  degree: "undergraduate",
  title: "",
  author: "",
  date: "",
  notes: "",
  sharing: privateSharing(),
};
const mb = (size: number) => (size / MB).toFixed(2);
function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
function BlobImage({ blob, alt }: { blob: Blob; alt: string }) {
  const ref = useRef<HTMLImageElement>(null);
  useEffect(() => {
    const url = URL.createObjectURL(blob);
    if (ref.current) ref.current.src = url;
    return () => URL.revokeObjectURL(url);
  }, [blob]);
  return <img ref={ref} alt={alt} className="thesis-cover" />;
}
function PdfLink({ draft, label }: { draft: ThesisDraft; label: string }) {
  const ref = useRef<HTMLAnchorElement>(null);
  useEffect(() => {
    const url = URL.createObjectURL(draft.file);
    if (ref.current) ref.current.href = url;
    return () => URL.revokeObjectURL(url);
  }, [draft.file]);
  return (
    <a
      ref={ref}
      className="thesis-text-link"
      target="_blank"
      rel="noopener noreferrer"
    >
      <Icon name="book" />
      {label} ↗
    </a>
  );
}
export function ResearchResourcesPage() {
  const { locale, t } = useI18n();
  const c = thesisCopy[locale];
  const [scope, setScope] = useState<"published" | "drafts">("published");
  const [category, setCategory] = useState<ThesisDegree | "all">("all");
  const [query, setQuery] = useState("");
  const [year, setYear] = useState("all");
  const [drafts, setDrafts] = useState<ThesisDraft[]>([]);
  const [loadError, setLoadError] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [degree, setDegree] = useState<ThesisDegree>("undergraduate");
  const [original, setOriginal] = useState<File | null>(null);
  const [inspection, setInspection] = useState<PdfInspection | null>(null);
  const [result, setResult] = useState<PdfCompressionResult | null>(null);
  const [images, setImages] = useState(false);
  const [job, setJob] = useState<"reading" | "compressing" | null>(null);
  const [progress, setProgress] = useState(0);
  const controller = useRef<AbortController | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const backupInput = useRef<HTMLInputElement>(null);
  const uploadRef = useRef<HTMLElement>(null);
  const [review, setReview] = useState(false);
  const [metadata, setMetadata] = useState<ThesisMetadata>(blank);
  const [saving, setSaving] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [remove, setRemove] = useState<ThesisDraft | null>(null);
  const [sharingDraft, setSharingDraft] = useState<ThesisDraft | null>(null);
  const [sharingMode, setSharingMode] = useState<"private" | "bibliography">(
    "private",
  );
  const [sharingPdf, setSharingPdf] = useState(false);
  const closeSharing = useCallback(() => {
    if (!actionBusy) setSharingDraft(null);
  }, [actionBusy]);
  const closeReview = useCallback(() => {
    if (!saving) setReview(false);
  }, [saving]);
  const closeRemove = useCallback(() => {
    if (!actionBusy) setRemove(null);
  }, [actionBusy]);
  useEffect(() => {
    let active = true;
    const refresh = () =>
      void listDrafts()
        .then((records) => {
          if (active) {
            setDrafts(records);
            setLoadError(false);
          }
        })
        .catch(() => {
          if (active) setLoadError(true);
        });
    refresh();
    const unsubscribe = subscribeDrafts(refresh);
    return () => {
      active = false;
      unsubscribe();
    };
  }, []);
  useEffect(() => () => controller.current?.abort(), []);
  const decision = original
    ? evaluateUpload(
        degree,
        original.size,
        result?.file.size ?? original.size,
        result?.report.completed ?? false,
      )
    : null;
  const records = scope === "drafts" ? drafts : publishedTheses;
  const years = [...new Set(records.map((item) => item.date.slice(0, 4)))]
    .sort()
    .reverse();
  const search = query.trim().toLocaleLowerCase();
  const filtered = records.filter(
    (item) =>
      (category === "all" || item.degree === category) &&
      (year === "all" || item.date.startsWith(year)) &&
      `${item.title} ${item.author} ${item.notes}`
        .toLocaleLowerCase()
        .includes(search),
  );
  const filteredActive = category !== "all" || year !== "all" || !!search;
  const resetFilters = () => {
    setCategory("all");
    setYear("all");
    setQuery("");
  };
  const storageMessage = (reason: unknown) =>
    reason instanceof DraftStorageError
      ? {
          unavailable: c.storageUnavailable,
          quota: c.quota,
          duplicate: c.duplicate,
          validation: c.validation,
          integrity: c.storageFailed,
          transaction: c.storageFailed,
        }[reason.code]
      : c.storageFailed;
  const pdfMessage = (reason: unknown) => {
    const code =
      reason && typeof reason === "object" && "code" in reason
        ? String(reason.code)
        : "";
    return code === "encrypted"
      ? c.encrypted
      : code === "signed"
        ? c.signed
        : code === "cancelled"
          ? c.cancelled
          : code === "unsupported"
            ? c.unsupported
            : c.pdfFailed;
  };
  async function selectPdf(file?: File) {
    controller.current?.abort();
    const abort = new AbortController();
    controller.current = abort;
    setError("");
    setNotice("");
    setResult(null);
    setInspection(null);
    setReview(false);
    setOriginal(file ?? null);
    setJob(null);
    if (!file) return;
    if (file.size === 0 || !/\.pdf$/i.test(file.name)) {
      setError(c.invalidFile);
      return;
    }
    if (file.size > MAX_LOCAL_BYTES) {
      setError(c.tooBigInput);
      return;
    }
    setJob("reading");
    try {
      const { inspectPdf } = await import("./pdf");
      const info = await inspectPdf(file, { signal: abort.signal });
      if (!abort.signal.aborted) setInspection(info);
    } catch (reason) {
      if (!abort.signal.aborted) setError(pdfMessage(reason));
    } finally {
      if (controller.current === abort) setJob(null);
    }
  }
  async function compress() {
    if (!original || !inspection || job) return;
    const abort = new AbortController();
    controller.current = abort;
    setJob("compressing");
    setProgress(0);
    setError("");
    try {
      const { compressPdf } = await import("./pdf");
      const output = await compressPdf(original, {
        signal: abort.signal,
        optimizeImages: images,
        targetBytes: DEGREE_POLICY[degree].compressedBytes ?? undefined,
        onProgress: setProgress,
      });
      if (!abort.signal.aborted) setResult(output);
    } catch (reason) {
      if (!abort.signal.aborted) setError(pdfMessage(reason));
    } finally {
      if (controller.current === abort) setJob(null);
    }
  }
  function cancel() {
    controller.current?.abort();
    setJob(null);
    setError(c.cancelled);
  }
  function startReview() {
    setError("");
    setMetadata({
      ...blank,
      degree,
      title: inspection?.titleCandidates[0] ?? "",
    });
    setReview(true);
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!original || !inspection || saving) return;
    try {
      validateMetadata(metadata);
    } catch {
      setError(c.validation);
      return;
    }
    const allowed = evaluateUpload(
      metadata.degree,
      original.size,
      result?.file.size ?? original.size,
      result?.report.completed ?? false,
    );
    if (!allowed.allowed) {
      setError(
        allowed.reason === "compressed-too-large"
          ? c.tooLarge
              .replace("{size}", mb(result?.file.size ?? original.size))
              .replace(
                "{limit}",
                String(
                  (DEGREE_POLICY[metadata.degree].compressedBytes ?? 0) / MB,
                ),
              )
          : c.needsCompression,
      );
      return;
    }
    setSaving(true);
    setError("");
    try {
      const file = result?.file ?? original;
      const now = new Date().toISOString();
      const id = crypto.randomUUID();
      const safeName =
        Array.from(original.name, (char) =>
          char.charCodeAt(0) < 32 ||
          char.charCodeAt(0) === 127 ||
          char === "/" ||
          char === "\\"
            ? "_"
            : char,
        )
          .join("")
          .slice(0, 245)
          .replace(/\.pdf$/i, "") + ".pdf";
      const draft: ThesisDraft = {
        ...metadata,
        title: metadata.title.trim(),
        author: metadata.author.trim(),
        notes: metadata.notes.trim(),
        id,
        publicationId: id,
        file,
        fileName: safeName,
        originalName: safeName,
        originalBytes: original.size,
        storedBytes: file.size,
        sha256: await hashPdf(file),
        pageCount: inspection.pageCount,
        titleSource:
          inspection.titleCandidates.includes(metadata.title.trim()) &&
          inspection.titleSource !== "none"
            ? inspection.titleSource
            : "manual",
        compression: result?.report ?? null,
        createdAt: now,
        updatedAt: now,
        storageStatus: "local-pending",
      };
      await saveDraft(draft);
      setDrafts((previous) => [
        ...previous.filter((item) => item.id !== draft.id),
        draft,
      ]);
      setScope("drafts");
      resetFilters();
      setReview(false);
      setNotice(c.saved);
      setOriginal(null);
      setInspection(null);
      setResult(null);
    } catch (reason) {
      setError(storageMessage(reason));
    } finally {
      setSaving(false);
    }
  }
  async function restore(file?: File) {
    if (!file || actionBusy) return;
    setActionBusy(true);
    setError("");
    setNotice("");
    try {
      const draft = await importDraftPackage(file);
      await saveDraft(draft);
      setDrafts((previous) => [
        ...previous.filter((item) => item.id !== draft.id),
        draft,
      ]);
      setScope("drafts");
      resetFilters();
      setNotice(c.restored);
    } catch (reason) {
      setError(
        reason instanceof DraftStorageError
          ? storageMessage(reason)
          : c.importFailed,
      );
    } finally {
      setActionBusy(false);
    }
  }
  async function backup(draft: ThesisDraft) {
    setActionBusy(true);
    setError("");
    try {
      download(await exportDraftPackage(draft), `QEL-${draft.id}.zip`);
      setNotice(c.exported);
    } catch {
      setError(c.storageFailed);
    } finally {
      setActionBusy(false);
    }
  }
  async function removeDraft() {
    if (!remove) return;
    setActionBusy(true);
    setError("");
    try {
      await deleteDraft(remove.id);
      setDrafts((previous) => previous.filter((item) => item.id !== remove.id));
      setRemove(null);
      setNotice(c.removed);
    } catch (reason) {
      setError(storageMessage(reason));
    } finally {
      setActionBusy(false);
    }
  }
  async function changeSharing() {
    if (!sharingDraft || actionBusy) return;
    setActionBusy(true);
    setError("");
    try {
      const now = new Date().toISOString();
      const updated: ThesisDraft = {
        ...sharingDraft,
        publicationId: sharingDraft.publicationId ?? sharingDraft.id,
        sharing:
          sharingMode === "private"
            ? privateSharing()
            : {
                visibility: "bibliography",
                consentedAt: now,
                pdfConsent: {
                  allowed: sharingPdf,
                  consentedAt: sharingPdf ? now : null,
                },
              },
        updatedAt: now,
      };
      await saveDraft(updated);
      setDrafts((previous) =>
        previous.map((item) => (item.id === updated.id ? updated : item)),
      );
      setSharingDraft(null);
      setNotice(c.sharingSaved);
    } catch (reason) {
      setError(storageMessage(reason));
    } finally {
      setActionBusy(false);
    }
  }
  function exportPublication(draft: ThesisDraft) {
    download(
      new Blob([JSON.stringify(publicationRequest(draft), null, 2)], {
        type: "application/json",
      }),
      `QEL-publication-${draft.publicationId ?? draft.id}.json`,
    );
    setNotice(c.publicationExported);
  }
  const sizeFailure = decision?.reason === "compressed-too-large";
  const sizeText = sizeFailure
    ? c.tooLarge
        .replace("{size}", mb(result?.file.size ?? 0))
        .replace(
          "{limit}",
          String((DEGREE_POLICY[degree].compressedBytes ?? 0) / MB),
        )
    : "";
  return (
    <main className="page-main workspace-page research-resources">
      <Breadcrumb
        label={t("navigation.breadcrumbLabel")}
        items={[
          {
            label: t("workspace.page.dashboard.title"),
            href: routePaths.workspaceDashboard,
          },
          { label: t("workspace.page.resources.title") },
        ]}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header className="thesis-hero">
        <div>
          <p className="eyebrow">QEL / RESEARCH ARCHIVE</p>
          <h1>{t("workspace.page.resources.title")}</h1>
          <p>{c.subtitle}</p>
        </div>
        <Button
          variant="outline"
          onClick={() => {
            uploadRef.current?.scrollIntoView({ block: "start" });
            fileInput.current?.focus({ preventScroll: true });
          }}
        >
          <Icon name="folder" />
          {c.prepare}
        </Button>
      </header>
      <aside className="thesis-local-notice">
        <Icon name="clock" />
        <div>
          <strong>{c.localBadge}</strong>
          <p>{c.localNotice}</p>
        </div>
      </aside>
      <div className="thesis-publication-link">
        <p>{c.publicationHelp}</p>
        <Link to={`${routePaths.publications}?source=theses`}>
          {c.publicationView} <Icon name="arrow" />
        </Link>
      </div>
      {notice && (
        <p className="thesis-feedback" role="status">
          {notice}
        </p>
      )}
      {error && !review && (
        <p className="thesis-feedback thesis-feedback--error" role="alert">
          {error}
        </p>
      )}
      <div className="thesis-layout">
        <section className="thesis-library" aria-label={c.published}>
          <div
            className="thesis-scopes"
            role="group"
            aria-label={locale === "en" ? "Library location" : "資料位置"}
          >
            {(["published", "drafts"] as const).map((value) => (
              <button
                type="button"
                key={value}
                aria-pressed={scope === value}
                onClick={() => {
                  setScope(value);
                  setYear("all");
                }}
              >
                {c[value]}
                <span>
                  {value === "published"
                    ? publishedTheses.length
                    : drafts.length}
                </span>
              </button>
            ))}
          </div>
          <div className="thesis-degrees" role="group" aria-label={c.degree}>
            {(["all", ...degrees] as const).map((value) => (
              <button
                type="button"
                key={value}
                aria-pressed={category === value}
                onClick={() => setCategory(value)}
              >
                {c[value]}
              </button>
            ))}
          </div>
          <div className="thesis-filters">
            <label>
              <span>{c.search}</span>
              <div className="thesis-search">
                <Icon name="search" />
                <input
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder={c.searchPlaceholder}
                />
              </div>
            </label>
            <label>
              <span>{c.year}</span>
              <select value={year} onChange={(e) => setYear(e.target.value)}>
                <option value="all">{c.allYears}</option>
                {years.map((item) => (
                  <option key={item}>{item}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="thesis-list-heading">
            <p aria-live="polite">
              {filtered.length} {c.results}
            </p>
            {filteredActive && (
              <button type="button" onClick={resetFilters}>
                {c.reset}
              </button>
            )}
          </div>
          {scope === "drafts" && loadError ? (
            <p role="alert">{c.loadFailed}</p>
          ) : filtered.length ? (
            <div className="thesis-list">
              {filtered.map((item) => (
                <article className="thesis-card" key={item.id}>
                  <div className="thesis-card__meta">
                    <span>{c[item.degree]}</span>
                    <time dateTime={item.date}>{item.date}</time>
                  </div>
                  <h2>{item.title}</h2>
                  <p className="thesis-author">{item.author}</p>
                  {item.notes && <p className="thesis-notes">{item.notes}</p>}
                  {"storageStatus" in item ? (
                    <>
                      <small>
                        {c.local} · {mb(item.storedBytes)} MB
                      </small>
                      <p className="thesis-sharing-status">
                        {sharingOf(item).visibility === "bibliography"
                          ? c.sharingPublic
                          : c.sharingPrivate}
                      </p>
                      <p className="thesis-sharing-status">
                        {locale === "zh-TW"
                          ? `PDF 意願：${sharingOf(item).pdfConsent?.allowed ? "同意公開（待雲端串接）" : "不公開"}`
                          : `PDF permission: ${sharingOf(item).pdfConsent?.allowed ? "allowed (storage pending)" : "keep private"}`}
                      </p>
                      <div className="thesis-card__actions">
                        <PdfLink draft={item} label={c.read} />
                        <Button
                          variant="ghost"
                          size="small"
                          disabled={actionBusy}
                          onClick={() => {
                            setError("");
                            setSharingDraft(item);
                            setSharingMode(sharingOf(item).visibility);
                            setSharingPdf(
                              sharingOf(item).pdfConsent?.allowed === true,
                            );
                          }}
                        >
                          {c.sharingSettings}
                        </Button>
                        <Button
                          variant="ghost"
                          size="small"
                          disabled={actionBusy}
                          onClick={() => exportPublication(item)}
                        >
                          {c.publicationExport}
                        </Button>
                        <Button
                          variant="ghost"
                          size="small"
                          disabled={actionBusy}
                          onClick={() => void backup(item)}
                        >
                          {c.backup}
                        </Button>
                        <Button
                          variant="ghost"
                          size="small"
                          disabled={actionBusy}
                          onClick={() => setRemove(item)}
                        >
                          {c.remove}
                        </Button>
                      </div>
                    </>
                  ) : (
                    item.downloadUrl &&
                    /^https:\/\//.test(item.downloadUrl) && (
                      <a
                        className="thesis-text-link"
                        href={item.downloadUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {c.read} ↗
                      </a>
                    )
                  )}
                </article>
              ))}
            </div>
          ) : (
            <div className="thesis-empty">
              <Icon name={filteredActive ? "search" : "book"} />
              <h2>
                {filteredActive
                  ? c.noResults
                  : scope === "published"
                    ? c.emptyTitle
                    : c.noDrafts}
              </h2>
              <p>
                {filteredActive
                  ? c.noResultsBody
                  : scope === "published"
                    ? c.emptyBody
                    : c.noDraftsBody}
              </p>
              <Button
                variant="outline"
                onClick={() => fileInput.current?.click()}
              >
                {c.choose}
              </Button>
            </div>
          )}
          <div className="thesis-backup">
            <Button
              variant="ghost"
              size="small"
              disabled={actionBusy}
              onClick={() => backupInput.current?.click()}
            >
              <Icon name="folder" />
              {c.importBackup}
            </Button>
            <input
              ref={backupInput}
              type="file"
              accept=".zip,application/zip"
              hidden
              onChange={(e) => {
                void restore(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <p>{c.backupHelp}</p>
          </div>
        </section>
        <section
          className="thesis-upload"
          ref={uploadRef}
          aria-labelledby="thesis-upload-title"
        >
          <p className="eyebrow">01 / PREPARE</p>
          <h2 id="thesis-upload-title">{c.uploadTitle}</h2>
          <p>{c.uploadBody}</p>
          <label className="thesis-field">
            <span>{c.degree}</span>
            <select
              value={degree}
              disabled={!!job}
              onChange={(e) => setDegree(e.target.value as ThesisDegree)}
            >
              {degrees.map((value) => (
                <option key={value} value={value}>
                  {c[value]}
                </option>
              ))}
            </select>
          </label>
          <div
            className="thesis-drop"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              if (!saving) void selectPdf(e.dataTransfer.files[0]);
            }}
          >
            <Icon name="folder" />
            <Button
              variant="outline"
              onClick={() => fileInput.current?.click()}
              disabled={saving}
            >
              {c.choose}
            </Button>
            <span>{c.drop}</span>
            <input
              ref={fileInput}
              className="thesis-file-input"
              type="file"
              aria-label={c.choose}
              accept=".pdf,application/pdf"
              onChange={(e) => {
                void selectPdf(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
          </div>
          {job && (
            <div className="thesis-processing" role="status">
              <span>
                {c[job]}{" "}
                {job === "compressing" ? `${Math.round(progress * 100)}%` : ""}
              </span>
              {job === "compressing" && <progress max="1" value={progress} />}
              <Button variant="ghost" size="small" onClick={cancel}>
                {c.cancel}
              </Button>
            </div>
          )}
          {original && (
            <div className="thesis-selected">
              <strong>{original.name}</strong>
              <p>
                {c.original} {mb(original.size)} MB{" "}
                {inspection && `· ${inspection.pageCount} ${c.pages}`}
                {result && ` · ${c.processed} ${mb(result.file.size)} MB`}
              </p>
              {inspection?.cover && (
                <BlobImage blob={inspection.cover} alt={c.coverAlt} />
              )}
              {inspection && (
                <>
                  <p className="thesis-title-found">
                    <strong>
                      {inspection.titleCandidates.length
                        ? c.readTitle
                        : c.manualTitle}
                    </strong>
                    <span>{inspection.titleCandidates[0] ?? c.manualBody}</span>
                  </p>
                  {decision?.reason === "compression-required" && (
                    <p>{c.needsCompression}</p>
                  )}
                  {sizeFailure && (
                    <p className="thesis-feedback--error" role="alert">
                      {sizeText}
                    </p>
                  )}
                  {result && !sizeFailure && (
                    <p>
                      {result.file.size >= original.size
                        ? c.noSavings
                        : c.compressedOK}
                    </p>
                  )}
                  <label className="thesis-optimize">
                    <input
                      type="checkbox"
                      checked={images}
                      disabled={!!job}
                      onChange={(e) => setImages(e.target.checked)}
                    />
                    <span>{c.optimizeImages}</span>
                  </label>
                  <p className="thesis-small">{c.policyNote}</p>
                  <div className="thesis-upload-actions">
                    <Button
                      variant="outline"
                      disabled={!!job}
                      onClick={() => void compress()}
                    >
                      {result ? c.retry : c.compress}
                    </Button>
                    {result && (
                      <Button
                        variant="ghost"
                        onClick={() =>
                          download(result.file, `optimized-${original.name}`)
                        }
                      >
                        {c.downloadResult}
                      </Button>
                    )}
                    <Button
                      disabled={!!job || !decision?.allowed}
                      onClick={startReview}
                    >
                      {c.review}
                    </Button>
                  </div>
                </>
              )}
            </div>
          )}
          <details className="thesis-rules">
            <summary>{c.limitsTitle}</summary>
            <table>
              <thead>
                <tr>
                  <th>{c.degree}</th>
                  <th>{c.direct}</th>
                  <th>{c.compressed}</th>
                </tr>
              </thead>
              <tbody>
                {degrees.map((value) => (
                  <tr key={value}>
                    <th>{c[value]}</th>
                    <td>≤ {DEGREE_POLICY[value].directBytes / MB} MB</td>
                    <td>
                      {DEGREE_POLICY[value].compressedBytes
                        ? `≤ ${DEGREE_POLICY[value].compressedBytes / MB} MB`
                        : c.noTarget}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p>{c.maxInput}</p>
          </details>
          <details
            className="thesis-external"
            open={!!sizeFailure || (original?.size ?? 0) > MAX_LOCAL_BYTES}
          >
            <summary>{c.externalTitle}</summary>
            <p>{c.externalBody}</p>
            <a
              className="thesis-text-link"
              href={`https://tools.pdf24.org/${locale === "en" ? "en" : "zh"}/compress-pdf`}
              target="_blank"
              rel="noopener noreferrer"
            >
              {c.externalLink} ↗
            </a>
          </details>
        </section>
      </div>
      <Dialog
        open={review}
        onClose={closeReview}
        title={c.dialogTitle}
        closeLabel={c.close}
      >
        <form className="thesis-confirm" onSubmit={(e) => void submit(e)}>
          <p>{c.dialogIntro}</p>
          <label>
            <span>{c.degree}</span>
            <select
              value={metadata.degree}
              onChange={(e) =>
                setMetadata({
                  ...metadata,
                  degree: e.target.value as ThesisDegree,
                })
              }
            >
              {degrees.map((value) => (
                <option key={value} value={value}>
                  {c[value]}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>{c.title}</span>
            <textarea
              required
              maxLength={1000}
              aria-label={c.title}
              rows={3}
              value={metadata.title}
              onChange={(e) =>
                setMetadata({ ...metadata, title: e.target.value })
              }
            />
          </label>
          {(inspection?.titleCandidates.length ?? 0) > 1 && (
            <details>
              <summary>{c.candidates}</summary>
              {inspection?.titleCandidates.map((title) => (
                <button
                  type="button"
                  className="thesis-candidate"
                  key={title}
                  onClick={() => setMetadata({ ...metadata, title })}
                >
                  {title}
                </button>
              ))}
            </details>
          )}
          <label>
            <span>{c.author}</span>
            <input
              required
              autoComplete="name"
              aria-label={c.author}
              maxLength={300}
              value={metadata.author}
              onChange={(e) =>
                setMetadata({ ...metadata, author: e.target.value })
              }
            />
          </label>
          <label>
            <span>{c.date}</span>
            <input
              required
              maxLength={10}
              placeholder="2026-06"
              value={metadata.date}
              aria-label={c.date}
              aria-describedby="thesis-date-hint"
              onChange={(e) =>
                setMetadata({ ...metadata, date: e.target.value })
              }
            />
            <small id="thesis-date-hint">{c.dateHint}</small>
          </label>
          <label>
            <span>{c.notes}</span>
            <textarea
              maxLength={4000}
              aria-label={c.notes}
              rows={3}
              value={metadata.notes}
              onChange={(e) =>
                setMetadata({ ...metadata, notes: e.target.value })
              }
            />
          </label>
          <SharingChoice
            zh={locale === "zh-TW"}
            value={metadata.sharing?.visibility ?? "private"}
            pdfAllowed={metadata.sharing?.pdfConsent?.allowed === true}
            onPdfChange={(allowed) =>
              setMetadata({
                ...metadata,
                sharing: {
                  ...(metadata.sharing ?? privateSharing()),
                  pdfConsent: {
                    allowed,
                    consentedAt: allowed ? new Date().toISOString() : null,
                  },
                },
              })
            }
            onChange={(visibility) =>
              setMetadata({
                ...metadata,
                sharing:
                  visibility === "private"
                    ? privateSharing()
                    : { visibility, consentedAt: new Date().toISOString() },
              })
            }
          />
          {error && (
            <p role="alert" className="thesis-feedback--error">
              {error}
            </p>
          )}
          <div className="thesis-upload-actions">
            <Button variant="ghost" disabled={saving} onClick={closeReview}>
              {c.cancel}
            </Button>
            <Button type="submit" loading={saving}>
              {saving ? c.saving : c.submit}
            </Button>
          </div>
        </form>
      </Dialog>
      <Dialog
        open={!!sharingDraft}
        onClose={closeSharing}
        title={c.sharingSettings}
        closeLabel={c.close}
      >
        <p>
          <strong>{sharingDraft?.title}</strong>
        </p>
        <SharingChoice
          zh={locale === "zh-TW"}
          value={sharingMode}
          pdfAllowed={sharingPdf}
          onPdfChange={setSharingPdf}
          onChange={(mode) => {
            setSharingMode(mode);
            if (mode === "private") setSharingPdf(false);
          }}
        />
        {error && <p role="alert">{error}</p>}
        <div className="thesis-upload-actions">
          <Button variant="ghost" disabled={actionBusy} onClick={closeSharing}>
            {c.cancel}
          </Button>
          <Button loading={actionBusy} onClick={() => void changeSharing()}>
            {c.sharingSave}
          </Button>
        </div>
      </Dialog>
      <Dialog
        open={!!remove}
        onClose={closeRemove}
        title={c.removeTitle}
        closeLabel={c.close}
      >
        <p>{c.removeBody}</p>
        <p>
          <strong>{remove?.title}</strong>
        </p>
        <div className="thesis-upload-actions">
          <Button variant="ghost" disabled={actionBusy} onClick={closeRemove}>
            {c.cancel}
          </Button>
          <Button
            variant="danger"
            loading={actionBusy}
            onClick={() => void removeDraft()}
          >
            {c.remove}
          </Button>
        </div>
      </Dialog>
    </main>
  );
}
