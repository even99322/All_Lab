import { Icon } from "../components/primitives/Icon";
import { pageIcons } from "../routes/pageIcons";
import { useEffect, useRef, useState } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useSession } from "../features/auth/session";
import { workspaceAllowed } from "../routes/workspaceAccess";
import { NavigationItem } from "../components/navigation/NavigationItem";
import { useI18n } from "../i18n/useI18n";
import {
  WORKSPACE_NAV_GROUPS,
  WORKSPACE_PAGES,
  routePaths,
} from "../routes/routeDefinitions";

import { Brand } from "./Brand";
import { GlobalControls } from "./GlobalControls";
import { GlobalSearch } from "./GlobalSearch";

export function WorkspaceLayout() {
  const session = useSession();
  const where = useLocation();
  // The lab workspace is for signed-in lab members. Without an account
  // backend (local preview, static hosting) it stays open as before.
  if (session.status === "signed-out")
    return (
      <Navigate
        replace
        to={`/login?next=${encodeURIComponent(where.pathname + where.search)}`}
      />
    );
  if (
    session.status === "signed-in" &&
    !workspaceAllowed(session.user, where.pathname)
  )
    return <Navigate replace to={`${routePaths.noAccess}?why=role`} />;
  return <WorkspaceShell />;
}

function WorkspaceShell() {
  const { t } = useI18n();
  const session = useSession();
  const user = session.status === "signed-in" ? session.user : null;
  const [compact, setCompact] = useState(false);
  const [openPath, setOpenPath] = useState<string | null>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const sidebarRef = useRef<HTMLElement>(null);
  const location = useLocation();
  const sidebarOpen = openPath === location.pathname;

  useEffect(() => {
    const closeOnHistoryNavigation = () => setOpenPath(null);
    window.addEventListener("popstate", closeOnHistoryNavigation);
    return () =>
      window.removeEventListener("popstate", closeOnHistoryNavigation);
  }, []);

  useEffect(() => {
    if (!sidebarOpen) return;
    const toggleButton = toggleRef.current;
    const sidebar = sidebarRef.current;
    sidebar?.querySelector<HTMLAnchorElement>("a[href]")?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpenPath(null);
        toggleButton?.focus();
        return;
      }
      if (event.key !== "Tab" || !sidebar) return;
      const focusable = Array.from(
        sidebar.querySelectorAll<HTMLElement>("a[href]"),
      );
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      toggleButton?.focus();
    };
  }, [sidebarOpen]);

  return (
    <div
      className={`workspace-shell${compact ? " workspace-shell--compact" : ""}`}
    >
      <button
        aria-label={t("navigation.close")}
        className={"workspace-backdrop" + (sidebarOpen ? " is-visible" : "")}
        hidden={!sidebarOpen}
        onClick={() => setOpenPath(null)}
        tabIndex={-1}
        type="button"
      />
      <aside
        aria-label={t("navigation.workspaceLabel")}
        aria-modal={sidebarOpen || undefined}
        className={"workspace-sidebar" + (sidebarOpen ? " is-open" : "")}
        id="workspace-sidebar"
        ref={sidebarRef}
        role={sidebarOpen ? "dialog" : undefined}
      >
        <Brand className="workspace-sidebar__brand" />
        <nav
          aria-label={t("navigation.workspaceLabel")}
          className="workspace-sidebar__nav"
        >
          <div className="workspace-sidebar__group">
            <span className="workspace-sidebar__heading">
              {t("navigation.workspaceLabel")}
            </span>
            <NavigationItem
              end
              title={t(WORKSPACE_PAGES[0].titleKey)}
              onNavigate={() => setOpenPath(null)}
              to={WORKSPACE_PAGES[0].path}
            >
              <Icon name="grid" />{" "}
              <span className="workspace-nav-label">
                {t(WORKSPACE_PAGES[0].titleKey)}
              </span>
            </NavigationItem>
          </div>
          {WORKSPACE_NAV_GROUPS.map((group) => (
            <div className="workspace-sidebar__group" key={group.id}>
              <span className="workspace-sidebar__heading">
                {t(group.labelKey)}
              </span>
              {group.pages
                .filter((page) => workspaceAllowed(user, page.path))
                .map((page) => (
                  <NavigationItem
                    key={page.id}
                    title={t(page.titleKey)}
                    onNavigate={() => setOpenPath(null)}
                    to={page.path}
                  >
                    <Icon name={pageIcons[page.id]} />{" "}
                    <span className="workspace-nav-label">
                      {t(page.titleKey)}
                    </span>
                  </NavigationItem>
                ))}
            </div>
          ))}
        </nav>
      </aside>
      <div className="workspace-main">
        <header className="workspace-topbar">
          <div className="workspace-topbar__title">
            <button
              aria-controls="workspace-sidebar"
              aria-expanded={sidebarOpen}
              aria-label={t(
                sidebarOpen ? "navigation.close" : "navigation.open",
              )}
              className="ui-icon-button workspace-topbar__menu"
              onClick={() =>
                setOpenPath(sidebarOpen ? null : location.pathname)
              }
              ref={toggleRef}
              type="button"
            >
              <Icon name="menu" />
            </button>
            <button
              type="button"
              className="ui-icon-button workspace-compact-toggle"
              aria-label={t(
                compact
                  ? "overview.expandNavigation"
                  : "overview.collapseNavigation",
              )}
              title={t(
                compact
                  ? "overview.expandNavigation"
                  : "overview.collapseNavigation",
              )}
              aria-expanded={!compact}
              aria-controls="workspace-sidebar"
              onClick={() => setCompact((value) => !value)}
            >
              <Icon name="menu" />
            </button>
            <p>{t("workspace.title")}</p>
          </div>
          <div className="workspace-topbar__actions">
            <GlobalSearch />
            <GlobalControls profileSettings />
          </div>
        </header>
        <div className="workspace-content">
          <Outlet />
        </div>
        <footer className="workspace-footer">
          {t("workspace.previewNote")}
        </footer>
      </div>
    </div>
  );
}
