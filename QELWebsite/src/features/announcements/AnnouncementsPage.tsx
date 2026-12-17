import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Dialog } from "../../components/feedback/Dialog";
import { Button } from "../../components/primitives/Button";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import type { Locale, TranslationKey } from "../../i18n/resources";
import { routePaths } from "../../routes/routeDefinitions";
import {
  AnnouncementError,
  categories,
  emptySnapshot,
  newAnnouncement,
  type Announcement,
  type Audience,
  type Issue,
} from "./model";
import { announcementRepository, subscribeAnnouncements } from "./repository";
import "./announcements.css";
const issueKeys: Record<Issue, TranslationKey> = {
  validation: "announcements.validation",
  storage: "announcements.storage",
  conflict: "announcements.conflict",
  corrupt: "announcements.corrupt",
  version: "announcements.version",
  limit: "announcements.limit",
};
const categoryKeys = {
  announcement: "announcements.categoryAnnouncement",
  event: "announcements.categoryEvent",
  publication: "announcements.categoryPublication",
  award: "announcements.categoryAward",
  other: "announcements.categoryOther",
} as const;
const getIssue = (e: unknown): Issue =>
  e instanceof AnnouncementError ? e.code : "storage";
function displayed(a: Announcement, locale: Locale) {
  return a.title[locale] || a.title[locale === "en" ? "zh-TW" : "en"];
}
export default function AnnouncementsPage() {
  const { locale, t } = useI18n();
  const [board, setBoard] = useState(emptySnapshot),
    [loading, setLoading] = useState(true),
    [error, setError] = useState<Issue | "">(""),
    [notice, setNotice] = useState("");
  const [filter, setFilter] = useState<Audience | "all">("all"),
    [query, setQuery] = useState("");
  const [edit, setEdit] = useState<Announcement | null>(null),
    [basis, setBasis] = useState(""),
    [revision, setRevision] = useState(0),
    [language, setLanguage] = useState<Locale>(locale);
  const [saving, setSaving] = useState(false),
    [editError, setEditError] = useState<Issue | "">(""),
    [discard, setDiscard] = useState(false);
  const generation = useRef(0),
    mounted = useRef(false);
  const dirty = edit !== null && JSON.stringify(edit) !== basis;
  const reload = useCallback(() => {
    const current = ++generation.current;
    announcementRepository
      .read("workspace")
      .then((s) => {
        if (mounted.current && current === generation.current) {
          setBoard(s);
          setLoading(false);
          setError("");
        }
      })
      .catch((e: unknown) => {
        if (mounted.current && current === generation.current) {
          setLoading(false);
          setError(getIssue(e));
        }
      });
  }, []);
  useEffect(() => {
    mounted.current = true;
    const stop = subscribeAnnouncements(reload);
    reload();
    return () => {
      mounted.current = false;
      stop();
    };
  }, [reload]);
  useEffect(() => {
    if (!dirty) return;
    const unload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", unload);
    return () => window.removeEventListener("beforeunload", unload);
  }, [dirty]);
  const open = (value: Announcement) => {
    const copy = structuredClone(value);
    setEdit(copy);
    setBasis(JSON.stringify(copy));
    setRevision(board.revision);
    setLanguage(locale);
    setDiscard(false);
    setEditError("");
    setNotice("");
  };
  const closeState = useRef({ saving, dirty, discard });
  useEffect(() => {
    closeState.current = { saving, dirty, discard };
  }, [saving, dirty, discard]);
  // Stable identity: Dialog must not restore focus on each input change.
  const close = useCallback(() => {
    const current = closeState.current;
    if (current.saving) return;
    if (current.discard) {
      setDiscard(false);
      return;
    }
    if (current.dirty) setDiscard(true);
    else setEdit(null);
  }, []);
  const patch = (value: Partial<Announcement>) => {
    setEdit((a) => (a ? { ...a, ...value } : a));
    setEditError("");
  };
  const save = async () => {
    if (!edit || saving) return;
    setSaving(true);
    setEditError("");
    try {
      const next = await announcementRepository.save(edit, revision);
      if (mounted.current) {
        setBoard(next);
        setEdit(null);
        setNotice(t("announcements.saved"));
      }
    } catch (e) {
      if (mounted.current) setEditError(getIssue(e));
    } finally {
      if (mounted.current) setSaving(false);
    }
  };
  const normalized = query.trim().normalize("NFKC").toLocaleLowerCase(locale);
  const rows = board.items
    .filter((a) => filter === "all" || a.audience === filter)
    .filter(
      (a) =>
        !normalized ||
        [
          a.title.en,
          a.title["zh-TW"],
          a.summary.en,
          a.summary["zh-TW"],
          a.body.en,
          a.body["zh-TW"],
        ]
          .join(" ")
          .normalize("NFKC")
          .toLocaleLowerCase(locale)
          .includes(normalized),
    )
    .sort(
      (a, b) =>
        b.date.localeCompare(a.date) ||
        b.updatedAt.localeCompare(a.updatedAt) ||
        a.id.localeCompare(b.id),
    );
  return (
    <main className="page-main ann-board" data-ui="announcements">
      <Breadcrumb
        items={[
          {
            label: t("workspace.page.dashboard.title"),
            href: routePaths.workspaceDashboard,
          },
          { label: t("announcements.title") },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header className="ann-board__header">
        <div>
          <h1>{t("announcements.title")}</h1>
          <p>{t("announcements.summary")}</p>
        </div>
        <div className="ann-board__actions">
          <Link to={routePaths.news}>
            {t("announcements.guestNews")}
            <Icon name="arrow" />
          </Link>
          <Button
            onClick={() => open(newAnnouncement())}
            disabled={loading || Boolean(error)}
          >
            {t("announcements.new")}
          </Button>
        </div>
      </header>
      <p className="ann-board__notice">{t("announcements.prototype")}</p>
      <section
        className="ann-board__toolbar"
        aria-label={t("announcements.filterLabel")}
      >
        <div
          className="ann-board__filters"
          role="group"
          aria-label={t("announcements.filterLabel")}
        >
          {(["all", "public", "internal"] as const).map((scope) => (
            <button
              type="button"
              key={scope}
              aria-pressed={filter === scope}
              onClick={() => setFilter(scope)}
            >
              {t(`announcements.${scope}`)}
              <span aria-hidden="true">
                {
                  board.items.filter(
                    (a) => scope === "all" || a.audience === scope,
                  ).length
                }
              </span>
            </button>
          ))}
        </div>
        <label className="ann-board__search">
          <span>{t("announcements.search")}</span>
          <input
            type="search"
            value={query}
            placeholder={t("announcements.searchHint")}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
      </section>
      {notice && (
        <p role="status" className="ann-board__success">
          {notice}
        </p>
      )}
      {loading && <p role="status">{t("announcements.loading")}</p>}
      {error && (
        <div className="ann-board__error" role="alert">
          <p>{t(issueKeys[error])}</p>
          <Button variant="secondary" onClick={reload}>
            {t("announcements.reload")}
          </Button>
        </div>
      )}
      {!loading && !error && !rows.length && (
        <section className="ann-board__empty">
          <h2>
            {t(
              board.items.length
                ? "announcements.filtered"
                : "announcements.empty",
            )}
          </h2>
          <p>{t("announcements.emptyBody")}</p>
          {(query || filter !== "all") && (
            <Button
              variant="secondary"
              onClick={() => {
                setFilter("all");
                setQuery("");
              }}
            >
              {t("announcements.clear")}
            </Button>
          )}
        </section>
      )}
      <div className="ann-board__list">
        {rows.map((a) => (
          <article
            className="ann-board__row"
            key={a.id}
            data-announcement-id={a.id}
            data-audience={a.audience}
            data-publication-status={a.status}
          >
            <div className="ann-board__row-meta">
              <time dateTime={a.date}>{a.date}</time>
              <span
                className={
                  "ann-board__audience ann-board__audience--" + a.audience
                }
              >
                {t(`announcements.${a.audience}`)}
              </span>
              <span>{t(`announcements.${a.status}`)}</span>
            </div>
            <div className="ann-board__row-copy">
              <h2>{displayed(a, locale)}</h2>
              <p>
                {a.summary[locale] ||
                  a.summary[locale === "en" ? "zh-TW" : "en"] ||
                  (
                    a.body[locale] || a.body[locale === "en" ? "zh-TW" : "en"]
                  ).slice(0, 180)}
              </p>
            </div>
            <div className="ann-board__row-actions">
              <Button
                variant="secondary"
                aria-label={
                  t("announcements.edit") + ": " + displayed(a, locale)
                }
                onClick={() => open(a)}
              >
                {t("announcements.edit")}
              </Button>
              {a.audience === "public" && a.status === "published" && (
                <Link to={routePaths.news + "/lab-" + a.id}>
                  {t("announcements.preview")}
                  <Icon name="arrow" />
                </Link>
              )}
            </div>
          </article>
        ))}
      </div>
      <Dialog
        open={Boolean(edit)}
        onClose={close}
        title={t(discard ? "announcements.discardTitle" : "announcements.edit")}
        closeLabel={t("announcements.close")}
        className="ann-editor"
      >
        {discard ? (
          <div className="ann-editor__discard">
            <p>{t("announcements.discardBody")}</p>
            <Button autoFocus onClick={() => setDiscard(false)}>
              {t("announcements.keepEditing")}
            </Button>
            <Button
              variant="danger"
              onClick={() => {
                setDiscard(false);
                setEdit(null);
              }}
            >
              {t("announcements.discard")}
            </Button>
          </div>
        ) : (
          edit && (
            <form
              id="announcement-editor"
              className="ann-editor__form"
              onSubmit={(e) => {
                e.preventDefault();
                void save();
              }}
            >
              <div className="ann-editor__fields">
                <fieldset disabled={saving} className="ann-editor__scope">
                  <legend>{t("announcements.scope")}</legend>
                  {(["internal", "public"] as const).map((scope) => (
                    <label key={scope}>
                      <input
                        type="radio"
                        name="announcement-audience"
                        value={scope}
                        checked={edit.audience === scope}
                        onChange={() => patch({ audience: scope })}
                      />
                      {t(`announcements.${scope}`)}
                    </label>
                  ))}
                  <p>{t("announcements.scopeHelp")}</p>
                </fieldset>
                <div className="ann-editor__metadata">
                  <label>
                    {t("announcements.status")}
                    <select
                      value={edit.status}
                      disabled={saving}
                      onChange={(e) =>
                        patch({
                          status: e.target.value as Announcement["status"],
                        })
                      }
                    >
                      <option value="draft">{t("announcements.draft")}</option>
                      <option value="published">
                        {t("announcements.published")}
                      </option>
                    </select>
                  </label>
                  <label>
                    {t("announcements.date")}
                    <input
                      type="date"
                      min="1900-01-01"
                      max="2100-12-31"
                      required
                      value={edit.date}
                      disabled={saving}
                      onChange={(e) => patch({ date: e.target.value })}
                    />
                    <small>{t("announcements.dateHelp")}</small>
                  </label>
                  <label>
                    {t("announcements.category")}
                    <select
                      value={edit.category}
                      disabled={saving}
                      onChange={(e) =>
                        patch({
                          category: e.target.value as Announcement["category"],
                        })
                      }
                    >
                      {categories.map((category) => (
                        <option value={category} key={category}>
                          {t(categoryKeys[category])}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <div
                  className="ann-editor__language"
                  role="group"
                  aria-label={t("announcements.language")}
                >
                  {(["zh-TW", "en"] as const).map((l) => (
                    <button
                      type="button"
                      disabled={saving}
                      key={l}
                      aria-pressed={language === l}
                      onClick={() => setLanguage(l)}
                    >
                      {l === "en" ? "English" : "繁體中文"}
                    </button>
                  ))}
                </div>
                <p className="ann-editor__hint">
                  {t("announcements.translationHelp")}
                </p>
                <label>
                  {t("announcements.titleField")}
                  <input
                    autoComplete="off"
                    value={edit.title[language]}
                    maxLength={160}
                    disabled={saving}
                    onChange={(e) =>
                      patch({
                        title: { ...edit.title, [language]: e.target.value },
                      })
                    }
                  />
                </label>
                <label>
                  {t("announcements.summaryField")}
                  <textarea
                    rows={2}
                    value={edit.summary[language]}
                    maxLength={320}
                    disabled={saving}
                    onChange={(e) =>
                      patch({
                        summary: {
                          ...edit.summary,
                          [language]: e.target.value,
                        },
                      })
                    }
                  />
                </label>
                <label>
                  {t("announcements.bodyField")}
                  <textarea
                    rows={7}
                    value={edit.body[language]}
                    maxLength={20000}
                    disabled={saving}
                    onChange={(e) =>
                      patch({
                        body: { ...edit.body, [language]: e.target.value },
                      })
                    }
                  />
                </label>
                <label>
                  {t("announcements.author")}
                  <input
                    value={edit.author}
                    maxLength={100}
                    disabled={saving}
                    onChange={(e) => patch({ author: e.target.value })}
                  />
                </label>
                {editError && (
                  <p role="alert" className="ann-board__error">
                    {t(issueKeys[editError])}
                  </p>
                )}
              </div>
              <div className="ann-editor__footer">
                {" "}
                <Button variant="secondary" disabled={saving} onClick={close}>
                  {t("announcements.cancel")}
                </Button>
                <Button type="submit" loading={saving}>
                  {t(
                    saving
                      ? "announcements.saving"
                      : edit?.audience === "public" &&
                          edit.status === "published"
                        ? "announcements.savePublic"
                        : "announcements.save",
                  )}
                </Button>
              </div>
            </form>
          )
        )}
      </Dialog>
    </main>
  );
}
