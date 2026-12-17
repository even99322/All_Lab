import { useCallback, useEffect, useMemo, useState } from "react";
import { newsArticles } from "../../content/placeholders/news";
import { selectDisplayableContent } from "../../content/visibility";
import type { NewsArticle } from "../../content/schema/news";
import { announcementArticle } from "./model";
import { announcementRepository, subscribeAnnouncements } from "./repository";
/** Approved, visible and valid display date. Dates are NOT scheduling gates. */
export function eligiblePublicNews(rows: readonly NewsArticle[]) {
  return selectDisplayableContent(rows, false)
    .filter((row) => Number.isFinite(Date.parse(row.publishedAt)))
    .sort((a, b) => Date.parse(b.publishedAt) - Date.parse(a.publishedAt));
}
/** Public feed ONLY. Workspace records are never read by guest routes or metadata. */
export function usePublishedNews(active = true) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<{
    local: readonly NewsArticle[];
    loading: boolean;
    error: boolean;
  }>({ local: [], loading: active, error: false });
  const retry = useCallback(() => {
    setState((s) => ({ ...s, loading: true, error: false }));
    setAttempt((n) => n + 1);
  }, []);
  useEffect(() => {
    if (!active) return;
    let alive = true,
      generation = 0;
    const refresh = () => {
      const current = ++generation;
      // Let repository report unavailable storage as Error, never as successful Empty.
      announcementRepository
        .read("public")
        .then((s) => {
          if (alive && generation === current)
            setState({
              local: s.items.map(announcementArticle),
              loading: false,
              error: false,
            });
        })
        .catch(() => {
          if (alive && generation === current)
            setState({ local: [], loading: false, error: true });
        });
    };
    const unsubscribe = subscribeAnnouncements(refresh);
    refresh();
    return () => {
      alive = false;
      generation++;
      unsubscribe();
    };
  }, [active, attempt]);
  const records = useMemo(
    () => eligiblePublicNews([...newsArticles, ...state.local]),
    [state.local],
  );
  const localIds = useMemo(
    () => new Set(state.local.map((row) => row.id)),
    [state.local],
  );
  const status = state.loading
    ? "loading"
    : state.error
      ? "error"
      : records.length === 0
        ? "empty"
        : "populated";
  return {
    records,
    localIds,
    loading: state.loading,
    error: state.error,
    status,
    retry,
  };
}
