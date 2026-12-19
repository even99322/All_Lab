import { useEffect, useMemo, useState } from "react";
import { isStaff, useSession } from "../auth/session";
import {
  WebDataError,
  webData,
  type HubAccounts,
  type ServerAudit,
  type ServerRoster,
  type ServerRosterPerson,
} from "../../services/webData";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Dialog } from "../../components/feedback/Dialog";
import { Button } from "../../components/primitives/Button";
import { Icon } from "../../components/primitives/Icon";
import { currentMembers } from "../../content/members";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";
import { professorProfile } from "../site-overview/catalog";
import {
  RosterError,
  SEAT_LIMIT,
  STAFF_LIMIT,
  addPerson,
  graduate,
  loadRoster,
  saveRoster,
  seatsUsed,
  seedRoster,
  setAccount,
  setEmail,
  setRole,
  setSuspended,
  type Roster,
  type RosterPerson,
  type RosterRole,
} from "./roster";
import "./staff-tools.css";

/**
 * Staff screens for the allowlist (mode "members") and graduation to alumni
 * (mode "graduation"). Screens only: the backend belongs to the sign-in
 * service; until it is connected, changes stay in this browser.
 */
export function MembersPage({ mode }: { mode: "members" | "graduation" }) {
  const { locale, t } = useI18n();
  const zh = locale === "zh-TW";
  const copy = (en: string, tw: string) => (zh ? tw : en);
  const seed = useMemo(
    () => () =>
      seedRoster(
        currentMembers.map((m) => ({
          id: m.id,
          name: m.content[locale].name[locale],
        })),
        professorProfile.name[locale],
      ),
    [locale],
  );
  const session = useSession();
  const server = session.status === "signed-in" && isStaff(session.user);
  const [roster, setRoster] = useState<Roster>(() =>
    server ? { people: [], audit: [] } : loadRoster(seed),
  );
  const [revision, setRevision] = useState(0);
  const [loadState, setLoadState] = useState<
    "idle" | "loading" | "ready" | "failed"
  >("idle");
  const [alumniAccount, setAlumniAccount] = useState("ccuqel_alumnus");
  const [form, setForm] = useState<{
    name: string;
    email: string;
    account: string;
    role: RosterRole;
  }>({ name: "", email: "", account: "", role: "member" });
  const [emails, setEmails] = useState<Record<string, string>>({});
  const [accounts, setAccounts] = useState<Record<string, string>>({});
  const [hub, setHub] = useState<HubAccounts | null>(null);
  const [dups, setDups] = useState<NonNullable<ServerRoster["duplicates"]>>([]);
  const auditFrom = (entries: ServerAudit[]) =>
    entries.map((a) => ({
      at: a.at,
      action: a.action as Roster["audit"][number]["action"],
      personId: a.target,
      detail: `${a.by} · ${a.detail}`,
    }));
  const loadServer = () =>
    Promise.all([
      webData.roster(),
      webData.audit().catch(() => null),
      webData.accounts().catch(() => null),
    ]).then(([r, a, h]) => {
      setHub(h);
      setDups(r.duplicates ?? []);
      setRoster({ people: r.people, audit: a ? auditFrom(a.entries) : [] });
      setRevision(r.revision);
      if (r.alumniAccount) setAlumniAccount(r.alumniAccount);
      setLoadState("ready");
    });
  useEffect(() => {
    if (!server || loadState !== "idle") return;
    queueMicrotask(() => setLoadState("loading"));
    loadServer().catch(() => setLoadState("failed"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [server, loadState]);
  const [message, setMessage] = useState<{
    tone: "ok" | "error";
    text: string;
  } | null>(null);
  const [confirm, setConfirm] = useState<RosterPerson | null>(null);
  const roleName = (r: RosterRole) =>
    r === "owner"
      ? copy("Permanent administrator", "永久管理員")
      : r === "staff"
        ? copy("Staff", "工作人員")
        : copy("Member", "一般成員");
  const statusName = (p: RosterPerson) =>
    p.status === "active"
      ? copy("Active", "在學")
      : p.status === "suspended"
        ? copy("Suspended", "已停權")
        : copy("Alumni", "校友");
  const errorText = (e: unknown) => {
    const code = e instanceof RosterError ? e.code : "state";
    const map: Record<string, [string, string]> = {
      email: ["Enter a valid email.", "請輸入正確的 Email。"],
      duplicate: [
        "This email or account is already on the list.",
        "這個 Email 或帳號已在名單中。",
      ],
      account: [
        "Accounts cannot contain spaces, / \\ < > or quotes.",
        "帳號不能有空白、/、\\、<、> 或引號。",
      ],
      seats: [
        `All ${SEAT_LIMIT} seats are in use.`,
        `${SEAT_LIMIT} 個名額已用完。`,
      ],
      staff: [
        `At most ${STAFF_LIMIT} staff seats.`,
        `工作人員最多 ${STAFF_LIMIT} 位。`,
      ],
      owner: [
        "The permanent administrator cannot be changed here.",
        "永久管理員不能在這裡變更。",
      ],
      state: [
        "That change is not possible for this person now.",
        "這個人目前不能進行這個變更。",
      ],
    };
    return copy(...map[code]!);
  };
  const apply = (make: () => Roster, ok: string) => {
    if (server) {
      let next: Roster;
      try {
        next = make();
      } catch (e) {
        setMessage({ tone: "error", text: errorText(e) });
        return false;
      }
      const people: ServerRosterPerson[] = next.people
        .filter((p) => p.role !== "owner")
        .map((p) => ({
          id: p.id,
          name: p.name,
          account: p.account ?? "",
          email: p.email,
          role: p.role === "staff" ? "staff" : "member",
          status: p.status,
          announcementEmail: p.announcementEmail,
        }));
      webData
        .saveRoster(revision, people)
        .then(() => loadServer())
        .then(() => setMessage({ tone: "ok", text: ok }))
        .catch((e: unknown) =>
          setMessage({
            tone: "error",
            text:
              e instanceof WebDataError
                ? e.message
                : copy("Could not save.", "儲存失敗。"),
          }),
        );
      return true;
    }
    try {
      const next = make();
      if (!saveRoster(next)) throw new Error("storage");
      setRoster(next);
      setMessage({ tone: "ok", text: ok });
      return true;
    } catch (e) {
      setMessage({
        tone: "error",
        text:
          e instanceof RosterError
            ? errorText(e)
            : copy("Could not save in this browser.", "無法儲存在這個瀏覽器。"),
      });
      return false;
    }
  };
  const now = () => new Date().toISOString();
  const used = seatsUsed(roster);
  const staffCount = roster.people.filter(
    (p) => p.role === "staff" && p.status === "active",
  ).length;
  const shown =
    mode === "graduation"
      ? roster.people.filter((p) => p.role !== "owner" && p.status !== "alumni")
      : roster.people;
  const alumni = roster.people.filter((p) => p.status === "alumni");
  const title =
    mode === "graduation"
      ? t("workspace.page.graduation.title")
      : t("workspace.page.members.title");

  return (
    <main className="page-main workspace-page staff-page">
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
          { label: title },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header className="staff-header">
        <p className="eyebrow">QEL / ADMINISTRATION</p>
        <h1>{title}</h1>
        <p className="lead">
          {mode === "graduation"
            ? copy(
                "Switch a member to alumni in one step. Their theses, journals and authorship stay.",
                "一次把成員改為校友。論文、日誌與作者紀錄都會保留。",
              )
            : copy(
                "Lab accounts are matched to their card at first sign-in (by name). Fill in an account here when it does not match; suspended or graduated accounts cannot sign in to the website.",
                "實驗室帳號第一次登入時會依名字自動對到卡片；對不到的在這裡填帳號。停權或已轉校友的帳號不能登入網站。",
              )}
        </p>
      </header>
      <p className="staff-banner">
        <Icon name="shield" />
        {server
          ? loadState === "failed"
            ? copy(
                "The NAS website service did not answer. Reload to try again.",
                "NAS 的網站服務沒有回應，請重新整理再試。",
              )
            : copy(
                `Saved on the lab NAS. Accounts are the lab accounts (paper library); a person signs in with theirs to edit their own card. The shared alumni account is ${alumniAccount}.`,
                `存在實驗室 NAS。帳號就是實驗室帳號（跟論文庫同一組），本人登入後只能改自己的卡片；校友共用帳號是 ${alumniAccount}。`,
              )
          : copy(
              "Not signed in as staff: changes stay in this browser only.",
              "目前不是以工作人員登入：這裡的修改只存在這個瀏覽器。",
            )}
      </p>

      <dl className="staff-stats">
        <div>
          <dt>{copy("Seats in use", "使用中名額")}</dt>
          <dd>
            {used} / {SEAT_LIMIT}
          </dd>
        </div>
        <div>
          <dt>{copy("Staff", "工作人員")}</dt>
          <dd>
            {staffCount} / {STAFF_LIMIT}
          </dd>
        </div>
        <div>
          <dt>{copy("Alumni", "已轉校友")}</dt>
          <dd>{alumni.length}</dd>
        </div>
      </dl>

      {message && (
        <p
          className={`staff-message staff-message--${message.tone}`}
          role={message.tone === "error" ? "alert" : "status"}
        >
          {message.text}
        </p>
      )}

      {mode === "members" && (
        <form
          className="staff-card staff-add"
          onSubmit={(e) => {
            e.preventDefault();
            if (
              apply(
                () => addPerson(roster, form, now(), crypto.randomUUID()),
                copy("Added to the allowlist.", "已加入名單。"),
              )
            )
              setForm({ name: "", email: "", account: "", role: "member" });
          }}
        >
          <h2>{copy("Add to allowlist", "加入名單")}</h2>
          <label>
            <span>{copy("Name", "姓名")}</span>
            <input
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </label>
          <label>
            <span>{copy("Lab account", "實驗室帳號")}</span>
            <input
              value={form.account}
              autoComplete="off"
              onChange={(e) => setForm({ ...form, account: e.target.value })}
            />
          </label>
          <label>
            <span>Email</span>
            <input
              type="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
            />
          </label>
          <label>
            <span>{copy("Role", "角色")}</span>
            <select
              value={form.role}
              onChange={(e) =>
                setForm({ ...form, role: e.target.value as RosterRole })
              }
            >
              <option value="member">{roleName("member")}</option>
              <option value="staff">{roleName("staff")}</option>
            </select>
          </label>
          <Button type="submit">{copy("Add", "加入")}</Button>
        </form>
      )}

      {server && dups.length > 0 && mode !== "graduation" && (
        <section className="staff-card" aria-labelledby="dup-cards-title">
          <h2 id="dup-cards-title">
            {copy("Possible duplicate cards", "可能重複的卡片")}
          </h2>
          <p className="staff-muted">
            {copy(
              "These members made a new card when they first saved their settings, but the lab list already had a card with the same name. Merging moves the account and settings to the original card and removes the new one.",
              "這些成員第一次儲存個人設定時多建了一張新卡片，但實驗室名單上原本就有同名的卡片。合併會把帳號和個人設定搬到原本那張，再拿掉新的那張。",
            )}
          </p>
          <ul className="staff-list">
            {dups.map((d) => (
              <li key={d.from}>
                <span>
                  {d.name} · {d.account}
                </span>
                <Button
                  size="small"
                  variant="outline"
                  onClick={() =>
                    webData
                      .mergeCards(d.from, d.into)
                      .then(() => loadServer())
                      .then(() =>
                        setMessage({
                          tone: "ok",
                          text: copy(
                            `Merged into ${d.name}'s original card.`,
                            `已併回 ${d.name} 原本的卡片。`,
                          ),
                        }),
                      )
                      .catch((e: unknown) =>
                        setMessage({
                          tone: "error",
                          text:
                            e instanceof WebDataError
                              ? e.message
                              : copy("Could not merge.", "合併失敗。"),
                        }),
                      )
                  }
                >
                  {copy("Merge into the original card", "併回原本的卡片")}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {server && hub && mode !== "graduation" && (
        <section className="staff-card" aria-labelledby="hub-accounts-title">
          <h2 id="hub-accounts-title">
            {copy("Hub accounts", "Hub 帳號對應")}
          </h2>
          <p className="staff-muted">
            {copy(
              "Each lab account (the same as the paper library) signs in to edit the card it is matched to.",
              "每個實驗室帳號（跟論文庫同一組）登入後，就是編輯它對應的那張卡片。",
            )}{" "}
            {hub.fetchedAt
              ? copy(
                  `List read ${new Date(hub.fetchedAt * 1000).toLocaleString("en")}${hub.live ? "" : " (refreshed when the owner opens this page)"}.`,
                  `清單讀取於 ${new Date(hub.fetchedAt * 1000).toLocaleString("zh-TW")}${hub.live ? "" : "（站長打開這一頁時會更新）"}。`,
                )
              : copy(
                  "The owner has not opened this page yet, so the account list is not available.",
                  "站長還沒打開過這一頁，所以還沒有帳號清單。",
                )}
          </p>
          {Object.keys(hub.suggestions).length > 0 && (
            <p>
              <Button
                onClick={() =>
                  apply(
                    () =>
                      Object.entries(hub.suggestions).reduce(
                        (r, [card, acc]) => setAccount(r, card, acc, now()),
                        roster,
                      ),
                    copy("Accounts matched by name.", "已依名字對應帳號。"),
                  )
                }
              >
                {copy(
                  `Match ${Object.keys(hub.suggestions).length} by name`,
                  `依名字自動對應 ${Object.keys(hub.suggestions).length} 筆`,
                )}
              </Button>{" "}
              <small className="staff-muted">
                {Object.entries(hub.suggestions)
                  .map(
                    ([card, acc]) =>
                      `${roster.people.find((p) => p.id === card)?.name ?? card} ← ${acc}`,
                  )
                  .join("、")}
              </small>
            </p>
          )}
          <ul className="staff-plain">
            {hub.accounts
              .filter((a) => !a.card && !a.suggest && !a.disabled)
              .map((a) => (
                <li key={a.username}>
                  <strong>{a.display_name || a.username}</strong>{" "}
                  <small className="staff-muted">{a.username}</small>{" "}
                  <select
                    aria-label={copy(
                      `Match ${a.username} to a card`,
                      `把 ${a.username} 對到卡片`,
                    )}
                    value=""
                    onChange={(e) => {
                      const card = e.target.value;
                      if (card === "__new__")
                        apply(
                          () =>
                            addPerson(
                              roster,
                              {
                                name: a.display_name || a.username,
                                email: "",
                                account: a.username,
                                role: "member",
                              },
                              now(),
                              crypto.randomUUID(),
                            ),
                          copy("Card created.", "已建立卡片。"),
                        );
                      else if (card)
                        apply(
                          () => setAccount(roster, card, a.username, now()),
                          copy("Account matched.", "已對應帳號。"),
                        );
                    }}
                  >
                    <option value="">{copy("Match to…", "對到…")}</option>
                    {roster.people
                      .filter((p) => !p.account && p.status !== "alumni")
                      .map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    <option value="__new__">
                      {copy("New card with this name", "用這個名字建立新卡片")}
                    </option>
                  </select>
                </li>
              ))}
          </ul>
          {hub.accounts.length > 0 &&
            !hub.accounts.some((a) => !a.card && !a.suggest && !a.disabled) && (
              <p className="staff-muted">
                {copy(
                  "Every active account is matched to a card.",
                  "所有啟用中的帳號都已經對到卡片。",
                )}
              </p>
            )}
          <datalist id="hub-account-list">
            {hub.accounts.map((a) => (
              <option key={a.username} value={a.username}>
                {a.display_name}
              </option>
            ))}
          </datalist>
        </section>
      )}
      <section className="staff-card" aria-labelledby="staff-list">
        <h2 id="staff-list">
          {mode === "graduation"
            ? copy("Current members", "目前成員")
            : copy("Allowlist", "名單")}
        </h2>
        <ul className="staff-list">
          {shown.map((p) => (
            <li key={p.id} data-status={p.status}>
              <div className="staff-person">
                <strong>{p.name}</strong>
                <span className="staff-tag">{statusName(p)}</span>
                {p.status === "alumni" && (
                  <span className="staff-tag">
                    {copy("No announcement email", "不寄公告信")}
                  </span>
                )}
              </div>
              {mode === "members" ? (
                <div className="staff-controls">
                  <label className="staff-email">
                    <span className="sr-only">
                      {copy("Lab account", "實驗室帳號")}
                    </span>
                    <input
                      placeholder={copy("Lab account", "實驗室帳號")}
                      autoComplete="off"
                      list={hub ? "hub-account-list" : undefined}
                      value={accounts[p.id] ?? p.account ?? ""}
                      onChange={(e) =>
                        setAccounts({ ...accounts, [p.id]: e.target.value })
                      }
                    />
                  </label>
                  {(accounts[p.id] ?? p.account ?? "") !==
                    (p.account ?? "") && (
                    <Button
                      variant="outline"
                      onClick={() => {
                        if (
                          apply(
                            () =>
                              setAccount(
                                roster,
                                p.id,
                                accounts[p.id] ?? "",
                                now(),
                              ),
                            copy("Account saved.", "已儲存帳號。"),
                          )
                        )
                          setAccounts((a) => {
                            const rest = { ...a };
                            delete rest[p.id];
                            return rest;
                          });
                      }}
                    >
                      {copy("Save", "儲存")}
                    </Button>
                  )}
                  <label className="staff-email">
                    <span className="sr-only">Email</span>
                    <input
                      type="email"
                      placeholder={copy(
                        "Email (staff fill in)",
                        "Email（由工作人員填入）",
                      )}
                      value={emails[p.id] ?? p.email}
                      onChange={(e) =>
                        setEmails({ ...emails, [p.id]: e.target.value })
                      }
                    />
                  </label>
                  {(emails[p.id] ?? p.email) !== p.email && (
                    <Button
                      variant="outline"
                      onClick={() =>
                        apply(
                          () =>
                            setEmail(roster, p.id, emails[p.id] ?? "", now()),
                          copy("Email saved.", "已儲存 Email。"),
                        )
                      }
                    >
                      {copy("Save", "儲存")}
                    </Button>
                  )}
                  <select
                    aria-label={copy("Role", "角色")}
                    value={p.role}
                    disabled={p.role === "owner" || p.status !== "active"}
                    onChange={(e) =>
                      apply(
                        () =>
                          setRole(
                            roster,
                            p.id,
                            e.target.value as RosterRole,
                            now(),
                          ),
                        copy("Role changed.", "已變更角色。"),
                      )
                    }
                  >
                    {p.role === "owner" && (
                      <option value="owner">{roleName("owner")}</option>
                    )}
                    <option value="member">{roleName("member")}</option>
                    <option value="staff">{roleName("staff")}</option>
                  </select>
                  {p.role !== "owner" && p.status !== "alumni" && (
                    <Button
                      variant="outline"
                      onClick={() =>
                        apply(
                          () =>
                            setSuspended(
                              roster,
                              p.id,
                              p.status === "active",
                              now(),
                            ),
                          p.status === "active"
                            ? copy("Suspended.", "已停權。")
                            : copy("Access restored.", "已恢復權限。"),
                        )
                      }
                    >
                      {p.status === "active"
                        ? copy("Suspend", "停權")
                        : copy("Restore access", "恢復權限")}
                    </Button>
                  )}
                </div>
              ) : (
                <Button variant="outline" onClick={() => setConfirm(p)}>
                  {copy("Graduate to alumni", "畢業轉校友")}
                </Button>
              )}
            </li>
          ))}
        </ul>
        {mode === "graduation" && !shown.length && (
          <p className="staff-muted">
            {copy("No current members.", "目前沒有在學成員。")}
          </p>
        )}
      </section>

      {mode === "graduation" && alumni.length > 0 && (
        <section className="staff-card" aria-labelledby="staff-alumni">
          <h2 id="staff-alumni">
            {server
              ? copy("Moved to alumni", "已轉為校友")
              : copy("Moved to alumni in this preview", "這次預覽中已轉為校友")}
          </h2>
          <ul className="staff-plain">
            {alumni.map((p) => (
              <li key={p.id}>{p.name}</li>
            ))}
          </ul>
        </section>
      )}

      <section className="staff-card" aria-labelledby="staff-audit">
        <h2 id="staff-audit">{copy("Change log", "變更紀錄")}</h2>
        {roster.audit.length ? (
          <ol className="staff-audit">
            {roster.audit.slice(0, 20).map((a, i) => (
              <li key={i}>
                <time>
                  {new Date(a.at).toLocaleString(zh ? "zh-TW" : "en")}
                </time>
                <span>
                  {
                    {
                      add: copy("Added", "加入"),
                      role: copy("Role", "角色"),
                      suspend: copy("Suspended", "停權"),
                      unsuspend: copy("Restored", "恢復"),
                      graduate: copy("Graduated", "轉校友"),
                      email: "Email",
                      account: copy("Account", "帳號"),
                      link: copy("Linked", "綁定帳號"),
                      profile: copy("Profile", "個人設定"),
                      avatar: copy("Photo", "頭像"),
                      alumni: copy("Alumni card", "校友卡片"),
                      restore: copy("Restored", "還原"),
                    }[a.action]
                  }
                </span>
                <span>{a.detail}</span>
              </li>
            ))}
          </ol>
        ) : (
          <p className="staff-muted">
            {copy("No changes yet.", "還沒有變更。")}
          </p>
        )}
      </section>

      {confirm && (
        <Dialog
          open
          title={copy("Graduate to alumni?", "確定畢業轉校友？")}
          onClose={() => setConfirm(null)}
          closeLabel={copy("Close dialog", "關閉對話框")}
          className="staff-dialog"
        >
          <p>
            <strong>{confirm.name}</strong>
          </p>
          <ul>
            <li>
              {copy(
                "Stops signing in to the internal workspace",
                "個人帳號停止登入內部工作區",
              )}
            </li>
            <li>{copy("Stops announcement email", "停止寄送公告信")}</li>
            <li>
              {copy("Card moves to the alumni section", "成員卡片移到校友區")}
            </li>
            <li>
              {copy("Frees one of the 30 seats", "釋出 30 人名額中的一位")}
            </li>
            <li>
              {copy(
                "Theses, journals and authorship are kept",
                "論文、日誌與作者紀錄保留不刪",
              )}
            </li>
          </ul>
          <div className="staff-dialog-actions">
            <Button variant="outline" onClick={() => setConfirm(null)}>
              {copy("Cancel", "取消")}
            </Button>
            <Button
              onClick={() => {
                apply(
                  () => graduate(roster, confirm.id, now()),
                  copy(
                    `${confirm.name} is now alumni.`,
                    `${confirm.name} 已轉為校友。`,
                  ),
                );
                setConfirm(null);
              }}
            >
              {copy("Confirm", "確定轉校友")}
            </Button>
          </div>
        </Dialog>
      )}
    </main>
  );
}
