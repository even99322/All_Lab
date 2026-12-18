import { useEffect, useMemo, useState, type ChangeEvent } from "react";
import { useSession } from "../auth/session";
import {
  WebDataError,
  webData,
  type AlumniEntryServer,
} from "../../services/webData";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon } from "../../components/primitives/Icon";
import { alumniMembers } from "../../content/members";
import { useI18n } from "../../i18n/useI18n";
import { usePageMotion } from "../../motion/usePageMotion";
import { routePaths } from "../../routes/routeDefinitions";
import {
  MAX_LINKS,
  NOW_MAX,
  PHOTO_MAX_BYTES,
  TAG_MAX,
  changedFields,
  emptyFields,
  loadStore,
  normalize,
  sameFields,
  saveCard,
  validate,
  writeStore,
  type AlumniFields,
  type AlumniStore,
} from "./alumniCards";
import "./alumni-editor.css";

const ACCOUNT = "ccuqel_alumnus";

/** The alumni account edits its pending version; staff edit the public one. */
function fromServer(e: AlumniEntryServer, needsApproval: boolean) {
  const shown = (needsApproval && e.pending?.fields) || e.current;
  return shown
    ? {
        current: shown,
        versions: e.versions
          .filter((v) => v.fields)
          .map((v) => ({ at: v.at, fields: v.fields! })),
      }
    : null;
}

