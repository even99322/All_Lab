import { useId, useState } from "react";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import type { TranslationKey } from "../../i18n/resources";
import { NetworkSelector } from "./NetworkSelector";
import { HfssSoftwareAccess } from "./HfssSoftwareAccess";
import { publicResourceUrl } from "./resources";
import type { ResourceLink, ResourceNetwork, SoftwareResource } from "./types";

type LinkKind = "download" | "website" | "video" | "pdf" | "note";
const groupKeys: Record<LinkKind, TranslationKey> = {
  download: "softwarePage.download",
  website: "softwarePage.website",
  video: "softwarePage.video",
  pdf: "softwarePage.pdf",
  note: "softwarePage.notes",
};
const statusKeys: Record<SoftwareResource["status"], TranslationKey> = {
  official: "softwarePage.officialStatus",
  "usb-only": "softwarePage.usb",
  lab: "softwarePage.labStatus",
  development: "softwarePage.development",
};
function ActionIcon({ kind }: { kind: LinkKind }) {
  if (kind === "download")
    return (
      <svg
        aria-hidden="true"
        className="qel-icon"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5" />
      </svg>
    );
  return (
    <Icon
      name={
        kind === "video"
          ? "video"
          : kind === "pdf"
            ? "book"
            : kind === "note"
              ? "monitor"
              : "link"
      }
    />
  );
}
function LinkGroup({
  kind,
  links,
  status,
  network = "vpn",
}: {
  kind: LinkKind;
  links: ResourceLink[];
  status: SoftwareResource["status"];
  network?: ResourceNetwork;
}) {
  const { locale, t } = useI18n();
  const zh = locale === "zh-TW";
  if (!links.length) return null;
  return (
    <section className="software-link-group">
      <h4>
        <ActionIcon kind={kind} />
        {t(groupKeys[kind])}
      </h4>
      <ul>
        {links.map((link) => {
          const url = publicResourceUrl(link, status, network);
          const label = zh ? link.label : link.labelEn;
          return (
            <li key={link.id}>
              {url ? (
                <a href={url} target="_blank" rel="noopener noreferrer">
                  <span className="software-network-link-copy">
                    <span>{label}</span>
                    {link.networkUrls && <small>{url}</small>}
                  </span>
                  <span
                    className="software-link-direction"
                    aria-label={t("softwarePage.newWindow")}
                  >
                    ↗
                  </span>
                </a>
              ) : (
                <div className="software-pending">
                  <span>{label}</span>
                  <small>
                    {t(
                      link.verification === "pending" && link.sourceUrl
                        ? "softwarePage.linkUnconfirmed"
                        : "softwarePage.comingSoon",
                    )}
                  </small>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
export function ResourceCard({
  resource: r,
  expanded,
  onToggle,
  onTailscale,
}: {
  resource: SoftwareResource;
  expanded: boolean;
  onToggle: () => void;
  onTailscale: () => void;
}) {
  const { locale, t } = useI18n();
  const zh = locale === "zh-TW";
  const uid = useId();
  const [network, setNetwork] = useState<ResourceNetwork>("vpn");
  const pairedLinks = [
    ...r.downloadLinks,
    ...r.websiteLinks,
    ...(r.noteLinks ?? []),
  ].some((link) => link.networkUrls);
  const title = zh ? r.title : r.titleEn;
  const [versionId, setVersionId] = useState(
    r.versions.find((v) => v.status === "recommended")?.id ??
      r.versions[0]?.id ??
      "",
  );
  const version = r.versions.find((v) => v.id === versionId) ?? r.versions[0];
  const platforms = r.versions.length
    ? [...new Set(r.versions.flatMap((v) => v.platforms))]
    : r.platforms;
  return (
    <article
      id={"software-" + r.id}
      className={
        "software-card" +
        (expanded ? " is-expanded" : "") +
        (r.id === "hfss" && expanded ? " software-card--hfss-expanded" : "")
      }
      data-resource-id={r.id}
      data-status={r.status}
      aria-labelledby={uid + "-title"}
    >
      <div className="software-card-top">
        <span
          className={
            r.logo
              ? (r.category === "official"
                  ? "software-official-logo software-official-logo--"
                  : "software-provided-logo software-provided-logo--") +
                r.logo.plate
              : "software-resource-icon"
          }
        >
          {r.logo ? (
            <img src={r.logo.src} alt={r.logo.alt} />
          ) : (
            <Icon name={r.icon} />
          )}
        </span>
        <span className="software-category-label">
          {t(
            `softwarePage.category${r.category === "official" ? "Official" : r.category === "lab" ? "Lab" : "Developed"}`,
          )}
        </span>
        <span className={"software-badge software-badge--" + r.status}>
          {t(statusKeys[r.status])}
        </span>
      </div>
      <h3 id={uid + "-title"}>{title}</h3>
      <p className="software-description">
        {zh ? r.description : r.descriptionEn}
      </p>
      <div
        className="software-platforms"
        aria-label={t("softwarePage.platforms")}
      >
        {platforms.length ? (
          platforms.map((p) => <span key={p}>{p}</span>)
        ) : (
          <span className="software-unknown">
            {t("softwarePage.platformPending")}
          </span>
        )}
        {r.versions.length > 0 && <small>{t("softwarePage.byVersion")}</small>}
      </div>
      {r.status === "usb-only" && !expanded && (
        <p className="software-usb-note">
          <Icon name="equipment" />
          {t("softwarePage.usbContact")}
        </p>
      )}
      {r.requiresVpn && (
        <div className="software-vpn-tag">
          <Icon name="shield" />
          <span>{t("softwarePage.vpnRequired")}</span>
        </div>
      )}
      <button
        type="button"
        className="software-expand"
        id={uid + "-toggle"}
        aria-expanded={expanded}
        aria-controls={uid + "-details"}
        aria-label={t(
          expanded ? "softwarePage.collapse" : "softwarePage.expand",
          { name: title },
        )}
        onClick={onToggle}
      >
        <span>
          {t(
            expanded ? "softwarePage.hideDetails" : "softwarePage.viewDetails",
          )}
        </span>
        <Icon name="arrow" />
      </button>
      <div
        className="software-accordion"
        id={uid + "-details"}
        aria-labelledby={uid + "-toggle"}
        aria-hidden={!expanded}
        inert={!expanded}
      >
        <div className="software-accordion-clip">
          <div className="software-card-details">
            {r.requiresVpn && (
              <div className="software-vpn-callout">
                <Icon name="shield" />
                <div>
                  <strong>{t("softwarePage.vpnRequired")}</strong>
                  <p>
                    {t(
                      pairedLinks
                        ? "softwarePage.vpnInstruction"
                        : "softwarePage.vpnOnlyInstruction",
                    )}
                  </p>
                  {pairedLinks && (
                    <NetworkSelector value={network} onChange={setNetwork} />
                  )}
                  <button type="button" onClick={onTailscale}>
                    {t("softwarePage.goTailscale")} <Icon name="arrow" />
                  </button>
                </div>
              </div>
            )}
            {r.id === "hfss" && <HfssSoftwareAccess />}
            {r.id !== "hfss" && (zh ? r.notes : r.notesEn).length > 0 && (
              <ul className="software-notes">
                {(zh ? r.notes : r.notesEn).map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            )}
            {version && (
              <section className="software-versions">
                <h4>{t("softwarePage.versions")}</h4>
                <div
                  role="tablist"
                  aria-label={t("softwarePage.versions")}
                  className="software-version-tabs"
                >
                  {r.versions.map((v, i) => (
                    <button
                      type="button"
                      key={v.id}
                      role="tab"
                      id={uid + "-version-" + v.id}
                      aria-controls={uid + "-version-panel"}
                      aria-selected={version.id === v.id}
                      tabIndex={version.id === v.id ? 0 : -1}
                      onClick={() => setVersionId(v.id)}
                      onKeyDown={(e) => {
                        if (
                          !["ArrowRight", "ArrowLeft", "Home", "End"].includes(
                            e.key,
                          )
                        )
                          return;
                        e.preventDefault();
                        const index =
                          e.key === "Home"
                            ? 0
                            : e.key === "End"
                              ? r.versions.length - 1
                              : (i +
                                  (e.key === "ArrowRight" ? 1 : -1) +
                                  r.versions.length) %
                                r.versions.length;
                        const next = r.versions[index]!;
                        setVersionId(next.id);
                        document
                          .getElementById(uid + "-version-" + next.id)
                          ?.focus();
                      }}
                    >
                      <span>{v.label}</span>
                      <small>
                        {t(
                          v.status === "recommended"
                            ? "softwarePage.recommended"
                            : "softwarePage.alternative",
                        )}
                      </small>
                    </button>
                  ))}
                </div>
                <div
                  role="tabpanel"
                  id={uid + "-version-panel"}
                  aria-labelledby={uid + "-version-" + version.id}
                  className="software-version-panel"
                  data-version={version.id}
                >
                  <div className="software-platforms">
                    {version.platforms.map((p) => (
                      <span key={p}>{p}</span>
                    ))}
                  </div>
                  <p>{zh ? version.description : version.descriptionEn}</p>
                  <LinkGroup
                    kind="download"
                    links={version.downloadLinks}
                    status={r.status}
                    network={network}
                  />
                </div>
              </section>
            )}
            {!version && r.category === "developed" && (
              <p className="software-version-pending">
                {t("softwarePage.versionPending")}
              </p>
            )}
            <div className="software-link-columns">
              <LinkGroup
                kind="download"
                links={r.downloadLinks}
                status={r.status}
                network={network}
              />
              <LinkGroup
                kind="website"
                links={r.websiteLinks}
                status={r.status}
                network={network}
              />
              <LinkGroup
                kind="video"
                links={r.videoLinks}
                status={r.status}
                network={network}
              />
              <LinkGroup
                kind="pdf"
                links={r.pdfGuides}
                status={r.status}
                network={network}
              />
            </div>
            <LinkGroup
              kind="note"
              links={r.noteLinks ?? []}
              status={r.status}
              network={network}
            />
            {r.additionalTools.length > 0 && (
              <section className="software-extra-tools">
                <h4>{t("softwarePage.additionalTools")}</h4>
                {r.additionalTools.map((tool) => (
                  <div className="software-additional-tool" key={tool.id}>
                    <h5>{zh ? tool.title : tool.titleEn}</h5>
                    <p>{zh ? tool.description : tool.descriptionEn}</p>
                    {tool.requiresVpn && (
                      <p className="software-tools-vpn">
                        <Icon name="shield" />
                        {t("softwarePage.vpnRequired")}{" "}
                        <button type="button" onClick={onTailscale}>
                          {t("softwarePage.goTailscale")} ↗
                        </button>
                      </p>
                    )}
                    {tool.requiresVpn && (
                      <p className="software-network-hint">
                        {t("softwarePage.vpnInstruction")}
                      </p>
                    )}
                    {tool.websiteLinks?.some((link) => link.networkUrls) && (
                      <NetworkSelector value={network} onChange={setNetwork} />
                    )}
                    <LinkGroup
                      kind="website"
                      links={tool.websiteLinks ?? []}
                      status="lab"
                      network={network}
                    />
                    <LinkGroup
                      kind="download"
                      links={tool.downloadLinks}
                      status="lab"
                      network={network}
                    />
                  </div>
                ))}
              </section>
            )}
          </div>
        </div>
      </div>
    </article>
  );
}
