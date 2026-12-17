import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon } from "../../components/primitives/Icon";
import { principalInvestigator } from "../../content/professor";
import { siteContent } from "../../content/siteContent";
import { getSafeHttpsUrl } from "../../content/externalLinks";
import { useI18n } from "../../i18n/useI18n";
import { useProfessorHeroMotion } from "../../motion/useProfessorHeroMotion";
import { useTheme } from "../../theme/useTheme";
import { routePaths } from "../../routes/routeDefinitions";

/** /pi and /professor intentionally render this same verified person. */
export function PIPage() {
  const motionRef = useProfessorHeroMotion();
  const { locale, t } = useI18n();
  const { resolvedAppearance } = useTheme();
  const profile = principalInvestigator.content[locale],
    contact = profile.contact!;
  const facts = [
    [t("peoplePage.office"), contact.office[locale]],
    [t("peoplePage.laboratory"), contact.laboratory[locale]],
    [t("peoplePage.officePhone"), contact.officePhone],
    [t("peoplePage.labPhone"), contact.labPhone],
  ];
  return (
    <main
      className="editorial-page professor-page"
      ref={motionRef}
      data-person-id={principalInvestigator.id}
    >
      <div className="page-main personnel-width">
        <Breadcrumb
          items={[
            { label: t("public.page.home.title"), href: routePaths.home },
            { label: t("public.page.pi.title") },
          ]}
          label={t("navigation.breadcrumbLabel")}
          renderLink={(href, children) => <Link to={href}>{children}</Link>}
        />
        <section className="professor-hero" aria-labelledby="professor-name">
          <div className="professor-portrait" data-hero-fade>
            <img
              src={`/people/professor-portrait-${resolvedAppearance}.png`}
              alt={t("peoplePage.professorPortraitAlt")}
              width={1254}
              height={1254}
              fetchPriority="high"
            />
          </div>
          <div className="professor-identity" data-hero-fade>
            <h1 id="professor-name">{profile.name[locale]}</h1>
            <p className="professor-role">
              {t("peoplePage.principalInvestigatorRole")}
            </p>
            {locale === "zh-TW" && (
              <p className="professor-roman-name">{siteContent().pi.enName}</p>
            )}
          </div>
        </section>
        <div className="professor-biography-grid">
          <div className="professor-profile-copy">
            <section aria-labelledby="professor-about">
              <p className="eyebrow">{t("peoplePage.profileAbout")}</p>
              <h2 id="professor-about">{t("peoplePage.biography")}</h2>
              <p className="professor-affiliation">
                <span>{profile.role[locale]}</span> ·{" "}
                {profile.affiliation![locale]}
              </p>
              <p className="professor-biography">
                {profile.biography![locale]}
              </p>
            </section>
            <section aria-labelledby="professor-career">
              <p className="eyebrow">ACADEMIC BACKGROUND</p>
              <h2 id="professor-career">
                {t("peoplePage.educationExperience")}
              </h2>
              <ol className="professor-career">
                {profile.career!.map((item) => (
                  <li key={item.period.en}>
                    <span>{item.period[locale]}</span>
                    <p>{item.description[locale]}</p>
                  </li>
                ))}
              </ol>
            </section>
          </div>
          <div className="professor-research-column">
            <figure className="professor-research-image">
              <img
                src="/people/professor-research.png"
                alt={t("peoplePage.professorResearchAlt")}
                width={1280}
                height={1338}
                decoding="async"
              />
            </figure>
            <section
              className="professor-research-details"
              aria-labelledby="professor-interests-title"
            >
              <h3 id="professor-interests-title">
                {t("peoplePage.researchInterests")}
              </h3>
              <ul className="professor-interests">
                {profile.researchInterests!.map((interest) => (
                  <li key={interest.en}>{interest[locale]}</li>
                ))}
              </ul>
              <div className="professor-academic-links">
                {profile.links!.map((link) => {
                  const href = getSafeHttpsUrl(link.href);
                  return href ? (
                    <a
                      className="editorial-text-link"
                      href={href}
                      key={href}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {link.label[locale]} <span aria-hidden="true">↗</span>
                    </a>
                  ) : null;
                })}
              </div>
            </section>
          </div>
        </div>
        <section
          className="professor-contact"
          aria-labelledby="professor-contact-title"
        >
          <div>
            <p className="eyebrow">CONTACT</p>
            <h2 id="professor-contact-title">{t("peoplePage.contact")}</h2>
            <a className="professor-email" href={"mailto:" + contact.email}>
              {contact.email} <Icon name="arrow" />
            </a>
          </div>
          <dl>
            {facts.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </section>
        <div className="personnel-next">
          <Link className="editorial-text-link" to={routePaths.people}>
            {t("public.page.people.title")} <Icon name="arrow" />
          </Link>
        </div>
      </div>
    </main>
  );
}
