import { useMemo, useState } from "react";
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
  const [roster, setRoster] = useState<Roster>(() => loadRoster(seed));
  const [form, setForm] = useState<{
    name: string;
    email: string;
    role: RosterRole;
  }>({ name: "", email: "", role: "member" });
  const [emails, setEmails] = useState<Record<string, string>>({});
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
        "This email is already on the list.",
        "這個 Email 已在名單中。",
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
                "Add an email before someone can sign in. No self sign-up.",
                "成員要先由工作人員把 Email 加入名單，才能登入；不開放自行註冊。",
              )}
        </p>
      </header>
      <p className="staff-banner">
        <Icon name="shield" />
        {copy(
          "Local preview: the allowlist and passwords are handled by the sign-in backend (a senior member). Until it is connected, changes stay in this browser only.",
          "本機預覽：白名單與帳號密碼由登入後端（學長）負責。接上之前，這裡的修改只存在這個瀏覽器。",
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
              setForm({ name: "", email: "", role: "member" });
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
            <span>Email</span>
            <input
              type="email"
              required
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
            {copy("Moved to alumni in this preview", "這次預覽中已轉為校友")}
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
