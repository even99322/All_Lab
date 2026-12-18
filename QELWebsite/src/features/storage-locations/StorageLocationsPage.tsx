import { useEffect, useId, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { usePageMotion } from "../../motion/usePageMotion";
import { routePaths } from "../../routes/routeDefinitions";
import { isStaff, useSession } from "../auth/session";
import {
  CONTENT_KINDS,
  isLocationList,
  nasLocations,
  DEFAULT_QUOTA_GB,
  MAX_LOCATIONS,
  NAME_MAX,
  loadLocations,
  move,
  newLocation,
  plannedFor,
  STOP_RATIO,
  WARN_RATIO,
  validName,
  warnings,
  writeLocations,
  type ContentKind,
  type Provider,
  type StorageLocation,
  type Usage,
} from "./storageLocations";
import {
  demoConnector,
  formatBytes,
  formatGB,
  nasConnector,
  saveNasLocations,
  type NasStorage,
  pendingConnector,
  type DriveConnector,
  type DriveStatus,
} from "./driveConnector";
import "./storage-locations.css";

/** Staff view: decide which drive holds each kind of file. Local preview only. */
export function StorageLocationsPage({
  connector = pendingConnector,
}: {
  connector?: DriveConnector;
}) {
  const { locale, t } = useI18n();
  const zh = locale === "zh-TW";
  const copy = (en: string, tw: string) => (zh ? tw : en);
  const motionRef = usePageMotion("storage-locations");
  const formId = useId();
  const session = useSession();
  // Signed in as staff on the live site: the lab NAS is the storage.
  const server = session.status === "signed-in" && isStaff(session.user);
  const [nas, setNas] = useState<NasStorage | null>(null);
  const nasLive = useMemo(() => nasConnector(setNas), []);
  const [locations, setLocations] = useState<StorageLocation[]>(() =>
    server ? nasLocations() : loadLocations(),
  );
  const [planLoaded, setPlanLoaded] = useState(false);
  useEffect(() => {
    if (!server || planLoaded || !nas) return;
    queueMicrotask(() => {
      setPlanLoaded(true);
      if (isLocationList(nas.locations)) setLocations(nas.locations);
    });
  }, [server, planLoaded, nas]);
  const [status, setStatus] = useState("");
  const [adding, setAdding] = useState(false);
  const [demo, setDemo] = useState(false);
  const [drive, setDrive] = useState<Record<string, DriveStatus>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const order = locations.map((l) => l.id).join("|");
  const active = useMemo(
    () =>
      demo ? demoConnector(order.split("|")) : server ? nasLive : connector,
    [demo, connector, order, server, nasLive],
  );
  useEffect(() => {
    let alive = true;
    Promise.all(
      order
        .split("|")
        .map(async (id) => [id, await active.status(id)] as const),
    ).then((entries) => {
      if (alive) setDrive(Object.fromEntries(entries));
    });
    return () => {
      alive = false;
    };
  }, [active, order]);
  const usage: Record<string, Usage> = Object.fromEntries(
    Object.entries(drive).map(([id, d]) => [
      id,
      d.state === "connected" ? d.usage : null,
    ]),
  );
  const runConnect = async (l: StorageLocation) => {
    setBusy(l.id);
    const result = await active.connect(l.id);
    setBusy(null);
    if (result.ok) {
      setDrive((d) => ({ ...d, [l.id]: result.status }));
      setStatus(copy(`${l.name} connected.`, `「${l.name}」已連線。`));
    } else
      setStatus(
        result.reason === "unavailable"
          ? copy(
              "The storage backend is not running yet, so nothing can connect (local preview).",
              "儲存後端尚未啟用，現在還不能連線（本機預覽）。",
            )
          : result.reason === "denied"
            ? copy("Authorization was declined.", "授權被拒絕，沒有連線。")
            : copy("Could not connect. Try again.", "連線失敗，請再試一次。"),
      );
  };
  const runDisconnect = async (l: StorageLocation) => {
    if (
      !window.confirm(
        copy(
          `Disconnect ${l.name}? Files already there stay; new uploads stop going to it.`,
          `中斷「${l.name}」的連線？已上傳的檔案會留著，只是不再往這裡存新檔案。`,
        ),
      )
    )
      return;
    const next = await active.disconnect(l.id);
    setDrive((d) => ({ ...d, [l.id]: next }));
    setStatus(copy(`${l.name} disconnected.`, `已中斷「${l.name}」。`));
  };
  const refresh = async (l: StorageLocation) => {
    setBusy(l.id);
    const next = await active.status(l.id);
    setBusy(null);
    setDrive((d) => ({ ...d, [l.id]: next }));
    setStatus(copy("Capacity refreshed.", "容量已更新。"));
  };
  const [form, setForm] = useState({
    name: "",
    provider: "google-drive" as Provider,
    quotaGB: DEFAULT_QUOTA_GB,
    kinds: [] as ContentKind[],
  });

  const kindName: Record<ContentKind, string> = {
    thesis: copy("Thesis PDFs", "論文 PDF"),
    knowledge: copy("Knowledge-base images", "知識庫圖片"),
    journal: copy("Workstation journal images", "工作站日誌圖片"),
    avatar: copy("Avatars and alumni cards", "頭像與校友卡片"),
    backup: copy("Database backups", "資料庫備份"),
  };
  const providerName: Record<Provider, string> = {
    nas: copy("Lab NAS", "實驗室 NAS"),
    "google-drive": copy("Google Drive", "Google 雲端硬碟"),
    other: copy("Other", "其他"),
  };

  const commit = (next: StorageLocation[], message: string) => {
    if (server) {
      void saveNasLocations(next).then((ok) => {
        if (ok) {
          setLocations(next);
          setStatus(message);
        } else setStatus(copy("Could not save to the NAS.", "存到 NAS 失敗。"));
      });
      return;
    }
    if (!writeLocations(next)) {
      setStatus(
        copy("Could not save in this browser.", "無法儲存在這個瀏覽器。"),
      );
      return;
    }
    setLocations(next);
    setStatus(message);
  };
  const patch = (id: string, change: Partial<StorageLocation>) =>
    commit(
      locations.map((l) => (l.id === id ? { ...l, ...change } : l)),
      server
        ? copy("Saved to the lab NAS.", "已存到實驗室 NAS。")
        : copy("Saved in this browser.", "已儲存在這個瀏覽器。"),
    );
  const toggleKind = (l: StorageLocation, kind: ContentKind) =>
    patch(l.id, {
      kinds: l.kinds.includes(kind)
        ? l.kinds.filter((k) => k !== kind)
        : CONTENT_KINDS.filter((k) => k === kind || l.kinds.includes(k)),
    });
  const remove = (l: StorageLocation) => {
    if (
      !window.confirm(
        copy(
          `Remove “${l.name}” from this plan? Files are not touched.`,
          `從規劃中移除「${l.name}」？不會動到雲端上的檔案。`,
        ),
      )
    )
      return;
    commit(
      locations.filter((x) => x.id !== l.id),
      copy(`Removed ${l.name}.`, `已移除「${l.name}」。`),
    );
  };
  const formValid =
    validName(form.name) &&
    Number.isFinite(form.quotaGB) &&
    form.quotaGB > 0 &&
    !locations.some((l) => l.name === form.name.trim());
  const add = (event: FormEvent) => {
    event.preventDefault();
    if (!formValid || locations.length >= MAX_LOCATIONS) return;
    const created = newLocation(locations, form);
    commit(
      [...locations, created],
      copy(`Added ${created.name}.`, `已新增「${created.name}」。`),
    );
    setForm({
      name: "",
      provider: "google-drive",
      quotaGB: DEFAULT_QUOTA_GB,
      kinds: [],
    });
    setAdding(false);
  };
  const nameOf = (id: string) => locations.find((l) => l.id === id)?.name;
  const issues = warnings(locations, usage);

  return (
    <main ref={motionRef} className="page-main workspace-page storage-page">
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
          { label: t("workspace.page.storage.title") },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header className="storage-header">
        <p className="eyebrow">QEL / STORAGE</p>
        <h1>{t("workspace.page.storage.title")}</h1>
        <p className="lead">
          {server
            ? copy(
                "Every kind of file is kept on the lab NAS. Another drive can be added later.",
                "每種檔案都存在實驗室 NAS；之後要再加別的硬碟也可以。",
              )
            : copy(
                "Choose which drive keeps each kind of file. Start with one; add another any time.",
                "決定每種檔案存在哪個雲端硬碟。先用一個，之後隨時可以再加。",
              )}
        </p>
      </header>
      <p className="storage-notice">
        <Icon name="shield" />
        <span>
          {server
            ? nas
              ? copy(
                  "Connected to the lab NAS. Capacity is the NAS volume's, reported by the NAS; sizes below are the folders in the NAS website folder.",
                  "已接上實驗室 NAS。容量是 NAS 回報的磁碟容量；下面的大小是 NAS「實驗室網站」資料夾裡各資料夾目前的大小。",
                )
              : copy(
                  "Asking the lab NAS for its capacity…",
                  "正在向實驗室 NAS 查容量…",
                )
            : copy(
                "Local preview: no drive is connected. Sign in as staff to use the lab NAS.",
                "本機預覽：尚未連線。以工作人員登入後就會使用實驗室 NAS。",
              )}
        </span>
      </p>
      {!server && (
        <label className="storage-demo-toggle">
          <input
            type="checkbox"
            checked={demo}
            onChange={(e) => {
              setDemo(e.target.checked);
              setStatus("");
            }}
          />
          {copy(
            "Preview the connected screen with sample numbers",
            "示範：用假數字看看連線後的樣子",
          )}
        </label>
      )}

      <section className="storage-section" aria-labelledby="storage-routes">
        <h2 id="storage-routes">
          {copy("Where each file goes", "每種檔案存到哪裡")}
        </h2>
        <ul className="storage-routes">
          {CONTENT_KINDS.map((kind) => {
            const target = plannedFor(kind, locations);
            return (
              <li key={kind} data-missing={!target || undefined}>
                <span>{kindName[kind]}</span>
                <Icon name="arrow" />
                <strong>
                  {target ? target.name : copy("Nowhere yet", "還沒有地方存")}
                </strong>
                {server && target?.provider === "nas" && nas?.folders[kind] && (
                  <small className="storage-folder">
                    {nas.folders[kind]!.paths.length
                      ? `${nas.folders[kind]!.paths.join("、")} · ${formatBytes(nas.folders[kind]!.bytes)}（${nas.folders[kind]!.files} ${copy("files", "個檔案")}）`
                      : (nas.folders[kind]!.note ?? "")}
                  </small>
                )}
              </li>
            );
          })}
        </ul>
        {issues.length > 0 && (
          <ul className="storage-warnings">
            {issues.map((w) => (
              <li key={`${w.type}-${"kind" in w ? w.kind : w.locationId}`}>
                {w.type === "uncovered"
                  ? copy(
                      `${kindName[w.kind]} has no drive. Tick it on one below.`,
                      `「${kindName[w.kind]}」沒有地方存，請在下方某個雲端硬碟勾選它。`,
                    )
                  : w.type === "backup-with-originals"
                    ? copy(
                        `Backups and originals are both in ${nameOf(w.locationId)}. After adding a second drive, move backups there.`,
                        `備份和正本都在「${nameOf(w.locationId)}」。加第二個雲端硬碟後，建議把備份移過去。`,
                      )
                    : copy(
                        `${nameOf(w.locationId)} is nearly full.`,
                        `「${nameOf(w.locationId)}」快滿了。`,
                      )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="storage-section" aria-labelledby="storage-drives">
        <div className="storage-section-heading">
          <h2 id="storage-drives">
            {server ? copy("Storage", "儲存空間") : copy("Drives", "雲端硬碟")}
          </h2>
          <span>
            {copy(
              "Earlier in the list is used first.",
              "排越前面越先使用；滿了才換下一個。",
            )}
          </span>
        </div>
        <ol className="storage-drives">
          {locations.map((l, index) => {
            const d = drive[l.id] ?? { state: "disconnected" as const };
            const ratio =
              d.state === "connected"
                ? d.usage.usedBytes / d.usage.quotaBytes
                : 0;
            const level =
              ratio >= STOP_RATIO
                ? "stop"
                : ratio >= WARN_RATIO
                  ? "warn"
                  : "ok";
            return (
              <li key={l.id} data-paused={!l.active || undefined}>
                <article aria-label={l.name}>
                  <header>
                    <span className="storage-order">{index + 1}</span>
                    <div>
                      <h3>{l.name}</h3>
                      <p>
                        {providerName[l.provider]} ·{" "}
                        {l.provider === "nas"
                          ? copy("capacity from the NAS", "容量由 NAS 回報")
                          : copy(
                              `up to ${l.quotaGB} GB`,
                              `上限 ${l.quotaGB} GB`,
                            )}{" "}
                        ·{" "}
                        {!l.active
                          ? copy("paused", "已暫停")
                          : d.state === "connected"
                            ? copy("connected", "已連線")
                            : d.state === "expired"
                              ? copy("authorization expired", "授權已失效")
                              : copy("not connected", "尚未連線")}
                      </p>
                    </div>
                    <span className="storage-state" data-state={d.state}>
                      {d.state === "connected"
                        ? copy("Connected", "已連線")
                        : d.state === "expired"
                          ? copy("Expired", "需重新授權")
                          : copy("Offline", "未連線")}
                    </span>
                  </header>
                  {d.state === "connected" ? (
                    <div className="storage-capacity" data-level={level}>
                      <div
                        className="storage-meter"
                        role="meter"
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={Math.round(ratio * 100)}
                        aria-label={copy("Used capacity", "已用容量")}
                      >
                        <span
                          style={{ width: `${Math.min(100, ratio * 100)}%` }}
                        />
                      </div>
                      <p>
                        {copy(
                          `${formatGB(d.usage.usedBytes)} of ${formatGB(d.usage.quotaBytes)} GB used (${Math.round(ratio * 100)}%)`,
                          `已用 ${formatGB(d.usage.usedBytes)} / ${formatGB(d.usage.quotaBytes)} GB（${Math.round(ratio * 100)}%）`,
                        )}
                        {level === "stop"
                          ? copy(
                              " · new uploads stopped",
                              " · 已停止存入新檔案",
                            )
                          : level === "warn"
                            ? copy(" · nearly full", " · 快滿了")
                            : ""}
                        {active.demo && (
                          <em>{copy(" · sample numbers", " · 示範數字")}</em>
                        )}
                      </p>
                    </div>
                  ) : (
                    <div className="storage-capacity">
                      <div
                        className="storage-meter storage-meter-unknown"
                        role="img"
                        aria-label={copy(
                          "Capacity unknown until connected",
                          "連線前不知道已用容量",
                        )}
                      >
                        <span />
                      </div>
                      <p>
                        {copy(
                          "Capacity appears after connecting.",
                          "連線後才會顯示容量。",
                        )}
                      </p>
                    </div>
                  )}
                  <div className="storage-connect">
                    {d.state === "connected" ? (
                      <>
                        <button
                          type="button"
                          disabled={busy === l.id}
                          onClick={() => refresh(l)}
                        >
                          {copy("Refresh capacity", "重新整理容量")}
                        </button>
                        {l.provider !== "nas" && (
                          <button
                            type="button"
                            onClick={() => runDisconnect(l)}
                          >
                            {copy("Disconnect", "中斷連線")}
                          </button>
                        )}
                      </>
                    ) : (
                      <button
                        type="button"
                        className="primary"
                        disabled={busy === l.id}
                        aria-label={copy(
                          `Connect ${l.name}`,
                          `連線「${l.name}」`,
                        )}
                        onClick={() => runConnect(l)}
                      >
                        {busy === l.id
                          ? copy("Connecting…", "連線中…")
                          : d.state === "expired"
                            ? copy("Authorize again", "重新授權")
                            : copy("Connect", "連線")}
                      </button>
                    )}
                  </div>
                  <fieldset>
                    <legend>{copy("Stores", "存放內容")}</legend>
                    {CONTENT_KINDS.map((kind) => (
                      <label key={kind}>
                        <input
                          type="checkbox"
                          checked={l.kinds.includes(kind)}
                          onChange={() => toggleKind(l, kind)}
                        />
                        {kindName[kind]}
                      </label>
                    ))}
                  </fieldset>
                  <div className="storage-actions">
                    <button
                      type="button"
                      disabled={index === 0}
                      onClick={() =>
                        commit(
                          move(locations, l.id, -1),
                          copy("Order saved.", "順序已儲存。"),
                        )
                      }
                    >
                      {copy("Move up", "上移")}
                    </button>
                    <button
                      type="button"
                      disabled={index === locations.length - 1}
                      onClick={() =>
                        commit(
                          move(locations, l.id, 1),
                          copy("Order saved.", "順序已儲存。"),
                        )
                      }
                    >
                      {copy("Move down", "下移")}
                    </button>
                    <button
                      type="button"
                      onClick={() => patch(l.id, { active: !l.active })}
                    >
                      {l.active
                        ? copy("Pause", "暫停使用")
                        : copy("Resume", "恢復使用")}
                    </button>
                    <button
                      type="button"
                      className="storage-remove"
                      disabled={locations.length === 1}
                      onClick={() => remove(l)}
                    >
                      {copy("Remove", "移除")}
                    </button>
                  </div>
                </article>
              </li>
            );
          })}
        </ol>

        {adding ? (
          <form
            className="storage-add"
            aria-labelledby={`${formId}-title`}
            onSubmit={add}
          >
            <h3 id={`${formId}-title`}>
              {copy("Add a drive", "新增雲端硬碟")}
            </h3>
            <label>
              {copy("Name", "名稱")}
              <input
                type="text"
                value={form.name}
                maxLength={NAME_MAX}
                placeholder={copy(
                  "e.g. Google Drive B",
                  "例如：Google 雲端硬碟 B",
                )}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
            </label>
            <label>
              {copy("Type", "類型")}
              <select
                value={form.provider}
                onChange={(e) =>
                  setForm({ ...form, provider: e.target.value as Provider })
                }
              >
                <option value="google-drive">
                  {providerName["google-drive"]}
                </option>
                <option value="other">{providerName.other}</option>
              </select>
            </label>
            <label>
              {copy("Capacity (GB)", "容量上限（GB）")}
              <input
                type="number"
                min={1}
                step={1}
                value={form.quotaGB}
                onChange={(e) =>
                  setForm({ ...form, quotaGB: Number(e.target.value) })
                }
              />
            </label>
            <fieldset>
              <legend>{copy("Stores", "存放內容")}</legend>
              {CONTENT_KINDS.map((kind) => (
                <label key={kind}>
                  <input
                    type="checkbox"
                    checked={form.kinds.includes(kind)}
                    onChange={() =>
                      setForm({
                        ...form,
                        kinds: form.kinds.includes(kind)
                          ? form.kinds.filter((k) => k !== kind)
                          : [...form.kinds, kind],
                      })
                    }
                  />
                  {kindName[kind]}
                </label>
              ))}
            </fieldset>
            <p className="storage-hint">
              {copy(
                "You can leave contents empty and assign them later.",
                "存放內容可以先不勾，之後再分配。",
              )}
            </p>
            <div className="storage-actions">
              <button type="submit" className="primary" disabled={!formValid}>
                {copy("Add", "新增")}
              </button>
              <button type="button" onClick={() => setAdding(false)}>
                {copy("Cancel", "取消")}
              </button>
            </div>
          </form>
        ) : (
          <button
            type="button"
            className="storage-add-open"
            disabled={locations.length >= MAX_LOCATIONS}
            onClick={() => setAdding(true)}
          >
            + {copy("Add a drive", "新增雲端硬碟")}
          </button>
        )}
        <p role="status" className="storage-status">
          {status}
        </p>
      </section>
    </main>
  );
}
