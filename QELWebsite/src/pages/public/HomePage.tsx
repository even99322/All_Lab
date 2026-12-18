import { Fragment, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ScaleNotice } from "../../components/feedback/ScaleNotice";
import { Icon } from "../../components/primitives/Icon";
import { newsArticles } from "../../content/placeholders/news";
import { selectDisplayableContent } from "../../content/visibility";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";
import { setupPreview } from "../../features/experimental-setup/config/previews";
import { getHealth } from "../../services/api";
import { researchTopics } from "../../features/research-topics/content";
import { professorProfile } from "../../features/site-overview/catalog";
import {
  homeCopy,
  researchLines,
  tourStops,
} from "../../features/home-cinematic/homeCopy";
import { useHomeScene } from "../../features/home-cinematic/useHomeScene";
import { useSlidePager } from "../../features/home-cinematic/useSlidePager";
import { useTheme } from "../../theme/useTheme";
import "../../features/home-cinematic/home-cinematic.css";

type HealthState = "loading" | "available" | "unavailable";
const ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"];
export function HomePage() {
  const sceneRef = useRef<HTMLElement>(null);
  const { resolvedAppearance } = useTheme();
  useHomeScene(sceneRef);
  const pager = useSlidePager(sceneRef);
  const { locale, t } = useI18n();
  const [health, setHealth] = useState<HealthState>("loading");
  useEffect(() => {
    // Keep the existing local diagnostic out of the published visitor experience.
    if (!import.meta.env.DEV) return;
    const controller = new AbortController();
    getHealth(controller.signal)
      .then(() => {
        if (!controller.signal.aborted) setHealth("available");
      })
      .catch(() => {
        if (!controller.signal.aborted) setHealth("unavailable");
      });
    return () => controller.abort();
  }, []);
  const publishedNews = selectDisplayableContent(newsArticles, false)
    .slice()
    .sort((a, b) => Date.parse(b.publishedAt) - Date.parse(a.publishedAt));
  const latestNews =
    publishedNews.find((article) => article.featured) ?? publishedNews[0];
  const L = (text: { "zh-TW": string; en: string }) => text[locale];
  const line = (text: string) => (
    <span className="home-mask">
      <span>{text}</span>
    </span>
  );

  return (
    <main ref={sceneRef} className="home-cinematic">
      <canvas className="home-particles" aria-hidden="true" />
      <nav className="home-pager" aria-label={L(homeCopy.pagerLabel)}>
        <button
          type="button"
          className="home-pager__step"
          onClick={pager.prev}
          disabled={pager.atStart}
          aria-label={L(homeCopy.pagerPrev)}
        >
          <Icon name="arrow" />
        </button>
        <ol>
          {homeCopy.pagerSections.slice(0, pager.sections).map((label, i) => (
            <li key={label.en}>
              <button
                type="button"
                aria-label={L(label)}
                aria-current={pager.section === i ? "step" : undefined}
                onClick={() => pager.goSection(i)}
              >
                <span>{L(label)}</span>
              </button>
            </li>
          ))}
        </ol>
        <button
          type="button"
          className="home-pager__step home-pager__step--down"
          onClick={pager.next}
          disabled={pager.atEnd}
          aria-label={L(homeCopy.pagerNext)}
        >
          <Icon name="arrow" />
        </button>
        <p className="home-pager__hint">{L(homeCopy.pagerHint)}</p>
      </nav>
      <section
        className="home-sec home-hero"
        data-home-shape="0"
        aria-labelledby="home-title"
      >
        <b className="home-giant" aria-hidden="true">
          QUANTUM
        </b>
        <div className="home-copy">
          <p className="home-kicker home-in">{L(homeCopy.lab)}</p>
          <h1 id="home-title" aria-label={t("site.heroTitle")}>
            <span aria-hidden="true">
              {t("site.heroTitle")
                .split(/(?<=，|, )/)
                .map((phrase) => (
                  <span key={phrase} className="home-mask">
                    <span>{phrase}</span>
                  </span>
                ))}
            </span>
          </h1>
          <p className="home-body home-in">{L(homeCopy.heroBody)}</p>
          <div className="home-actions home-in">
            <Link
              className="home-button home-button--primary"
              to={routePaths.experimentalSetup}
            >
              {t("site.heroPrimary")} <Icon name="arrow" />
            </Link>
            <Link className="home-button" to={routePaths.about}>
              {t("site.heroSecondary")} <Icon name="arrow" />
            </Link>
          </div>
          <p className="home-note home-in">{L(homeCopy.heroNote)}</p>
        </div>
        <p className="home-scroll" aria-hidden="true">
          <i />
          {L(homeCopy.scroll)}
        </p>
      </section>

      <section
        className="home-sec home-sec--right"
        data-home-shape="1"
        aria-labelledby="home-micro-title"
      >
        <b className="home-giant" aria-hidden="true">
          MICROWAVE
        </b>
        <div className="home-copy">
          <p className="home-kicker home-in">
            <em>01</em>
            {L(homeCopy.microKicker)}
          </p>
          <h2 id="home-micro-title" className="home-title">
            {homeCopy.microTitle.map((part) => (
              <Fragment key={part.en}>{line(L(part))}</Fragment>
            ))}
          </h2>
          <p className="home-body home-in">{L(homeCopy.microBody)}</p>
        </div>
      </section>

      <section
        className="home-sec"
        data-home-shape="2"
        aria-labelledby="home-research-title"
      >
        <b className="home-giant" aria-hidden="true">
          MODES
        </b>
        <div className="home-copy">
          <p className="home-kicker home-in">
            <em>02</em>
            <span id="home-research-title">{L(homeCopy.researchKicker)}</span>
          </p>
          <ol className="home-research">
            {researchTopics.map((topic, i) => (
              <li
                key={topic.id}
                className="home-in"
                style={{ transitionDelay: `${i * 70}ms` }}
              >
                <span>{ROMAN[i] ?? String(i + 1)}</span>
                <b>{topic[locale].name}</b>
                <small>{L(researchLines[topic.id])}</small>
              </li>
            ))}
          </ol>
          <div className="home-links home-in">
            <Link className="home-link" to={routePaths.research}>
              {L(homeCopy.researchMore)} <Icon name="arrow" />
            </Link>
            <Link className="home-link" to={routePaths.about}>
              {L(homeCopy.aboutMore)} <Icon name="arrow" />
            </Link>
          </div>
        </div>
      </section>

      <section
        className="home-sec home-reveal"
        data-home-shape="3"
        aria-label={t("overview.apparatusTitle")}
      >
        <div className="home-reveal__pin">
          <div className="home-reveal__window">
            <div className="home-reveal__frame">
              <img
                src={setupPreview("overview", resolvedAppearance)}
                alt={t("overview.apparatusAlt")}
                width="1440"
                height="824"
                loading="lazy"
                decoding="async"
              />
              {tourStops
                .filter((stop) => stop.label)
                .map((stop) => (
                  <div
                    key={stop.id}
                    className="home-call"
                    data-stop={stop.id}
                    style={{
                      left: `${stop.fx * 100}%`,
                      top: `${stop.fy * 100}%`,
                    }}
                  >
                    <i />
                    <span>
                      <b>{stop.label && L(stop.label)}</b>
                      <small>{stop.note && L(stop.note)}</small>
                    </span>
                  </div>
                ))}
            </div>
          </div>
          <div className="home-reveal__title" aria-hidden="true">
            {homeCopy.revealTitle.map((part) => (
              <b key={part.en}>{L(part)}</b>
            ))}
          </div>
          <p className="home-reveal__hint">{L(homeCopy.revealHint)}</p>
          <ScaleNotice className="home-reveal__scale" />
        </div>
      </section>

      <section
        className="home-sec home-cta"
        data-home-shape="5"
        aria-labelledby="home-cta-title"
      >
        <div className="home-copy home-copy--center">
          <h2 id="home-cta-title" className="home-title home-title--huge">
            {homeCopy.ctaTitle.map((part) => (
              <Fragment key={part.en}>{line(L(part))}</Fragment>
            ))}
          </h2>
          <Link
            className="home-button home-button--primary home-cta__button"
            to={routePaths.about}
          >
            {L(homeCopy.ctaButton)} <Icon name="arrow" />
          </Link>
          <nav
            className="home-shortcuts home-in"
            aria-label={t("public.exploreLabel")}
          >
            <Link to={routePaths.professor}>
              <Icon name="people" />
              <span>{t("public.page.pi.title")}</span>
            </Link>
            <Link to={routePaths.people}>
              <Icon name="people" />
              <span>{t("public.page.people.title")}</span>
            </Link>
          </nav>
          <div className="home-contact home-in" aria-labelledby="contact-title">
            <h2 id="contact-title">{t("site.contactTitle")}</h2>
            <p>{t("site.contactBody")}</p>
            {professorProfile.contact && (
              <a href={`mailto:${professorProfile.contact.email}`}>
                {professorProfile.contact.email}
              </a>
            )}
            <Link className="home-link" to={routePaths.professor}>
              {t("overview.contactMore")} <Icon name="arrow" />
            </Link>
          </div>
          {latestNews && (
            <Link
              className="home-news home-in"
              to={`${routePaths.news}/${latestNews.slug}`}
              aria-labelledby="news-title"
            >
              <span id="news-title" className="home-kicker">
                {t("site.newsTitle")}
              </span>
              <b>{latestNews.title[locale]}</b>
              <small>{latestNews.summary[locale]}</small>
            </Link>
          )}
        </div>
      </section>
      {import.meta.env.DEV && (
        <section
          className="health-inline page-main"
          aria-label={t("public.healthHeading")}
        >
          <span
            aria-hidden="true"
            className="health-indicator"
            data-state={health}
          />
          <p aria-live="polite" role="status">
            {health === "loading"
              ? t("public.healthLoading")
              : health === "available"
                ? t("public.healthAvailable")
                : t("public.healthUnavailable")}
          </p>
        </section>
      )}
    </main>
  );
}
