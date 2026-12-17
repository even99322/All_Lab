import { useState } from "react";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { useTheme } from "../../theme/useTheme";
import { usePageMotion } from "../../motion/usePageMotion";
import { routePaths } from "../../routes/routeDefinitions";
import { contactCopy, contactDetails } from "./contactCopy";
import "./contact.css";
import { QelResearchArtwork } from "../../components/science/QelResearchArtwork";

const opportunities = [
  "postdoc",
  "doctoral",
  "master",
  "undergraduate",
] as const;
export function ContactPage() {
  const motionRef = usePageMotion("contact-opportunities-final");
  const { locale, t } = useI18n();
  const { resolvedAppearance } = useTheme();
  const c = contactCopy[locale];
  const [copyStatus, setCopyStatus] = useState<"idle" | "copied" | "failed">(
    "idle",
  );
  const copyEmail = async () => {
    try {
      if (!navigator.clipboard?.writeText)
        throw new Error("Clipboard unavailable");
      await navigator.clipboard.writeText(contactDetails.email);
      setCopyStatus("copied");
    } catch {
      setCopyStatus("failed");
    }
  };
  return (
    <main className="qel-contact-opportunities" ref={motionRef}>
      <div className="page-main">
        <Breadcrumb
          label={t("navigation.breadcrumbLabel")}
          items={[
            { label: t("public.page.home.title"), href: routePaths.home },
            { label: c.title },
          ]}
          renderLink={(href, children) => <Link to={href}>{children}</Link>}
        />
        <header className="contact-editorial-hero">
          <div className="contact-wave-background" aria-hidden="true">
            <svg viewBox="0 0 1200 440" preserveAspectRatio="none">
              <path
                d="M-50 290C150 90 280 440 480 225S810 90 1250 255M-50 310C150 110 280 460 480 245S810 110 1250 275M-50 330C150 130 280 480 480 265S810 130 1250 295"
                fill="none"
                stroke="currentColor"
              />
            </svg>
          </div>
          <div className="contact-hero-copy">
            <p className="contact-identity" data-reveal>
              {c.identity}
            </p>
            <h1 data-reveal>
              <span>{c.headlineFirst}</span> <span>{c.headlineSecond}</span>
            </h1>
            <p className="contact-hero-subtitle" data-reveal>
              {c.subtitle}
            </p>
            <p className="contact-hero-intro" data-reveal>
              {c.intro}
            </p>
            <a
              className="contact-primary-action"
              href={contactDetails.mailto}
              data-reveal
            >
              {c.contact}
              <Icon name="arrow" />
            </a>
          </div>
          <figure className="contact-hero-visual" data-reveal>
            <QelResearchArtwork
              label={c.illustration}
              description={c.illustrationDescription}
            />
            <figcaption>{c.illustrationNote}</figcaption>
          </figure>
        </header>
        <section
          className="contact-opportunity-section"
          aria-labelledby="opportunities-title"
        >
          <div className="contact-section-intro">
            <h2 id="opportunities-title" data-reveal>
              {c.opportunities}
            </h2>
            <p data-reveal>{c.opportunitiesNote}</p>
          </div>
          <ul className="contact-opportunity-labels">
            {opportunities.map((kind) => (
              <li key={kind} data-reveal>
                {c[kind]}
              </li>
            ))}
          </ul>
        </section>
        <section
          className="contact-pi-section"
          aria-labelledby="contact-pi-title"
        >
          <div className="contact-pi-identity" data-reveal>
            <img
              src={`/people/professor-portrait-${resolvedAppearance}.png`}
              alt={c.professor}
              width="88"
              height="88"
              loading="lazy"
            />
            <div>
              <h2 id="contact-pi-title">{c.professor}</h2>
              <p>
                {c.department}
                <br />
                {c.university}
              </p>
            </div>
          </div>
          <div className="contact-pi-action" data-reveal>
            <p>{c.piNote}</p>
            <a
              className="contact-pi-email"
              href={`mailto:${contactDetails.email}`}
            >
              {contactDetails.email}
            </a>
            <a className="contact-primary-action" href={contactDetails.mailto}>
              {c.contact}
              <Icon name="arrow" />
            </a>
          </div>
        </section>
        <section
          className="contact-location-section"
          aria-labelledby="contact-location-title"
          id="contact-methods"
        >
          <h2 id="contact-location-title" data-reveal>
            {c.locationTitle}
          </h2>
          <div className="contact-location-columns">
            <div data-reveal>
              <h3>{c.direct}</h3>
              <div className="contact-email-row">
                <a
                  className="contact-directory-email"
                  href={`mailto:${contactDetails.email}`}
                >
                  {contactDetails.email}
                </a>
                <button
                  className="contact-copy-action"
                  type="button"
                  onClick={copyEmail}
                  aria-label={c.copy}
                  title={copyStatus === "copied" ? c.copied : c.copy}
                  data-copy-state={copyStatus}
                >
                  <Icon name={copyStatus === "copied" ? "check" : "copy"} />
                </button>
              </div>
              <p
                className={
                  copyStatus === "failed" ? "contact-copy-status" : "sr-only"
                }
                role="status"
                aria-live="polite"
              >
                {copyStatus === "copied"
                  ? c.copied
                  : copyStatus === "failed"
                    ? c.copyFailed
                    : ""}
              </p>
              <dl className="contact-secondary-details">
                <div>
                  <dt>{c.officePhone}</dt>
                  <dd>
                    <a href="tel:+88652720411;ext=66327">
                      +886-5-2720411 <span>{c.extension} 66327</span>
                    </a>
                  </dd>
                </div>
                <div>
                  <dt>{c.labPhone}</dt>
                  <dd>
                    <a href="tel:+88652720411;ext=61340">
                      +886-5-2720411 <span>{c.extension} 61340</span>
                    </a>
                    <a href="tel:+88652720411;ext=61341">
                      +886-5-2720411 <span>{c.extension} 61341</span>
                    </a>
                  </dd>
                </div>
                <div>
                  <dt>{c.fax}</dt>
                  <dd>
                    <a href="tel:+88652720587">05-2720587</a>
                  </dd>
                </div>
              </dl>
            </div>
            <div data-reveal>
              <h3>{c.location}</h3>
              <p className="contact-location-university">
                {c.university}
                <br />
                {c.department}
              </p>
              <dl className="contact-room-details">
                <div>
                  <dt>{c.office}</dt>
                  <dd>{c.officeValue}</dd>
                </div>
                <div>
                  <dt>{c.lab}</dt>
                  <dd>{c.labValue}</dd>
                </div>
                <div>
                  <dt>{c.address}</dt>
                  <dd>
                    <address>{c.addressValue}</address>
                  </dd>
                </div>
              </dl>
              <a
                className="contact-map-link"
                href={contactDetails.maps}
                target="_blank"
                rel="noopener noreferrer"
              >
                <Icon name="school" />
                {c.map}
                <span aria-hidden="true">↗</span>
              </a>
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
