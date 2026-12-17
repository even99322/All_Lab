import { useState } from "react";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon, type IconName } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";
import { usePageMotion } from "../../motion/usePageMotion";
import policy from "./policy-summary.json";
import { readinessItems, type ReadinessFilter } from "./readiness";
import "./administration.css";

export function AdministrationPage() {
  const { locale, t } = useI18n();
  const zh = locale === "zh-TW";
  const motionRef = usePageMotion("administration-readiness");
  const [filter, setFilter] = useState<ReadinessFilter>("all");
  const items = readinessItems.filter(
    (item) => filter === "all" || item.kind === filter,
  );
  const labels = zh
    ? {
        all: "全部",
        implementation: "可先整理",
        content: "待正式資料",
        service: "待服務串接",
      }
    : {
        all: "All",
        implementation: "Implementation",
        content: "Approved content",
        service: "Service setup",
      };
  const roles = [
    {
      id: "member",
      limit: policy.limits.member,
      name: zh ? "一般成員" : "Members",
      body: zh
        ? "管理自己的個人資料與論文稿件。"
        : "Manage their own profile and thesis submissions.",
    },
    {
      id: "staff",
      limit: policy.limits.staff,
      name: zh ? "可交接工作人員" : "Transferable staff seats",
      body: zh
        ? "管理一般成員、網站內容與版面，並將自己的席次交給符合資格的成員。"
        : "Manage ordinary members, site content and layout; transfer their own seat to an eligible member.",
    },
    {
      id: "owner",
      limit: policy.limits.owner,
      name: zh ? "永久管理員" : "Permanent administrator",
      body: zh
        ? "管理兩個工作人員席次；永久席位不由工作人員移除或接管。"
        : "Manage both staff seats. Staff cannot remove or take over this permanent seat.",
    },
    {
      id: "alumni",
      limit: 1,
      unit: zh ? "帳號" : "account",
      name: zh ? "校友共用帳號" : "Shared alumni account",
      body: zh
        ? "qelgradduated：只能編輯校友卡片，其他內容只能瀏覽；不佔成員名額、不收公告信，密碼由工作人員重設。"
        : "qelgradduated: edits alumni cards only and browses everything else. Uses no member seat, receives no announcement email; staff reset its password.",
    },
  ];
  const tools: {
    id: string;
    icon: IconName;
    name: string;
    body: string;
    state: string;
    to?: string;
  }[] = [
    {
      id: "storage",
      icon: "folder",
      name: zh ? "儲存位置" : "Storage locations",
      body: zh
        ? "每種檔案存在哪個雲端硬碟、連線與容量。"
        : "Which drive keeps each kind of file; connection and capacity.",
      state: zh ? "本機預覽" : "Local preview",
      to: routePaths.workspaceStorage,
    },
    {
      id: "alumni",
      icon: "people",
      name: zh ? "校友卡片" : "Alumni cards",
      body: zh
        ? "查看校友共用帳號登入後看到的編輯畫面。"
        : "See the editor the shared alumni account gets after sign-in.",
      state: zh ? "本機預覽" : "Local preview",
      to: routePaths.workspaceAlumni,
    },
    {
      id: "members",
      icon: "user",
      name: zh ? "成員與白名單" : "Members and allowlist",
      body: zh
        ? "加入成員 email、指定角色、停權；後端由學長負責。"
        : "Add member emails, assign roles, suspend; backend by a senior member.",
      state: zh ? "本機預覽・待登入後端" : "Local preview · awaiting backend",
      to: routePaths.workspaceMembers,
    },
    {
      id: "graduation",
      icon: "school",
      name: zh ? "畢業轉校友" : "Graduation to alumni",
      body: zh
        ? "一次把成員改為校友、停止公告信、釋出名額。"
        : "Switch a member to alumni, stop announcement email, free the seat.",
      state: zh ? "本機預覽" : "Local preview",
      to: routePaths.workspaceGraduation,
    },
    {
      id: "restore",
      icon: "clock",
      name: zh ? "還原校友卡片" : "Restore alumni cards",
      body: zh
        ? "從修改紀錄選舊版還原。"
        : "Pick an earlier version from the edit history and restore it.",
      state: zh ? "本機預覽" : "Local preview",
      to: routePaths.workspaceAlumniRestore,
    },
  ];
  return (
    <main ref={motionRef} className="page-main workspace-page admin-page">
      <Breadcrumb
        items={[
          {
            label: t("workspace.page.dashboard.title"),
            href: routePaths.workspaceDashboard,
          },
          { label: t("workspace.page.administration.title") },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header className="admin-header">
        <p className="eyebrow">QEL / ADMINISTRATION</p>
        <h1>{t("workspace.page.administration.title")}</h1>
        <p className="lead">
          {zh
            ? "先把規則準備好，讓每次交接都有依據。"
            : "Clear roles. Deliberate handovers."}
        </p>
      </header>
      <section className="admin-notice" aria-labelledby="admin-access">
        <Icon name="shield" />
        <div>
          <h2 id="admin-access">{t("workspace.authNotice")}</h2>
          <p>
            {zh
              ? "目前為公開的功能準備總覽，不顯示私人帳號。角色規則已完成離線驗證；登入、建立帳號、席次交接與線上編輯尚未啟用。"
              : "This public readiness overview contains no private accounts. Role rules have been tested offline; sign-in, account provisioning, seat transfers and online editing are not active."}
          </p>
        </div>
      </section>
      <section className="admin-section" aria-labelledby="admin-tools">
        <div className="admin-section-heading">
          <h2 id="admin-tools">{zh ? "管理工具" : "Admin tools"}</h2>
          <span>
            {zh
              ? "管理員要用的功能都從這裡進入"
              : "Every staff tool starts here"}
          </span>
        </div>
        <ul className="admin-tools">
          {tools.map((tool) => (
            <li key={tool.id} data-ready={tool.to ? "true" : undefined}>
              {tool.to ? (
                <Link to={tool.to}>
                  <Icon name={tool.icon} />
                  <span>
                    <strong>{tool.name}</strong>
                    <small>{tool.body}</small>
                  </span>
                  <em>{tool.state}</em>
                </Link>
              ) : (
                <div aria-disabled="true">
                  <Icon name={tool.icon} />
                  <span>
                    <strong>{tool.name}</strong>
                    <small>{tool.body}</small>
                  </span>
                  <em>{tool.state}</em>
                </div>
              )}
            </li>
          ))}
        </ul>
      </section>
      <section className="admin-section" aria-labelledby="admin-roles">
        <div className="admin-section-heading">
          <h2 id="admin-roles">{zh ? "人員與權限規則" : "Membership rules"}</h2>
          <span>
            {zh
              ? "以下為席次上限，非目前人數"
              : "Seat limits, not current account counts"}
          </span>
        </div>
        <div className="admin-role-list">
          {roles.map((role) => (
            <article key={role.id}>
              <div className="admin-role-limit">
                <strong>{role.limit}</strong>
                <span>{"unit" in role ? role.unit : zh ? "席" : "seats"}</span>
              </div>
              <div>
                <h3>{role.name}</h3>
                <p>{role.body}</p>
              </div>
            </article>
          ))}
        </div>
        <details className="admin-handover">
          <summary>
            {zh ? "工作人員如何交接？" : "How will a staff handover work?"}
          </summary>
          <ol>
            <li>
              {zh
                ? "目前工作人員只能交接自己的席次；永久管理員可處理任一工作席次。"
                : "Staff can transfer only their own seat; the permanent administrator can manage either seat."}
            </li>
            <li>
              {zh
                ? "接任者必須是有效的一般成員，不能是停權、已畢業或已刪除的帳號。"
                : "The recipient must be an active ordinary member, not a suspended, alumni or deleted account."}
            </li>
            <li>
              {zh
                ? "一次完成新舊角色轉換；原工作人員回到一般成員，或在交接時一併標記畢業。"
                : "One transition changes both roles: the outgoing staff member returns to ordinary membership or is marked as graduated."}
            </li>
          </ol>
          <p>
            {zh
              ? "這是已測試的規則說明；實際操作須等登入服務與資料庫交易接上後才會開放。"
              : "These are tested rules. Actual controls require authenticated identity and transactional database integration."}
          </p>
        </details>
      </section>
      <section className="admin-section" aria-labelledby="admin-tasks">
        <div className="admin-section-heading">
          <h2 id="admin-tasks">{zh ? "尚待完成" : "Remaining work"}</h2>
          <span role="status">
            {items.length} {zh ? "項" : "items"}
          </span>
        </div>
        <div
          className="admin-filters"
          role="group"
          aria-label={zh ? "待辦類型" : "Work type"}
        >
          {(Object.keys(labels) as ReadinessFilter[]).map((key) => (
            <button
              key={key}
              type="button"
              aria-pressed={filter === key}
              onClick={() => setFilter(key)}
            >
              {labels[key]}
            </button>
          ))}
        </div>
        <ul className="admin-task-list">
          {items.map((item) => (
            <li key={item.id}>
              <span className="admin-task-kind">{labels[item.kind]}</span>
              <div>
                <h3>{zh ? item.zh : item.en}</h3>
                <p>{zh ? item.bodyZh : item.bodyEn}</p>
              </div>
            </li>
          ))}
        </ul>
      </section>
      <footer className="admin-footer">
        <span>{zh ? "目前已可使用" : "Available now"}</span>
        <Link to={routePaths.workspaceEquipment}>
          {zh ? "儀器教學" : "Instrument lessons"}
          <Icon name="arrow" />
        </Link>
        <Link to={routePaths.workspaceResources}>
          {zh ? "準備論文稿件" : "Prepare a thesis"}
          <Icon name="arrow" />
        </Link>
        <Link to={routePaths.publications}>
          {zh ? "公開書目" : "Public bibliography"}
          <Icon name="arrow" />
        </Link>
      </footer>
    </main>
  );
}
