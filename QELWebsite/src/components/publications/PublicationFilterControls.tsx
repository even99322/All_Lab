import { Button } from "../primitives/Button";
import { FormField } from "../forms/FormField";
import { Input } from "../forms/Input";
import { Select } from "../forms/Select";
import { Icon } from "../primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import type { PublicationFilters as PublicationFiltersState } from "./publicationFilters";

type PublicationFiltersProps = {
  filters: PublicationFiltersState;
  years: readonly number[];
  onChange: (filters: PublicationFiltersState) => void;
  onReset: () => void;
};

export function PublicationFilters({
  filters,
  years,
  onChange,
  onReset,
}: PublicationFiltersProps) {
  const { t } = useI18n();
  const update = (key: keyof PublicationFiltersState, value: string) => {
    onChange({ ...filters, [key]: value });
  };
  const isDefault =
    !filters.query &&
    filters.year === "all" &&
    filters.type === "all" &&
    filters.sort === "year-desc";

  return (
    <form
      aria-label={t("publicationPage.filterHeading")}
      className="publication-filters"
      onSubmit={(event) => event.preventDefault()}
    >
      <div className="publication-filters__search ui-form-field">
        <label className="ui-form-field__label" htmlFor="publication-search">
          {t("publicationPage.search")}
        </label>
        <div className="publication-search-input">
          <Icon name="search" />
          <Input
            autoComplete="off"
            id="publication-search"
            onChange={(event) => update("query", event.currentTarget.value)}
            placeholder={t("publicationPage.searchPlaceholder")}
            type="search"
            value={filters.query}
          />
        </div>
      </div>
      <FormField id="publication-year" label={t("publicationPage.year")}>
        <Select
          onChange={(event) => update("year", event.currentTarget.value)}
          value={filters.year}
        >
          <option value="all">{t("publicationPage.allYears")}</option>
          {years.map((year) => (
            <option key={year} value={String(year)}>
              {year}
            </option>
          ))}
        </Select>
      </FormField>
      <FormField id="publication-type" label={t("publicationPage.type")}>
        <Select
          onChange={(event) => update("type", event.currentTarget.value)}
          value={filters.type}
        >
          <option value="all">{t("publicationPage.allTypes")}</option>
          <option value="journal">{t("publicationPage.typeJournal")}</option>
          <option value="conference">
            {t("publicationPage.typeConference")}
          </option>
          <option value="preprint">{t("publicationPage.typePreprint")}</option>
          <option value="thesis">{t("publicationPage.typeThesis")}</option>
          <option value="other">{t("publicationPage.typeOther")}</option>
        </Select>
      </FormField>
      <FormField id="publication-sort" label={t("publicationPage.sort")}>
        <Select
          onChange={(event) => update("sort", event.currentTarget.value)}
          value={filters.sort}
        >
          <option value="year-desc">{t("publicationPage.newest")}</option>
          <option value="year-asc">{t("publicationPage.oldest")}</option>
          <option value="title">{t("publicationPage.titleSort")}</option>
        </Select>
      </FormField>
      <Button
        className="publication-filters__reset"
        disabled={isDefault}
        onClick={onReset}
        type="button"
        variant="outline"
      >
        {t("publicationPage.reset")}
      </Button>
    </form>
  );
}
