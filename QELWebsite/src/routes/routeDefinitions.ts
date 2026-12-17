import type { TranslationKey } from "../i18n/resources";

export const routePaths = {
  home: "/",
  about: "/about",
  pi: "/pi",
  professor: "/professor",
  people: "/people",
  research: "/research",
  experimentalSetup: "/research/experimental-setup",
  publications: "/publications",
  highlights: "/highlights",
  news: "/news",
  contact: "/contact",
  login: "/login",
  noAccess: "/no-access",
  workspaceDashboard: "/workspace",
  workspaceSoftware: "/workspace/software",
  workspaceAcademy: "/workspace/academy",
  workspaceInteractiveLab: "/workspace/interactive-lab",
  workspaceVideos: "/workspace/videos",
  workspaceEquipment: "/workspace/equipment",
  workspaceResources: "/workspace/resources",
  workspaceWorkstations: "/workspace/workstations",
  workspaceAnnouncements: "/workspace/announcements",
  workspaceAdministration: "/workspace/administration",
  // Admin tools live under the administration hub so its sidebar entry stays active.
  workspaceAlumni: "/workspace/administration/alumni",
  workspaceStorage: "/workspace/administration/storage",
  workspaceMembers: "/workspace/administration/members",
  workspaceGraduation: "/workspace/administration/graduation",
  workspaceAlumniRestore: "/workspace/administration/alumni-restore",
  workspaceSettings: "/workspace/settings",
  componentGallery: "/__dev/components",
} as const;

type PageDefinition = {
  id: string;
  path: string;
  area: "public" | "workspace";
  titleKey: TranslationKey;
  descriptionKey: TranslationKey;
};

export const PUBLIC_PAGES = [
  {
    id: "home",
    path: routePaths.home,
    area: "public",
    titleKey: "public.page.home.title",
    descriptionKey: "public.page.home.description",
  },
  {
    id: "about",
    path: routePaths.about,
    area: "public",
    titleKey: "public.page.about.title",
    descriptionKey: "public.page.about.description",
  },
  {
    id: "pi",
    path: routePaths.pi,
    area: "public",
    titleKey: "public.page.pi.title",
    descriptionKey: "public.page.pi.description",
  },
  {
    id: "people",
    path: routePaths.people,
    area: "public",
    titleKey: "public.page.people.title",
    descriptionKey: "public.page.people.description",
  },
  {
    id: "research",
    path: routePaths.research,
    area: "public",
    titleKey: "public.page.research.title",
    descriptionKey: "public.page.research.description",
  },
  {
    id: "publications",
    path: routePaths.publications,
    area: "public",
    titleKey: "public.page.publications.title",
    descriptionKey: "public.page.publications.description",
  },
  {
    id: "setup",
    path: routePaths.experimentalSetup,
    area: "public",
    titleKey: "setup.title",
    descriptionKey: "setup.description",
  },
  {
    id: "news",
    path: routePaths.news,
    area: "public",
    titleKey: "public.page.news.title",
    descriptionKey: "public.page.news.description",
  },
  {
    id: "contact",
    path: routePaths.contact,
    area: "public",
    titleKey: "public.page.contact.title",
    descriptionKey: "public.page.contact.description",
  },
] as const satisfies readonly PageDefinition[];

export const WORKSPACE_PAGES = [
  {
    id: "dashboard",
    path: routePaths.workspaceDashboard,
    area: "workspace",
    titleKey: "workspace.page.dashboard.title",
    descriptionKey: "workspace.page.dashboard.description",
  },
  {
    id: "software",
    path: routePaths.workspaceSoftware,
    area: "workspace",
    titleKey: "workspace.page.software.title",
    descriptionKey: "workspace.page.software.description",
  },
  {
    id: "academy",
    path: routePaths.workspaceAcademy,
    area: "workspace",
    titleKey: "workspace.page.academy.title",
    descriptionKey: "workspace.page.academy.description",
  },
  {
    id: "interactiveLab",
    path: routePaths.workspaceInteractiveLab,
    area: "workspace",
    titleKey: "workspace.page.interactiveLab.title",
    descriptionKey: "workspace.page.interactiveLab.description",
  },
  {
    id: "video",
    path: routePaths.workspaceVideos,
    area: "workspace",
    titleKey: "workspace.page.video.title",
    descriptionKey: "workspace.page.video.description",
  },
  {
    id: "equipment",
    path: routePaths.workspaceEquipment,
    area: "workspace",
    titleKey: "workspace.page.equipment.title",
    descriptionKey: "workspace.page.equipment.description",
  },
  {
    id: "resources",
    path: routePaths.workspaceResources,
    area: "workspace",
    titleKey: "workspace.page.resources.title",
    descriptionKey: "workspace.page.resources.description",
  },
  {
    id: "workstations",
    path: routePaths.workspaceWorkstations,
    area: "workspace",
    titleKey: "workspace.page.workstations.title",
    descriptionKey: "workspace.page.workstations.description",
  },
  {
    id: "announcements",
    path: routePaths.workspaceAnnouncements,
    area: "workspace",
    titleKey: "workspace.page.announcements.title",
    descriptionKey: "workspace.page.announcements.description",
  },
  {
    id: "administration",
    path: routePaths.workspaceAdministration,
    area: "workspace",
    titleKey: "workspace.page.administration.title",
    descriptionKey: "workspace.page.administration.description",
  },
  {
    id: "alumni",
    path: routePaths.workspaceAlumni,
    area: "workspace",
    titleKey: "workspace.page.alumni.title",
    descriptionKey: "workspace.page.alumni.description",
  },
  {
    id: "storage",
    path: routePaths.workspaceStorage,
    area: "workspace",
    titleKey: "workspace.page.storage.title",
    descriptionKey: "workspace.page.storage.description",
  },
  {
    id: "members",
    path: routePaths.workspaceMembers,
    area: "workspace",
    titleKey: "workspace.page.members.title",
    descriptionKey: "workspace.page.members.description",
  },
  {
    id: "graduation",
    path: routePaths.workspaceGraduation,
    area: "workspace",
    titleKey: "workspace.page.graduation.title",
    descriptionKey: "workspace.page.graduation.description",
  },
  {
    id: "alumniRestore",
    path: routePaths.workspaceAlumniRestore,
    area: "workspace",
    titleKey: "workspace.page.alumniRestore.title",
    descriptionKey: "workspace.page.alumniRestore.description",
  },
  {
    id: "settings",
    path: routePaths.workspaceSettings,
    area: "workspace",
    titleKey: "workspace.page.settings.title",
    descriptionKey: "workspace.page.settings.description",
  },
] as const satisfies readonly PageDefinition[];

