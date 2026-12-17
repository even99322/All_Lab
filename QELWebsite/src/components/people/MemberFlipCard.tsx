import { useId, useLayoutEffect, useRef, useState } from "react";
import type { PersonRecord } from "../../content/schema/people";
import type { ImageReference } from "../../content/schema/content";
import { getSafeHttpsUrl } from "../../content/externalLinks";
import { useI18n } from "../../i18n/useI18n";
import { useTheme } from "../../theme/useTheme";
import { useMemberCardMotion } from "../../motion/useMemberCardMotion";
import { MemberLinkIcon } from "./MemberLinkIcon";
import { memberLinkPlatform } from "./memberLinks";
import "./people-flip-cards.css";
import "./holographic/holographic-cards.css";
import { useHolographicCard } from "./holographic/useHolographicCard";

export type MemberFlipCardProps = {
  category: string;
  position: number;
  record?: PersonRecord;
  image?: ImageReference;
  holographic?: boolean;
};

/** Current members, alumni and empty layout slots use identical controls. */
export function MemberFlipCard({
  category,
  position,
  record,
  image,
  holographic = false,
}: MemberFlipCardProps) {
  const { locale, t } = useI18n();
  const { resolvedAppearance } = useTheme();
  const id = useId();
  const [flipped, setFlipped] = useState(false);
  const root = useRef<HTMLElement>(null);
  const frontButton = useRef<HTMLButtonElement>(null);
  const backButton = useRef<HTMLButtonElement>(null);
  const interacted = useRef(false);
  const pointerStart = useRef<{ x: number; y: number } | null>(null);
  const profile = record?.content[locale];
  const name = profile?.name[locale] ?? t("peoplePage.memberNameSlot");
  const secondaryLocale = locale === "zh-TW" ? "en" : "zh-TW";
  const alternateName =
    profile?.secondaryName?.[locale]?.trim() ||
    record?.content[secondaryLocale].name[secondaryLocale]?.trim();
  const signatureName =
    holographic && alternateName && alternateName !== name
      ? alternateName
      : undefined;
  const portrait =
    profile?.portraitVariants?.[resolvedAppearance] ??
    profile?.portrait ??
    image;
  const cardLabel = profile
    ? name
    : t("peoplePage.cardPosition", { category, position });
  const otherItems = [
    ...(profile?.links ?? []),
    ...(profile?.other ?? []),
  ].flatMap((item) => {
    const href = item.href ? getSafeHttpsUrl(item.href) : undefined;
    // An invalid supplied URL is hidden; only an explicitly absent URL is pending.
    if (item.href !== undefined && !href) return [];
    const platform = href
      ? memberLinkPlatform(href, item.platform)
      : item.platform;
    return platform ? [{ label: item.label[locale], href, platform }] : [];
  });
  useMemberCardMotion(root, !holographic);
  useHolographicCard(root, holographic, flipped);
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

  return (
    <article
      ref={root}
      tabIndex={-1}
      className="member-flip-card"
      data-flipped={flipped}
      data-holographic={holographic || undefined}
      data-profile-placeholder={!record || undefined}
      data-person-id={record?.id}
      onKeyDown={(event) => {
        if (event.key === "Escape" && flipped) {
          event.preventDefault();
          turn(false);
        }
      }}
    >
      <div className="member-card__tilt">
        <div className="member-card__flip">
          <div
            className="member-card__face member-card__front"
            aria-hidden={flipped}
            inert={flipped}
          >
            <div className="member-card__portrait">
              <img
                className="member-card__portrait-image"
                src={
                  portrait?.src ??
                  `/people/member-placeholder-${resolvedAppearance}.svg`
                }
                alt={portrait?.alt[locale] ?? ""}
                data-portrait-placeholder={!portrait || undefined}
                style={{ objectFit: portrait?.fit ?? "cover" }}
                loading="lazy"
                decoding="async"
              />
              {holographic && (
                <>
                  <div className="member-holo__fallback" aria-hidden="true" />
                  <div className="member-holo__slot" aria-hidden="true" />
                </>
              )}
            </div>
            <div
              className="member-card__identity"
              data-has-signature={Boolean(signatureName) || undefined}
            >
              <h3 title={name}>{name}</h3>
              {signatureName && (
                <span
                  className="member-card__signature"
                  lang={secondaryLocale}
                  aria-hidden="true"
                  title={signatureName}
                >
                  {signatureName}
                </span>
              )}
            </div>
            <div className="member-card__sweep" aria-hidden="true" />
            <button
              ref={frontButton}
              type="button"
              className="member-card__open"
              aria-label={t("peoplePage.showBiography", { name: cardLabel })}
              aria-expanded={flipped}
              aria-controls={id + "-biography"}
              onClick={() => turn(true)}
            />
          </div>
          <div
            id={id + "-biography"}
            className="member-card__face member-card__back"
            aria-hidden={!flipped}
            inert={!flipped}
            onPointerDown={(event) => {
              pointerStart.current = { x: event.clientX, y: event.clientY };
            }}
            onClick={(event) => {
              if (
                (event.target as HTMLElement).closest(
                  "a, button, [data-no-flip]",
                ) ||
                window.getSelection()?.toString()
              )
                return;
              const start = pointerStart.current;
              if (
                start &&
                Math.hypot(event.clientX - start.x, event.clientY - start.y) > 8
              )
                return;
              turn(false);
            }}
          >
            <div className="member-card__sweep" aria-hidden="true" />
            <div className="member-card__back-content">
              <button
                ref={backButton}
                type="button"
                className="member-card__return"
                aria-label={t("peoplePage.returnToFront", { name: cardLabel })}
                aria-expanded={flipped}
                aria-controls={id + "-biography"}
                onClick={() => turn(false)}
              >
                <span aria-hidden="true">↶</span>
              </button>
              <div
                className="member-card__biography"
                tabIndex={0}
                role="region"
                aria-labelledby={id + "-name"}
              >
                <header className="member-card__profile-header">
                  <p className="member-card__brand">QEL / MEMBER</p>
                  <h3 id={id + "-name"}>{name}</h3>
                  {profile?.secondaryName?.[locale] && (
                    <p className="member-card__secondary-name">
                      {profile.secondaryName[locale]}
                    </p>
                  )}
                  {profile?.role[locale] && (
                    <p className="member-card__role">{profile.role[locale]}</p>
                  )}
                  {profile?.degree?.[locale] && (
                    <p className="member-card__degree">
                      {profile.degree[locale]}
                    </p>
                  )}
                  {record?.group === "alumni" &&
                    profile?.graduatedYear != null && (
                      <p className="member-card__year">
                        {t("peoplePage.graduatedYear", {
                          year: profile.graduatedYear,
                        })}
                      </p>
                    )}
                </header>
                {profile?.biography?.[locale] && (
                  <p className="member-card__bio-copy">
                    {profile.biography[locale]}
                  </p>
                )}
                {profile?.researchInterests?.length ? (
                  <section
                    className="member-card__research"
                    aria-labelledby={id + "-research"}
                  >
                    <h4 id={id + "-research"}>
                      {t("peoplePage.researchDirections")}
                    </h4>
                    <ul className="member-card__interests">
                      {profile.researchInterests.map((interest) => (
                        <li key={interest.en}>{interest[locale]}</li>
                      ))}
                    </ul>
                  </section>
                ) : null}
                {otherItems.length || profile?.otherDetails?.length ? (
                  <section
                    className="member-card__other"
                    aria-labelledby={id + "-other"}
                  >
                    <h4 id={id + "-other"}>{t("peoplePage.other")}</h4>
                    {profile?.otherDetails?.length ? (
                      <ul className="member-card__other-details">
                        {profile.otherDetails.map((detail, index) => (
                          <li key={index}>{detail[locale]}</li>
                        ))}
                      </ul>
                    ) : null}
                    {otherItems.length ? (
                      <div className="member-card__links">
                        {otherItems.map((item, index) =>
                          item.href ? (
                            <a
                              key={item.href + index}
                              href={item.href}
                              target="_blank"
                              rel="noopener noreferrer"
                              aria-label={item.label}
                              title={item.label}
                              onClick={(event) => event.stopPropagation()}
                            >
                              <MemberLinkIcon platform={item.platform} />
                            </a>
                          ) : (
                            <span
                              key={item.platform + index}
                              className="member-card__pending-icon"
                              role="img"
                              data-no-flip
                              aria-label={t("peoplePage.otherPending", {
                                name: item.label,
                              })}
                              title={t("peoplePage.otherPending", {
                                name: item.label,
                              })}
                              onClick={(event) => event.stopPropagation()}
                            >
                              <MemberLinkIcon platform={item.platform} />
                            </span>
                          ),
                        )}
                      </div>
                    ) : null}
                  </section>
                ) : null}
              </div>
              <p className="member-card__footer">QUANTUM ENGINEERING LAB</p>
            </div>
          </div>
        </div>
      </div>
    </article>
  );
}
