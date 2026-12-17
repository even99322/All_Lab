import type {
  PublicationRecord,
  PublicationType,
} from "../../content/schema/publication";
import type { TranslationKey } from "../../i18n/resources";
import { useI18n } from "../../i18n/useI18n";
import { Card } from "../primitives/Card";
import { Icon } from "../primitives/Icon";
import { getPublicationUrl } from "./publicationFilters";

const typeKeys: Record<PublicationType, TranslationKey> = {
  journal: "publicationPage.typeJournal",
  conference: "publicationPage.typeConference",
  preprint: "publicationPage.typePreprint",
  thesis: "publicationPage.typeThesis",
  other: "publicationPage.typeOther",
};

type PublicationCardProps = { record: PublicationRecord };

export function PublicationCard({ record }: PublicationCardProps) {
  const { locale, t } = useI18n();
  const publication = record.content[locale];
  const href = getPublicationUrl(publication);

  return (
    <Card className="publication-card" padding="comfortable">
      <div className="publication-card__meta">
        <span>{t(typeKeys[publication.type])}</span>
        <span>{publication.year ?? t("publicationPage.yearUnknown")}</span>
      </div>
      <h3>{publication.title[locale]}</h3>
      <p className="publication-card__authors">
        <strong>{t("publicationPage.authorLabel")}:</strong>{" "}
        {publication.authors.join(", ")}
      </p>
      {publication.venue && (
        <p className="publication-card__venue">
          <strong>{t("publicationPage.venueLabel")}:</strong>{" "}
          {publication.venue}
        </p>
      )}
      {publication.doi && (
        <p className="publication-card__doi">
          <strong>{t("publicationPage.doiLabel")}:</strong> {publication.doi}
        </p>
      )}
      {publication.abstract && (
        <details className="publication-card__abstract">
          <summary>{t("publicationPage.abstractLabel")}</summary>
          <p>{publication.abstract[locale]}</p>
        </details>
      )}
      {href && (
        <a
          className="editorial-text-link publication-card__source"
          href={href}
          rel="noreferrer"
          target="_blank"
        >
          {t("publicationPage.readSource")} <Icon name="arrow" />
        </a>
      )}
    </Card>
  );
}
