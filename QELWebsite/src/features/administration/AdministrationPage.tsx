import { useState } from "react";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon, type IconName } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";
import { usePageMotion } from "../../motion/usePageMotion";
import policy from "./policy-summary.json";
import {
  readinessItems,
  type ReadinessFilter,
  type ReadinessStatus,
} from "./readiness";
import { isStaff, useSession } from "../auth/session";
import "./administration.css";

export function AdministrationPage() {
  const { locale, t } = useI18n();
  const zh = locale === "zh-TW";
  const motionRef = usePageMotion("administration-readiness");
  const [filter, setFilter] = useState<ReadinessFilter>("all");
  const session = useSession();
  // Signed in as staff on the live site: the tools read and write the NAS.
  const live = session.status === "signed-in" && isStaff(session.user);
  const nas = zh ? "已接上 NAS" : "Connected to the NAS";
  const local = zh
    ? "本機預覽・登入工作人員後接上 NAS"
    : "Local preview · sign in as staff";
  const statusName: Record<ReadinessStatus, string> = zh
    ? { done: "已完成", partial: "部分完成", todo: "尚未完成" }
    : { done: "Done", partial: "Partly done", todo: "Not done" };
  const counts = (["done", "partial", "todo"] as const).map(
    (k) => [k, readinessItems.filter((i) => i.status === k).length] as const,
  );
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
        ? "ccuqel_alumnus：只能編輯校友卡片，修改要站長或工作人員核准才公開；其他內容只能瀏覽。不佔成員名額、不收公告信，密碼由站長在論文庫重設。"
        : "ccuqel_alumnus: edits alumni cards only; changes go public after the owner or staff approve them. Browses everything else, uses no member seat, receives no announcement email; the owner resets its password in the paper library.",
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
      state: live ? nas : local,
      to: routePaths.workspaceStorage,
    },
    {
      id: "alumni",
      icon: "people",
      name: zh ? "校友卡片" : "Alumni cards",
      body: zh
        ? "校友共用帳號登入後看到的編輯畫面；工作人員也可以直接改。"
        : "The editor the shared alumni account gets after sign-in; staff can edit too.",
      state: live ? nas : local,
      to: routePaths.workspaceAlumni,
    },
    {
      id: "members",
      icon: "user",
      name: zh ? "成員與白名單" : "Members and allowlist",
      body: zh
        ? "成員卡片對應實驗室帳號、指定角色、停權。"
        : "Match cards to lab accounts, assign roles, suspend.",
      state: live ? nas : local,
      to: routePaths.workspaceMembers,
    },
    {
      id: "graduation",
      icon: "school",
      name: zh ? "畢業轉校友" : "Graduation to alumni",
      body: zh
        ? "一次把成員改為校友、停止公告信、釋出名額。"
        : "Switch a member to alumni, stop announcement email, free the seat.",
      state: live ? nas : local,
      to: routePaths.workspaceGraduation,
    },
    {
      id: "restore",
      icon: "clock",
      name: zh ? "校友卡片核准與還原" : "Approve and restore alumni cards",
      body: zh
        ? "核准或退回校友帳號送出的修改；從修改紀錄選舊版還原。"
        : "Approve or reject changes sent by the alumni account; restore an earlier version.",
      state: live ? nas : local,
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
              ? "這一頁不顯示私人帳號。登入、個人設定、成員名單、畢業轉校友、校友卡片與還原已接上 NAS（工作人員登入後就會直接存檔）；儲存位置使用實驗室 NAS；公告寄信、從網站上傳論文與線上編輯網站內容尚未啟用。"
              : "This page shows no private accounts. Sign-in, profiles, the member list, graduation, alumni cards and restore are connected to the NAS (staff changes save directly once signed in); storage uses the lab NAS; announcement email, thesis upload from the site and online content editing are not active."}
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
              ? "目前由站長（永久管理員）在「成員與白名單」改角色；工作人員自己交接席次尚未開放。"
              : "For now the owner (permanent administrator) changes roles on Members; staff handing over their own seat is not open yet."}
          </p>
        </details>
      </section>
      <section className="admin-section" aria-labelledby="admin-tasks">
        <div className="admin-section-heading">
          <h2 id="admin-tasks">{zh ? "功能完成度" : "Feature status"}</h2>
          <span role="status">
            {counts.map(([k, n]) => `${statusName[k]} ${n}`).join(" · ")}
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
            <li key={item.id} data-status={item.status}>
              <span className="admin-task-kind">
                <span className="admin-task-status">
                  {statusName[item.status]}
                </span>
                {item.status !== "done" && <span>{labels[item.kind]}</span>}
              </span>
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
