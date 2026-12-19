import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useI18n } from "../../i18n/useI18n";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Button } from "../../components/primitives/Button";
import { Dialog } from "../../components/feedback/Dialog";
import { Icon } from "../../components/primitives/Icon";
import { MemberFlipCard } from "../../components/people/MemberFlipCard";
import { useUnsavedLinks } from "../workspace-prototype/useUnsavedLinks";
import { reloadSession, useSession } from "../auth/session";
import { alumniMembers, currentMembers } from "../../content/members";
import { WebDataError, webData } from "../../services/webData";
import {
  draftFromRecord,
  emptyRecord,
  extraIcons,
  mergeProfile,
  readProfile,
  saveProfile,
  readAvatar,
  previewRecord,
  validateProfile,
  PROFILE_KEY,
  ProfileError,
  stages,
  stageLabels,
  type ProfileDraft,
  type ProfileRecord,
  type Visibility,
} from "./profile";
import "./profile-settings.css";
function initial() {
  try {
    return { record: readProfile(), error: "" };
  } catch (e) {
    return {
      record: emptyRecord(),
      error: e instanceof ProfileError ? e.code : "storage",
    };
  }
}
export default function ProfileSettingsPage() {
  const { locale, t } = useI18n(),
    zh = locale === "zh-TW",
    copy = (en: string, tw: string) => (zh ? tw : en);
  const session = useSession(),
    user = session.status === "signed-in" ? session.user : null,
    server = !!user,
    alumniAccount = user?.role === "alumni";
  const [loaded] = useState(initial),
    [saved, setSaved] = useState<ProfileRecord>(loaded.record),
    [draft, setDraft] = useState<ProfileDraft>(loaded.record.data),
    [error, setError] = useState(loaded.error),
    [notice, setNotice] = useState(""),
    [uploading, setUploading] = useState(false),
    [confirm, setConfirm] = useState<"" | "restore" | "clear">(""),
    [serverMsg, setServerMsg] = useState(""),
    [remote, setRemote] = useState<"idle" | "loading" | "ready" | "failed">(
      "idle",
    ),
    [card, setCard] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null),
    uploadGeneration = useRef(0);
  const base = useMemo(
    () =>
      [...currentMembers, ...alumniMembers].find((r) => r.id === card) ?? null,
    [card],
  );
  const dirty = JSON.stringify(draft) !== JSON.stringify(saved.data),
    navigation = useUnsavedLinks(dirty),
    blocked =
      (!server && (error === "corrupt" || error === "version")) ||
      alumniAccount ||
      (server && remote !== "ready"),
    canSave = dirty || (server && remote === "ready" && saved.revision === 0);
  const preview = useMemo(() => {
    if (!server) return previewRecord(draft, zh);
    try {
      return mergeProfile(
        base,
        { ...draft, name: draft.name || (zh ? "你的姓名" : "Your name") },
        card ?? "profile-preview",
        base?.group ?? (draft.stage === "alumni" ? "alumni" : draft.stage),
        0,
      );
    } catch {
      return previewRecord(draft, zh);
    }
  }, [server, draft, zh, base, card]);
  // Signed in: load the saved settings from the NAS, or start from the current card.
  useEffect(() => {
    if (!user || user.role === "alumni" || remote !== "idle") return;
    queueMicrotask(() => setRemote("loading"));
    webData
      .profile()
      .then((r) => {
        setCard(r.card);
        const baseCard =
          [...currentMembers, ...alumniMembers].find((x) => x.id === r.card) ??
          null;
        const rec: ProfileRecord = r.record
          ? {
              schemaVersion: 1,
              revision: r.record.revision,
              updatedAt: r.record.updatedAt,
              data: r.record.data,
            }
          : {
              schemaVersion: 1,
              revision: 0,
              updatedAt: "",
              data: draftFromRecord(baseCard, user.display_name),
            };
        setSaved(rec);
        setDraft(rec.data);
        setError("");
        setRemote("ready");
      })
      .catch((e: unknown) => {
        setServerMsg(e instanceof WebDataError ? e.message : "");
        setError("server");
        setRemote("failed");
      });
  }, [user, remote]);
  const closeConfirm = useCallback(() => setConfirm(""), []);
  useEffect(
    () => () => {
      uploadGeneration.current++;
    },
    [],
  );
  useEffect(() => {
    if (server) return;
    const changed = (e: StorageEvent) => {
      if (e.key === PROFILE_KEY || e.key === null) {
        setError("conflict");
        setNotice("");
      }
    };
    window.addEventListener("storage", changed);
    return () => window.removeEventListener("storage", changed);
  }, [server]);
  const edit = (key: keyof Omit<ProfileDraft, "visible">, value: string) => {
    setDraft((d) => ({ ...d, [key]: value }));
    setNotice("");
  };
  const extras = useMemo(() => extraIcons(base), [base]);
  const hiddenExtras = new Set(
    (draft.hideOther ?? "").split("\n").filter(Boolean),
  );
  const showExtra = (key: string, value: boolean) => {
    setDraft((d) => {
      const set = new Set((d.hideOther ?? "").split("\n").filter(Boolean));
      if (value) set.delete(key);
      else set.add(key);
      return { ...d, hideOther: [...set].join("\n") };
    });
    setNotice("");
  };
  const show = (key: keyof Visibility, value: boolean) => {
    setDraft((d) => ({ ...d, visible: { ...d.visible, [key]: value } }));
    setNotice("");
  };
  const restore = () => {
    if (server) {
      setDraft(saved.data);
      setError("");
      setConfirm("");
      setNotice(copy("Saved version restored.", "已還原儲存的版本。"));
      return;
    }
    try {
      const next = readProfile();
      uploadGeneration.current++;
      setUploading(false);
      setSaved(next);
      setDraft(next.data);
      setError("");
      setNotice(copy("Saved draft restored.", "已還原儲存的草稿。"));
      setConfirm("");
    } catch (e) {
      setError(e instanceof ProfileError ? e.code : "storage");
    }
  };
  const issue: Record<string, string> = {
    server:
      serverMsg ||
      copy(
        "The NAS website service did not answer. Try again later.",
        "NAS 的網站服務沒有回應，請稍後再試。",
      ),
    validation: copy(
      "Check your name, email, HTTPS links and years. Graduation cannot precede the year joined.",
      "請確認姓名、信箱、HTTPS 連結與年份；畢業年份不可早於加入年份。",
    ),
    avatar: copy(
      "Use a valid PNG, JPEG or WebP image, up to 1 MB and 4096 px per side.",
      "請選擇有效的 PNG、JPEG 或 WebP 圖片，最多 1 MB、每邊不超過 4096 px。",
    ),
    storage: copy(
      "Browser storage could not be accessed. Your edits remain here; nothing was reported as saved.",
      "無法讀寫瀏覽器儲存空間；目前編輯仍保留，尚未儲存成功。",
    ),
    conflict: copy(
      "This draft changed in another tab. Keep your edits or restore the latest saved version before saving.",
      "其他分頁已變更此草稿。請先保留目前編輯內容，再還原最新儲存版本。",
    ),
    corrupt: copy(
      "The saved draft is invalid and has not been overwritten. Clear only this profile draft to start again.",
      "既有草稿異常，未覆寫。可僅清除此個人設定雛形後重新開始。",
    ),
    version: copy(
      "The saved draft uses an unsupported version. It has not been overwritten.",
      "既有草稿版本不相容，未覆寫。",
    ),
  };
  const fields: [
    keyof Omit<ProfileDraft, "visible" | "avatar" | "stage">,
    string,
    string,
    number,
    string?,
  ][] = [
    ["name", "Display name *", "顯示姓名 *", 80],
    ["englishName", "English / alternative name", "英文／其他姓名", 100],
    ["program", "Degree / program", "學位／學程", 160],
    ["joinedYear", "Year joined", "加入年份", 4, "number"],
    [
      "graduatedYear",
      "Graduation year (optional)",
      "畢業年份（選填）",
      4,
      "number",
    ],
    ["interests", "Research interests", "研究方向", 300],
    ["bio", "Short biography", "個人簡介", 600],
    ["email", "Contact email", "聯絡信箱", 200, "email"],
    ["website", "Personal website (HTTPS)", "個人網站（HTTPS）", 400, "url"],
    ["github", "GitHub URL (HTTPS)", "GitHub 網址（HTTPS）", 400, "url"],
  ];
  return (
    <main className="page-main profile-settings">
      <Breadcrumb
        items={[
          { label: copy("Workspace", "工作區"), href: "/workspace" },
          { label: t("workspace.page.settings.title") },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header className="profile-settings__header">
        <p className="profile-settings__eyebrow">QEL / PERSONAL SETTINGS</p>
        <h1>{t("workspace.page.settings.title")}</h1>
        <p>
          {copy(
            "Your name. Your research. Your public profile.",
            "你的姓名、研究方向與公開名片。",
          )}
        </p>
      </header>
      {server ? (
        <p className="profile-settings__notice">
          <span>{alumniAccount ? "ALUMNI ACCOUNT" : "SIGNED IN"}</span>
          {alumniAccount
            ? copy(
                "The shared alumni account edits alumni cards only (Administration → Alumni cards).",
                "校友共用帳號只能改校友卡片（管理 → 校友卡片）。",
              )
            : copy(
                `Signed in as ${user!.display_name || user!.username}. Saving updates your card on the public People page.`,
                `已登入：${user!.display_name || user!.username}。儲存後會更新公開成員頁上你的卡片。`,
              ) +
              (remote === "ready" && !card
                ? copy(
                    " You have no member card yet; your first save creates one.",
                    "你還沒有成員卡片，第一次儲存就會建立。",
                  )
                : "")}
        </p>
      ) : (
        <p className="profile-settings__notice">
          <span>LOCAL PROTOTYPE</span>
          {copy(
            "Not signed in: saved only in this browser, and the public People page is not changed. Sign in to save to your card.",
            "尚未登入：只會儲存在這個瀏覽器，也不會更新公開成員頁。登入後才會存到你的成員卡片。",
          )}
        </p>
      )}
      <div className="profile-settings__layout">
        <form
          className="profile-settings__form"
          onSubmit={(e) => {
            e.preventDefault();
            setNotice("");
            if (server) {
              let valid: ProfileDraft;
              try {
                valid = validateProfile(draft);
              } catch {
                setError("validation");
                return;
              }
              const hadCard = !!card;
              void webData
                .saveProfile(saved.revision, valid)
                .then((r) => {
                  const next: ProfileRecord = {
                    schemaVersion: 1,
                    revision: r.record.revision,
                    updatedAt: r.record.updatedAt,
                    data: r.record.data,
                  };
                  setSaved(next);
                  setDraft(next.data);
                  setCard(r.card);
                  setError("");
                  setNotice(
                    copy(
                      "Saved. Your card on the People page shows it after a reload.",
                      "已儲存。成員頁重新整理後就會看到你的卡片更新。",
                    ),
                  );
                  if (!hadCard) void reloadSession();
                })
                .catch((problem: unknown) => {
                  if (problem instanceof WebDataError) {
                    setServerMsg(problem.message);
                    setError(
                      problem.reason === "conflict"
                        ? "conflict"
                        : problem.reason === "validation"
                          ? "validation"
                          : "server",
                    );
                  } else setError("server");
                });
              return;
            }
            try {
              const next = saveProfile(draft, saved.revision);
              setSaved(next);
              setDraft(next.data);
              setError("");
              setNotice(
                copy(
                  "Profile draft saved in this browser.",
                  "個人設定草稿已儲存在此瀏覽器。",
                ),
              );
            } catch (problem) {
              setError(
                problem instanceof ProfileError ? problem.code : "storage",
              );
            }
          }}
        >
          <section aria-labelledby="profile-identity">
            <div className="profile-settings__section-title">
              <span>01</span>
              <h2 id="profile-identity">
                {copy("Profile details", "個人資料")}
              </h2>
            </div>
            <div className="profile-settings__avatar">
              <div className="profile-settings__avatar-image">
                {draft.avatar ? (
                  <img
                    src={draft.avatar}
                    alt={copy("Selected profile photo", "已選取的個人頭像")}
                  />
                ) : (
                  <Icon name="user" />
                )}
              </div>
              <div>
                <strong>{copy("Profile photo", "個人頭像")}</strong>
                <p>
                  {server
                    ? copy(
                        "PNG / JPEG / WebP · up to 1 MB. Uploaded to the lab NAS.",
                        "PNG／JPEG／WebP · 最多 1 MB，上傳到實驗室 NAS。",
                      )
                    : copy(
                        "PNG / JPEG / WebP · up to 1 MB. Stored locally.",
                        "PNG／JPEG／WebP · 最多 1 MB，僅本機儲存。",
                      )}
                </p>
                <div className="profile-settings__photo-actions">
                  <Button
                    variant="outline"
                    size="small"
                    disabled={uploading || blocked}
                    onClick={() => input.current?.click()}
                  >
                    {uploading
                      ? copy("Reading…", "讀取中…")
                      : copy("Choose photo", "選擇頭像")}
                  </Button>
                  {draft.avatar && (
                    <Button
                      variant="ghost"
                      size="small"
                      onClick={() => {
                        uploadGeneration.current++;
                        setUploading(false);
                        edit("avatar", "");
                      }}
                    >
                      {copy("Remove photo", "移除頭像")}
                    </Button>
                  )}
                </div>
                <input
                  ref={input}
                  className="profile-settings__file"
                  aria-label={copy("Choose profile photo", "選擇個人頭像")}
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = "";
                    if (!file) return;
                    const generation = ++uploadGeneration.current;
                    setUploading(true);
                    void readAvatar(file)
                      .then((data) =>
                        server
                          ? webData.uploadAvatar(file).then((r) => r.url)
                          : data,
                      )
                      .then((data) => {
                        if (generation === uploadGeneration.current) {
                          edit("avatar", data);
                          setError("");
                        }
                      })
                      .catch((problem) => {
                        if (generation === uploadGeneration.current)
                          setError(
                            problem instanceof ProfileError
                              ? problem.code
                              : "avatar",
                          );
                      })
                      .finally(() => {
                        if (generation === uploadGeneration.current)
                          setUploading(false);
                      });
                  }}
                />
              </div>
            </div>
            <div className="profile-settings__fields">
              {fields.map(([key, en, tw, max, type]) => (
                <label
                  className={
                    key === "bio" || key === "interests" ? "is-wide" : ""
                  }
                  key={key}
                >
                  <span>{copy(en, tw)}</span>
                  {key === "bio" ? (
                    <textarea
                      aria-label={copy(en, tw)}
                      rows={5}
                      maxLength={max}
                      value={draft[key]}
                      onChange={(e) => edit(key, e.target.value)}
                    />
                  ) : (
                    <input
                      aria-label={copy(en, tw)}
                      type={type ?? "text"}
                      required={key === "name"}
                      maxLength={max}
                      min={type === "number" ? 1900 : undefined}
                      max={type === "number" ? 2100 : undefined}
                      value={draft[key]}
                      onChange={(e) => edit(key, e.target.value)}
                    />
                  )}
                  {key === "interests" && (
                    <small>
                      {copy(
                        "Separate interests with commas; preview shows up to eight.",
                        "以逗號分隔，預覽最多顯示八項。",
                      )}
                    </small>
                  )}
                </label>
              ))}
              <label>
                <span>
                  {copy("Member stage (card only)", "成員身分（僅名片資訊）")}
                </span>
                <select
                  aria-label={copy(
                    "Member stage (card only)",
                    "成員身分（僅名片資訊）",
                  )}
                  value={draft.stage}
                  onChange={(e) => edit("stage", e.target.value)}
                >
                  {stages.map((stage) => (
                    <option key={stage} value={stage}>
                      {stageLabels[stage][zh ? 1 : 0]}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </section>
          <section aria-labelledby="profile-visibility">
            <div className="profile-settings__section-title">
              <span>02</span>
              <h2 id="profile-visibility">
                {copy("Shown on your card", "名片顯示內容")}
              </h2>
            </div>
            <p className="profile-settings__hint">
              {server
                ? copy(
                    "Your name, alternative name, stage and program are always shown. These switches decide what else your public card shows.",
                    "姓名、其他姓名、身分與學程一定會顯示；以下開關決定公開名片還顯示哪些。",
                  )
                : copy(
                    "Your name, alternative name, stage and program remain visible in this preview. These switches do not publish anything.",
                    "姓名、其他姓名、身分與學程固定顯示於預覽；以下開關只控制預覽內容，不代表發布。",
                  )}
            </p>
            <div className="profile-settings__visibility">
              {(
                [
                  ["avatar", "Profile photo", "頭像"],
                  ["bio", "Biography", "個人簡介"],
                  ["interests", "Research interests", "研究方向"],
                  ["email", "Contact email", "聯絡信箱"],
                  ["links", "Website & GitHub", "網站與 GitHub"],
                  ["years", "Joined / graduation years", "加入／畢業年份"],
                ] as const
              ).map(([key, en, tw]) => (
                <label key={key}>
                  <input
                    type="checkbox"
                    aria-label={copy("Show " + en, "顯示" + tw)}
                    checked={draft.visible[key]}
                    onChange={(e) => show(key, e.target.checked)}
                  />
                  <span>{copy(en, tw)}</span>
                </label>
              ))}
            </div>
            {server && extras.length > 0 && (
              <>
                <p className="profile-settings__hint">
                  {copy(
                    "Other icons on your card (from the lab's list). Untick to remove one.",
                    "卡片上的其他圖示（實驗室名單原本就有的）。取消勾選就會從卡片拿掉。",
                  )}
                </p>
                <div className="profile-settings__visibility">
                  {extras.map((x) => (
                    <label key={x.key}>
                      <input
                        type="checkbox"
                        aria-label={copy(
                          "Show icon " + x.label,
                          "顯示圖示 " + x.label,
                        )}
                        checked={!hiddenExtras.has(x.key)}
                        onChange={(e) => showExtra(x.key, e.target.checked)}
                      />
                      <span>{x.label}</span>
                    </label>
                  ))}
                </div>
              </>
            )}
          </section>
          <div className="profile-settings__save">
            {error && (
              <div role="alert">
                <p>{issue[error] ?? issue.storage}</p>
                {blocked && (
                  <Button
                    variant="outline"
                    size="small"
                    onClick={() => setConfirm("clear")}
                  >
                    {copy("Clear this profile draft", "清除此設定草稿")}
                  </Button>
                )}
              </div>
            )}
            {notice && <p role="status">{notice}</p>}
            <div className="profile-settings__save-actions">
              <Button type="submit" disabled={uploading || blocked || !canSave}>
                {server
                  ? copy("Save", "儲存")
                  : copy("Save local draft", "儲存本機草稿")}
              </Button>
              <Button
                variant="outline"
                disabled={!dirty && error !== "conflict"}
                onClick={() => setConfirm("restore")}
              >
                {copy("Restore saved", "還原已儲存")}
              </Button>
              <span>
                {dirty
                  ? copy("Unsaved changes", "有尚未儲存的變更")
                  : saved.updatedAt
                    ? copy("Saved · ", "已儲存 · ") +
                      new Intl.DateTimeFormat(zh ? "zh-TW" : "en", {
                        dateStyle: "short",
                        timeStyle: "short",
                      }).format(new Date(saved.updatedAt))
                    : server
                      ? remote === "loading"
                        ? copy("Loading…", "讀取中…")
                        : copy("Not saved yet", "還沒儲存過")
                      : copy("No saved draft yet", "尚未儲存草稿")}
              </span>
            </div>
          </div>
        </form>
        <aside
          className="profile-settings__preview"
          aria-label={copy("Public member card preview", "公開成員卡片預覽")}
        >
          <div className="profile-settings__preview-title">
            <span>LIVE PREVIEW</span>
            <h2>{copy("Your public card", "你的公開名片")}</h2>
            <p>
              {copy(
                "Click the card to view its back. Changes appear as you type.",
                "點擊卡片查看背面；編輯時即時更新。",
              )}
            </p>
          </div>
          <MemberFlipCard
            record={preview}
            category={copy("Preview", "預覽")}
            position={1}
          />
          <p className="profile-settings__preview-note">
            <Icon name="eye" />
            {server
              ? copy(
                  "Shown on the People page after saving",
                  "儲存後會顯示在成員頁",
                )
              : copy("Preview only · not published", "僅供預覽 · 尚未公開")}
          </p>
        </aside>
      </div>
      <Dialog
        open={!!confirm}
        onClose={closeConfirm}
        title={
          confirm === "clear"
            ? copy("Clear profile draft?", "清除個人設定草稿？")
            : copy("Restore saved draft?", "還原已儲存的草稿？")
        }
        closeLabel={copy("Close dialog", "關閉對話框")}
      >
        <p>
          {confirm === "clear"
            ? copy(
                "Only this local profile draft will be removed. Other workspace data is retained.",
                "只會清除此本機個人設定草稿，其他工作區資料會保留。",
              )
            : copy(
                "Unsaved edits will be replaced by the latest saved version.",
                "尚未儲存的編輯將被最新儲存版本取代。",
              )}
        </p>
        <div className="profile-settings__dialog-actions">
          <Button variant="outline" onClick={closeConfirm}>
            {copy("Cancel", "取消")}
          </Button>
          <Button
            onClick={() => {
              if (confirm === "restore") restore();
              else
                try {
                  localStorage.removeItem(PROFILE_KEY);
                  const next = emptyRecord();
                  setSaved(next);
                  setDraft(next.data);
                  setError("");
                  setNotice(
                    copy("Profile draft cleared.", "已清除個人設定草稿。"),
                  );
                  closeConfirm();
                } catch {
                  setError("storage");
                }
            }}
          >
            {copy("Confirm", "確認")}
          </Button>
        </div>
      </Dialog>
      <Dialog
        open={!!navigation.pending}
        onClose={navigation.cancel}
        title={copy("Leave unsaved changes?", "離開尚未儲存的編輯？")}
        closeLabel={copy("Close dialog", "關閉對話框")}
      >
        <p>
          {copy(
            "Save your draft before leaving to keep these changes.",
            "若要保留變更，請先儲存草稿。",
          )}
        </p>
        <div className="profile-settings__dialog-actions">
          <Button variant="outline" onClick={navigation.cancel}>
            {copy("Keep editing", "繼續編輯")}
          </Button>
          <Button variant="danger" onClick={navigation.leave}>
            {copy("Discard and leave", "捨棄並離開")}
          </Button>
        </div>
      </Dialog>
    </main>
  );
}
