import { EmptyState } from "../feedback/EmptyState";
import { Skeleton } from "../feedback/Skeleton";
import { Card } from "../primitives/Card";
import { Icon } from "../primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import type { PublicationRecord } from "../../content/schema/publication";
import type { PublicationFilters } from "./publicationFilters";
import { groupPublicationsByYear } from "./publicationFilters";
import { PublicationCard } from "./PublicationCard";

type PublicationResultsProps = {
  records: readonly PublicationRecord[];
  filters: PublicationFilters;
  loading?: boolean;
};

export function PublicationResults({
  records,
  filters,
  loading = false,
}: PublicationResultsProps) {
  const { locale, t, tPlural } = useI18n();
  const hasNarrowingFilter =
    Boolean(filters.query.trim()) ||
    filters.year !== "all" ||
    filters.type !== "all";

  if (loading) {
    return (
      <div
        aria-busy="true"
        aria-label={t("publicationPage.loading")}
        className="publication-loading"
        role="status"
      >
        {[0, 1, 2].map((item) => (
          <Card key={item} padding="comfortable">
            <Skeleton height="1.4rem" width="64%" />
            <Skeleton height="0.9rem" width="88%" />
            <Skeleton height="0.9rem" width="47%" />
          </Card>
        ))}
      </div>
    );
  }

  if (records.length === 0) {
    return (
      <EmptyState
        description={t(
          hasNarrowingFilter
            ? "publicationPage.filteredDescription"
            : "publicationPage.emptyDescription",
        )}
        icon={<Icon name="book" />}
        title={t(
          hasNarrowingFilter
            ? "publicationPage.filteredTitle"
            : "publicationPage.emptyTitle",
        )}
      />
    );
  }

  return (
    <div className="publication-results">
      <p
        aria-live="polite"
        className="publication-results__count"
        role="status"
      >
        {tPlural("resultCount", records.length)}
      </p>
      {groupPublicationsByYear(records, locale).map((group) => (
        <section
          aria-labelledby={`publication-year-${group.year ?? "unknown"}`}
          className="publication-year-group"
          key={group.year ?? "unknown"}
        >
          <h3 id={`publication-year-${group.year ?? "unknown"}`}>
            {group.year ?? t("publicationPage.yearUnknown")}
          </h3>
          <div className="publication-results__grid">
            {group.records.map((record) => (
              <PublicationCard key={record.id} record={record} />
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
