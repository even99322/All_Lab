import { useState } from "react";
import { Link } from "react-router-dom";
import { Dialog } from "../../components/feedback/Dialog";
import { Button } from "../../components/primitives/Button";
import { instruments } from "../instrument-studio/content";
import { useCopy, usePrototype } from "./prototype-data";
import { Confirm, OperationError } from "./shared";
import type {
  Article,
  LocalFile,
  KnowledgeLocation,
  KnowledgeFolder,
} from "./types";
import {
  instrumentIds,
  knowledgeLocation,
  knowledgeUrl,
  locationTarget,
  matchesKnowledge,
  type KnowledgeScope,
} from "./knowledge";

export function LocationLabel({ row }: { row: Article | LocalFile }) {
  const { copy, zh } = useCopy(),
    { state } = usePrototype(),
    location = knowledgeLocation(row);
  const target =
    location.area === "instruments"
      ? location.instrumentId
        ? instruments[location.instrumentId].model
        : copy("General", "綜合知識")
      : (state?.knowledgeFolders?.find((p) => p.id === location.folderId)
          ?.name ?? copy("Unfiled", "待歸檔"));
  return (
    <Link
      className="wp-location-label"
      to={knowledgeUrl(location)}
      lang={zh ? "zh-TW" : "en"}
    >
      {location.area === "instruments"
        ? copy("Instruments", "儀器")
        : copy("Topics", "專題")}{" "}
      / {target}
    </Link>
  );
}
export function KnowledgeNavigator({
  scope,
  onChange,
}: {
  scope: KnowledgeScope;
  onChange: (scope: KnowledgeScope) => void;
}) {
  const { copy, zh } = useCopy(),
    { state, repository, run, busy } = usePrototype();
  const [editingFolder, setEditingFolder] = useState<
    KnowledgeFolder | "new" | null
  >(null);
  const [deletingFolder, setDeletingFolder] = useState<KnowledgeFolder | null>(
    null,
  );
  if (!state) return null;
  const counts = (area: KnowledgeScope["area"], target = "") =>
    `${state.articles.filter((a) => matchesKnowledge(a, { area, target })).length} ${copy("articles", "篇文章")} · ${state.files.filter((f) => matchesKnowledge(f, { area, target })).length} ${copy("resources", "項資源")}`;
  const locations =
    scope.area === "instruments"
      ? instrumentIds.map((id) => ({
          id,
          name: instruments[id].model,
          subtitle: instruments[id].name[zh ? "zh-TW" : "en"],
        }))
      : (state.knowledgeFolders ?? []).map((f) => ({
          id: f.id,
          name: f.name,
          subtitle: copy("Topic folder", "專題資料夾"),
        }));
  const selectedFolder =
    scope.area === "projects"
      ? state.knowledgeFolders?.find((f) => f.id === scope.target)
      : undefined;
  return (
    <section
      className="wp-knowledge-nav"
      aria-label={copy("Knowledge collections", "知識收納")}
    >
      <div className="wp-section-heading">
        <span className="wp-muted">
          {copy("ORGANIZE YOUR KNOWLEDGE", "整理你的研究知識")}
        </span>
        <button
          className="wp-text-button"
          aria-pressed={!scope.area}
          onClick={() => onChange({ area: "", target: "" })}
        >
          {copy("Library overview", "知識庫總覽")}
        </button>
      </div>
      <div
        className="wp-knowledge-areas"
        role="group"
        aria-label={copy("Knowledge area", "知識區域")}
      >
        {(["instruments", "projects"] as const).map((area, i) => (
          <button
            key={area}
            aria-pressed={scope.area === area}
            onClick={() => onChange({ area, target: "" })}
          >
            <span className="wp-muted">0{i + 1}</span>
            <div>
              <h2>
                {area === "instruments"
                  ? copy("Instruments", "儀器")
                  : copy("Topics", "專題")}
              </h2>
              <p>
                {area === "instruments"
                  ? copy(
                      "Operation, calibration & practical notes.",
                      "操作、校正與實務經驗。",
                    )
                  : copy(
                      "Your own folders for methods, reading & ideas.",
                      "用自己的資料夾，整理方法、閱讀與研究知識。",
                    )}
              </p>
              <small>{counts(area)}</small>
            </div>
            <span aria-hidden="true">↗</span>
          </button>
        ))}
      </div>
      {scope.area && (
        <div className="wp-knowledge-locations">
          <div className="wp-actions">
            <button
              className="wp-location-chip"
              aria-pressed={!scope.target}
              onClick={() => onChange({ ...scope, target: "" })}
            >
              {copy("All in this collection", "此區全部")}
            </button>
            <button
              className="wp-location-chip"
              aria-pressed={scope.target === "unfiled"}
              onClick={() => onChange({ ...scope, target: "unfiled" })}
            >
              {scope.area === "instruments"
                ? copy("General", "綜合知識")
                : copy("Unfiled", "待歸檔")}
            </button>
            {scope.area === "projects" && (
              <Button
                variant="outline"
                size="small"
                disabled={busy}
                onClick={() => setEditingFolder("new")}
              >
                {copy("New folder", "新增資料夾")}
              </Button>
            )}
          </div>
          <div className="wp-location-grid">
            {locations.map((l) => (
              <button
                key={l.id}
                aria-pressed={scope.target === l.id}
                onClick={() => onChange({ ...scope, target: l.id })}
              >
                <strong>{l.name}</strong>
                <small>{l.subtitle}</small>
                <small>{counts(scope.area, l.id)}</small>
              </button>
            ))}
          </div>
          {scope.area === "projects" && (
            <p className="wp-muted">
              {copy(
                "Topic folders belong to Live Academy, independently of Workstation projects.",
                "專題資料夾由 Live Academy 獨立管理，與工作站專題分開。",
              )}
            </p>
          )}
          {selectedFolder && (
            <div className="wp-folder-actions">
              <strong>{selectedFolder.name}</strong>
              <Button
                size="small"
                variant="outline"
                disabled={busy}
                onClick={() => setEditingFolder(selectedFolder)}
              >
                {copy("Rename folder", "重新命名資料夾")}
              </Button>
              <Button
                size="small"
                variant="danger"
                disabled={busy}
                onClick={() => setDeletingFolder(selectedFolder)}
              >
                {copy("Delete folder", "刪除資料夾")}
              </Button>
            </div>
          )}
        </div>
      )}
      {editingFolder && (
        <KnowledgeFolderDialog
          key={editingFolder === "new" ? "new" : editingFolder.id}
          folder={editingFolder === "new" ? undefined : editingFolder}
          onClose={() => setEditingFolder(null)}
          onSaved={(id) => {
            setEditingFolder(null);
            onChange({ area: "projects", target: id });
          }}
        />
      )}
      {deletingFolder && (
        <Confirm
          title={copy("Delete this folder?", "刪除此資料夾？")}
          body={copy(
            "Only the folder is removed. Its articles and resources move to Unfiled; content and attachment bytes are kept.",
            "只刪除資料夾；其中的文章與資源會移至「待歸檔」，內容和附件都會保留。",
          )}
          onClose={() => setDeletingFolder(null)}
          onConfirm={() =>
            run(
              async () => {
                await repository.removeKnowledgeFolder(
                  deletingFolder.id,
                  deletingFolder.revision,
                );
                setDeletingFolder(null);
                onChange({ area: "projects", target: "unfiled" });
              },
              copy(
                "Folder removed; knowledge kept in Unfiled.",
                "資料夾已移除，知識保留在待歸檔。",
              ),
            )
          }
        />
      )}
    </section>
  );
}
function KnowledgeFolderDialog({
  folder,
  onClose,
  onSaved,
}: {
  folder?: KnowledgeFolder;
  onClose: () => void;
  onSaved: (id: string) => void;
}) {
  const { copy } = useCopy(),
    { repository, run, busy } = usePrototype(),
    [name, setName] = useState(folder?.name ?? "");
  return (
    <Dialog
      open
      title={
        folder
          ? copy("Rename folder", "重新命名資料夾")
          : copy("New topic folder", "新增專題資料夾")
      }
      onClose={onClose}
      closeLabel={copy("Cancel", "取消")}
      className="wp-dialog"
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void run(
            async () => {
              const id = await repository.saveKnowledgeFolder(
                folder?.id,
                name,
                folder?.revision,
              );
              onSaved(id);
            },
            copy(
              "Folder saved in Live Academy.",
              "資料夾已儲存在 Live Academy。",
            ),
          );
        }}
      >
        <label className="wp-field">
          <span>{copy("Folder name", "資料夾名稱")}</span>
          <input
            required
            maxLength={120}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <OperationError />
        <div className="wp-actions">
          <Button variant="outline" onClick={onClose}>
            {copy("Cancel", "取消")}
          </Button>
          <Button type="submit" disabled={busy || !name.trim()}>
            {copy("Save folder", "儲存資料夾")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
export function KnowledgeLocationPicker({
  value,
  onChange,
  disabled = false,
}: {
  value: KnowledgeLocation;
  onChange: (value: KnowledgeLocation) => void;
  disabled?: boolean;
}) {
  const { copy, zh } = useCopy(),
    { state } = usePrototype();
  return (
    <fieldset className="wp-location-picker" disabled={disabled}>
      <legend>{copy("Save location", "收納位置")}</legend>
      <label className="wp-field">
        <span>{copy("Knowledge area", "知識區域")}</span>
        <select
          value={value.area}
          onChange={(e) =>
            onChange(
              e.target.value === "instruments"
                ? { area: "instruments", instrumentId: "" }
                : { area: "projects", folderId: "" },
            )
          }
        >
          <option value="instruments">{copy("Instruments", "儀器")}</option>
          <option value="projects">{copy("Topics", "專題")}</option>
        </select>
      </label>
      <label className="wp-field">
        <span>
          {value.area === "instruments"
            ? copy("Instrument", "儀器項目")
            : copy("Topic folder", "專題資料夾")}
        </span>
        <select
          value={locationTarget(value)}
          onChange={(e) =>
            onChange(
              value.area === "instruments"
                ? {
                    area: "instruments",
                    instrumentId:
                      instrumentIds.find((id) => id === e.target.value) ?? "",
                  }
                : { area: "projects", folderId: e.target.value },
            )
          }
        >
          <option value="">
            {value.area === "instruments"
              ? copy("General instrument knowledge", "儀器綜合知識")
              : copy("Unfiled topic knowledge", "專題待歸檔")}
          </option>
          {value.area === "instruments"
            ? instrumentIds.map((id) => (
                <option value={id} key={id}>
                  {instruments[id].model} ·{" "}
                  {instruments[id].name[zh ? "zh-TW" : "en"]}
                </option>
              ))
            : state?.knowledgeFolders?.map((p) => (
                <option value={p.id} key={p.id}>
                  {p.name}
                </option>
              ))}
        </select>
      </label>
    </fieldset>
  );
}
export function MoveKnowledge({
  row,
  kind,
  onClose,
}: {
  row: Article | LocalFile;
  kind: "articles" | "files";
  onClose: () => void;
}) {
  const { copy } = useCopy(),
    { repository, run, busy } = usePrototype(),
    [location, setLocation] = useState(() => knowledgeLocation(row));
  return (
    <Dialog
      open
      title={copy("Move knowledge", "移動知識")}
      onClose={onClose}
      closeLabel={copy("Cancel", "取消")}
      className="wp-dialog"
    >
      <p>{"title" in row ? row.title : row.name}</p>
      <KnowledgeLocationPicker
        value={location}
        onChange={setLocation}
        disabled={busy}
      />
      <p className="wp-muted">
        {copy(
          "Only the location changes. Content, attachments and existing links are kept.",
          "只變更收納位置，保留內容、附件及原有連結。",
        )}
      </p>
      <OperationError />
      <div className="wp-actions">
        <Button variant="outline" onClick={onClose}>
          {copy("Cancel", "取消")}
        </Button>
        <Button
          disabled={busy}
          onClick={() =>
            void run(
              async () => {
                await repository.save(kind, row.id, { location }, row.revision);
                onClose();
              },
              copy("Knowledge moved locally.", "知識已在本機重新歸檔。"),
            )
          }
        >
          {copy("Save location", "儲存位置")}
        </Button>
      </div>
    </Dialog>
  );
}
