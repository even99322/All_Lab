import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
/** Keep route links from silently discarding an unsaved article. Native unload is separate. */
export function useUnsavedLinks(dirty: boolean) {
  const [pending, setPending] = useState(""),
    navigate = useNavigate();
  useEffect(() => {
    if (!dirty) return;
    const onClick = (event: MouseEvent) => {
      const anchor = (event.target as Element | null)?.closest?.("a[href]");
      if (
        !(anchor instanceof HTMLAnchorElement) ||
        anchor.target === "_blank" ||
        anchor.hasAttribute("download") ||
        event.button !== 0 ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey
      )
        return;
      const url = new URL(anchor.href);
      if (!["http:", "https:"].includes(url.protocol)) return;
      if (
        url.origin === location.origin &&
        url.pathname === location.pathname &&
        url.search === location.search
      )
        return;
      event.preventDefault();
      event.stopPropagation();
      setPending(url.href);
    };
    const unload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    document.addEventListener("click", onClick, true);
    window.addEventListener("beforeunload", unload);
    return () => {
      document.removeEventListener("click", onClick, true);
      window.removeEventListener("beforeunload", unload);
    };
  }, [dirty]);
  const cancel = useCallback(() => setPending(""), []);
  const leave = () => {
    const url = new URL(pending);
    setPending("");
    if (url.origin === location.origin)
      navigate(url.pathname + url.search + url.hash);
    else location.assign(url.href);
  };
  return { pending, cancel, leave };
}
