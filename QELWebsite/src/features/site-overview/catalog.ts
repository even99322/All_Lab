import type { IconName } from "../../components/primitives/Icon";
import type { TranslationKey } from "../../i18n/resources";
import { routePaths } from "../../routes/routeDefinitions";
import { principalInvestigator } from "../../content/professor";
import { peopleRecords } from "../../content/placeholders/people";
import { selectDisplayableContent } from "../../content/visibility";
import { softwareResources } from "../software-center/catalog";
import { publicResourceUrl } from "../software-center/resources";
import { videoCatalog } from "../video-library/catalog";
import { displayableVideos } from "../video-library/filtering";

export type OverviewEntry = {
  id: string;
  path: string;
  icon: IconName;
  titleKey: TranslationKey;
  descriptionKey: TranslationKey;
};
export const overviewEntries: readonly OverviewEntry[] = [
  {
    id: "equipment",
    path: routePaths.workspaceEquipment,
    icon: "equipment",
    titleKey: "workspace.page.equipment.title",
    descriptionKey: "overview.equipmentBody",
  },
  {
    id: "interactive",
    path: routePaths.workspaceInteractiveLab,
    icon: "research",
    titleKey: "workspace.page.interactiveLab.title",
    descriptionKey: "overview.interactiveBody",
  },
  {
    id: "videos",
    path: routePaths.workspaceVideos,
    icon: "video",
    titleKey: "workspace.page.video.title",
    descriptionKey: "overview.videosBody",
  },
  {
    id: "software",
    path: routePaths.workspaceSoftware,
    icon: "code",
    titleKey: "workspace.page.software.title",
    descriptionKey: "overview.softwareBody",
  },
];
export const trainerEntrances = [
  {
    id: "dc",
    title: "GS200",
    path: routePaths.workspaceEquipment + "?instrument=dc",
  },
  {
    id: "vna",
    title: "ZNA",
    path: routePaths.workspaceEquipment + "?instrument=vna",
  },
  {
    id: "quantum",
    title: "SHFQC",
    path: routePaths.workspaceEquipment + "?instrument=quantum",
  },
] as const;
export const existingGuides = softwareResources.flatMap((resource) =>
  resource.pdfGuides.flatMap((guide) => {
    const href =
      guide.audience === "public"
        ? publicResourceUrl(guide, resource.status)
        : null;
    return href?.startsWith("/software-guides/")
      ? [{ id: guide.id, resource, guide, href }]
      : [];
  }),
);
const publicPeople = selectDisplayableContent(peopleRecords, false);
export const overviewCounts = {
  software: softwareResources.length,
  videos: displayableVideos(videoCatalog).length,
  guides: existingGuides.length,
  currentMembers: publicPeople.filter(
    (p) => p.group !== "alumni" && p.group !== "principal-investigator",
  ).length,
  alumni: publicPeople.filter((p) => p.group === "alumni").length,
};
export const professorProfile = principalInvestigator.content["zh-TW"];
