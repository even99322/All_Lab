import type { ContentRecord, ImageReference, LocaleText } from "./content";
export type PersonProfile = {
  name: LocaleText;
  secondaryName?: LocaleText;
  /** Explicitly supplied romanization only; never derive from Chinese names. */
  romanizedName?: string;
  alumniCohort?: number;
  portraitPosition?: { x: number; y: number };
  role: LocaleText;
  /** Alumni card: short personal tag set by the shared alumni account. */
  alumniTag?: LocaleText;
  biography?: LocaleText;
  affiliation?: LocaleText;
  career?: readonly { period: LocaleText; description: LocaleText }[];
  contact?: {
    email: string;
    office: LocaleText;
    laboratory: LocaleText;
    officePhone: string;
    labPhone: string;
  };
  researchInterests?: readonly LocaleText[];
  joinedYear?: number;
  graduatedYear?: number;
  portrait?: ImageReference;
  portraitVariants?: Partial<Record<"light" | "dark", ImageReference>>;
  degree?: LocaleText;
  other?: readonly MemberOtherItem[];
  otherDetails?: readonly LocaleText[];
  links?: readonly {
    label: LocaleText;
    href: string;
    platform?: MemberLinkPlatform;
  }[];
};
export type MemberLinkPlatform =
  | "github"
  | "website"
  | "linkedin"
  | "google-scholar"
  | "orcid"
  | "game"
  | "custom";
export type MemberOtherItem = {
  label: LocaleText;
  platform: MemberLinkPlatform;
  /** Absent for an explicitly requested icon awaiting its real destination. */
  href?: string;
};
export type PeopleGroup =
  | "principal-investigator"
  | "postdoc"
  | "phd-student"
  | "master-student"
  | "undergraduate"
  | "alumni";
export type PersonRecord = ContentRecord<PersonProfile> & {
  group: PeopleGroup;
};
