export type KnowledgeLocation =
  | { area: "instruments"; instrumentId: "" | "dc" | "vna" | "quantum" }
  | { area: "projects"; folderId: string };
export type Category =
  "physics" | "instruments" | "software" | "papers" | "videos" | "experience";
export const categories: Category[] = [
  "physics",
  "instruments",
  "software",
  "papers",
  "videos",
  "experience",
];
export type Lifecycle = "draft" | "review" | "published" | "archived";
export type DocumentNode = {
  type: string;
  text?: string;
  attrs?: Record<string, unknown>;
  marks?: { type: string; attrs?: Record<string, unknown> }[];
  content?: DocumentNode[];
};
export type Base = {
  id: string;
  createdAt: string;
  updatedAt: string;
  revision: number;
  demo: boolean;
};
export type KnowledgeFolder = Base & { name: string };
export type Article = Base & {
  title: string;
  subtitle: string;
  author: string;
  category: Category;
  location?: KnowledgeLocation;
  tags: string[];
  status: Lifecycle;
  content: DocumentNode;
  fileIds: string[];
  relatedIds: string[];
  references: string[];
  labScene: string;
  favorite: boolean;
  history: {
    revision: number;
    at: string;
    title: string;
    content: DocumentNode;
  }[];
};
export type LocalFile = Base & {
  name: string;
  description: string;
  mime: string;
  size: number;
  hash: string;
  kind: "pdf" | "image" | "video" | "text" | "url" | "file";
  url: string;
  category: Category;
  location?: KnowledgeLocation;
  tags: string[];
  author: string;
};
export type Member = { id: string; name: string; demo: boolean };
export type Project = Base & {
  name: string;
  description: string;
  type: "research" | "measurement" | "software";
  category: Category;
  status: "active" | "paused" | "completed" | "archived";
  visibility: "assigned" | "lab";
  members: { memberId: string; role: "owner" | "editor" | "viewer" }[];
  tags: string[];
  fileIds: string[];
  sopIds: string[];
};
export type Experiment = Base & {
  projectId: string;
  name: string;
  date: string;
  operator: string;
  sample: string;
  instruments: string[];
  parameters: string;
  notes: string;
};
export type Dataset = Base & {
  projectId: string;
  name: string;
  fileId: string;
  experimentId: string;
  classification: "original" | "derived";
  parentId: string;
  tags: string[];
  notes: string;
};
export type Note = Base & {
  projectId: string;
  title: string;
  markdown: string;
  experimentIds: string[];
  datasetIds: string[];
  fileIds: string[];
};
export type Task = Base & {
  projectId: string;
  title: string;
  description: string;
  memberId: string;
  due: string;
  priority: "low" | "normal" | "high";
  status: "todo" | "progress" | "review" | "done";
  resourceType: "" | "experiment" | "dataset" | "note";
  resourceId: string;
};
export type Activity = {
  id: string;
  at: string;
  projectId: string;
  action: string;
  label: string;
  demo: boolean;
};
export type PrototypeState = {
  schemaVersion: 1;
  revision: number;
  knowledgeFolders?: KnowledgeFolder[];
  articles: Article[];
  files: LocalFile[];
  members: Member[];
  projects: Project[];
  experiments: Experiment[];
  datasets: Dataset[];
  notes: Note[];
  tasks: Task[];
  activity: Activity[];
};
export type Collection =
  | "articles"
  | "files"
  | "projects"
  | "experiments"
  | "datasets"
  | "notes"
  | "tasks";
export type EntityMap = {
  articles: Article;
  files: LocalFile;
  projects: Project;
  experiments: Experiment;
  datasets: Dataset;
  notes: Note;
  tasks: Task;
};
export type ErrorCode =
  | "unavailable"
  | "quota"
  | "corrupt"
  | "version"
  | "validation"
  | "duplicate"
  | "conflict"
  | "reference"
  | "in-use"
  | "transaction";
export class PrototypeError extends Error {
  constructor(
    public code: ErrorCode,
    message: string,
  ) {
    super(message);
    this.name = "PrototypeError";
  }
}
export const LOCAL_MEMBER = "local-author";
export const MAX_FILE_BYTES = 10 * 1024 * 1024;
export const MAX_TOTAL_BYTES = 50 * 1024 * 1024;
export const MAX_METADATA_BYTES = 2 * 1024 * 1024;