export type PublicPageId = (typeof PUBLIC_PAGES)[number]["id"];
export type WorkspacePageId = (typeof WORKSPACE_PAGES)[number]["id"];

export const PAGE_DEFINITIONS = [...PUBLIC_PAGES, ...WORKSPACE_PAGES] as const;

/** Sign-in screens: titled pages, but not listed in navigation or site search. */
export const AUTH_PAGES = [
  {
    id: "login",
    path: routePaths.login,
    area: "public",
    titleKey: "public.page.login.title",
    descriptionKey: "public.page.login.description",
  },
  {
    id: "noAccess",
    path: routePaths.noAccess,
    area: "public",
    titleKey: "public.page.noAccess.title",
    descriptionKey: "public.page.noAccess.description",
  },
] as const satisfies readonly PageDefinition[];

export const PUBLIC_NAV_GROUPS = [
  {
    id: "qel",
    labelKey: "navigation.publicGroup",
    pages: PUBLIC_PAGES.filter((page) =>
      ["about", "pi", "people"].includes(page.id),
    ).map((page) =>
      page.id === "pi" ? { ...page, path: routePaths.professor } : page,
    ),
  },
  {
    id: "research",
    labelKey: "navigation.researchGroup",
    pages: PUBLIC_PAGES.filter((page) =>
      ["research", "setup", "publications"].includes(page.id),
    ),
  },
  {
    id: "community",
    labelKey: "navigation.communityGroup",
    pages: PUBLIC_PAGES.filter((page) => ["news", "contact"].includes(page.id)),
  },
] as const satisfies readonly {
  id: string;
  labelKey: TranslationKey;
  pages: readonly PageDefinition[];
}[];

export const WORKSPACE_NAV_GROUPS = [
  {
    id: "learning",
    labelKey: "navigation.workspaceLearning",
    pages: WORKSPACE_PAGES.filter((page) =>
      ["academy", "interactiveLab", "video"].includes(page.id),
    ),
  },
  {
    id: "resources",
    labelKey: "navigation.workspaceResources",
    pages: WORKSPACE_PAGES.filter((page) =>
      ["software", "equipment", "resources", "workstations"].includes(page.id),
    ),
  },
  {
    id: "community",
    labelKey: "navigation.workspaceCommunity",
    pages: WORKSPACE_PAGES.filter((page) =>
      ["announcements", "administration", "settings"].includes(page.id),
    ),
  },
] as const satisfies readonly {
  id: string;
  labelKey: TranslationKey;
  pages: readonly PageDefinition[];
}[];

function normalizePath(pathname: string) {
  return pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
}

export function getPageDefinition(pathname: string) {
  const path = normalizePath(pathname);
  const normalized =
    path === routePaths.professor
      ? routePaths.pi
      : path === routePaths.highlights
        ? routePaths.publications
        : path;
  return (
    PAGE_DEFINITIONS.find((page) => page.path === normalized) ??
    AUTH_PAGES.find((page) => page.path === normalized) ??
    (normalized.startsWith(`${routePaths.news}/`) &&
    normalized.slice(routePaths.news.length + 1).length > 0 &&
    !normalized.slice(routePaths.news.length + 1).includes("/")
      ? PUBLIC_PAGES.find((page) => page.id === "news")
      : undefined)
  );
}
