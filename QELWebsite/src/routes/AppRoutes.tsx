import { PrivateLabEntry } from "../features/private-lab/PrivateLabEntry";
import { lazy, Suspense, useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { LoadingSpinner } from "../components/feedback/LoadingSpinner";
import { useI18n } from "../i18n/useI18n";
import type { TranslationKey } from "../i18n/resources";
import { PublicLayout } from "../layouts/PublicLayout";
import { WorkspaceLayout } from "../layouts/WorkspaceLayout";
import { ScrollToTop } from "./ScrollToTop";
import { AboutPage } from "../pages/public/AboutPage";
import { HighlightsPage } from "../pages/public/HighlightsPage";
import { HomePage } from "../pages/public/HomePage";
import { NotFoundPage } from "../pages/public/NotFoundPage";
import { PIPage } from "../pages/public/PIPage";
import { PeoplePage } from "../pages/public/PeoplePage";
import { PublicPage } from "../pages/public/PublicPage";
import { PublicationsPage } from "../pages/public/PublicationsPage";
import { ResearchPage } from "../pages/public/ResearchPage";
import { usePublishedNews } from "../features/announcements/useAnnouncements";
import { DashboardPage } from "../features/site-overview/DashboardPage";
import {
  getPageDefinition,
  PUBLIC_PAGES,
  routePaths,
  type PublicPageId,
  WORKSPACE_PAGES,
} from "./routeDefinitions";

const AnnouncementsPage = lazy(
  () => import("../features/announcements/AnnouncementsPage"),
);

const ProfileSettingsPage = lazy(
  () => import("../features/profile-settings/ProfileSettingsPage"),
);

const AcademyPage = lazy(
  () => import("../features/workspace-prototype/AcademyPage"),
);
const WorkstationPage = lazy(
  () => import("../features/workspace-prototype/WorkstationPage"),
);

const AlumniEditorPage = lazy(() =>
  import("../features/alumni-editor/AlumniEditorPage").then((module) => ({
    default: module.AlumniEditorPage,
  })),
);
const LoginPage = lazy(() =>
  import("../features/auth/LoginPage").then((module) => ({
    default: module.LoginPage,
  })),
);
const NoAccessPage = lazy(() =>
  import("../features/auth/NoAccessPage").then((module) => ({
    default: module.NoAccessPage,
  })),
);
const MembersPage = lazy(() =>
  import("../features/staff-tools/MembersPage").then((module) => ({
    default: module.MembersPage,
  })),
);
const AlumniRestorePage = lazy(() =>
  import("../features/staff-tools/AlumniRestorePage").then((module) => ({
    default: module.AlumniRestorePage,
  })),
);
const StorageLocationsPage = lazy(() =>
  import("../features/storage-locations/StorageLocationsPage").then(
    (module) => ({ default: module.StorageLocationsPage }),
  ),
);
const AdministrationPage = lazy(() =>
  import("../features/administration/AdministrationPage").then((module) => ({
    default: module.AdministrationPage,
  })),
);

const ResearchResourcesPage = lazy(() =>
  import("../features/research-resources/ResearchResourcesPage").then(
    (module) => ({
      default: module.ResearchResourcesPage,
    }),
  ),
);

const VideoLibraryPage = lazy(() =>
  import("../features/video-library/VideoLibraryPage").then((module) => ({
    default: module.VideoLibraryPage,
  })),
);

const SoftwareCenterPage = lazy(() =>
  import("../features/software-center/SoftwareCenterPage").then((module) => ({
    default: module.SoftwareCenterPage,
  })),
);

const EquipmentStudioPage = lazy(() =>
  import("../features/instrument-studio/EquipmentStudioPage").then(
    (module) => ({ default: module.EquipmentStudioPage }),
  ),
);

const NewsPage = lazy(() =>
  import("../pages/public/NewsPage").then((module) => ({
    default: module.NewsPage,
  })),
);
const ExperimentalSetupPage = lazy(() =>
  import("../features/experimental-setup/ExperimentalSetupPage").then(
    (module) => ({
      default: module.ExperimentalSetupPage,
    }),
  ),
);
const NewsDetailPage = lazy(() =>
  import("../pages/public/NewsDetailPage").then((module) => ({
    default: module.NewsDetailPage,
  })),
);
const ContactPage = lazy(() =>
  import("../pages/public/ContactPage").then((module) => ({
    default: module.ContactPage,
  })),
);

function GalleryLoading() {
  const { t } = useI18n();
  return <LoadingSpinner label={t("gallery.loadingGallery")} />;
}

function renderPublicPage(pageId: Exclude<PublicPageId, "home">) {
  if (pageId === "about") return <AboutPage />;
  if (pageId === "pi") return <PIPage />;
  if (pageId === "people") return <PeoplePage />;
  if (pageId === "research") return <ResearchPage />;
  if (pageId === "setup")
    return (
      <Suspense fallback={<PublicRouteLoading labelKey="setup.loading" />}>
        <ExperimentalSetupPage />
      </Suspense>
    );
  if (pageId === "publications") return <PublicationsPage />;
  if (pageId === "news") return <NewsPage />;
  return <PublicPage pageId={pageId} />;
}

function PublicRouteLoading({
  labelKey = "newsPage.loading",
}: {
  labelKey?: TranslationKey;
}) {
  const { t } = useI18n();
  return <LoadingSpinner label={t(labelKey)} />;
}

function RouteDocumentMetadata() {
  const { pathname } = useLocation();
  const { locale, t } = useI18n();
  const detailMatch = pathname.match(/^\/news\/([^/]+)\/?$/);
  let detailSlug: string | undefined;
  try {
    detailSlug = detailMatch?.[1]
      ? decodeURIComponent(detailMatch[1])
      : undefined;
  } catch {
    detailSlug = undefined;
  }
  const { records } = usePublishedNews(Boolean(detailMatch));
  const article = detailSlug
    ? records.find((item) => item.slug === detailSlug)
    : undefined;
  const page = getPageDefinition(pathname);
  const isGallery =
    import.meta.env.DEV && pathname === routePaths.componentGallery;
  // The temporary companion preview is not a registered page; name it
  // explicitly instead of falling back to the not-found title.
  const isCompanionPreview =
    companionPreviewRoute !== null && pathname === "/companions-preview";
  const title = article
    ? article.seo?.title?.[locale] || article.title[locale]
    : detailMatch
      ? t("newsPage.articleUnavailable")
      : isGallery
        ? t("gallery.title")
        : isCompanionPreview
          ? locale === "zh-TW"
            ? "角色預覽"
            : "Companion preview"
          : page
            ? t(page.titleKey)
            : t("public.notFoundTitle");
  const description = article
    ? article.seo?.description?.[locale] || article.summary[locale]
    : detailMatch
      ? t("newsPage.articleUnavailableDescription")
      : page
        ? t(page.descriptionKey)
        : t("public.notFoundDescription");

  useEffect(() => {
    document.title = `${title} | QEL`;
    const upsertMeta = (
      attribute: "name" | "property",
      key: string,
      content: string,
    ) => {
      const selector = `meta[${attribute}="${key}"]`;
      let tag = document.querySelector<HTMLMetaElement>(selector);
      if (!tag) {
        tag = document.createElement("meta");
        tag.setAttribute(attribute, key);
        document.head.append(tag);
      }
      tag.content = content;
    };

    upsertMeta("name", "description", description);
    upsertMeta("name", "robots", "noindex, nofollow");
    upsertMeta("property", "og:title", title);
    upsertMeta("property", "og:description", description);
    upsertMeta("property", "og:site_name", "QEL | Quantum Engineering Lab");
    upsertMeta("property", "og:type", article ? "article" : "website");
    upsertMeta("property", "og:locale", locale === "zh-TW" ? "zh_TW" : "en_US");
    upsertMeta("name", "twitter:card", "summary");
    upsertMeta("name", "twitter:title", title);
    upsertMeta("name", "twitter:description", description);
  }, [article, description, locale, title]);

  return null;
}

/** Temporary companion review page: dev and private previews only (VITE_COMPANION_PREVIEW=1). */
const PreviewBadge =
  import.meta.env.VITE_COMPANION_PREVIEW === "1"
    ? lazy(() =>
        import("../features/auth/companion/previewEntry").then((m) => ({
          default: m.PreviewBadge,
        })),
      )
    : null;
const companionPreviewRoute =
  import.meta.env.DEV || import.meta.env.VITE_COMPANION_PREVIEW === "1"
    ? (() => {
        const CompanionPreviewPage = lazy(() =>
          import("../features/auth/companion/CompanionPreviewPage").then(
            (module) => ({ default: module.CompanionPreviewPage }),
          ),
        );
        return (
          <Route
            path="companions-preview"
            element={
              <Suspense fallback={<PublicRouteLoading />}>
                <CompanionPreviewPage />
              </Suspense>
            }
          />
        );
      })()
    : null;
const developmentGalleryRoute = import.meta.env.DEV
  ? (() => {
      const ComponentGalleryPage = lazy(() =>
        import("../pages/dev/ComponentGalleryPage").then((module) => ({
          default: module.ComponentGalleryPage,
        })),
      );
      return (
        <Route
          path={routePaths.componentGallery.slice(1)}
          element={
            <Suspense fallback={<GalleryLoading />}>
              <ComponentGalleryPage />
            </Suspense>
          }
        />
      );
    })()
  : null;

export function AppRoutes() {
  return (
    <>
      <ScrollToTop />
      <RouteDocumentMetadata />
      {PreviewBadge && (
        <Suspense fallback={null}>
          <PreviewBadge />
        </Suspense>
      )}
      <Routes>
        <Route element={<PublicLayout />}>
          <Route index element={<HomePage />} />
          <Route path={routePaths.professor} element={<PIPage />} />
          <Route path={routePaths.highlights} element={<HighlightsPage />} />
          <Route
            path={routePaths.login}
            element={
              <Suspense fallback={<PublicRouteLoading />}>
                <LoginPage />
              </Suspense>
            }
          />
          <Route
            path={routePaths.noAccess}
            element={
              <Suspense fallback={<PublicRouteLoading />}>
                <NoAccessPage />
              </Suspense>
            }
          />
          {PUBLIC_PAGES.filter((page) => page.id !== "home").map((page) => (
            <Route
              element={
                page.id === "news" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <NewsPage />
                  </Suspense>
                ) : page.id === "contact" ? (
                  <Suspense
                    fallback={
                      <PublicRouteLoading labelKey="contactPage.loading" />
                    }
                  >
                    <ContactPage />
                  </Suspense>
                ) : (
                  renderPublicPage(page.id as Exclude<PublicPageId, "home">)
                )
              }
              key={page.id}
              path={page.path}
            />
          ))}
          <Route
            element={
              <Suspense fallback={<PublicRouteLoading />}>
                <NewsDetailPage />
              </Suspense>
            }
            path="news/:slug"
          />
          {developmentGalleryRoute}
          {companionPreviewRoute}
          {/* The public resources page was withdrawn (2026-12-12): software is
              not offered to outside visitors. Old links go home. */}
          <Route
            path="resources"
            element={<Navigate to={routePaths.home} replace />}
          />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
        <Route element={<WorkspaceLayout />}>
          {WORKSPACE_PAGES.map((page) => (
            <Route
              element={
                page.id === "announcements" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <AnnouncementsPage />
                  </Suspense>
                ) : page.id === "settings" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <ProfileSettingsPage />
                  </Suspense>
                ) : page.id === "academy" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <AcademyPage />
                  </Suspense>
                ) : page.id === "workstations" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <WorkstationPage />
                  </Suspense>
                ) : page.id === "dashboard" ? (
                  <DashboardPage />
                ) : page.id === "resources" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <ResearchResourcesPage />
                  </Suspense>
                ) : page.id === "software" ? (
                  <Suspense
                    fallback={
                      <PublicRouteLoading labelKey="softwarePage.loading" />
                    }
                  >
                    <SoftwareCenterPage />
                  </Suspense>
                ) : page.id === "video" ? (
                  <Suspense
                    fallback={
                      <PublicRouteLoading labelKey="videoPage.loading" />
                    }
                  >
                    <VideoLibraryPage />
                  </Suspense>
                ) : page.id === "interactiveLab" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <PrivateLabEntry />
                  </Suspense>
                ) : page.id === "alumni" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <AlumniEditorPage />
                  </Suspense>
                ) : page.id === "members" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <MembersPage mode="members" />
                  </Suspense>
                ) : page.id === "graduation" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <MembersPage mode="graduation" />
                  </Suspense>
                ) : page.id === "alumniRestore" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <AlumniRestorePage />
                  </Suspense>
                ) : page.id === "storage" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <StorageLocationsPage />
                  </Suspense>
                ) : page.id === "administration" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <AdministrationPage />
                  </Suspense>
                ) : page.id === "equipment" ? (
                  <Suspense fallback={<PublicRouteLoading />}>
                    <EquipmentStudioPage />
                  </Suspense>
                ) : null
              }
              key={page.id}
              path={page.path}
            />
          ))}
        </Route>
      </Routes>
    </>
  );
}
