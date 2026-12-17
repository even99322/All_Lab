import { createContext, useCallback, useContext } from "react";
import { useI18n } from "../../i18n/useI18n";
import type { PrototypeState } from "./types";
import { PrototypeError } from "./types";
import type { PrototypeRepository } from "./repository";
export { categoryNames, statusNames } from "./labels";
export function useCopy() {
  const { locale } = useI18n();
  const zh = locale === "zh-TW";
  const copy = useCallback((en: string, tw: string) => (zh ? tw : en), [zh]);
  return { zh, copy };
}
export const tags = (value: string) =>
  [
    ...new Set(
      value
        .split(/[,，]/)
        .map((x) => x.trim())
        .filter(Boolean),
    ),
  ].slice(0, 30);
export const bytes = (n: number) =>
  n < 1024
    ? n + " B"
    : n < 1048576
      ? (n / 1024).toFixed(1) + " KiB"
      : (n / 1048576).toFixed(1) + " MiB";
export function errorCopy(e: unknown, zh: boolean) {
  const code = e instanceof PrototypeError ? e.code : "transaction";
  const messages: Record<string, [string, string]> = {
    unavailable: [
      "Local storage is unavailable. Enable browser storage and retry.",
      "本機儲存無法使用，請允許瀏覽器儲存後重試。",
    ],
    quota: [
      "Local storage limit reached (10 MiB/file, 50 MiB attachments, 2 MiB text). Previous data is retained.",
      "已達本機儲存限制（單檔 10 MiB、附件合計 50 MiB、文字 2 MiB），既有資料保留。",
    ],
    corrupt: [
      "Stored data is invalid. Export it before an explicit reset; nothing was overwritten.",
      "本機資料異常，未覆寫。請先匯出，再決定是否重設。",
    ],
    version: [
      "This data schema is unsupported. Keep an export and use a compatible version.",
      "資料版本不相容，未覆寫。請保留匯出檔並使用相容版本。",
    ],
    validation: [
      "Check required fields, valid dates, links and document limits. Nothing was saved.",
      "請確認必填欄位、有效日期、連結與文件限制；此次未儲存。",
    ],
    duplicate: [
      "This item already exists. Select the existing resource or use a different name.",
      "資料或檔案已存在，請選擇既有資源或使用不同名稱。",
    ],
    conflict: [
      "Another edit changed this record. Keep your text, reopen the latest record and try again.",
      "此筆資料已被其他編輯更新，請保留文字、重新開啟最新版本再儲存。",
    ],
    reference: [
      "A linked record is missing or belongs to another project. Check links and project ownership.",
      "關聯資料不存在、屬於其他專案，或未指定擁有者；請檢查關聯。",
    ],
    "in-use": [
      "This file is linked. Remove its dataset registration and unlink it from articles, notebooks and project files first.",
      "檔案仍被引用，請先移除資料集登錄，並從文章（含內嵌圖片修訂歷史）、筆記與專案檔案解除連結。",
    ],
    transaction: [
      "The local transaction failed. Previous committed data is retained; retry after checking storage.",
      "本機交易失敗，既有已儲存資料保留；請確認儲存空間後重試。",
    ],
  };
  return messages[code]?.[zh ? 1 : 0] ?? messages.transaction![zh ? 1 : 0];
}
export function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob),
    a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
export type DataContext = {
  state: PrototypeState | null;
  error: unknown;
  notice: string;
  busy: boolean;
  repository: PrototypeRepository;
  refresh: () => Promise<void>;
  run: <T>(
    operation: () => Promise<T>,
    message?: string,
  ) => Promise<T | undefined>;
};
export const Context = createContext<DataContext | null>(null);
export function usePrototype() {
  const v = useContext(Context);
  if (!v) throw Error("PrototypeProvider missing");
  return v;
}