/** Shared alumni account view: one task only — keep your own alumni card current. */
export function AlumniEditorPage() {
  const { locale, t } = useI18n();
  const zh = locale === "zh-TW";
  const copy = (en: string, tw: string) => (zh ? tw : en);
  const motionRef = usePageMotion("alumni-editor");
  const people = useMemo(
    () =>
      alumniMembers.map((record) => {
        const profile = record.content[locale];
        return {
          id: record.id,
          name: profile.name[locale],
          base: {
            ...emptyFields(
              profile.portrait?.stillSrc ?? profile.portrait?.src ?? "",
            ),
            graduatedYear: profile.graduatedYear
              ? String(profile.graduatedYear)
              : "",
          },
        };
      }),
    [locale],
  );
  const session = useSession();
  const user = session.status === "signed-in" ? session.user : null;
  const server =
    !!user &&
    (user.role === "alumni" ||
      user.role === "staff" ||
      user.role === "owner" ||
      user.owner);
  const [store, setStore] = useState<AlumniStore>(() =>
    server ? {} : loadStore(),
  );
  const [serverVersions, setServerVersions] = useState<Record<string, number>>(
    {},
  );
  const [serverState, setServerState] = useState<
    "idle" | "loading" | "ready" | "failed"
  >("idle");
  const [busy, setBusy] = useState(false);
  const needsApproval = user?.role === "alumni";
  const [pendingAt, setPendingAt] = useState<Record<string, string>>({});
  useEffect(() => {
    if (!server || serverState !== "idle") return;
    queueMicrotask(() => setServerState("loading"));
    webData
      .alumni()
      .then((r) => {
        const next: AlumniStore = {};
        const vers: Record<string, number> = {};
        const pend: Record<string, string> = {};
        for (const [id, e] of Object.entries(r.cards)) {
          vers[id] = e.version;
          if (e.pending) pend[id] = e.pending.at;
          const local = fromServer(e, needsApproval);
          if (local) next[id] = local;
        }
        setPendingAt(pend);
        setStore(next);
        setServerVersions(vers);
        setServerState("ready");
      })
      .catch(() => setServerState("failed"));
  }, [server, serverState, needsApproval]);
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draft, setDraft] = useState<AlumniFields | null>(null);
  const [status, setStatus] = useState("");
  const [photoError, setPhotoError] = useState("");

  const selected = people.find((p) => p.id === selectedId) ?? null;
  const saved = selected
    ? (store[selected.id]?.current ?? selected.base)
    : null;
  const versions = selected ? (store[selected.id]?.versions ?? []) : [];
  const issues = draft ? validate(draft) : [];
  const dirty = !!draft && !!saved && !sameFields(draft, saved);
  const visible = people.filter((p) =>
    p.name.toLowerCase().includes(query.trim().toLowerCase()),
  );

  const choose = (id: string) => {
    if (
      dirty &&
      !window.confirm(copy("Discard unsaved changes?", "放棄尚未儲存的修改？"))
    )
      return;
    const person = people.find((p) => p.id === id)!;
    setSelectedId(id);
    setDraft(structuredClone(store[id]?.current ?? person.base));
    setStatus("");
    setPhotoError("");
  };
  const update = (patch: Partial<AlumniFields>) => {
    setDraft((d) => (d ? { ...d, ...patch } : d));
    setStatus("");
  };
  const setLink = (index: number, key: "label" | "url", value: string) =>
    update({
      links: draft!.links.map((l, i) =>
        i === index ? { ...l, [key]: value } : l,
      ),
    });
  const onPhoto = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      setPhotoError(copy("Choose an image file.", "請選擇圖片檔。"));
      return;
    }
    if (file.size > PHOTO_MAX_BYTES) {
      setPhotoError(
        copy("Images must be 1 MB or smaller.", "圖片需在 1 MB 以內。"),
      );
      return;
    }
    if (server && selected) {
      setBusy(true);
      webData
        .uploadAlumniPhoto(selected.id, file)
        .then((r) => {
          setPhotoError("");
          update({ photo: r.url });
        })
        .catch((e: unknown) =>
          setPhotoError(
            e instanceof WebDataError
              ? e.message
              : copy("Upload failed.", "上傳失敗。"),
          ),
        )
        .finally(() => setBusy(false));
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      setPhotoError("");
      update({ photo: String(reader.result) });
    };
    reader.readAsDataURL(file);
  };
  const save = () => {
    if (!selected || !draft || issues.length) return;
    if (server) {
      setBusy(true);
      webData
        .saveAlumni(
          selected.id,
          normalize(draft),
          serverVersions[selected.id] ?? 0,
        )
        .then((r) => {
          const e = r.entry;
          setServerVersions((v) => ({ ...v, [selected.id]: e.version }));
          const local = fromServer(e, needsApproval);
          if (local) {
            setStore((st) => ({ ...st, [selected.id]: local }));
            setDraft(structuredClone(local.current));
          }
          setPendingAt((m) => {
            const n = { ...m };
            if (e.pending) n[selected.id] = e.pending.at;
            else delete n[selected.id];
            return n;
          });
          setStatus(
            needsApproval
              ? e.pending
                ? copy(
                    "Sent. It goes public after the owner or staff approve it.",
                    "已送出，等站長或工作人員核准後才會公開。",
                  )
                : copy(
                    "Same as the public card; nothing to approve.",
                    "跟目前公開的一樣，不需要核准。",
                  )
              : copy(
                  "Saved to the lab NAS. The previous version was kept; the public card updates after a reload.",
                  "已存到實驗室 NAS，舊版已保留；公開卡片重新整理後就會更新。",
                ),
          );
        })
        .catch((e: unknown) =>
          setStatus(
            e instanceof WebDataError
              ? e.message
              : copy("Could not save.", "儲存失敗。"),
          ),
        )
        .finally(() => setBusy(false));
      return;
    }
    const next = saveCard(store, selected.id, selected.base, draft);
    if (!writeStore(next)) {
      setStatus(
        copy("Could not save in this browser.", "無法儲存在這個瀏覽器。"),
      );
      return;
    }
    setStore(next);
    setDraft(structuredClone(next[selected.id]!.current));
    setStatus(
      copy("Saved. The previous version was kept.", "已儲存，舊版已保留。"),
    );
  };

  const fieldName: Record<keyof AlumniFields, string> = {
    photo: copy("photo", "照片"),
    tag: copy("tag", "個性標註"),
    graduatedYear: copy("graduation year", "畢業年份"),
    now: copy("current path", "目前去向"),
    links: copy("links", "連結"),
  };
  const time = (iso: string) =>
    new Date(iso).toLocaleString(zh ? "zh-TW" : "en", {
      dateStyle: "medium",
      timeStyle: "short",
    });

  return (
    <main ref={motionRef} className="page-main workspace-page alumni-page">
      <Breadcrumb
        items={[
          {
            label: t("workspace.page.dashboard.title"),
            href: routePaths.workspaceDashboard,
          },
          {
            label: t("workspace.page.administration.title"),
            href: routePaths.workspaceAdministration,
          },
          { label: t("workspace.page.alumni.title") },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header className="alumni-header">
        <p className="eyebrow">QEL / ALUMNI</p>
        <h1>{t("workspace.page.alumni.title")}</h1>
        <p className="lead">
          {copy(
            "Find your card. Update your photo, tag and links.",
            "找到自己的卡片，更新照片、標註與連結。",
          )}
        </p>
      </header>
      <section
        className="alumni-account"
        aria-label={copy("Signed-in account", "目前登入帳號")}
      >
        <div className="alumni-account-id">
          <Icon name="shield" />
          <div>
            <strong>
              {copy("Shared alumni account", "校友共用帳號")} ·{" "}
              {user?.role === "alumni" ? user.username : ACCOUNT}
            </strong>
            <span>
              {server
                ? serverState === "failed"
                  ? copy(
                      "The NAS website service did not answer. Reload to try again.",
                      "NAS 的網站服務沒有回應，請重新整理再試。",
                    )
                  : copy(
                      `Signed in as ${user!.username}. Changes are saved to the lab NAS; every save keeps the previous version.`,
                      `已登入：${user!.username}。修改會存到實驗室 NAS，每次儲存都保留舊版。`,
                    )
                : copy(
                    "Not signed in — changes stay in this browser. Sign in with the shared alumni account to save.",
                    "尚未登入：修改只存在這個瀏覽器。用校友共用帳號登入後才會存到 NAS。",
                  )}
            </span>
          </div>
        </div>
        <ul className="alumni-scope">
          <li data-scope="edit">
            {copy("Can edit: alumni cards", "可編輯：校友卡片")}
          </li>
          <li data-scope="view">
            {copy(
              "View only: Academy, theses, announcements, workstations",
              "只能瀏覽：Academy、論文、公告、工作站",
            )}
          </li>
        </ul>
      </section>

      <div className="alumni-layout">
        <section className="alumni-list" aria-labelledby="alumni-list-title">
          <h2 id="alumni-list-title">{copy("Alumni", "校友名單")}</h2>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={copy("Search by name", "搜尋姓名")}
            aria-label={copy("Search alumni by name", "以姓名搜尋校友")}
          />
          <ul>
            {visible.map((person) => {
              const photo =
                store[person.id]?.current.photo ?? person.base.photo;
              return (
                <li key={person.id}>
                  <button
                    type="button"
                    aria-pressed={person.id === selectedId}
                    onClick={() => choose(person.id)}
                  >
                    <span className="alumni-thumb" aria-hidden="true">
                      {photo ? (
                        <img src={photo} alt="" />
                      ) : (
                        person.name.slice(0, 1)
                      )}
                    </span>
                    <span>{person.name}</span>
                    {store[person.id] && (
                      <small>{copy("edited", "已修改")}</small>
                    )}
                  </button>
                </li>
              );
            })}
          </ul>
          {!visible.length && (
            <p>{copy("No matching name.", "找不到這個姓名。")}</p>
          )}
        </section>

        {selected && draft ? (
          <section
            className="alumni-editor"
            aria-labelledby="alumni-editor-title"
          >
            <div className="alumni-editor-head">
              <h2 id="alumni-editor-title">{selected.name}</h2>
              <span>
                {copy(
                  "Name and category are maintained by staff.",
                  "姓名與分類由工作人員維護。",
                )}
              </span>
              {server && pendingAt[selected.id] && (
                <p className="alumni-pending" role="status">
                  {needsApproval
                    ? copy(
                        `Waiting for approval (sent ${new Date(pendingAt[selected.id]!).toLocaleString("en")}). The public card is unchanged until then; saving again replaces the request.`,
                        `等待核准中（${new Date(pendingAt[selected.id]!).toLocaleString("zh-TW")} 送出）。核准前公開卡片不會變；再儲存一次會取代這次的申請。`,
                      )
                    : copy(
                        "The alumni account sent a change for this card. Review it on Approve and restore alumni cards.",
                        "校友帳號送出了這張卡片的修改，請到「校友卡片核准與還原」審核。",
                      )}
                </p>
              )}
            </div>
            <div className="alumni-editor-body">
              <form
                className="alumni-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  save();
                }}
              >
                <div className="alumni-photo-field">
                  <span className="alumni-photo">
                    {draft.photo ? (
                      <img src={draft.photo} alt="" />
                    ) : (
                      selected.name.slice(0, 1)
                    )}
                  </span>
                  <div>
                    <label className="alumni-photo-button">
                      {copy("Change photo", "更換照片")}
                      <input type="file" accept="image/*" onChange={onPhoto} />
                    </label>
                    <small>
                      {copy("Image, up to 1 MB.", "圖片，1 MB 以內。")}
                    </small>
                    {photoError && <small role="alert">{photoError}</small>}
                  </div>
                </div>
                <label>
                  <span>
                    {copy("Tag", "個性標註")}
                    <em>
                      {[...draft.tag].length}/{TAG_MAX}
                    </em>
                  </span>
                  <input
                    value={draft.tag}
                    onChange={(e) => update({ tag: e.target.value })}
                    placeholder={copy(
                      "e.g. Coffee-powered RF engineer",
                      "例如：靠咖啡運轉的射頻工程師",
                    )}
                    aria-invalid={issues.includes("tag")}
                  />
                </label>
                <div className="alumni-row">
                  <label>
                    <span>{copy("Graduation year", "畢業年份")}</span>
                    <input
                      inputMode="numeric"
                      value={draft.graduatedYear}
                      onChange={(e) =>
                        update({ graduatedYear: e.target.value })
                      }
                      placeholder="2024"
                      aria-invalid={issues.includes("year")}
                    />
                  </label>
                  <label>
                    <span>
                      {copy("Now at", "目前去向")}
                      <em>
                        {[...draft.now].length}/{NOW_MAX}
                      </em>
                    </span>
                    <input
                      value={draft.now}
                      onChange={(e) => update({ now: e.target.value })}
                      placeholder={copy(
                        "e.g. PhD, NTHU Physics",
                        "例如：清大物理博士班",
                      )}
                      aria-invalid={issues.includes("now")}
                    />
                  </label>
                </div>
                <fieldset>
                  <legend>
                    {copy("Links", "連結")}{" "}
                    <em>
                      {copy(`up to ${MAX_LINKS}`, `最多 ${MAX_LINKS} 個`)}
                    </em>
                  </legend>
                  {draft.links.map((link, index) => (
                    <div className="alumni-link" key={index}>
                      <input
                        value={link.label}
                        onChange={(e) =>
                          setLink(index, "label", e.target.value)
                        }
                        placeholder={copy("Name", "名稱")}
                        aria-label={copy(
                          `Link ${index + 1} name`,
                          `連結 ${index + 1} 名稱`,
                        )}
                      />
                      <input
                        type="url"
                        value={link.url}
                        onChange={(e) => setLink(index, "url", e.target.value)}
                        placeholder="https://"
                        aria-label={copy(
                          `Link ${index + 1} URL`,
                          `連結 ${index + 1} 網址`,
                        )}
                      />
                      <button
                        type="button"
                        className="alumni-remove"
                        onClick={() =>
                          update({
                            links: draft.links.filter((_, i) => i !== index),
                          })
                        }
                        aria-label={copy(
                          `Remove link ${index + 1}`,
                          `移除連結 ${index + 1}`,
                        )}
                      >
                        ×
                      </button>
                    </div>
                  ))}
                  {draft.links.length < MAX_LINKS && (
                    <button
                      type="button"
                      className="alumni-add"
                      onClick={() =>
                        update({
                          links: [...draft.links, { label: "", url: "" }],
                        })
                      }
                    >
                      + {copy("Add link", "新增連結")}
                    </button>
                  )}
                </fieldset>
                {issues.length > 0 && (
                  <p className="alumni-issues" role="alert">
                    {copy("Please check: ", "請檢查：")}
                    {issues
                      .map((issue) =>
                        issue === "tag"
                          ? copy(
                              `tag ≤ ${TAG_MAX} characters`,
                              `標註 ${TAG_MAX} 字以內`,
                            )
                          : issue === "now"
                            ? copy(
                                `current path ≤ ${NOW_MAX} characters`,
                                `去向 ${NOW_MAX} 字以內`,
                              )
                            : issue === "year"
                              ? copy("a valid year", "有效的年份")
                              : copy(
                                  "links must start with https://",
                                  "連結需以 https:// 開頭",
                                ),
                      )
                      .join(copy(", ", "、"))}
                  </p>
                )}
                <div className="alumni-actions">
                  <button
                    type="submit"
                    disabled={busy || !dirty || issues.length > 0}
                  >
                    {copy("Save", "儲存")}
                  </button>
                  <button
                    type="button"
                    disabled={!dirty}
                    onClick={() => {
                      setDraft(structuredClone(saved!));
                      setStatus("");
                    }}
                  >
                    {copy("Undo changes", "取消修改")}
                  </button>
                  <span role="status">{status}</span>
                </div>
              </form>

              <aside
                className="alumni-preview"
                aria-label={copy("Card preview", "卡片預覽")}
              >
                <p className="alumni-preview-label">
                  {copy("Preview", "預覽")}
                </p>
                <article className="alumni-card">
                  <span className="alumni-card-photo">
                    {draft.photo ? (
                      <img src={draft.photo} alt="" />
                    ) : (
                      selected.name.slice(0, 1)
                    )}
                  </span>
                  <h3>{selected.name}</h3>
                  <p className="alumni-card-meta">
                    {copy("Alumni", "校友")}
                    {draft.graduatedYear && ` · ${draft.graduatedYear}`}
                  </p>
                  {draft.tag.trim() && (
                    <p className="alumni-card-tag">{draft.tag}</p>
                  )}
                  {draft.now.trim() && <p>{draft.now}</p>}
                  {draft.links.some((l) => l.url.trim()) && (
                    <ul>
                      {draft.links
                        .filter((l) => l.url.trim())
                        .map((l, i) => (
                          <li key={i}>{l.label.trim() || l.url}</li>
                        ))}
                    </ul>
                  )}
                </article>
                <details className="alumni-history">
                  <summary>
                    {copy("Edit history", "修改紀錄")} ({versions.length})
                  </summary>
                  {versions.length ? (
                    <ol>
                      {versions.map((v, i) => {
                        const after =
                          i === 0 ? saved! : versions[i - 1]!.fields;
                        return (
                          <li key={v.at + i}>
                            <time dateTime={v.at}>{time(v.at)}</time>
                            <span>
                              {changedFields(v.fields, after)
                                .map((k) => fieldName[k])
                                .join(copy(", ", "、"))}
                            </span>
                          </li>
                        );
                      })}
                    </ol>
                  ) : (
                    <p>{copy("No edits yet.", "尚無修改。")}</p>
                  )}
                  <p>
                    {copy(
                      "Earlier versions are kept. To restore one, contact lab staff.",
                      "舊版都會保留；需要還原請聯絡實驗室工作人員。",
                    )}
                  </p>
                </details>
              </aside>
            </div>
          </section>
        ) : (
          <section className="alumni-empty">
            <p>
              {copy(
                "Choose your name on the left to edit your card.",
                "從左邊選自己的名字，開始編輯卡片。",
              )}
            </p>
          </section>
        )}
      </div>
    </main>
  );
}
