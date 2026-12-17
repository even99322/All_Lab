import { Link } from "react-router-dom";
import { useI18n } from "../i18n/useI18n";
import { routePaths } from "../routes/routeDefinitions";

export function Brand({ className = "" }: { className?: string }) {
  const { t } = useI18n();
  return (
    <Link
      aria-label={t("common.brandHomeLabel")}
      className={`brand ${className}`.trim()}
      to={routePaths.home}
    >
      <svg
        aria-hidden="true"
        focusable="false"
        className="brand-mark"
        viewBox="0 0 48 48"
      >
        <path
          fill="currentColor"
          d="M24 7h-5C12.4 7 7 12.4 7 19v10h8V19c0-2.2 1.8-4 4-4h5V7Zm0 34h5c6.6 0 12-5.4 12-12V19h-8v10c0 2.2-1.8 4-4 4h-5v8Zm0-23.5 6.5 6.5-6.5 6.5-6.5-6.5 6.5-6.5Z"
        />
      </svg>
      <span>QEL</span>
    </Link>
  );
}
