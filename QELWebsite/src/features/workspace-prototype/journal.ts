/**
 * P01 project work journal (rules confirmed by the user, 2026-12-04 / 12-12).
 *
 * - While a project is open, only three kinds of entries are kept: problems
 *   met, results of discussion, and important findings. Plain text first;
 *   images only when needed (at most 50 per project, compressed).
 * - A separate plain-text "raw data location" (file names, NAS folders). It
 *   is never turned into a link, never opened and never checked.
 * - Closing: the owner writes a closing summary and first moves anything
 *   worth keeping into a knowledge-base (Academy) article; the process
 *   journal is then cleared. The summary + raw data location stay.
 * - Cleared entries can be restored by staff for 3 months, then deleted for
 *   good. The project can be reopened within 1 month of closing (by the
 *   owner or staff), which also brings the entries back.
 *
 * Pure functions only; storage lives in journalStore.ts. Roles here are a
 * preview: the real permissions come from the login backend.
 */
export type EntryKind = "problem" | "discussion" | "finding";
export type JournalRole = "owner" | "staff" | "member" | "alumni";
export type JournalImage = {
  id: string;
  name: string;
  dataUrl: string;
  bytes: number;
};
export type JournalEntry = {
  id: string;
  kind: EntryKind;
  text: string;
  images: JournalImage[];
  createdAt: string;
  author: string;
};
export type ClosingSummary = {
  problems: string;
  conclusions: string;
  findings: string;
  conditions: string;
  outcomes: string;
};
export type JournalEvent = {
  at: string;
  action: "close" | "reopen" | "restore" | "purge";
  by: JournalRole;
};
export type Journal = {
  projectId: string;
  entries: JournalEntry[];
  rawLocation: string;
  state: "open" | "closed";
  closedAt?: string;
  summary?: ClosingSummary;
  /** entries removed at closing, kept until purgeAfter */
  cleared?: JournalEntry[];
  reopenUntil?: string;
  purgeAfter?: string;
  /** staff restored the entries for reading after closing */
  restored?: boolean;
  events: JournalEvent[];
};

export const JOURNAL_LIMITS = {
  images: 50,
  restoreMonths: 3,
  reopenMonths: 1,
  textLength: 4000,
} as const;

export class JournalError extends Error {
  constructor(
    public code:
      | "empty"
      | "too-long"
      | "images"
      | "closed"
      | "forbidden"
      | "summary"
      | "article"
      | "window",
  ) {
    super(code);
  }
}

export const emptyJournal = (projectId: string): Journal => ({
  projectId,
  entries: [],
  rawLocation: "",
  state: "open",
  events: [],
});

const addMonths = (iso: string, months: number) => {
  const d = new Date(iso);
  d.setMonth(d.getMonth() + months);
  return d.toISOString();
};

export const imageCount = (j: Journal) =>
  j.entries.reduce((n, e) => n + e.images.length, 0);

export const can = {
  write: (role: JournalRole) =>
    role === "owner" || role === "member" || role === "staff",
  close: (role: JournalRole) => role === "owner" || role === "staff",
  reopen: (role: JournalRole) => role === "owner" || role === "staff",
  restore: (role: JournalRole) => role === "staff",
};

export function addEntry(
  j: Journal,
  input: { kind: EntryKind; text: string; images?: JournalImage[] },
  role: JournalRole,
  now: string,
  id: string,
): Journal {
  if (!can.write(role)) throw new JournalError("forbidden");
  if (j.state !== "open") throw new JournalError("closed");
  const text = input.text.trim();
  if (!text) throw new JournalError("empty");
  if (text.length > JOURNAL_LIMITS.textLength)
    throw new JournalError("too-long");
  const images = input.images ?? [];
  if (imageCount(j) + images.length > JOURNAL_LIMITS.images)
    throw new JournalError("images");
  return {
    ...j,
    entries: [
      ...j.entries,
      { id, kind: input.kind, text, images, createdAt: now, author: role },
    ],
  };
}

