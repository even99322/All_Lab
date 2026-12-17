import { useEffect, useId, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { signOut, useSession } from "../features/auth/session";
import { Icon } from "../components/primitives/Icon";
import { useI18n } from "../i18n/useI18n";
import { routePaths } from "../routes/routeDefinitions";

/** Workspace account menu: lab account session from the NAS website gateway. */
export function AccountMenu() {
  const { t } = useI18n();
  const session = useSession();
  const navigate = useNavigate();
  const signedIn = session.status === "signed-in";
  const [open, setOpen] = useState(false);
  const id = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    };
    const onPointer = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
    };
  }, [open]);

  return (
    <div className="account-menu" ref={rootRef}>
      <button
        ref={buttonRef}
        type="button"
        className="account-placeholder"
        aria-label={t("common.accountMenu")}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
      >
        <Icon name="user" />
      </button>
      <div id={id} className="account-menu__panel" hidden={!open}>
        <p className="account-menu__status">
          {signedIn
            ? session.user.display_name || session.user.username
            : t("common.signedOutPreview")}
        </p>
        {!signedIn && (
          <Link to={routePaths.login} onClick={() => setOpen(false)}>
            {t("common.signIn")}
          </Link>
        )}
        <Link to={routePaths.workspaceSettings} onClick={() => setOpen(false)}>
          {t("workspace.page.settings.title")}
        </Link>
        <button
          type="button"
          disabled={!signedIn}
          title={signedIn ? undefined : t("common.signOutUnavailable")}
          onClick={async () => {
            setOpen(false);
            await signOut();
            navigate(routePaths.home ?? "/");
          }}
        >
          {t("common.signOut")}
        </button>
      </div>
    </div>
  );
}
