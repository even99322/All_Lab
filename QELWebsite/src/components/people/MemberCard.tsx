import { Link } from "react-router-dom";
import type { PersonRecord } from "../../content/schema/people";
import { useI18n } from "../../i18n/useI18n";
import { Card } from "../primitives/Card";
import { Icon } from "../primitives/Icon";
import { MediaSlot } from "../media/MediaSlot";
import { Badge } from "../primitives/Badge";
import {
  contentStateKeys,
  contentStateVariant,
} from "../research/contentStatus";
import { getSafeHttpsUrl } from "../../content/externalLinks";

type MemberCardProps = {
  record: PersonRecord;
  profileHref?: string;
};

export function MemberCard({ record, profileHref }: MemberCardProps) {
  const { locale, t } = useI18n();
  const profile = record.content[locale];
  const isPrincipal = record.group === "principal-investigator";
  const media = {
    id: isPrincipal ? "professor-portrait" : "member-portrait",
    ratio: "portrait",
    image: profile.portrait,
  } as const;
  const links = (profile.links ?? [])
    .map((item) => ({
      label: item.label[locale],
      href: getSafeHttpsUrl(item.href),
    }))
    .filter((item): item is { label: string; href: string } =>
      Boolean(item.href),
    );

  return (
    <Card className="member-card" padding="compact">
      <MediaSlot spec={media} label={t("peoplePage.portrait")} />
      <div className="member-card__body">
        <div className="member-card__meta">
          <Badge variant={contentStateVariant(record.state)}>
            {t(contentStateKeys[record.state])}
          </Badge>
          {profile.joinedYear && (
            <span>
              {t("peoplePage.joinedYear", { year: profile.joinedYear })}
            </span>
          )}
          {profile.graduatedYear && (
            <span>
              {t("peoplePage.graduatedYear", { year: profile.graduatedYear })}
            </span>
          )}
        </div>
        <h3>{profile.name[locale]}</h3>
        <p className="member-card__role">{profile.role[locale]}</p>
        {profile.biography && <p>{profile.biography[locale]}</p>}
        {profile.researchInterests?.length ? (
          <div
            className="member-card__interests"
            aria-label={t("peoplePage.interestsLabel")}
          >
            {profile.researchInterests.map((interest) => (
              <span key={interest.en}>{interest[locale]}</span>
            ))}
          </div>
        ) : null}
        <div className="member-card__links">
          {profileHref && (
            <Link className="editorial-text-link" to={profileHref}>
              {t("peoplePage.viewProfile")} <Icon name="arrow" />
            </Link>
          )}
          {links.map((item) => (
            <a
              className="editorial-text-link"
              href={item.href}
              key={item.href}
              rel="noreferrer"
              target="_blank"
            >
              {item.label} <Icon name="arrow" />
            </a>
          ))}
        </div>
      </div>
    </Card>
  );
}
