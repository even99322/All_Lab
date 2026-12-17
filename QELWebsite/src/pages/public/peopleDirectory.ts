import type { PeopleGroup } from "../../content/schema/people";
import type { TranslationKey } from "../../i18n/resources";
/** Fixed category order. Render only groups with named, approved members. */
export const peopleDirectory: readonly {
  id: string;
  group: PeopleGroup;
  title: TranslationKey;
  english: string;
}[] = [
  {
    id: "postdoc",
    group: "postdoc",
    title: "peoplePage.postdocGroup",
    english: "Postdoc",
  },
  {
    id: "phd",
    group: "phd-student",
    title: "peoplePage.phdGroup",
    english: "PhD Students",
  },
  {
    id: "master",
    group: "master-student",
    title: "peoplePage.masterGroup",
    english: "Master’s Students",
  },
  {
    id: "undergraduate",
    group: "undergraduate",
    title: "peoplePage.undergraduateGroup",
    english: "Undergraduates",
  },
  {
    id: "alumni",
    group: "alumni",
    title: "peoplePage.alumniGroup",
    english: "Alumni",
  },
];
