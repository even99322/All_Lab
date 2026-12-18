import { useCallback, useId, useLayoutEffect, useRef, useState } from "react";
import type { PersonRecord } from "../../content/schema/people";
import { getSafeHttpsUrl } from "../../content/externalLinks";
import { useI18n } from "../../i18n/useI18n";
import { useTheme } from "../../theme/useTheme";
import { useMemberCardMotion } from "../../motion/useMemberCardMotion";
import { Dialog } from "../feedback/Dialog";
import { MemberLinkIcon } from "./MemberLinkIcon";
import { memberLinkPlatform } from "./memberLinks";
import "./alumni-badges.css";

/** Compact alumni-only view; original member cards and profile data stay intact. */
export function AlumniBadge({ record }: { record: PersonRecord }) {
  const { locale, t } = useI18n();
  const { resolvedAppearance } = useTheme();
  const profile = record.content[locale];
  const name = profile.name["zh-TW"];
  const romanizedName = profile.romanizedName?.trim();
  const id = useId();
  const root = useRef<HTMLElement>(null);
  const frontButton = useRef<HTMLButtonElement>(null);
  const backButton = useRef<HTMLButtonElement>(null);
  const interacted = useRef(false);
  const pointerStart = useRef<{ x: number; y: number } | null>(null);
  const [flipped, setFlipped] = useState(false);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const closeDetails = useCallback(() => setDetailsOpen(false), []);
  const portrait =
    profile.portraitVariants?.[resolvedAppearance] ?? profile.portrait;
  const position = (n: number | undefined) =>
    Number.isFinite(n) ? Math.max(0, Math.min(100, n!)) : 50;
  const cohort = profile.alumniCohort;
  const hasCohort =
    cohort !== undefined && Number.isInteger(cohort) && cohort > 0;
  const research = (profile.researchInterests ?? [])
    .map((item) => item[locale])
    .filter(Boolean);
  const links = [...(profile.links ?? []), ...(profile.other ?? [])].flatMap(
    (item) => {
      const href = item.href ? getSafeHttpsUrl(item.href) : undefined;
      return href
        ? [
            {
              label: item.label[locale],
              href,
              platform: memberLinkPlatform(href, item.platform),
            },
          ]
        : [];
    },
  );
  useMemberCardMotion(root);
  const turn = (next: boolean) => {
    root.current?.focus({ preventScroll: true });
    interacted.current = true;
    setFlipped(next);
  };
  useLayoutEffect(() => {
    if (interacted.current)
      (flipped ? backButton : frontButton).current?.focus({
        preventScroll: true,
      });
  }, [flipped]);
  const linkIcons = (all = false) =>
    (all ? links : links.slice(0, 2)).map((link, index) => (
      <a
        key={link.href + index}
        href={link.href}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={link.label}
        title={link.label}
        onClick={(event) => event.stopPropagation()}
      >
        <MemberLinkIcon platform={link.platform} />
      </a>
    ));

  return (
    <>
      <article
        ref={root}
        className="alumni-badge"
        tabIndex={-1}
        data-person-id={record.id}
        data-flipped={flipped}
        onKeyDown={(event) => {
          if (event.key === "Escape" && flipped && !detailsOpen) {
            event.preventDefault();
            turn(false);
          }
        }}
      >
        <div className="member-card__tilt alumni-badge__tilt">
          <div className="alumni-badge__flip">
            <div
              className="alumni-badge__face alumni-badge__front"
              aria-hidden={flipped}
              inert={flipped}
            >
              <div className="alumni-badge__breath" aria-hidden="true" />
              <div className="alumni-badge__photo">
                <div className="member-card__portrait-image alumni-badge__portrait-image">
                  {portrait ? (
                    <picture className="alumni-badge__portrait-picture">
                      {portrait.stillSrc && (
                        <source
                          media="(prefers-reduced-motion: reduce)"
                          srcSet={portrait.stillSrc}
                        />
                      )}
                      <img
                        src={portrait.src}
                        alt={portrait.alt[locale]}
                        loading="lazy"
                        decoding="async"
                        style={{
                          objectPosition: `${position(profile.portraitPosition?.x)}% ${position(profile.portraitPosition?.y)}%`,
                        }}
                      />
                    </picture>
                  ) : (
                    <svg
                      className="alumni-badge__placeholder"
                      viewBox="0 0 200 200"
                      aria-hidden="true"
                      focusable="false"
                      data-portrait-placeholder
                    >
                      <circle cx="100" cy="73" r="29" />
                      <path d="M43 160v-7a57 57 0 0 1 114 0v7Z" />
                    </svg>
                  )}
                </div>
              </div>
              <svg
                className="alumni-badge__names"
                viewBox="0 0 200 200"
                aria-hidden="true"
                focusable="false"
              >
                <defs>
                  <path id={id + "-chinese"} d="M20 100A80 80 0 0 1 180 100" />
                  <path id={id + "-roman"} d="M20 100A80 80 0 0 0 180 100" />
                </defs>
                <text
                  className="alumni-badge__chinese-name"
                  fontSize={Math.min(
                    18,
                    180 / Math.max(1, Array.from(name).length),
                  )}
                >
                  <textPath
                    href={"#" + id + "-chinese"}
                    startOffset="50%"
                    textAnchor="middle"
                  >
                    {name}
                  </textPath>
                </text>
                {romanizedName && (
                  <text
                    className="alumni-badge__roman-name"
                    fontSize={Math.min(
                      11,
                      240 / Math.max(1, romanizedName.length),
                    )}
                  >
                    <textPath
                      href={"#" + id + "-roman"}
                      startOffset="50%"
                      textAnchor="middle"
                    >
                      {romanizedName}
                    </textPath>
                  </text>
                )}
              </svg>
              <div
                className="member-card__sweep alumni-badge__sweep"
                aria-hidden="true"
              />
              <button
                ref={frontButton}
                type="button"
                className="alumni-badge__open"
                aria-label={t("alumniPage.open", { name })}
                aria-expanded={flipped}
                aria-controls={id + "-back"}
                onClick={() => turn(true)}
              />
            </div>
            <div
              id={id + "-back"}
              className="alumni-badge__face alumni-badge__back"
              aria-hidden={!flipped}
              inert={!flipped}
              onPointerDown={(event) => {
                pointerStart.current = { x: event.clientX, y: event.clientY };
              }}
              onClick={(event) => {
                if (
                  (event.target as HTMLElement).closest("a,button") ||
                  window.getSelection()?.toString()
                )
                  return;
                const start = pointerStart.current;
                if (
                  start &&
                  Math.hypot(event.clientX - start.x, event.clientY - start.y) >
                    8
                )
                  return;
                turn(false);
              }}
            >
              <div
                className="member-card__sweep alumni-badge__sweep"
                aria-hidden="true"
              />
              <button
                ref={backButton}
                className="alumni-badge__return"
                type="button"
                aria-label={t("alumniPage.return", { name })}
                onClick={() => turn(false)}
              >
                <span aria-hidden="true">↶</span>
              </button>
              <div className="alumni-badge__info">
                <h3>{name}</h3>
                {hasCohort && (
                  <p className="alumni-badge__cohort">
                    {t("alumniPage.cohort", { cohort })}
                  </p>
                )}
                {profile.alumniTag?.[locale] && (
                  <p className="alumni-badge__tag">
                    {profile.alumniTag[locale]}
                  </p>
                )}
                {profile.affiliation?.[locale] && (
                  <p className="alumni-badge__now">
                    {profile.affiliation[locale]}
                  </p>
                )}
                {research.length > 0 && (
                  <button
                    type="button"
                    className="alumni-badge__research"
                    aria-label={t("alumniPage.researchDetails", { name })}
                    onClick={() => setDetailsOpen(true)}
                  >
                    <span>
                      Research <span aria-hidden="true">↗</span>
                    </span>
                    <span className="alumni-badge__research-summary">
                      {research[0]}
                    </span>
                  </button>
                )}
                {links.length > 0 && (
                  <div
                    className="alumni-badge__links"
                    aria-label={t("alumniPage.links")}
                  >
                    {linkIcons()}
                    {links.length > 2 && (
                      <button
                        type="button"
                        aria-label={t("alumniPage.moreLinks", { name })}
                        onClick={() => setDetailsOpen(true)}
                      >
                        <span aria-hidden="true">···</span>
                      </button>
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </article>
      <Dialog
        open={detailsOpen}
        onClose={closeDetails}
        title={t("alumniPage.details", { name })}
        closeLabel={t("alumniPage.close")}
      >
        <div className="alumni-badge-details">
          {hasCohort && <p>{t("alumniPage.cohort", { cohort })}</p>}
          {research.length > 0 && (
            <section>
              <h3>Research</h3>
              <ul>
                {research.map((item, index) => (
                  <li key={index}>{item}</li>
                ))}
              </ul>
            </section>
          )}
          {links.length > 0 && (
            <section>
              <h3>{t("alumniPage.links")}</h3>
              <div className="alumni-badge-details__links">
                {linkIcons(true)}
              </div>
            </section>
          )}
        </div>
      </Dialog>
    </>
  );
}
