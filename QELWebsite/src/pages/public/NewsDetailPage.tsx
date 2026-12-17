import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { MediaSlot } from "../../components/media/MediaSlot";
import { Icon } from "../../components/primitives/Icon";
import { usePublishedNews } from "../../features/announcements/useAnnouncements";
import { PublicNewsNotice } from "../../features/announcements/PublicNewsNotice";
import { LoadingSpinner } from "../../components/feedback/LoadingSpinner";
import type { NewsArticle } from "../../content/schema/news";
import { formatDate } from "../../i18n/translate";
import { useI18n } from "../../i18n/useI18n";
import { usePageMotion } from "../../motion/usePageMotion";
import { routePaths } from "../../routes/routeDefinitions";

function ArticleBlock({ article }: { article: NewsArticle }) {
  const { locale, t } = useI18n();
  return (
    <div className="news-article__body" aria-label={t("newsPage.bodyStatus")}>
      {article.body[locale].map((block, index) => {
        const key = `${article.id}-${locale}-${index}`;
        if (block.type === "heading")
          return <h2 key={key}>{block.text[locale]}</h2>;
        if (block.type === "quote")
          return (
            <blockquote key={key}>
              <p>{block.text[locale]}</p>
              {block.attribution && <cite>{block.attribution[locale]}</cite>}
            </blockquote>
          );
        if (block.type === "list")
          return (
            <ul key={key}>
              {block.items.map((item, itemIndex) => (
                <li key={`${key}-${itemIndex}`}>{item[locale]}</li>
              ))}
            </ul>
          );
        return <p key={key}>{block.text[locale]}</p>;
      })}
    </div>
  );
}

export function NewsDetailPage() {
  const motionRef = usePageMotion("news-detail-v02d");
  const { locale, t } = useI18n();
  const { slug = "" } = useParams();
  const [shareFeedback, setShareFeedback] = useState("");
  const { records, localIds, loading } = usePublishedNews();
  const article = records.find((item) => item.slug === slug);

  if (!article && loading)
    return (
      <main className="page-main">
        <LoadingSpinner label={t("announcements.loading")} />
      </main>
    );
  if (!article) {
    return (
      <main className="editorial-page news-page" ref={motionRef}>
        <div className="page-main news-unavailable">
          <Breadcrumb
            items={[
              { label: t("public.page.home.title"), href: routePaths.home },
              { label: t("public.page.news.title"), href: routePaths.news },
              { label: t("newsPage.articleUnavailable") },
            ]}
            label={t("navigation.breadcrumbLabel")}
            renderLink={(href, children) => <Link to={href}>{children}</Link>}
          />
          <section
            aria-labelledby="news-unavailable-title"
            className="news-missing"
          >
            <span className="news-missing__icon" aria-hidden="true">
              <Icon name="book" />
            </span>
            <h1 id="news-unavailable-title">
              {t("newsPage.articleUnavailable")}
            </h1>
            <p>{t("newsPage.articleUnavailableDescription")}</p>
            <Link
              className="editorial-button editorial-button--primary"
              to={routePaths.news}
            >
              {t("newsPage.backToNews")} <Icon name="arrow" />
            </Link>
          </section>
        </div>
      </main>
    );
  }

  const related = records
    .filter(
      (item) =>
        article.relatedArticleIds?.includes(item.id) && item.id !== article.id,
    )
    .slice(0, 3);
  const copyLink = async () => {
    try {
      if (!navigator.clipboard?.writeText)
        throw new Error("Clipboard unavailable");
      await navigator.clipboard.writeText(window.location.href);
      setShareFeedback(t("newsPage.copied"));
    } catch {
      setShareFeedback(t("newsPage.copyFailed"));
    }
  };

  return (
    <main className="editorial-page news-page" ref={motionRef}>
      <div className="page-main">
        <Breadcrumb
          items={[
            { label: t("public.page.home.title"), href: routePaths.home },
            { label: t("public.page.news.title"), href: routePaths.news },
            { label: article.title[locale] },
          ]}
          label={t("navigation.breadcrumbLabel")}
          renderLink={(href, children) => <Link to={href}>{children}</Link>}
        />
        {localIds.has(article.id) && <PublicNewsNotice />}
        <article className="news-article">
          <header className="news-article__header">
            <Link className="news-back-link" to={routePaths.news}>
              <Icon name="arrow" />
              {t("newsPage.backToNews")}
            </Link>
            <p className="eyebrow">{t("newsPage.kicker")}</p>
            <h1>{article.title[locale]}</h1>
            <p className="news-article__summary">{article.summary[locale]}</p>
            <div className="news-article__meta">
              <time dateTime={article.publishedAt}>
                {formatDate(new Date(article.publishedAt), locale, {
                  dateStyle: "long",
                })}
              </time>
              {article.author && (
                <span>
                  {t("newsPage.author", { author: article.author[locale] })}
                </span>
              )}
              <button onClick={copyLink} type="button">
                <Icon name="link" />
                {t("newsPage.share")}
              </button>
              <span aria-live="polite" role="status">
                {shareFeedback}
              </span>
            </div>
          </header>
          {article.cover && (
            <MediaSlot
              className="news-article__cover"
              label={t("site.media.news")}
              spec={{
                id: "news-thumbnail",
                ratio: "wide",
                image: article.cover,
              }}
            />
          )}
          <ArticleBlock article={article} />
          {article.gallery && article.gallery.length > 0 && (
            <section
              aria-labelledby="news-gallery-title"
              className="news-article__gallery"
            >
              <h2 id="news-gallery-title">{t("newsPage.gallery")}</h2>
              <div>
                {article.gallery.map((image, index) => (
                  <figure key={`${image.src}-${index}`}>
                    <img
                      src={image.src}
                      alt={image.alt[locale]}
                      loading="lazy"
                    />
                    <figcaption>{image.credit?.[locale]}</figcaption>
                  </figure>
                ))}
              </div>
            </section>
          )}
        </article>
        {related.length > 0 && (
          <section
            aria-labelledby="news-related-title"
            className="news-related"
          >
            <h2 id="news-related-title">{t("newsPage.related")}</h2>
            <div>
              {related.map((item) => (
                <Link key={item.id} to={`${routePaths.news}/${item.slug}`}>
                  <span>
                    {formatDate(new Date(item.publishedAt), locale, {
                      dateStyle: "medium",
                    })}
                  </span>
                  <strong>{item.title[locale]}</strong>
                  <Icon name="arrow" />
                </Link>
              ))}
            </div>
          </section>
        )}
      </div>
    </main>
  );
}
