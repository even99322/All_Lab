import { Icon } from "../components/primitives/Icon";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { NavLink } from "react-router-dom";
import { EmptyState } from "../components/feedback/EmptyState";
import { Input } from "../components/forms/Input";
import { useI18n } from "../i18n/useI18n";
import { PAGE_DEFINITIONS } from "../routes/routeDefinitions";

/**
 * Page search. On the public site only public pages are listed: the lab
 * workspace is reached only from its header entry or the account menu.
 */
export function GlobalSearch({ area }: { area?: "public" } = {}) {
  const { locale, t, tPlural } = useI18n();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const rootRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const id = useId();
  const inputId = id + "-input";
  const resultsId = id + "-results";
  const hintId = id + "-hint";
  const normalizedQuery = query.trim().toLocaleLowerCase(locale);
  const results = useMemo(() => {
    if (!normalizedQuery) return [];
    return PAGE_DEFINITIONS.filter((page) => {
      if (area === "public" && page.area !== "public") return false;
      const searchableText = [
        t(page.titleKey),
        t(page.descriptionKey),
        page.path,
      ]
        .join(" ")
        .toLocaleLowerCase(locale);
      return searchableText.includes(normalizedQuery);
    });
  }, [area, locale, normalizedQuery, t]);

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  const closeSearch = () => {
    setOpen(false);
    setQuery("");
    triggerRef.current?.focus();
  };

  return (
    <div className="global-search" ref={rootRef}>
      <button
        aria-controls={id + "-panel"}
        aria-expanded={open}
        aria-label={t(
          open ? "navigation.searchClose" : "navigation.searchOpen",
        )}
        className="ui-icon-button global-search__trigger"
        onClick={() => setOpen((isOpen) => !isOpen)}
        ref={triggerRef}
        type="button"
      >
        <Icon name="search" />
      </button>
      <div
        aria-label={t("navigation.searchLabel")}
        className="global-search__panel"
        hidden={!open}
        id={id + "-panel"}
        role="search"
      >
        <label className="global-search__label" htmlFor={inputId}>
          {t("navigation.searchLabel")}
        </label>
        <Input
          aria-describedby={hintId}
          aria-controls={resultsId}
          autoComplete="off"
          id={inputId}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Escape") closeSearch();
          }}
          placeholder={t("navigation.searchPlaceholder")}
          ref={inputRef}
          type="search"
          value={query}
        />
        {query.length > 0 && (
          <button
            className="global-search__clear"
            onClick={() => {
              setQuery("");
              inputRef.current?.focus();
            }}
            type="button"
          >
            {t("navigation.searchClear")}
          </button>
        )}
        <p aria-live="polite" className="global-search__hint" id={hintId}>
          {normalizedQuery
            ? tPlural("resultCount", results.length)
            : t("navigation.searchHint")}
        </p>
        {normalizedQuery && results.length === 0 && (
          <EmptyState
            description={t("navigation.searchNoResultsDescription")}
            title={t("navigation.searchNoResultsTitle")}
          />
        )}
        <ul
          aria-label={t("navigation.searchResults")}
          className="global-search__results"
          id={resultsId}
        >
          {results.map((page) => (
            <li key={page.path}>
              <NavLink onClick={closeSearch} to={page.path}>
                <span>{t(page.titleKey)}</span>
                <Icon name="arrow" />
              </NavLink>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
