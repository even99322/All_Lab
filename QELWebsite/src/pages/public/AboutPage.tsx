import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon } from "../../components/primitives/Icon";
import { EditorialHeading } from "../../components/content/EditorialHeading";
import { alumniMembers, currentMembers } from "../../content/members";
import type { PeopleGroup } from "../../content/schema/people";
import { useI18n } from "../../i18n/useI18n";
import { usePageMotion } from "../../motion/usePageMotion";
import { routePaths } from "../../routes/routeDefinitions";
import { professorProfile } from "../../features/site-overview/catalog";
import { researchTopics } from "../../features/research-topics/content";
import { researchLines } from "../../features/home-cinematic/homeCopy";
import "./about.css";

/**
 * About QEL = the lab itself (research directions, team, capabilities,
 * where to find us). The home page is the entrance and latest news; the
 * professor page holds the full biography. Only verified data is used:
 * research interests and contact from the professor profile, team numbers
 * counted from the member records, instruments from the apparatus page.
 */
const teamGroups: { group: PeopleGroup; zh: string; en: string }[] = [
  { group: "postdoc", zh: "博士後研究員", en: "Postdocs" },
  { group: "phd-student", zh: "博士生", en: "PhD students" },
  { group: "master-student", zh: "碩士生", en: "Master’s students" },
  { group: "undergraduate", zh: "大學部", en: "Undergraduates" },
  { group: "alumni", zh: "校友", en: "Alumni" },
];

const instruments = [
  { zh: "向量網路分析儀", en: "Vector network analyzer", model: "R&S ZNA" },
  {
    zh: "量子控制器",
    en: "Quantum controller",
    model: "Zurich Instruments SHFQC",
  },
  { zh: "直流電源", en: "DC sources", model: "YOKOGAWA GS200" },
  { zh: "頻譜分析儀", en: "Spectrum analyzer", model: "Keysight EXA" },
  {
    zh: "射頻訊號源",
    en: "RF signal generators",
    model: "R&S SGS100A · Keysight EXG",
  },
  { zh: "電磁鐵與 YIG 樣品台", en: "Electromagnet and YIG stage", model: "" },
];

export function AboutPage() {
  const motionRef = usePageMotion("about-integrated");
  const { locale, t } = useI18n();
  const zh = locale === "zh-TW";
  const copy = (en: string, tw: string) => (zh ? tw : en);
  const contact = professorProfile.contact;
  const count = (group: PeopleGroup) =>
    group === "alumni"
      ? alumniMembers.length
      : currentMembers.filter((m) => m.group === group).length;
  return (
    <main className="editorial-page overview-about about-lab" ref={motionRef}>
      <div className="page-main">
        <Breadcrumb
          items={[
            { label: t("public.page.home.title"), href: routePaths.home },
            { label: t("public.page.about.title") },
          ]}
          label={t("navigation.breadcrumbLabel")}
          renderLink={(href, children) => <Link to={href}>{children}</Link>}
        />
        <header className="about-lab__hero">
          <h1 id="about-title" data-reveal>
            {t("public.page.about.title")}
          </h1>
          <p className="about-lab__statement" data-reveal>
            {t("overview.aboutHeadline")}
          </p>
          <p className="about-lab__summary" data-reveal>
            {t("overview.aboutSummary")}
          </p>
          <p className="v02b-institution">
            <Icon name="school" />
            {professorProfile.affiliation?.[locale]}
          </p>
        </header>
        <nav className="qel-jump-nav" aria-label={t("overview.aboutSections")}>
          <a href="#about-research">{copy("Research", "研究方向")}</a>
          <a href="#about-team">{t("overview.aboutTeamTitle")}</a>
          <a href="#about-capability">{copy("Capabilities", "實驗能力")}</a>
          <a href="#about-contact">{t("overview.contactTitle")}</a>
        </nav>

        <section
          className="about-lab__section"
          aria-labelledby="about-research"
        >
          <EditorialHeading
            id="about-research"
            title={copy("Research directions", "研究方向")}
            summary={copy(
              "Microwave resonances, magnons and the wave physics of open systems.",
              "以微波共振、磁振子與開放系統的波動物理為主軸。",
            )}
          />
          <ol className="about-lab__interests">
            {researchTopics.map((topic, i) => (
              <li key={topic.id}>
                <span className="about-lab__index">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <h3>{topic[locale].name}</h3>
                <p>{researchLines[topic.id][locale]}</p>
              </li>
            ))}
          </ol>
          <Link className="editorial-text-link" to={routePaths.research}>
            {copy("Explore research areas", "看研究領域")} <Icon name="arrow" />
          </Link>
        </section>

        <section className="about-lab__section" aria-labelledby="about-team">
          <EditorialHeading
            id="about-team"
            title={t("overview.aboutTeamTitle")}
            summary={copy(
              "Counted from the current member and alumni records.",
              "依目前成員與校友名單計算。",
            )}
          />
          <ul className="about-lab__team">
            {teamGroups.map(({ group, zh: label, en }) => (
              <li key={group}>
                <strong>{count(group)}</strong>
                <span>{zh ? label : en}</span>
              </li>
            ))}
          </ul>
          <div className="about-lab__links">
            <Link className="editorial-text-link" to={routePaths.people}>
              {t("public.page.people.title")} <Icon name="arrow" />
            </Link>
            <Link className="editorial-text-link" to={routePaths.professor}>
              {t("overview.professorMore")} <Icon name="arrow" />
            </Link>
          </div>
        </section>

        <section
          className="about-lab__section"
          aria-labelledby="about-capability"
        >
          <EditorialHeading
            id="about-capability"
            title={copy("Capabilities", "實驗能力")}
            summary={copy(
              "Microwave and magnon experiments with these instruments.",
              "以下儀器支援微波與磁振子相關實驗。",
            )}
          />
          <ul className="about-lab__instruments">
            {instruments.map((item) => (
              <li key={item.en}>
                <span>{zh ? item.zh : item.en}</span>
                {item.model && <small>{item.model}</small>}
              </li>
            ))}
          </ul>
          <div className="about-lab__links">
            <Link
              className="editorial-text-link"
              to={routePaths.experimentalSetup}
            >
              {copy("3D experimental setup", "3D 實驗架設")}{" "}
              <Icon name="arrow" />
            </Link>
          </div>
        </section>

        {contact && (
          <section
            className="overview-contact-card"
            aria-labelledby="about-contact"
          >
            <div>
              <h2 id="about-contact">{t("overview.contactTitle")}</h2>
              <Link className="editorial-text-link" to={routePaths.contact}>
                {copy("Joining QEL", "招生與加入")} <Icon name="arrow" />
              </Link>
            </div>
            <dl>
              <div>
                <dt>{t("overview.contactEmail")}</dt>
                <dd>
                  <a href={`mailto:${contact.email}`}>{contact.email}</a>
                </dd>
              </div>
              <div>
                <dt>{t("overview.contactOffice")}</dt>
                <dd>{contact.office[locale]}</dd>
              </div>
              <div>
                <dt>{t("overview.contactLab")}</dt>
                <dd>{contact.laboratory[locale]}</dd>
              </div>
            </dl>
          </section>
        )}
        <p className="overview-source-note">
          <strong>{t("overview.sourceLabel")}</strong>
          {t("overview.sourceNote")}
        </p>
      </div>
    </main>
  );
}
