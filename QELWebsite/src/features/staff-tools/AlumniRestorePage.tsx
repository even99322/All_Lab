import { useEffect, useMemo, useState } from "react";
import { isStaff, useSession } from "../auth/session";
import {
  WebDataError,
  webData,
  type AlumniEntryServer,
} from "../../services/webData";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Dialog } from "../../components/feedback/Dialog";
import { Button } from "../../components/primitives/Button";
import { Icon } from "../../components/primitives/Icon";
import { alumniMembers } from "../../content/members";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";
import {
  changedFields,
  emptyFields,
  loadStore,
  saveCard,
  writeStore,
  type AlumniFields,
  type AlumniStore,
  type AlumniVersion,
} from "../alumni-editor/alumniCards";
import "./staff-tools.css";

/**
 * Staff restore an alumni card to an earlier version (approved 2026-12-03).
 * The shared alumni account cannot tell who edited, so every save keeps the
 * previous version (up to 10). Restoring is itself saved as a new version,
 * so it can be undone the same way.
 */
export function AlumniRestorePage() {
  const { locale, t } = useI18n();
  const zh = locale === "zh-TW";
  const copy = (en: string, tw: string) => (zh ? tw : en);
  const people = useMemo(
    () =>
      alumniMembers.map((record) => {
        const profile = record.content[locale];
        return {
          id: record.id,
          name: profile.name[locale],
          base: {
            ...emptyFields(
              profile.portrait?.stillSrc ?? profile.portrait?.src ?? "",
            ),
            graduatedYear: profile.graduatedYear
              ? String(profile.graduatedYear)
              : "",
          } as AlumniFields,
        };
      }),
    [locale],
  );
  const session = useSession();
  const server = session.status === "signed-in" && isStaff(session.user);
  const [store, setStore] = useState<AlumniStore>(() =>
    server ? {} : loadStore(),
  );
  const [loadState, setLoadState] = useState<
    "idle" | "loading" | "ready" | "failed"
  >("idle");
  const [pendings, setPendings] = useState<
    Record<string, NonNullable<AlumniEntryServer["pending"]>>
  >({});
  const pendingFrom = (cards: Record<string, AlumniEntryServer>) =>
    Object.fromEntries(
      Object.entries(cards)
        .filter(([, e]) => e.pending)
        .map(([id, e]) => [id, e.pending!]),
    );
  const toStore = (cards: Record<string, AlumniEntryServer>) => {
    const next: AlumniStore = {};
    for (const [id, e] of Object.entries(cards))
      if (e.current)
        next[id] = {
          current: e.current,
          versions: e.versions
            .filter((v) => v.fields)
            .map((v) => ({ at: v.at, fields: v.fields! })),
        };
    return next;
  };
  useEffect(() => {
    if (!server || loadState !== "idle") return;
    queueMicrotask(() => setLoadState("loading"));
    webData
      .alumni()
      .then((r) => {
        setStore(toStore(r.cards));
        setPendings(pendingFrom(r.cards));
        setLoadState("ready");
      })
      .catch(() => setLoadState("failed"));
  }, [server, loadState]);
  const [selected, setSelected] = useState<string | null>(null);
  const [pending, setPending] = useState<AlumniVersion | null>(null);
  const [message, setMessage] = useState<{
    tone: "ok" | "error";
    text: string;
  } | null>(null);
  const edited = people.filter((p) => store[p.id]?.versions.length);
  const person = people.find((p) => p.id === selected) ?? null;
  const entry = person ? store[person.id] : undefined;
  const fieldName = (k: keyof AlumniFields) =>
    ({
      photo: copy("Photo", "照片"),
      tag: copy("Tag line", "個性標註"),
      graduatedYear: copy("Graduation year", "畢業年份"),
      now: copy("Now", "目前去向"),
      links: copy("Links", "連結"),
    })[k];
  const describe = (f: AlumniFields) =>
    [
      f.tag && `「${f.tag}」`,
      f.graduatedYear,
      f.now,
      f.links.length ? `${f.links.length} ${copy("links", "個連結")}` : "",
    ]
      .filter(Boolean)
      .join(" · ") || copy("(empty)", "（空白）");

  const review = (id: string, name: string, approve: boolean) => {
    webData
      .reviewAlumni(id, approve)
      .then((r) => {
        setStore((st) => ({ ...st, ...toStore({ [id]: r.entry }) }));
        setPendings((m) => {
          const n = { ...m };
          delete n[id];
          return n;
        });
        setMessage({
          tone: "ok",
          text: approve
            ? copy(
                `${name}'s change is now public.`,
                `已核准，${name} 的卡片已公開更新。`,
              )
            : copy(
                `${name}'s change was rejected.`,
                `已退回 ${name} 的修改，公開卡片不變。`,
              ),
        });
      })
      .catch((e: unknown) =>
        setMessage({
          tone: "error",
          text:
            e instanceof WebDataError
              ? e.message
              : copy("Could not save.", "儲存失敗。"),
        }),
      );
  };
  const restore = () => {
    if (!person || !pending) return;
    if (server) {
      const at = pending.at;
      setPending(null);
      webData
        .restoreAlumni(person.id, at)
        .then((r) => {
          setStore((st) => ({ ...st, ...toStore({ [person.id]: r.entry }) }));
          setMessage({
            tone: "ok",
            text: copy(
              `${person.name}'s card was restored.`,
              `已還原 ${person.name} 的卡片。`,
            ),
          });
        })
        .catch((e: unknown) =>
          setMessage({
            tone: "error",
            text:
              e instanceof WebDataError
                ? e.message
                : copy("Could not restore.", "還原失敗。"),
          }),
        );
      return;
    }
    const next = saveCard(store, person.id, person.base, pending.fields);
    if (!writeStore(next)) {
      setMessage({
        tone: "error",
        text: copy("Could not save in this browser.", "無法儲存在這個瀏覽器。"),
      });
    } else {
      setStore(next);
      setMessage({
        tone: "ok",
        text: copy(
          `${person.name}'s card was restored.`,
          `已還原 ${person.name} 的卡片。`,
        ),
      });
    }
    setPending(null);
  };

  return (
    <main className="page-main workspace-page staff-page">
      <Breadcrumb
        items={[
          {
            label: t("workspace.page.dashboard.title"),
            href: routePaths.workspaceDashboard,
          },
          {
            label: t("workspace.page.administration.title"),
            href: routePaths.workspaceAdministration,
          },
          { label: t("workspace.page.alumniRestore.title") },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header className="staff-header">
        <p className="eyebrow">QEL / ADMINISTRATION</p>
        <h1>{t("workspace.page.alumniRestore.title")}</h1>
        <p className="lead">
          {copy(
            "Changes from the shared alumni account go public only after you approve them. Every published change keeps the previous version; restoring is kept as a version too.",
            "校友共用帳號的修改要你核准後才公開；每次公開都保留上一版，可以選舊版還原，還原本身也會留下一版。",
          )}
        </p>
      </header>
      <p className="staff-banner">
        <Icon name="shield" />
        {server
          ? loadState === "failed"
            ? copy(
                "The NAS website service did not answer. Reload to try again.",
                "NAS 的網站服務沒有回應，請重新整理再試。",
              )
            : copy(
                "Versions are read from the lab NAS. Restoring takes effect on the public card immediately.",
                "版本紀錄來自實驗室 NAS；還原後公開卡片就會改回來。",
              )
          : copy(
              "Not signed in as staff: versions are read from this browser only.",
              "目前不是以工作人員登入：版本紀錄只來自這個瀏覽器。",
            )}
      </p>
      {message && (
        <p
          className={`staff-message staff-message--${message.tone}`}
          role={message.tone === "error" ? "alert" : "status"}
        >
          {message.text}
        </p>
      )}
      {server && loadState === "ready" && (
        <section className="staff-card" aria-labelledby="approve-title">
          <h2 id="approve-title">
            {copy("Waiting for approval", "待核准的修改")}{" "}
            <small>{Object.keys(pendings).length}</small>
          </h2>
          {Object.keys(pendings).length ? (
            <ul className="staff-versions">
              {Object.entries(pendings).map(([id, p]) => {
                const name = people.find((x) => x.id === id)?.name ?? id;
                const cur = store[id]?.current;
                const diff = cur ? changedFields(p.fields, cur) : [];
                return (
                  <li key={id}>
                    <div>
                      <strong>{name}</strong>{" "}
                      <time>
                        {new Date(p.at).toLocaleString(zh ? "zh-TW" : "en")}
                      </time>
                      <p>{describe(p.fields)}</p>
                      <small>
                        {cur
                          ? `${copy("Changes", "改了")}：${diff.map(fieldName).join("、") || copy("nothing", "沒有")}`
                          : copy(
                              "First edit of this card",
                              "這張卡片第一次修改",
                            )}
                        {cur
                          ? ` · ${copy("now", "目前")}：${describe(cur)}`
                          : ""}
                      </small>
                    </div>
                    <div className="staff-dialog-actions">
                      <Button
                        variant="outline"
                        onClick={() => review(id, name, false)}
                      >
                        {copy("Reject", "退回")}
                      </Button>
                      <Button onClick={() => review(id, name, true)}>
                        {copy("Approve", "核准公開")}
                      </Button>
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="staff-muted">
              {copy(
                "Nothing is waiting. Changes sent by the alumni account appear here.",
                "目前沒有待核准的修改；校友帳號送出的修改會出現在這裡。",
              )}
            </p>
          )}
        </section>
      )}
      <div className="staff-split">
        <section className="staff-card" aria-labelledby="restore-who">
          <h2 id="restore-who">{copy("Edited cards", "有修改紀錄的卡片")}</h2>
          {edited.length ? (
            <ul className="staff-pick">
              {edited.map((p) => (
                <li key={p.id}>
                  <button
                    aria-pressed={p.id === selected}
                    onClick={() => setSelected(p.id)}
                  >
                    <strong>{p.name}</strong>
                    <small>
                      {store[p.id]!.versions.length}{" "}
                      {copy("earlier versions", "個舊版")}
                    </small>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="staff-muted">
              {copy(
                "No alumni card has been edited yet.",
                "目前還沒有校友修改過卡片。",
              )}{" "}
              <Link to={routePaths.workspaceAlumni}>
                {copy("Open the alumni editor", "開啟校友卡片編輯")} →
              </Link>
            </p>
          )}
        </section>
        <section className="staff-card" aria-labelledby="restore-versions">
          <h2 id="restore-versions">
            {person ? person.name : copy("Versions", "版本")}
          </h2>
          {person && entry ? (
            <>
              <div className="staff-current">
                <span>{copy("Current", "目前")}</span>
                <p>{describe(entry.current)}</p>
              </div>
              <ol className="staff-versions">
                {entry.versions.map((v, i) => {
                  const diff = changedFields(v.fields, entry.current);
                  return (
                    <li key={`${v.at}${i}`}>
                      <div>
                        <time>
                          {new Date(v.at).toLocaleString(zh ? "zh-TW" : "en")}
                        </time>
                        <p>{describe(v.fields)}</p>
                        <small>
                          {diff.length
                            ? `${copy("Differs in", "與目前不同")}：${diff.map(fieldName).join("、")}`
                            : copy("Same as current", "與目前相同")}
                        </small>
                      </div>
                      <Button
                        variant="outline"
                        disabled={!diff.length}
                        onClick={() => setPending(v)}
                      >
                        {copy("Restore", "還原這版")}
                      </Button>
                    </li>
                  );
                })}
              </ol>
            </>
          ) : (
            <p className="staff-muted">
              {copy("Pick a card on the left.", "請從左邊選一張卡片。")}
            </p>
          )}
        </section>
      </div>
      {pending && person && (
        <Dialog
          open
          title={copy("Restore this version?", "確定還原這一版？")}
          onClose={() => setPending(null)}
          closeLabel={copy("Close dialog", "關閉對話框")}
          className="staff-dialog"
        >
          <p>
            <strong>{person.name}</strong> ·{" "}
            {new Date(pending.at).toLocaleString(zh ? "zh-TW" : "en")}
          </p>
          <p>{describe(pending.fields)}</p>
          <div className="staff-dialog-actions">
            <Button variant="outline" onClick={() => setPending(null)}>
              {copy("Cancel", "取消")}
            </Button>
            <Button onClick={restore}>{copy("Restore", "確定還原")}</Button>
          </div>
        </Dialog>
      )}
    </main>
  );
}
