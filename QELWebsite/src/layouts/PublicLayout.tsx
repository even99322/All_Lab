import { Icon } from "../components/primitives/Icon";
import { pageIcons } from "../routes/pageIcons";
import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useI18n } from "../i18n/useI18n";
import {
  PUBLIC_NAV_GROUPS,
  PUBLIC_PAGES,
  routePaths,
} from "../routes/routeDefinitions";
import { GlobalSearch } from "./GlobalSearch";
import { Brand } from "./Brand";
import { GlobalControls } from "./GlobalControls";
import { APP_VERSION } from "../app/version";

function PublicPageLink({
  page,
}: {
  page: Omit<(typeof PUBLIC_PAGES)[number], "path"> & { path: string };
}) {
  const { t } = useI18n();
  return (
    <NavLink
      className={({ isActive }) => (isActive ? "is-active" : undefined)}
      to={page.path}
    >
      <Icon name={pageIcons[page.id]} /> {t(page.titleKey)}
    </NavLink>
  );
}

export function PublicLayout() {
  const { t } = useI18n();
  const [openPath, setOpenPath] = useState<string | null>(null);
  const location = useLocation();
  const navigationOpen = openPath === location.pathname;
  const toggleRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLElement>(null);
  const navRef = useRef<HTMLElement>(null);
  const [disclosure, setDisclosure] = useState<{
    id: string;
    key: string;
  } | null>(null);
  const openGroup = disclosure?.key === location.key ? disclosure.id : null;
  useEffect(() => {
    if (!openGroup) return;
    const outside = (event: PointerEvent) => {
      if (!navRef.current?.contains(event.target as Node)) setDisclosure(null);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setDisclosure(null);
      navRef.current
        ?.querySelector<HTMLButtonElement>(
          `[aria-controls="public-menu-${openGroup}"]`,
        )
        ?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [openGroup]);

  useEffect(() => {
    const closeOnHistoryNavigation = () => setOpenPath(null);
    window.addEventListener("popstate", closeOnHistoryNavigation);
    return () =>
      window.removeEventListener("popstate", closeOnHistoryNavigation);
  }, []);

  useEffect(() => {
    if (!navigationOpen) return;
    const toggle = toggleRef.current;
    const dialog = dialogRef.current;
    const focusable = () =>
      Array.from(
        dialog?.querySelectorAll<HTMLElement>(
          "a[href], button:not([disabled])",
        ) ?? [],
      );
    focusable()[0]?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpenPath(null);
        toggle?.focus();
        return;
      }
      if (event.key === "Tab") {
        const elements = focusable();
        const first = elements[0];
        const last = elements[elements.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last?.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first?.focus();
        }
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      toggle?.focus();
    };
  }, [navigationOpen]);

  const closeMenu = () => setOpenPath(null);
  const homePage = PUBLIC_PAGES[0];

  return (
    <>
      <header
        className={
          "site-header" +
          (location.pathname === routePaths.experimentalSetup
            ? " setup-public-header"
            : "")
        }
      >
        <Brand />
        <button
          aria-controls="public-mobile-dialog"
          aria-expanded={navigationOpen}
          aria-label={t(
            navigationOpen ? "navigation.close" : "navigation.open",
          )}
          className="ui-icon-button mobile-nav-toggle"
          onClick={() => setOpenPath(navigationOpen ? null : location.pathname)}
          ref={toggleRef}
          type="button"
        >
          <Icon name={navigationOpen ? "close" : "menu"} />
        </button>
        <nav
          aria-label={t("navigation.primaryLabel")}
          className="primary-nav"
          id="public-navigation"
          ref={navRef}
          onClick={(event) => {
            if ((event.target as Element).closest("a")) setDisclosure(null);
          }}
          onBlur={(event) => {
            if (
              !event.currentTarget.contains(event.relatedTarget as Node | null)
            )
              setDisclosure(null);
          }}
        >
          <PublicPageLink page={homePage} />
          {PUBLIC_NAV_GROUPS.map((group) => (
            <div
              className="primary-nav__group"
              data-active={group.pages.some(
                (page) =>
                  page.path === location.pathname ||
                  (page.id === "news" &&
                    location.pathname.startsWith(`${page.path}/`)),
              )}
              key={group.id}
            >
              <button
                className="primary-nav__trigger"
                type="button"
                aria-expanded={openGroup === group.id}
                aria-controls={`public-menu-${group.id}`}
                onClick={() =>
                  setDisclosure(
                    openGroup === group.id
                      ? null
                      : { id: group.id, key: location.key },
                  )
                }
                onKeyDown={(event) => {
                  if (event.key !== "ArrowDown" && event.key !== "ArrowUp")
                    return;
                  event.preventDefault();
                  const last = event.key === "ArrowUp";
                  setDisclosure({ id: group.id, key: location.key });
                  requestAnimationFrame(() => {
                    const links = document
                      .getElementById(`public-menu-${group.id}`)
                      ?.querySelectorAll<HTMLAnchorElement>("a");
                    (last ? links?.[links.length - 1] : links?.[0])?.focus();
                  });
                }}
              >
                {t(group.labelKey)}
              </button>
              <div
                className="primary-nav__menu"
                id={`public-menu-${group.id}`}
                hidden={openGroup !== group.id}
              >
                {group.pages.map((page) => (
                  <PublicPageLink key={page.id} page={page} />
                ))}
              </div>
            </div>
          ))}
          <NavLink
            className={({ isActive }) => (isActive ? "is-active" : undefined)}
            to={routePaths.workspaceDashboard}
          >
            {t("public.workspaceLink")}
          </NavLink>
        </nav>
        <GlobalSearch area="public" />
        <GlobalControls />
      </header>
      <div className="public-mobile-menu" hidden={!navigationOpen}>
        <button
          aria-label={t("navigation.close")}
          className="public-mobile-menu__backdrop"
          onClick={closeMenu}
          tabIndex={-1}
          type="button"
        />
        <section
          aria-labelledby="public-mobile-title"
          aria-modal="true"
          className="public-mobile-dialog"
          id="public-mobile-dialog"
          ref={dialogRef}
          role="dialog"
        >
          <div className="public-mobile-dialog__header">
            <h2 id="public-mobile-title">{t("navigation.dialogTitle")}</h2>
            <button
              aria-label={t("navigation.close")}
              className="ui-icon-button"
              onClick={closeMenu}
              type="button"
            >
              <Icon name="close" />
            </button>
          </div>
          <nav
            aria-label={t("navigation.primaryLabel")}
            className="public-mobile-dialog__nav"
            onClick={(event) => {
              if ((event.target as Element).closest("a")) closeMenu();
            }}
          >
            <PublicPageLink page={homePage} />
            {PUBLIC_NAV_GROUPS.map((group) => (
              <section
                aria-labelledby={"mobile-group-" + group.id}
                key={group.id}
              >
                <h3 id={"mobile-group-" + group.id}>{t(group.labelKey)}</h3>
                {group.pages.map((page) => (
                  <PublicPageLink key={page.id} page={page} />
                ))}
              </section>
            ))}
            <NavLink to={routePaths.workspaceDashboard}>
              {t("public.workspaceLink")}
            </NavLink>
            <NavLink
              className="public-mobile-dialog__signin"
              to={routePaths.login}
            >
              <Icon name="user" />
              {t("common.signIn")}
            </NavLink>
          </nav>
        </section>
      </div>
      <Outlet />
      <footer className="editorial-footer">
        <div className="page-main editorial-footer__grid">
          <div className="editorial-footer__identity">
            <Brand className="editorial-footer__brand" />
            <p>{t("site.footerIntro")}</p>
          </div>
          <nav aria-label={t("site.footerExplore")}>
            <h2>{t("site.footerExplore")}</h2>
            <NavLink to={routePaths.about}>
              {t("public.page.about.title")}
            </NavLink>
            <NavLink to={routePaths.pi}>{t("public.page.pi.title")}</NavLink>
            <NavLink to={routePaths.people}>
              {t("public.page.people.title")}
            </NavLink>
          </nav>
          <nav aria-label={t("site.footerResearch")}>
            <h2>{t("site.footerResearch")}</h2>
            <NavLink to={routePaths.research}>
              {t("public.page.research.title")}
            </NavLink>
            <NavLink to={routePaths.publications}>
              {t("public.page.publications.title")}
            </NavLink>
            <NavLink to={routePaths.news}>
              {t("public.page.news.title")}
            </NavLink>
          </nav>
          <nav aria-label={t("site.footerConnect")}>
            <h2>{t("site.footerConnect")}</h2>
            <NavLink to={routePaths.contact}>
              {t("public.page.contact.title")}
            </NavLink>
          </nav>
        </div>
        <div className="page-main editorial-footer__base">
          <span>QEL · {t("common.institutionName")}</span>
          <span>
            {t("site.footerPreview")} · {t("common.developmentFoundation")}{" "}
            {APP_VERSION}
          </span>
        </div>
      </footer>
    </>
  );
}
