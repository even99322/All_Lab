import { useFilePreview } from "./useFilePreview";
import { useCallback, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Button } from "../../components/primitives/Button";
import { Dialog } from "../../components/feedback/Dialog";
import {
  PrototypeFrame,
  Label,
  TagList,
  DemoBadge,
  DateLabel,
  Empty,
  Fields,
  OperationError,
  Confirm,
  type Field,
} from "./shared";
import {
  usePrototype,
  useCopy,
  categoryNames,
  statusNames,
  tags,
  bytes,
} from "./prototype-data";
import { PrototypeProvider } from "./PrototypeProvider";
import {
  categories,
  LOCAL_MEMBER,
  type Project,
  type Collection,
  type EntityMap,
  type PrototypeState,
} from "./types";
import { searchProjects, projectActivity } from "./repository";
import { MarkdownBody } from "./editor";
import { ResourceUpload } from "./files";
import { JournalPanel } from "./JournalPanel";
const sections = [
  "overview",
  "journal",
  "experiments",
  "data",
  "notebook",
  "tasks",
  "files",
  "members",
  "activity",
] as const;
const sectionNames: Record<string, [string, string]> = {
  overview: ["Overview", "總覽"],
  journal: ["Work journal", "工作日誌"],
  experiments: ["Experiments", "實驗紀錄"],
  data: ["Data Center", "資料中心"],
  notebook: ["Notebook", "研究筆記"],
  tasks: ["Tasks", "任務"],
  files: ["Files", "檔案"],
  members: ["Members", "成員"],
  activity: ["Activity", "活動"],
};
const entityNames: Record<Collection, [string, string]> = {
  projects: ["project", "專案"],
  experiments: ["experiment", "實驗"],
  datasets: ["dataset", "資料集"],
  notes: ["note", "筆記"],
  tasks: ["task", "任務"],
  files: ["file", "檔案"],
  articles: ["article", "文章"],
};
function Workstation() {
  const { state, repository, run, busy } = usePrototype(),
    { copy, zh } = useCopy(),
    [params, setParams] = useSearchParams(),
    [dialog, setDialog] = useState<{
      kind: Collection;
      id?: string;
      overrides?: Record<string, string | string[]>;
    } | null>(null),
    [removing, setRemoving] = useState<{
      kind: Collection;
      id: string;
      revision: number;
    } | null>(null),
    [upload, setUpload] = useState(false),
    [memberDialog, setMemberDialog] = useState(false),
    [removeMember, setRemoveMember] = useState<string | null>(null),
    [linkFile, setLinkFile] = useState(false),
    [query, setQuery] = useState(""),
    [taskFilter, setTaskFilter] = useState("");
  const preview = useFilePreview();
  const closeDialog = useCallback(() => setDialog(null), []),
    closeRemoving = useCallback(() => setRemoving(null), []),
    closeUpload = useCallback(() => setUpload(false), []),
    closeMembers = useCallback(() => setMemberDialog(false), []),
    closeRemoveMember = useCallback(() => setRemoveMember(null), []),
    closeLink = useCallback(() => setLinkFile(false), []);
  const projectId = params.get("project"),
    project = state?.projects.find((p) => p.id === projectId),
    raw = params.get("section") ?? "overview",
    section = sections.includes(raw as never) ? raw : "overview";
  const change = (next: Record<string, string | null>) =>
    setParams((old) => {
      const p = new URLSearchParams(old);
      for (const [k, v] of Object.entries(next)) {
        if (v) p.set(k, v);
        else p.delete(k);
      }
      return p;
    });
  const goto = (p: Project, s = "overview") =>
    change({ project: p.id, section: s });
  const edit = (
    kind: Collection,
    id?: string,
    overrides?: Record<string, string | string[]>,
  ) => setDialog({ kind, id, overrides });
  const remove = (kind: Collection, row: { id: string; revision: number }) =>
    setRemoving({ kind, id: row.id, revision: row.revision });
  const projectRows = <
    K extends "experiments" | "datasets" | "notes" | "tasks",
  >(
    kind: K,
  ): EntityMap[K][] =>
    ((state?.[kind] ?? []) as EntityMap[K][])
      .filter(
        (x) =>
          x.projectId === projectId &&
          JSON.stringify(x).toLowerCase().includes(query.toLowerCase()),
      )
      .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
  const actions = (kind: Collection, row: { id: string; revision: number }) => (
    <div className="wp-row-actions">
      <button onClick={() => edit(kind, row.id)}>{copy("Edit", "編輯")}</button>
      <button onClick={() => remove(kind, row)}>
        {copy("Delete", "刪除")}
      </button>
    </div>
  );
  return (
    <PrototypeFrame
      module="workstation"
      title={project ? project.name : copy("Workstation", "工作站")}
      subtitle={
        project
          ? project.description
          : copy(
              "Your research, connected. From a question to a reproducible record.",
              "串起研究問題、實驗與資料，留下可追溯的工作紀錄。",
            )
      }
      crumbs={
        projectId
          ? [{ label: "Workstation", href: "/workspace/workstations" }]
          : []
      }
      actions={
        project ? (
          <>
            <Button
              variant="outline"
              onClick={() => change({ project: null, section: null })}
            >
              {copy("All projects", "全部專案")}
            </Button>
            <Button onClick={() => edit("projects", project.id)}>
              {copy("Edit project", "編輯專案")}
            </Button>
          </>
        ) : (
          <Button disabled={!state} onClick={() => edit("projects")}>
            {copy("Create project", "建立專案")}
          </Button>
        )
      }
    >
      {state && project ? (
        <>
          <div className="wp-project-meta">
            <DemoBadge demo={project.demo} />
            <Label value={project.status} />
            <span>
              <Label value={project.type} />
            </span>
            <span>
              <Label value={project.visibility} />
            </span>
            <span>rev {project.revision}</span>
            <DateLabel value={project.updatedAt} />
            <TagList values={project.tags} />
          </div>
          <nav
            className="wp-project-nav"
            aria-label={copy("Project sections", "專案區域")}
          >
            {sections.map((s) => (
              <button
                key={s}
                aria-current={s === section ? "page" : undefined}
                onClick={() => {
                  setQuery("");
                  change({ section: s });
                }}
              >
                {sectionNames[s]![zh ? 1 : 0]}
              </button>
            ))}
          </nav>
          {section === "overview" ? (
            <>
              <div className="wp-project-overview">
                <section>
                  <div className="wp-section-heading">
                    <h2>{copy("Project overview", "專案摘要")}</h2>
                    <div className="wp-row-actions">
                      <button
                        disabled={busy}
                        onClick={() =>
                          void run(
                            () =>
                              repository.save(
                                "projects",
                                project.id,
                                {
                                  status:
                                    project.status === "archived"
                                      ? "active"
                                      : "archived",
                                },
                                project.revision,
                              ),
                            copy(
                              "Project state saved locally.",
                              "專案狀態已儲存於本機。",
                            ),
                          )
                        }
                      >
                        {project.status === "archived"
                          ? copy("Restore project", "恢復專案")
                          : copy("Archive project", "封存專案")}
                      </button>
                      <button onClick={() => remove("projects", project)}>
                        {copy("Delete project", "刪除專案")}
                      </button>
                    </div>
                  </div>
                  <p className="wp-prose">{project.description}</p>
                  <h3>{copy("People & responsibility", "人員與分工")}</h3>
                  {project.members.map((m) => (
                    <p key={m.memberId}>
                      {state.members.find((x) => x.id === m.memberId)?.name} ·{" "}
                      <Label value={m.role} />
                    </p>
                  ))}
                  <p className="wp-muted">
                    {copy(
                      "Roles and visibility are local workflow metadata. They do not grant access to real laboratory data.",
                      "角色與可見性僅是本機流程資料，不會授予真實實驗室資料的存取權。",
                    )}
                  </p>
                </section>
                <section>
                  <h2>{copy("Methods & knowledge", "方法與知識")}</h2>
                  {project.sopIds.length ? (
                    project.sopIds.map((id) => (
                      <p key={id}>
                        <Link to={"/workspace/academy?article=" + id}>
                          {state.articles.find((a) => a.id === id)?.title} ↗
                        </Link>
                      </p>
                    ))
                  ) : (
                    <p>
                      {copy(
                        "Link Academy articles in Edit project.",
                        "可在「編輯專案」連結 Academy 文章。",
                      )}
                    </p>
                  )}
                  <ResearchTools />
                </section>
              </div>
              <div className="wp-two-columns">
                <SummaryList
                  title={copy("Recent experiments", "近期實驗")}
                  rows={state.experiments
                    .filter((e) => e.projectId === project.id)
                    .slice()
                    .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
                    .slice(0, 4)
                    .map((e) => ({ id: e.id, title: e.name, detail: e.date }))}
                  onOpen={() => goto(project, "experiments")}
                />
                <SummaryList
                  title={copy("Open tasks", "未完成任務")}
                  rows={state.tasks
                    .filter(
                      (t) => t.projectId === project.id && t.status !== "done",
                    )
                    .slice(0, 4)
                    .map((t) => ({ id: t.id, title: t.title, detail: t.due }))}
                  onOpen={() => goto(project, "tasks")}
                />
                <SummaryList
                  title={copy("Recent files", "近期檔案")}
                  rows={project.fileIds.slice(-4).map((id) => {
                    const f = state.files.find((x) => x.id === id)!;
                    return { id, title: f.name, detail: bytes(f.size) };
                  })}
                  onOpen={() => goto(project, "files")}
                />
                <ActivityList
                  rows={projectActivity(state, project).slice(0, 5)}
                />
              </div>
            </>
          ) : section === "journal" ? (
            <JournalPanel projectId={project.id} projectName={project.name} />
          ) : section === "members" ? (
            <section>
              <div className="wp-section-heading">
                <h2>{copy("Project members", "專案成員")}</h2>
                <Button onClick={() => setMemberDialog(true)}>
                  {copy("Add demo member", "新增示範成員")}
                </Button>
              </div>
              <p className="wp-muted">
                {copy(
                  "Prototype only. Owner transfer changes local metadata, not real website staff privileges. Removing a member unassigns their project tasks.",
                  "僅供雛形操作。擁有者交接只修改本機資料，不影響真正的網站人員權限；移除成員後，其任務將取消指派。",
                )}
              </p>
              {project.members.map((m) => (
                <div className="wp-file-row" key={m.memberId}>
                  <div>
                    <strong>
                      {state.members.find((x) => x.id === m.memberId)?.name}
                    </strong>
                    <p>
                      {m.memberId === LOCAL_MEMBER
                        ? copy("Local prototype author", "本機雛形作者")
                        : "DEMO"}
                    </p>
                  </div>
                  <label className="wp-field">
                    <span>{copy("Project role", "專案角色")}</span>
                    <select
                      aria-label={copy("Project role", "專案角色")}
                      value={m.role}
                      onChange={(e) =>
                        void run(
                          () =>
                            repository.memberRole(
                              project.id,
                              m.memberId,
                              e.target.value as "owner" | "editor" | "viewer",
                            ),
                          copy(
                            "Local project role updated.",
                            "本機專案角色已更新。",
                          ),
                        )
                      }
                    >
                      {["owner", "editor", "viewer"].map((r) => (
                        <option value={r} key={r}>
                          {statusNames[r]![zh ? 1 : 0]}
                        </option>
                      ))}
                    </select>
                  </label>
                  <Button
                    variant="outline"
                    onClick={() => setRemoveMember(m.memberId)}
                  >
                    {copy("Remove member", "移除成員")}
                  </Button>
                </div>
              ))}
            </section>
          ) : section === "activity" ? (
            <ActivityList rows={projectActivity(state, project)} />
          ) : (
            <section>
              <div className="wp-section-heading">
                <h2>{sectionNames[section]![zh ? 1 : 0]}</h2>
                <div className="wp-actions">
                  {section === "files" ? (
                    <>
                      <Button
                        variant="outline"
                        onClick={() => setLinkFile(true)}
                      >
                        {copy("Link existing file", "連結既有檔案")}
                      </Button>
                      <Button onClick={() => setUpload(true)}>
                        {copy("Add local file", "新增本機檔案")}
                      </Button>
                    </>
                  ) : (
                    <Button
                      onClick={() =>
                        edit(
                          section === "data"
                            ? "datasets"
                            : section === "notebook"
                              ? "notes"
                              : (section as Collection),
                        )
                      }
                    >
                      {section === "experiments"
                        ? copy("Create experiment", "建立實驗")
                        : section === "data"
                          ? copy("Add dataset", "新增資料集")
                          : section === "notebook"
                            ? copy("Create note", "新增筆記")
                            : copy("Create task", "新增任務")}
                    </Button>
                  )}
                </div>
              </div>
              <div className="wp-toolbar">
                <label className="wp-search">
                  <span>{copy("Search this section", "搜尋此區域")}</span>
                  <input
                    type="search"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                  />
                </label>
                {section === "tasks" && (
                  <select
                    aria-label={copy("Task state filter", "任務狀態篩選")}
                    value={taskFilter}
                    onChange={(e) => setTaskFilter(e.target.value)}
                  >
                    <option value="">
                      {copy("All task states", "全部任務狀態")}
                    </option>
                    {["todo", "progress", "review", "done"].map((s) => (
                      <option key={s} value={s}>
                        {statusNames[s]![zh ? 1 : 0]}
                      </option>
                    ))}
                  </select>
                )}
                <button
                  className="wp-text-button"
                  onClick={() => {
                    setQuery("");
                    setTaskFilter("");
                  }}
                >
                  {copy("Clear filters", "清除篩選")}
                </button>
              </div>
              {section === "experiments" ? (
                <>
                  {projectRows("experiments").map((e) => (
                    <article className="wp-record" key={e.id}>
                      <div className="wp-section-heading">
                        <div>
                          <h3>{e.name}</h3>
                          <p>
                            {e.date} · {e.operator} · {e.sample}
                          </p>
                        </div>
                        {actions("experiments", e)}
                      </div>
                      <p>{e.instruments.join(" · ")}</p>
                      <details>
                        <summary>
                          {copy("Parameters & notes", "參數與筆記")}
                        </summary>
                        <pre>{e.parameters}</pre>
                        <p className="wp-prose">{e.notes}</p>
                      </details>
                      <div className="wp-meta">
                        {copy("Linked datasets", "關聯資料集")}:{" "}
                        {state.datasets
                          .filter((d) => d.experimentId === e.id)
                          .map((d) => (
                            <button
                              className="wp-text-button"
                              key={d.id}
                              onClick={() => goto(project, "data")}
                            >
                              {d.name}
                            </button>
                          ))}
                      </div>
                      <button
                        className="wp-link-button"
                        onClick={() =>
                          edit("datasets", undefined, { experimentId: e.id })
                        }
                      >
                        {copy(
                          "Register dataset for this experiment",
                          "為此實驗登錄資料集",
                        )}{" "}
                        ↗
                      </button>
                    </article>
                  ))}
                  {!projectRows("experiments").length && (
                    <Empty
                      title={copy(
                        "No matching experiments",
                        "尚無符合的實驗紀錄",
                      )}
                    />
                  )}
                </>
              ) : section === "data" ? (
                <>
                  <p className="wp-muted">
                    {copy(
                      "HDF5 / NetCDF: file metadata only. CSV: bounded table preview. Original data is never replaced by an analysis result.",
                      "HDF5／NetCDF 僅顯示檔案資訊，CSV 支援有容量限制的表格預覽。分析結果不會覆寫原始檔。",
                    )}
                  </p>
                  {projectRows("datasets").map((d) => {
                    const f = state.files.find((x) => x.id === d.fileId)!;
                    return (
                      <article className="wp-record" key={d.id}>
                        <div className="wp-section-heading">
                          <div>
                            <h3>{d.name}</h3>
                            <p>
                              <Label value={d.classification} /> · {f.name} ·{" "}
                              {bytes(f.size)}
                            </p>
                          </div>
                          {actions("datasets", d)}
                        </div>
                        <TagList values={d.tags} />
                        <p>
                          {copy("Experiment", "實驗")}:{" "}
                          {state.experiments.find(
                            (e) => e.id === d.experimentId,
                          )?.name ?? "—"}{" "}
                          · {copy("Source dataset", "來源資料集")}:{" "}
                          {state.datasets.find((x) => x.id === d.parentId)
                            ?.name ?? "—"}
                        </p>
                        <p className="wp-prose">{d.notes}</p>
                        <details>
                          <summary>{copy("File metadata", "檔案資訊")}</summary>
                          <dl className="wp-metadata">
                            <dt>MIME</dt>
                            <dd>{f.mime}</dd>
                            <dt>SHA-256</dt>
                            <dd>{f.hash}</dd>
                            <dt>{copy("Registered", "登錄時間")}</dt>
                            <dd>
                              <DateLabel value={d.createdAt} />
                            </dd>
                          </dl>
                        </details>
                        <div className="wp-actions">
                          <Button
                            variant="outline"
                            onClick={() => preview.preview(f)}
                          >
                            {copy("Preview file", "預覽檔案")}
                          </Button>
                          <Button
                            variant="outline"
                            onClick={() =>
                              edit("notes", undefined, {
                                title: copy("Analysis: ", "分析：") + d.name,
                                datasetIds: [d.id],
                                markdown: copy(
                                  "# Analysis note\n\nRecord the method, inputs and interpretation. No analysis has been executed automatically.",
                                  "# 分析筆記\n\n請記錄方法、輸入與詮釋。目前沒有自動執行分析。",
                                ),
                              })
                            }
                          >
                            {copy("Create analysis note", "建立分析筆記")}
                          </Button>
                        </div>
                      </article>
                    );
                  })}
                  {!projectRows("datasets").length && (
                    <Empty
                      title={copy("No registered datasets", "尚未登錄資料集")}
                      description={copy(
                        "Register a real local file; the prototype will show its actual metadata.",
                        "登錄本機檔案後，將顯示它的實際資訊。",
                      )}
                    />
                  )}
                </>
              ) : section === "notebook" ? (
                <>
                  {projectRows("notes").map((n) => (
                    <article className="wp-record" key={n.id}>
                      <div className="wp-section-heading">
                        <div>
                          <h3>{n.title}</h3>
                          <span>
                            rev {n.revision} · <DateLabel value={n.updatedAt} />
                          </span>
                        </div>
                        {actions("notes", n)}
                      </div>
                      <MarkdownBody value={n.markdown} fileIds={n.fileIds} />
                      <div className="wp-meta">
                        {n.experimentIds.map((id) => (
                          <button
                            className="wp-text-button"
                            key={id}
                            onClick={() => goto(project, "experiments")}
                          >
                            {state.experiments.find((e) => e.id === id)?.name}
                          </button>
                        ))}
                        {n.datasetIds.map((id) => (
                          <button
                            className="wp-text-button"
                            key={id}
                            onClick={() => goto(project, "data")}
                          >
                            {state.datasets.find((d) => d.id === id)?.name}
                          </button>
                        ))}
                      </div>
                      <div className="wp-attachment-links">
                        {n.fileIds.map((id) => (
                          <button
                            className="wp-link-button"
                            key={id}
                            onClick={() =>
                              preview.preview(
                                state.files.find((f) => f.id === id)!,
                              )
                            }
                          >
                            {state.files.find((f) => f.id === id)?.name} ↗
                          </button>
                        ))}
                      </div>
                    </article>
                  ))}
                  {!projectRows("notes").length && (
                    <Empty
                      title={copy(
                        "Start the research notebook",
                        "開始記錄研究",
                      )}
                      description={copy(
                        "Markdown, LaTeX and linked local attachments.",
                        "支援 Markdown、LaTeX 與本機附件關聯。",
                      )}
                    />
                  )}
                </>
              ) : section === "tasks" ? (
                <>
                  {projectRows("tasks")
                    .filter((t) => !taskFilter || t.status === taskFilter)
                    .map((t) => (
                      <article className="wp-task-row" key={t.id}>
                        <div>
                          <h3>{t.title}</h3>
                          <p>{t.description}</p>
                          <div className="wp-meta">
                            <Label value={t.priority} />
                            <span>
                              {state.members.find((m) => m.id === t.memberId)
                                ?.name ?? copy("Unassigned", "未指派")}
                            </span>
                            <span>
                              {t.due || copy("No due date", "無到期日")}
                            </span>
                            {t.resourceId && (
                              <button
                                className="wp-text-button"
                                onClick={() =>
                                  goto(
                                    project,
                                    t.resourceType === "experiment"
                                      ? "experiments"
                                      : t.resourceType === "dataset"
                                        ? "data"
                                        : "notebook",
                                  )
                                }
                              >
                                {copy("Related resource", "相關資源")} ↗
                              </button>
                            )}
                          </div>
                        </div>
                        <label className="wp-field">
                          <span>{copy("Task state", "任務狀態")}</span>
                          <select
                            aria-label={copy("Task state", "任務狀態")}
                            value={t.status}
                            onChange={(e) =>
                              void run(
                                () =>
                                  repository.save(
                                    "tasks",
                                    t.id,
                                    {
                                      status: e.target
                                        .value as EntityMap["tasks"]["status"],
                                    },
                                    t.revision,
                                  ),
                                copy(
                                  "Task state saved locally.",
                                  "本機任務狀態已儲存。",
                                ),
                              )
                            }
                          >
                            {["todo", "progress", "review", "done"].map((s) => (
                              <option key={s} value={s}>
                                {statusNames[s]![zh ? 1 : 0]}
                              </option>
                            ))}
                          </select>
                        </label>
                        {actions("tasks", t)}
                      </article>
                    ))}
                  {!projectRows("tasks").filter(
                    (t) => !taskFilter || t.status === taskFilter,
                  ).length && (
                    <Empty
                      title={copy("No matching tasks", "沒有符合的任務")}
                    />
                  )}
                </>
              ) : (
                <>
                  {project.fileIds
                    .map((id) => state.files.find((f) => f.id === id)!)
                    .filter((f) =>
                      [f.name, f.tags.join(" "), f.description]
                        .join(" ")
                        .toLowerCase()
                        .includes(query.toLowerCase()),
                    )
                    .map((f) => (
                      <div className="wp-file-row" key={f.id}>
                        <div>
                          <button
                            className="wp-link-button"
                            onClick={() => preview.preview(f)}
                          >
                            {f.name}
                          </button>
                          <p>
                            {f.mime} · {bytes(f.size)}
                          </p>
                          <TagList values={f.tags} />
                        </div>
                        <div className="wp-row-actions">
                          <button onClick={() => edit("files", f.id)}>
                            {copy("Rename / edit", "重新命名／編輯")}
                          </button>
                          <button
                            onClick={() =>
                              void run(
                                () =>
                                  repository.save(
                                    "projects",
                                    project.id,
                                    {
                                      fileIds: project.fileIds.filter(
                                        (id) => id !== f.id,
                                      ),
                                    },
                                    project.revision,
                                  ),
                                copy(
                                  "File unlinked from this project. Original stays in the Academy file library.",
                                  "已解除此專案的檔案連結，原檔仍保留於 Academy 資源庫。",
                                ),
                              )
                            }
                          >
                            {copy("Unlink", "解除連結")}
                          </button>
                          <button onClick={() => remove("files", f)}>
                            {copy("Delete local file", "刪除本機檔案")}
                          </button>
                        </div>
                      </div>
                    ))}
                  {!project.fileIds.length && (
                    <Empty
                      title={copy("No project files", "尚無專案檔案")}
                      description={copy(
                        "Register a local file or link an existing Academy resource.",
                        "可新增本機檔案，或連結 Academy 的既有資源。",
                      )}
                    />
                  )}
                </>
              )}
            </section>
          )}
        </>
      ) : state && projectId ? (
        <Empty
          title={copy("Project not found", "找不到專案")}
          action={
            <Button onClick={() => change({ project: null, section: null })}>
              {copy("Back to projects", "返回專案")}
            </Button>
          }
        />
      ) : state ? (
        <WorkstationHome onOpen={goto} onCreate={() => edit("projects")} />
      ) : null}
      {dialog && state && (
        <EntityDialog
          key={dialog.kind + dialog.id}
          kind={dialog.kind}
          entityId={dialog.id}
          project={project}
          overrides={dialog.overrides}
          onClose={closeDialog}
          onDone={(id) => {
            if (dialog.kind === "projects")
              change({ project: id, section: "overview" });
            closeDialog();
          }}
        />
      )}
      {removing && (
        <Confirm
          title={copy(
            "Delete " + entityNames[removing.kind][0] + "?",
            "刪除" + entityNames[removing.kind][1] + "？",
          )}
          body={
            removing.kind === "projects"
              ? copy(
                  "This removes this project and its experiments, dataset registrations, notes and tasks. Original files remain in the Academy file library.",
                  "將刪除專案及其實驗、資料集登錄、筆記與任務；原始檔案仍保留於 Academy 資源庫。",
                )
              : removing.kind === "datasets"
                ? copy(
                    "Remove the dataset registration and clear related notebook/task links. Original file bytes are retained.",
                    "移除資料集登錄並解除筆記／任務關聯，原始檔案仍保留。",
                  )
                : copy(
                    "This removes the local record. Linked references are cleared; original file bytes are kept unless you delete an unlinked file.",
                    "將刪除此本機紀錄並解除關聯，原始檔案會保留；若刪除未被引用的檔案，將移除其內容。",
                  )
          }
          onClose={closeRemoving}
          onConfirm={() =>
            run(
              async () => {
                await repository.remove(
                  removing.kind,
                  removing.id,
                  removing.revision,
                  removing.kind === "files" ? project?.id : undefined,
                );
                if (removing.kind === "projects")
                  change({ project: null, section: null });
                closeRemoving();
              },
              copy("Local record removed.", "本機紀錄已移除。"),
            )
          }
        />
      )}{" "}
      {preview.node}
      {upload && project && (
        <ResourceUpload
          onClose={closeUpload}
          onAdded={async (id) => {
            await repository.save(
              "projects",
              project.id,
              { fileIds: [...project.fileIds, id] },
              project.revision,
            );
          }}
        />
      )}
      {memberDialog && project && (
        <MemberDialog project={project} onClose={closeMembers} />
      )}{" "}
      {removeMember && project && (
        <Confirm
          title={copy("Remove project member?", "移除專案成員？")}
          body={copy(
            "Project task assignments will be cleared. You must transfer ownership before removing the owner.",
            "此成員的專案任務將取消指派；移除擁有者前必須先交接。",
          )}
          onClose={closeRemoveMember}
          onConfirm={() =>
            run(
              async () => {
                await repository.memberRole(project.id, removeMember, "remove");
                closeRemoveMember();
              },
              copy(
                "Demo member removed from the project.",
                "示範成員已從專案移除。",
              ),
            )
          }
        />
      )}{" "}
      {linkFile && project && (
        <LinkFileDialog project={project} onClose={closeLink} />
      )}
    </PrototypeFrame>
  );
}
function SummaryList({
  title,
  rows,
  onOpen,
}: {
  title: string;
  rows: { id: string; title: string; detail: string }[];
  onOpen: () => void;
}) {
  const { copy } = useCopy();
  return (
    <section className="wp-summary">
      <div className="wp-section-heading">
        <h2>{title}</h2>
        <button className="wp-text-button" onClick={onOpen}>
          {copy("View all", "查看全部")} ↗
        </button>
      </div>
      {rows.length ? (
        rows.map((r) => (
          <button className="wp-summary-row" key={r.id} onClick={onOpen}>
            <strong>{r.title}</strong>
            <span>{r.detail}</span>
          </button>
        ))
      ) : (
        <p className="wp-muted">{copy("No records yet.", "尚無紀錄。")}</p>
      )}
    </section>
  );
}
function WorkstationHome({
  onOpen,
  onCreate,
}: {
  onOpen: (p: Project, s?: string) => void;
  onCreate: () => void;
}) {
  const { state } = usePrototype(),
    { copy } = useCopy(),
    [query, setQuery] = useState(""),
    [status, setStatus] = useState(""),
    [sort, setSort] = useState("updated"),
    [mine, setMine] = useState(false);
  const list = searchProjects(state!, query, status, sort, mine);
  return (
    <>
      <div
        className="wp-tabs"
        role="group"
        aria-label={copy("Project scope", "專案範圍")}
      >
        <button aria-pressed={!mine} onClick={() => setMine(false)}>
          {copy("All accessible projects", "所有可用專案")}
        </button>
        <button aria-pressed={mine} onClick={() => setMine(true)}>
          {copy("My projects", "我的專案")}
        </button>
      </div>
      <div className="wp-toolbar">
        <label className="wp-search">
          <span>{copy("Search prototype projects", "搜尋本機專案")}</span>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={copy("Name, member or tag…", "名稱、成員或標籤…")}
          />
        </label>
        <select
          aria-label={copy("Project status", "專案狀態")}
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="">{copy("All states", "全部狀態")}</option>
          {["active", "paused", "completed", "archived"].map((s) => (
            <option key={s} value={s}>
              {statusNames[s]![copy("en", "zh") === "en" ? 0 : 1]}
            </option>
          ))}
        </select>
        <select
          aria-label={copy("Sort projects", "專案排序")}
          value={sort}
          onChange={(e) => setSort(e.target.value)}
        >
          <option value="updated">{copy("Updated date", "更新日期")}</option>
          <option value="title">{copy("Name", "名稱")}</option>
        </select>
        <button
          className="wp-text-button"
          onClick={() => {
            setQuery("");
            setStatus("");
            setSort("updated");
          }}
        >
          {copy("Clear filters", "清除篩選")}
        </button>
      </div>
      <div className="wp-section-heading">
        <h2>{copy("Projects in focus", "研究專案")}</h2>
        <span>
          {list.length} {copy("local projects", "個本機專案")}
        </span>
      </div>
      {list.length ? (
        <div className="wp-project-list">
          {list.map((p, i) => (
            <article key={p.id} className="wp-project-row">
              <span className="wp-row-number">
                {String(i + 1).padStart(2, "0")}
              </span>
              <div>
                <div className="wp-meta">
                  <DemoBadge demo={p.demo} />
                  <Label value={p.status} />
                  <Label value={p.type} />
                </div>
                <h3>
                  <button className="wp-title-button" onClick={() => onOpen(p)}>
                    {p.name}
                  </button>
                </h3>
                <p>{p.description}</p>
                <TagList values={p.tags} />
                <div className="wp-meta">
                  <span>
                    {p.members
                      .map(
                        (m) =>
                          state!.members.find((x) => x.id === m.memberId)?.name,
                      )
                      .join(" · ")}
                  </span>
                  <DateLabel value={p.updatedAt} />
                </div>
              </div>
              <button
                className="wp-open-button"
                aria-label={copy("Open project ", "開啟專案 ") + p.name}
                onClick={() => onOpen(p)}
              >
                ↗
              </button>
            </article>
          ))}
        </div>
      ) : (
        <Empty
          title={copy("No matching projects", "沒有符合的專案")}
          action={
            <Button onClick={onCreate}>
              {copy("Create project", "建立專案")}
            </Button>
          }
        />
      )}
      <div className="wp-two-columns wp-home-lower">
        <ActivityList rows={state!.activity.slice(0, 6)} />
        <section>
          <h2>{copy("Pending tasks", "待處理任務")}</h2>
          {state!.tasks
            .filter((t) => t.status !== "done")
            .slice(0, 5)
            .map((t) => (
              <button
                className="wp-summary-row"
                key={t.id}
                onClick={() =>
                  onOpen(
                    state!.projects.find((p) => p.id === t.projectId)!,
                    "tasks",
                  )
                }
              >
                {t.title} · {t.due || "—"}
              </button>
            ))}
          {!state!.tasks.some((t) => t.status !== "done") && (
            <p className="wp-muted">
              {copy("No pending tasks.", "目前沒有待處理任務。")}
            </p>
          )}
          <h2>{copy("Recent datasets", "近期資料集")}</h2>
          {state!.datasets
            .slice()
            .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
            .slice(0, 5)
            .map((d) => (
              <button
                className="wp-summary-row"
                key={d.id}
                onClick={() =>
                  onOpen(
                    state!.projects.find((p) => p.id === d.projectId)!,
                    "data",
                  )
                }
              >
                {d.name}
              </button>
            ))}
          {!state!.datasets.length && (
            <p className="wp-muted">
              {copy("No dataset registered.", "尚未登錄資料集。")}
            </p>
          )}
          <ResearchTools />
        </section>
      </div>
    </>
  );
}
function ResearchTools() {
  const { copy } = useCopy();
  return (
    <section className="wp-tools">
      <h3>{copy("Research tools", "研究工具")}</h3>
      <Link to="/workspace/software">
        {copy("Software & installation guides", "軟體與安裝說明")} ↗
      </Link>
      <Link to="/workspace/equipment">
        {copy("Instruments & SOP", "儀器與操作規範")} ↗
      </Link>
      <Link to="/workspace/interactive-lab">
        {copy("Interactive Lab", "互動實驗室")} ↗
      </Link>
      <p className="wp-muted">
        {copy(
          "LabLogViewer, Measurement and SDP are desktop tools. No verified web-launch protocol is configured; these links provide information only.",
          "LabLogViewer、Measurement 與 SDP 是桌面工具，目前沒有已驗證的網頁啟動協定；入口僅提供資訊。",
        )}
      </p>
    </section>
  );
}
function ActivityList({ rows }: { rows: PrototypeState["activity"] }) {
  const { copy } = useCopy();
  const action = (s: string) =>
    ({
      "demo.loaded": copy("Demo initialized", "示範資料初始化"),
      "project.created": copy("Project created", "專案建立"),
      "project.updated": copy("Project updated", "專案更新"),
      "experiment.created": copy("Experiment added", "新增實驗"),
      "experiment.updated": copy("Experiment updated", "更新實驗"),
      "dataset.created": copy("Dataset registered", "資料集登錄"),
      "dataset.updated": copy("Dataset updated", "資料集更新"),
      "note.created": copy("Note created", "新增筆記"),
      "note.updated": copy("Note updated", "更新筆記"),
      "task.created": copy("Task created", "新增任務"),
      "task.completed": copy("Task completed", "任務完成"),
      "task.updated": copy("Task updated", "任務更新"),
      "file.created": copy("File registered", "檔案登錄"),
      "file.removed": copy("File removed", "檔案移除"),
      "project.member-added": copy("Demo member added", "新增示範成員"),
      "project.members-updated": copy("Project roles updated", "專案角色更新"),
    })[s] ?? copy("Record removed / updated", "移除／更新紀錄");
  return (
    <section className="wp-activity">
      <h2>{copy("Recent activity", "最近活動")}</h2>
      {rows.length ? (
        <ol>
          {rows.map((a) => (
            <li key={a.id}>
              <div>
                <strong>{action(a.action)}</strong>
                {a.demo && <DemoBadge demo />}
                <p>{a.label}</p>
              </div>
              <DateLabel value={a.at} />
            </li>
          ))}
        </ol>
      ) : (
        <p className="wp-muted">
          {copy(
            "Actions will appear here as you work.",
            "操作完成後會在此留下紀錄。",
          )}
        </p>
      )}
    </section>
  );
}
function EntityDialog({
  kind,
  entityId,
  project,
  overrides,
  onClose,
  onDone,
}: {
  kind: Collection;
  entityId?: string;
  project?: Project;
  overrides?: Record<string, string | string[]>;
  onClose: () => void;
  onDone: (id: string) => void;
}) {
  const { state, repository, run, busy } = usePrototype(),
    { copy, zh } = useCopy(),
    record = entityId
      ? (state![kind] as EntityMap[Collection][]).find((x) => x.id === entityId)
      : undefined,
    [expected] = useState(record?.revision),
    [values, setValues] = useState<Record<string, string | string[]>>(() =>
      entityValues(kind, record, project, overrides),
    ),
    [preview, setPreview] = useState(false),
    [upload, setUpload] = useState(false);
  const closeUpload = useCallback(() => setUpload(false), []);
  const fields = entityFields(kind, state!, project, copy, zh);
  const images = state!.files.filter((f) => f.kind === "image");
  return (
    <Dialog
      open
      title={
        (record ? copy("Edit ", "編輯") : copy("Create ", "新增")) +
        entityNames[kind][zh ? 1 : 0]
      }
      onClose={onClose}
      closeLabel={copy("Close dialog", "關閉對話框")}
      className={"wp-dialog " + (kind === "notes" ? "wp-note-dialog" : "")}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          e.stopPropagation();
          void run(
            async () => {
              const saved = await repository.save(
                kind,
                entityId,
                entityPayload(kind, values, project, record),
                expected,
              );
              onDone(saved);
            },
            copy("Record saved locally.", "紀錄已儲存於本機。"),
          );
        }}
      >
        <Fields fields={fields} values={values} setValues={setValues} />
        {kind === "datasets" && (
          <Button variant="outline" onClick={() => setUpload(true)}>
            {copy("Register another local file", "登錄另一個本機檔案")}
          </Button>
        )}
        {kind === "notes" && (
          <>
            <div className="wp-actions">
              <Button variant="outline" onClick={() => setPreview((x) => !x)}>
                {preview
                  ? copy("Hide rendered preview", "隱藏內容預覽")
                  : copy("Show rendered preview", "顯示內容預覽")}
              </Button>
              <label className="wp-field">
                <span>{copy("Insert a local image", "插入本機圖片")}</span>
                <select
                  aria-label={copy("Insert a local image", "插入本機圖片")}
                  defaultValue=""
                  onChange={(e) => {
                    const f = images.find((x) => x.id === e.target.value);
                    if (f)
                      setValues((v) => ({
                        ...v,
                        markdown:
                          String(v.markdown) +
                          "\n\n![" +
                          f.name.replaceAll("[", "").replaceAll("]", "") +
                          "](qel-file:" +
                          f.id +
                          ")",
                        fileIds: [
                          ...new Set([...(v.fileIds as string[]), f.id]),
                        ],
                      }));
                    e.target.value = "";
                  }}
                >
                  <option value="">
                    {copy("Choose registered image", "選擇已登錄的圖片")}
                  </option>
                  {images.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {preview && (
              <div className="wp-note-preview">
                <MarkdownBody
                  value={String(values.markdown)}
                  fileIds={values.fileIds as string[]}
                />
              </div>
            )}
            <p className="wp-muted">
              {copy(
                "Markdown supports headings, lists, links, code and $LaTeX$. HTML is not executed; images use selected local attachments.",
                "Markdown 支援標題、清單、連結、程式碼與 $LaTeX$。不執行 HTML，圖片使用已選取的本機附件。",
              )}
            </p>
          </>
        )}
        {kind === "projects" && (
          <p className="wp-muted">
            {copy(
              "Members, owner and visibility are prototype metadata, not real authorization. The selected owner is always included.",
              "成員、擁有者與可見性僅為雛形資料，不是正式權限；擁有者會自動列入成員。",
            )}
          </p>
        )}
        <OperationError />
        <div className="wp-dialog-actions">
          <Button variant="outline" onClick={onClose}>
            {copy("Cancel", "取消")}
          </Button>
          <Button type="submit" disabled={busy}>
            {copy("Save ", "儲存") + entityNames[kind][zh ? 1 : 0]}
          </Button>
        </div>
      </form>
      {upload && (
        <ResourceUpload
          onClose={closeUpload}
          onAdded={(id) => setValues((v) => ({ ...v, fileId: id }))}
        />
      )}
    </Dialog>
  );
}
function entityValues(
  kind: Collection,
  record: EntityMap[Collection] | undefined,
  p: Project | undefined,
  overrides?: Record<string, string | string[]>,
): Record<string, string | string[]> {
  const r = record as unknown as Record<string, unknown> | undefined;
  const base: Record<string, string | string[]> = {
    name: "",
    description: "",
    type: "research",
    category: "physics",
    status: kind === "tasks" ? "todo" : "active",
    visibility: "assigned",
    members: p?.members.map((m) => m.memberId) ?? [LOCAL_MEMBER],
    owner: LOCAL_MEMBER,
    tags: "",
    sopIds: [],
    date: new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Taipei" }).format(
      new Date(),
    ),
    operator: "Local author / 本機作者",
    sample: "",
    instruments: "",
    parameters: "",
    notes: "",
    fileId: "",
    experimentId: "",
    classification: "original",
    parentId: "",
    title: "",
    markdown: "",
    experimentIds: [],
    datasetIds: [],
    fileIds: [],
    memberId: "",
    due: "",
    priority: "normal",
    resource: "",
  };
  if (r)
    for (const k of Object.keys(base)) {
      if (k === "tags" || k === "instruments")
        base[k] = ((r[k] as string[]) ?? []).join(", ");
      else if (k === "members")
        base.members = (
          Array.isArray(r.members) ? (r.members as Project["members"]) : []
        ).map((x) => x.memberId);
      else if (k === "owner")
        base.owner =
          (r.members as Project["members"] | undefined)?.find(
            (x) => x.role === "owner",
          )?.memberId ?? LOCAL_MEMBER;
      else if (k === "resource")
        base.resource = r.resourceId
          ? String(r.resourceType) + ":" + String(r.resourceId)
          : "";
      else if (r[k] !== undefined) base[k] = r[k] as string | string[];
    }
  return { ...base, ...overrides };
}
function entityFields(
  kind: Collection,
  s: PrototypeState,
  p: Project | undefined,
  c: (en: string, zh: string) => string,
  zh: boolean,
): Field[] {
  const f = (
    key: string,
    en: string,
    tw: string,
    type?: Field["type"],
    required = false,
  ): Field => ({ key, label: c(en, tw), type, required });
  const select = (
    key: string,
    en: string,
    tw: string,
    values: string[],
  ): Field => ({
    ...f(key, en, tw, "select"),
    options: values.map((value) => ({
      value,
      label: statusNames[value]?.[zh ? 1 : 0] ?? value,
    })),
  });
  const category = {
    ...f("category", "Research category", "研究分類", "select"),
    options: categories.map((v) => ({
      value: v,
      label: categoryNames[v][zh ? 1 : 0],
    })),
  };
  const options = (kind: "experiments" | "datasets" | "notes") =>
    s[kind]
      .filter((x) => x.projectId === p?.id)
      .map((x) => ({ value: x.id, label: "name" in x ? x.name : x.title }));
  const multi = (
    key: string,
    en: string,
    tw: string,
    opts: { value: string; label: string }[],
  ) => ({
    ...f(key, en, tw, "multi"),
    options: opts,
    hint: c(
      "Use Ctrl / ⌘ to select multiple items.",
      "可按 Ctrl／⌘ 選取多個項目。",
    ),
  });
  if (kind === "projects")
    return [
      f("name", "Project name", "專案名稱", undefined, true),
      f("description", "Description", "說明", "textarea"),
      select("type", "Project type", "專案類型", [
        "research",
        "measurement",
        "software",
      ]),
      category,
      select("status", "Status", "狀態", [
        "active",
        "paused",
        "completed",
        "archived",
      ]),
      select("visibility", "Visibility · Prototype", "可見性 · Prototype", [
        "assigned",
        "lab",
      ]),
      multi(
        "members",
        "Members · Prototype",
        "成員 · Prototype",
        s.members.map((m) => ({ value: m.id, label: m.name })),
      ),
      {
        ...f("owner", "Project owner", "專案擁有者", "select", true),
        options: s.members.map((m) => ({ value: m.id, label: m.name })),
      },
      f("tags", "Tags (comma separated)", "標籤（逗號分隔）"),
      multi(
        "sopIds",
        "Related Academy SOP / articles",
        "相關 Academy SOP／文章",
        s.articles.map((a) => ({ value: a.id, label: a.title })),
      ),
    ];
  if (kind === "experiments")
    return [
      f("name", "Experiment name", "實驗名稱", undefined, true),
      f("date", "Experiment date", "實驗日期", "date", true),
      f("operator", "Operator", "操作者", undefined, true),
      f("sample", "Sample", "樣品"),
      f("instruments", "Instruments (comma separated)", "儀器（逗號分隔）"),
      f("parameters", "Parameters / units", "參數／單位", "textarea"),
      f("notes", "Notes", "備註", "textarea"),
    ];
  if (kind === "datasets")
    return [
      f("name", "Dataset name", "資料集名稱", undefined, true),
      {
        ...f("fileId", "Registered file", "已登錄檔案", "select", true),
        options: [
          { value: "", label: c("Select local file", "選擇本機檔案") },
          ...s.files
            .filter((f) => !f.url)
            .map((f) => ({
              value: f.id,
              label: f.name + " · " + bytes(f.size),
            })),
        ],
      },
      select("classification", "Original / derived", "原始／衍生", [
        "original",
        "derived",
      ]),
      {
        ...f("experimentId", "Linked experiment", "關聯實驗", "select"),
        options: [
          { value: "", label: c("None", "無") },
          ...options("experiments"),
        ],
      },
      {
        ...f(
          "parentId",
          "Source dataset (derived only)",
          "來源資料集（限衍生資料）",
          "select",
        ),
        options: [
          { value: "", label: c("None", "無") },
          ...options("datasets"),
        ],
      },
      f("tags", "Tags (comma separated)", "標籤（逗號分隔）"),
      f("notes", "Provenance / notes", "來源與備註", "textarea"),
    ];
  if (kind === "notes")
    return [
      f("title", "Note title", "筆記標題", undefined, true),
      {
        ...f("markdown", "Markdown / LaTeX", "Markdown／LaTeX", "textarea"),
        maxLength: 200000,
      },
      multi(
        "experimentIds",
        "Linked experiments",
        "關聯實驗",
        options("experiments"),
      ),
      multi("datasetIds", "Linked datasets", "關聯資料集", options("datasets")),
      multi(
        "fileIds",
        "Attachments",
        "附件",
        s.files.map((f) => ({ value: f.id, label: f.name })),
      ),
    ];
  if (kind === "tasks")
    return [
      f("title", "Task title", "任務名稱", undefined, true),
      f("description", "Description", "說明", "textarea"),
      {
        ...f("memberId", "Assigned member", "指派成員", "select"),
        options: [
          { value: "", label: c("Unassigned", "未指派") },
          ...(p?.members ?? []).map((m) => ({
            value: m.memberId,
            label:
              s.members.find((x) => x.id === m.memberId)?.name ?? m.memberId,
          })),
        ],
      },
      f("due", "Due date", "到期日", "date"),
      select("priority", "Priority", "優先順序", ["low", "normal", "high"]),
      select("status", "Task status", "任務狀態", [
        "todo",
        "progress",
        "review",
        "done",
      ]),
      {
        ...f("resource", "Related resource", "相關資源", "select"),
        options: [
          { value: "", label: c("None", "無") },
          ...(["experiments", "datasets", "notes"] as const).flatMap((k) =>
            options(k).map((o) => ({
              value:
                (k === "experiments"
                  ? "experiment"
                  : k === "datasets"
                    ? "dataset"
                    : "note") +
                ":" +
                o.value,
              label: o.label,
            })),
          ),
        ],
      },
    ];
  return [
    f("name", "File name", "檔案名稱", undefined, true),
    f("description", "Description", "說明", "textarea"),
    category,
    f("tags", "Tags (comma separated)", "標籤（逗號分隔）"),
  ];
}
function entityPayload(
  kind: Collection,
  v: Record<string, string | string[]>,
  p: Project | undefined,
  record: EntityMap[Collection] | undefined,
): Partial<EntityMap[Collection]> {
  const str = (k: string) => String(v[k] ?? ""),
    ids = (k: string) => v[k] as string[];
  if (kind === "projects") {
    const owner = str("owner"),
      old = record as Project | undefined;
    return {
      name: str("name").trim(),
      description: str("description"),
      type: str("type"),
      category: str("category"),
      status: str("status"),
      visibility: str("visibility"),
      tags: tags(str("tags")),
      fileIds: old?.fileIds ?? [],
      sopIds: ids("sopIds"),
      members: [...new Set([...ids("members"), owner])].map((memberId) => ({
        memberId,
        role:
          memberId === owner
            ? "owner"
            : old?.members.find((m) => m.memberId === memberId)?.role ===
                "viewer"
              ? "viewer"
              : "editor",
      })),
    } as Partial<EntityMap[Collection]>;
  }
  const base = { projectId: p?.id };
  if (kind === "experiments")
    return {
      ...base,
      name: str("name").trim(),
      date: str("date"),
      operator: str("operator"),
      sample: str("sample"),
      instruments: tags(str("instruments")),
      parameters: str("parameters"),
      notes: str("notes"),
    } as Partial<EntityMap[Collection]>;
  if (kind === "datasets")
    return {
      ...base,
      name: str("name").trim(),
      fileId: str("fileId"),
      classification: str("classification"),
      experimentId: str("experimentId"),
      parentId: str("classification") === "derived" ? str("parentId") : "",
      tags: tags(str("tags")),
      notes: str("notes"),
    } as Partial<EntityMap[Collection]>;
  if (kind === "notes")
    return {
      ...base,
      title: str("title").trim(),
      markdown: str("markdown"),
      experimentIds: ids("experimentIds"),
      datasetIds: ids("datasetIds"),
      fileIds: ids("fileIds"),
    } as Partial<EntityMap[Collection]>;
  if (kind === "tasks") {
    const [resourceType = "", resourceId = ""] = str("resource").split(":");
    return {
      ...base,
      title: str("title").trim(),
      description: str("description"),
      memberId: str("memberId"),
      due: str("due"),
      priority: str("priority"),
      status: str("status"),
      resourceType,
      resourceId,
    } as Partial<EntityMap[Collection]>;
  }
  return {
    name: str("name").trim(),
    description: str("description"),
    category: str("category"),
    tags: tags(str("tags")),
  } as Partial<EntityMap[Collection]>;
}
function MemberDialog({
  project,
  onClose,
}: {
  project: Project;
  onClose: () => void;
}) {
  const { repository, run, busy } = usePrototype(),
    { copy } = useCopy(),
    [name, setName] = useState(""),
    [role, setRole] = useState<"editor" | "viewer">("editor");
  return (
    <Dialog
      closeLabel={copy("Close dialog", "關閉對話框")}
      open
      onClose={onClose}
      title={copy("Add demo project member", "新增示範專案成員")}
      className="wp-dialog"
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          e.stopPropagation();
          void run(
            async () => {
              await repository.addMember(project.id, name, role);
              onClose();
            },
            copy("Demo member added locally.", "示範成員已新增於本機。"),
          );
        }}
      >
        <label className="wp-field">
          <span>{copy("Demo member name", "示範成員名稱")}</span>
          <input
            required
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="wp-field">
          <span>{copy("Project role", "專案角色")}</span>
          <select
            aria-label={copy("Project role", "專案角色")}
            value={role}
            onChange={(e) => setRole(e.target.value as typeof role)}
          >
            <option value="editor">{copy("Editor", "編輯者")}</option>
            <option value="viewer">{copy("Viewer", "檢視者")}</option>
          </select>
        </label>
        <OperationError />
        <div className="wp-dialog-actions">
          <Button variant="outline" onClick={onClose}>
            {copy("Cancel", "取消")}
          </Button>
          <Button type="submit" disabled={busy}>
            {copy("Add demo member", "新增示範成員")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
function LinkFileDialog({
  project,
  onClose,
}: {
  project: Project;
  onClose: () => void;
}) {
  const { state, repository, run, busy } = usePrototype(),
    { copy } = useCopy(),
    [selected, setSelected] = useState("");
  return (
    <Dialog
      closeLabel={copy("Close dialog", "關閉對話框")}
      open
      onClose={onClose}
      title={copy("Link existing resource", "連結既有資源")}
      className="wp-dialog"
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          e.stopPropagation();
          void run(
            async () => {
              await repository.save(
                "projects",
                project.id,
                { fileIds: [...project.fileIds, selected] },
                project.revision,
              );
              onClose();
            },
            copy("Local file linked.", "本機檔案已連結。"),
          );
        }}
      >
        <label className="wp-field">
          <span>{copy("Resource", "資源")}</span>
          <select
            required
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
          >
            <option value="">{copy("Choose resource", "選擇資源")}</option>
            {state!.files
              .filter((f) => !project.fileIds.includes(f.id))
              .map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name}
                </option>
              ))}
          </select>
        </label>
        <OperationError />
        <div className="wp-dialog-actions">
          <Button variant="outline" onClick={onClose}>
            {copy("Cancel", "取消")}
          </Button>
          <Button disabled={busy} type="submit">
            {copy("Link file", "連結檔案")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
export default function WorkstationPage() {
  return (
    <PrototypeProvider>
      <Workstation />
    </PrototypeProvider>
  );
}
