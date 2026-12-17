import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import "./hfss-software-access.css";
export const HFSS_STUDENT_URL =
  "https://www.ansys.com/academic/students/ansys-electronics-desktop-student";
export function HfssSoftwareAccess() {
  const { t } = useI18n();
  return (
    <section
      className="hfss-access"
      aria-labelledby="hfss-access-title"
      data-testid="hfss-software-access"
    >
      <header className="hfss-access-heading">
        <div>
          <p className="hfss-eyebrow">{t("hfssAccess.accessEyebrow")}</p>
          <h2 id="hfss-access-title">{t("hfssAccess.accessTitle")}</h2>
        </div>
        <span className="hfss-access-mark">
          <Icon name="spark" /> HFSS
        </span>
      </header>
      <div className="hfss-access-options">
        <article className="hfss-access-option">
          <div className="hfss-access-option-top">
            <span className="hfss-option-icon">
              <Icon name="equipment" />
            </span>
            <span className="hfss-tag">{t("hfssAccess.labVersion")}</span>
          </div>
          <h3>{t("hfssAccess.labTitle")}</h3>
          <p>{t("hfssAccess.labDescription")}</p>
          <div className="hfss-access-method">
            <Icon name="people" />
            <span>{t("hfssAccess.labMethod")}</span>
          </div>
          <p className="hfss-license-note">{t("hfssAccess.licenseNote")}</p>
        </article>
        <article className="hfss-access-option hfss-access-option--student">
          <div className="hfss-access-option-top">
            <span className="hfss-option-icon">
              <Icon name="school" />
            </span>
            <span className="hfss-tag">{t("hfssAccess.studentVersion")}</span>
          </div>
          <h3>{t("hfssAccess.studentTitle")}</h3>
          <p>{t("hfssAccess.studentDescription")}</p>
          <a
            className="hfss-student-link"
            href={HFSS_STUDENT_URL}
            target="_blank"
            rel="noopener noreferrer"
          >
            <span>{t("hfssAccess.studentLink")}</span>
            <span aria-hidden="true">↗</span>
            <span className="hfss-sr-only">{t("softwarePage.newWindow")}</span>
          </a>
          <p className="hfss-license-note">{t("hfssAccess.educationalUse")}</p>
        </article>
      </div>
      <aside className="hfss-disclaimer" aria-labelledby="hfss-notice-title">
        <svg
          aria-hidden="true"
          viewBox="0 0 24 24"
          className="qel-icon"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
        >
          <circle cx="12" cy="12" r="9" />
          <path d="M12 11v6m0-10v1" />
        </svg>
        <div>
          <h3 id="hfss-notice-title">{t("hfssAccess.noticeTitle")}</h3>
          <p>{t("hfssAccess.disclaimer")}</p>
        </div>
      </aside>
    </section>
  );
}
