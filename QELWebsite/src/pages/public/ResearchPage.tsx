import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Dialog } from "../../components/feedback/Dialog";
import { researchAreas } from "../../content/placeholders/research";
import { selectDisplayableContent } from "../../content/visibility";
import {
  researchTopics,
  researchOverview,
  type ResearchTopic,
} from "../../features/research-topics/content";
import { researchIndexIntros } from "../../features/research-topics/indexPresentation";
import { ResearchOrbit } from "../../features/research-topics/ResearchOrbit";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";
import "../../features/research-topics/research-topics.css";

export function ResearchPage() {
  const { locale, t } = useI18n(),
    zh = locale === "zh-TW";
  const [selected, setSelected] = useState<ResearchTopic | null>(null);
  useEffect(() => {
    if (!selected) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, [selected]);
  const close = useCallback(() => setSelected(null), []);
  // One highlighted topic, shared by the chips, the orbit nodes, the fixed card and the index rows.
  const [active, setActiveNow] = useState<number | null>(null);
  const clearTimer = useRef(0);
  const pointerKind = useRef("mouse");
  const setActive = useCallback((index: number | null) => {
    window.clearTimeout(clearTimer.current);
    if (index === null)
      clearTimer.current = window.setTimeout(() => setActiveNow(null), 180);
    else setActiveNow(index);
  }, []);
  useEffect(() => () => window.clearTimeout(clearTimer.current), []);
  /** Mouse: click opens the notes. Touch: first tap shows the card, second tap opens. */
  const choose = useCallback(
    (topic: ResearchTopic) => {
      const index = researchTopics.indexOf(topic);
      if (pointerKind.current !== "mouse" && active !== index) {
        setActive(index);
        return;
      }
      setSelected(topic);
    },
    [active, setActive],
  );
  const copy = selected?.[locale];
  const legacy = selectDisplayableContent(researchAreas).filter(
    (x) => x.state !== "pending",
  );
  return (
    <main className="editorial-page research-index-page">
      <div className="page-main">
        <Breadcrumb
          items={[
            { label: t("public.page.home.title"), href: routePaths.home },
            { label: t("public.page.research.title") },
          ]}
          label={t("navigation.breadcrumbLabel")}
          renderLink={(href, children) => <Link to={href}>{children}</Link>}
        />
        <header className="research-index-hero research-index-hero--orbit">
          <div className="research-index-hero__intro">
            <p className="research-index-hero__kicker">
              {zh ? "Research · 研究" : "Research"}
            </p>
            <h1 lang="en">Research Areas</h1>
            {zh && <p className="research-index-hero__zh">研究領域</p>}
            <p className="research-index-hero__lead">
              {zh
                ? "微波與集體磁性激發如何交互作用、交換能量，又如何回應損耗。六個概念，圍繞同一顆 YIG。"
                : "How microwaves and collective magnetic excitations interact, exchange energy and respond to loss: six concepts around one YIG sphere."}
            </p>
            <div
              className="research-chips"
              role="group"
              aria-label={zh ? "研究主題" : "Research topics"}
            >
              {researchTopics.map((topic, index) => (
                <button
                  key={topic.id}
                  type="button"
                  className={
                    "research-chip" + (active === index ? " is-active" : "")
                  }
                  aria-pressed={active === index}
                  onPointerEnter={(e) => {
                    pointerKind.current = e.pointerType;
                    if (e.pointerType === "mouse") setActive(index);
                  }}
                  onPointerLeave={(e) => {
                    if (e.pointerType === "mouse") setActive(null);
                  }}
                  onPointerDown={(e) => {
                    pointerKind.current = e.pointerType;
                  }}
                  onFocus={() => setActive(index)}
                  onBlur={() => setActive(null)}
                  onKeyDown={() => {
                    pointerKind.current = "mouse";
                  }}
                  onClick={() => choose(topic)}
                >
                  {topic[locale].name}
                </button>
              ))}
            </div>
          </div>
          <ResearchOrbit
            topics={researchTopics}
            locale={locale}
            active={active}
            onActive={setActive}
            onOpen={(topic) => {
              const index = researchTopics.indexOf(topic);
              if (pointerKind.current !== "mouse" && active !== index)
                setActive(index);
              else setSelected(topic);
            }}
            onPointerKind={(kind) => {
              pointerKind.current = kind;
            }}
          />
        </header>
        <section
          id="research-topics"
          className="research-index"
          aria-labelledby="research-index-title"
        >
          <div className="research-index__head">
            <h2 id="research-index-title">
              {zh ? "研究索引" : "Research index"}
            </h2>
            <p>{researchOverview[locale]}</p>
          </div>
          <ol
            className="research-index__list"
            aria-label={zh ? "六個研究主題" : "Six research topics"}
          >
            {researchTopics.map((topic, index) => (
              <li
                key={topic.id}
                className={
                  "research-index__item" +
                  (active === index ? " is-active" : "")
                }
              >
                <span className="research-index__number" aria-hidden="true">
                  {/* taste-skill-ignore: exact 01–06 index requested by the owner. */}
                  {String(index + 1).padStart(2, "0")}
                </span>
                <div className="research-index__identity">
                  <h3 lang="en">{topic.en.name}</h3>
                  <p lang="zh-TW">{topic["zh-TW"].name}</p>
                </div>
                <p className="research-index__summary">
                  {researchIndexIntros[topic.id][locale]}
                </p>
                <button
                  type="button"
                  className="research-index__action"
                  onClick={() => setSelected(topic)}
                  aria-haspopup="dialog"
                  aria-label={
                    zh
                      ? `認識${topic[locale].name}`
                      : `About ${topic[locale].name}`
                  }
                >
                  <span>{zh ? "概念筆記" : "Concept notes"}</span>
                  <span className="research-index__arrow" aria-hidden="true">
                    ↗
                  </span>
                </button>
              </li>
            ))}
          </ol>
        </section>
        {legacy.length > 0 && (
          <section className="research-index-legacy">
            <h2>{zh ? "其他研究方向" : "Further research directions"}</h2>
            {legacy.map((record) => (
              <article key={record.id}>
                <h3>{record.content[locale].title}</h3>
                <p>{record.content[locale].summary}</p>
                {record.content[locale].interests.length > 0 && (
                  <ul>
                    {record.content[locale].interests.map((interest) => (
                      <li key={interest}>{interest}</li>
                    ))}
                  </ul>
                )}
              </article>
            ))}
          </section>
        )}
        <nav
          className="research-index-links"
          aria-label={zh ? "相關公開研究內容" : "Related public research"}
        >
          <Link to={routePaths.publications}>
            {zh ? "論文與研究成果" : "Publications & Research"}
            <span aria-hidden="true">↗</span>
          </Link>
          <Link to={routePaths.experimentalSetup}>
            {zh ? "實驗裝置介紹" : "Experimental apparatus"}
            <span aria-hidden="true">↗</span>
          </Link>
        </nav>
        <Dialog
          open={selected !== null}
          onClose={close}
          title={copy?.name ?? ""}
          closeLabel={zh ? "關閉概念筆記" : "Close concept notes"}
          className="research-concept-dialog"
          backdropClassName="research-concept-backdrop"
        >
          {selected && copy && (
            <div className="research-concept-notes">
              <p className="research-concept-notes__lead">{copy.summary}</p>
              {[
                [zh ? "這是什麼？" : "What is it?", copy.what],
                [zh ? "為何重要？" : "Why does it matter?", copy.why],
                [zh ? "關鍵物理概念" : "Key physical idea", copy.idea],
              ].map(([heading, body]) => (
                <section key={heading}>
                  <h3>{heading}</h3>
                  <p>{body}</p>
                </section>
              ))}
              <section>
                <h3>{zh ? "關鍵關係" : "Key relation"}</h3>
                <p className="research-concept-formula">{selected.formula}</p>
              </section>
              <p>{copy.caution}</p>
              <a href={selected.reference.url} target="_blank" rel="noreferrer">
                {selected.reference.title} <span aria-hidden="true">↗</span>
              </a>
            </div>
          )}
        </Dialog>
      </div>
    </main>
  );
}