export function removeEntry(
  j: Journal,
  id: string,
  role: JournalRole,
): Journal {
  if (!can.write(role)) throw new JournalError("forbidden");
  if (j.state !== "open") throw new JournalError("closed");
  return { ...j, entries: j.entries.filter((e) => e.id !== id) };
}

export function setRawLocation(
  j: Journal,
  text: string,
  role: JournalRole,
): Journal {
  if (!can.write(role)) throw new JournalError("forbidden");
  return { ...j, rawLocation: text };
}

export function closeProject(
  j: Journal,
  summary: ClosingSummary,
  articleHandled: boolean,
  role: JournalRole,
  now: string,
): Journal {
  if (!can.close(role)) throw new JournalError("forbidden");
  if (j.state !== "open") throw new JournalError("closed");
  if (!summary.conclusions.trim()) throw new JournalError("summary");
  if (!articleHandled) throw new JournalError("article");
  return {
    ...j,
    state: "closed",
    closedAt: now,
    summary,
    cleared: j.entries,
    entries: [],
    restored: false,
    reopenUntil: addMonths(now, JOURNAL_LIMITS.reopenMonths),
    purgeAfter: addMonths(now, JOURNAL_LIMITS.restoreMonths),
    events: [...j.events, { at: now, action: "close", by: role }],
  };
}

export const canReopen = (j: Journal, role: JournalRole, now: string) =>
  j.state === "closed" &&
  can.reopen(role) &&
  !!j.reopenUntil &&
  now <= j.reopenUntil;

export const canRestore = (j: Journal, role: JournalRole, now: string) =>
  j.state === "closed" &&
  can.restore(role) &&
  !j.restored &&
  !!j.cleared?.length &&
  !!j.purgeAfter &&
  now <= j.purgeAfter;

export function reopenProject(
  j: Journal,
  role: JournalRole,
  now: string,
): Journal {
  if (!can.reopen(role)) throw new JournalError("forbidden");
  if (!canReopen(j, role, now)) throw new JournalError("window");
  const back = j.purgeAfter && now <= j.purgeAfter ? (j.cleared ?? []) : [];
  return {
    ...j,
    state: "open",
    entries: [...back, ...j.entries],
    cleared: undefined,
    restored: false,
    reopenUntil: undefined,
    purgeAfter: undefined,
    events: [...j.events, { at: now, action: "reopen", by: role }],
  };
}

/** Staff bring the cleared entries back for reading; the project stays closed. */
export function restoreEntries(
  j: Journal,
  role: JournalRole,
  now: string,
): Journal {
  if (!can.restore(role)) throw new JournalError("forbidden");
  if (!canRestore(j, role, now)) throw new JournalError("window");
  return {
    ...j,
    restored: true,
    events: [...j.events, { at: now, action: "restore", by: role }],
  };
}

/** Past the 3-month window the cleared entries are deleted for good. */
export function purgeExpired(j: Journal, now: string): Journal {
  if (
    j.state !== "closed" ||
    !j.cleared ||
    !j.purgeAfter ||
    now <= j.purgeAfter
  )
    return j;
  return {
    ...j,
    cleared: undefined,
    restored: false,
    events: [...j.events, { at: now, action: "purge", by: "staff" }],
  };
}

/** Plain-text draft for a knowledge-base article built from the summary. */
export function articleDraft(
  title: string,
  s: ClosingSummary,
  rawLocation: string,
) {
  const part = (h: string, v: string) =>
    v.trim() ? `## ${h}\n${v.trim()}\n` : "";
  return [
    `# ${title}`,
    "",
    part("遇到的問題", s.problems),
    part("討論後的結論", s.conclusions),
    part("重要發現", s.findings),
    part("關鍵條件", s.conditions),
    part("成果", s.outcomes),
    rawLocation.trim() ? `## 原始數據位置\n${rawLocation.trim()}\n` : "",
  ]
    .filter(Boolean)
    .join("\n");
}
