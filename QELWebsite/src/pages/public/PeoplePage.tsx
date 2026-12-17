import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon } from "../../components/primitives/Icon";
import { MemberFlipCard } from "../../components/people/MemberFlipCard";
import { AlumniWall } from "../../components/people/AlumniWall";
import { peopleRecords } from "../../content/placeholders/people";
import { namedPeople, reconcilePeople } from "../../content/peopleDirectory";
import { useI18n } from "../../i18n/useI18n";
import { usePageMotion } from "../../motion/usePageMotion";
import { useMemberGridEntrance } from "../../motion/useMemberGridEntrance";
import { routePaths } from "../../routes/routeDefinitions";
import { peopleDirectory } from "./peopleDirectory";

export function PeoplePage() {
  const motionRef = usePageMotion("people-directory-gallery3"),
    { locale, t } = useI18n();
  useMemberGridEntrance(motionRef);
  const title = t("public.page.people.title");
  const records = namedPeople(reconcilePeople(peopleRecords), locale);
  const sections = peopleDirectory
    .map((section) => ({
      ...section,
      members: records.filter((record) => record.group === section.group),
    }))
    .filter((section) => section.members.length > 0);
  return (
    <main className="editorial-page personnel-directory" ref={motionRef}>
      <div className="page-main personnel-width">
        <Breadcrumb
          items={[
            { label: t("public.page.home.title"), href: routePaths.home },
            { label: title },
          ]}
          label={t("navigation.breadcrumbLabel")}
          renderLink={(href, children) => <Link to={href}>{children}</Link>}
        />
        <section
          className="personnel-directory-hero"
          aria-labelledby="people-title"
        >
          <div data-reveal>
            <h1 id="people-title">{title}</h1>
          </div>
          <div data-reveal>
            <p>{t("peoplePage.heroSummary")}</p>
            <Link className="editorial-text-link" to={routePaths.professor}>
              {t("peoplePage.professorLink")} <Icon name="arrow" />
            </Link>
          </div>
        </section>
        <nav
          className="personnel-category-nav"
          aria-label={t("peoplePage.groupNavigation")}
        >
          {sections.map((section) => (
            <a key={section.id} href={"#" + section.id}>
              {t(section.title)}{" "}
              <span aria-hidden="true">{section.members.length}</span>
            </a>
          ))}
        </nav>
        <p className="personnel-flip-instruction">
          {t("peoplePage.flipInstruction")}
        </p>
        <h2 className="personnel-members-heading">
          {t("peoplePage.currentMembers")}
        </h2>
        {sections.map((section) => {
          const { members } = section;
          return (
            <section
              className="personnel-section"
              id={section.id}
              key={section.id}
              aria-labelledby={section.id + "-title"}
            >
              <header data-reveal>
                {section.group === "alumni" ? (
                  <h2 id={section.id + "-title"}>{t(section.title)}</h2>
                ) : (
                  <h3 id={section.id + "-title"}>{t(section.title)}</h3>
                )}
                {locale === "zh-TW" && <span>{section.english}</span>}
              </header>
              {section.group === "alumni" ? (
                <AlumniWall members={members} />
              ) : (
                <div className="personnel-member-grid">
                  {members.map((record, index) => (
                    <MemberFlipCard
                      holographic
                      key={record.id}
                      record={record}
                      category={t(section.title)}
                      position={index + 1}
                    />
                  ))}
                </div>
              )}
            </section>
          );
        })}
      </div>
    </main>
  );
}
