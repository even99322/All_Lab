import type { DocumentNode } from "./types";
import { PrototypeError } from "./types";
export function safeUrl(value: string, internal = false): boolean {
  if (internal && value.startsWith("/") && !value.startsWith("//")) return true;
  try {
    const u = new URL(value);
    return (
      ["http:", "https:", "mailto:"].includes(u.protocol) &&
      !u.username &&
      !u.password
    );
  } catch {
    return false;
  }
}
export function documentText(doc: DocumentNode): string {
  return [doc.text, doc.attrs?.latex, ...(doc.content ?? []).map(documentText)]
    .filter((x) => typeof x === "string")
    .join(" ");
}
export function imageIds(doc: DocumentNode): string[] {
  return [
    ...new Set([
      ...(doc.type === "image" && typeof doc.attrs?.resourceId === "string"
        ? [doc.attrs.resourceId]
        : []),
      ...(doc.content ?? []).flatMap(imageIds),
    ]),
  ];
}
const nodes = new Set([
  "doc",
  "paragraph",
  "text",
  "heading",
  "blockquote",
  "bulletList",
  "orderedList",
  "listItem",
  "codeBlock",
  "hardBreak",
  "horizontalRule",
  "inlineMath",
  "blockMath",
  "image",
]);
export function validateDocument(doc: DocumentNode, depth = 0): void {
  if (!doc || typeof doc !== "object" || !nodes.has(doc.type) || depth > 25)
    throw new PrototypeError("validation", "Unsupported article document");
  if (depth === 0 && doc.type !== "doc")
    throw new PrototypeError("validation", "Expected document root");
  if (
    doc.text !== undefined &&
    (typeof doc.text !== "string" || doc.text.length > 200000)
  )
    throw new PrototypeError("validation", "Invalid text");
  for (const mark of doc.marks ?? []) {
    if (
      !["bold", "italic", "strike", "code", "underline", "link"].includes(
        mark.type,
      )
    )
      throw new PrototypeError("validation", "Unsupported text style");
    if (mark.type === "link" && !safeUrl(String(mark.attrs?.href ?? ""), true))
      throw new PrototypeError("validation", "Unsafe hyperlink");
  }
  if (doc.type === "image" && (!doc.attrs?.resourceId || doc.attrs.src))
    throw new PrototypeError(
      "validation",
      "Images must refer to a local resource, without a persisted URL",
    );
  if (
    ["inlineMath", "blockMath"].includes(doc.type) &&
    (typeof doc.attrs?.latex !== "string" || doc.attrs.latex.length > 4000)
  )
    throw new PrototypeError("validation", "Invalid equation");
  if (doc.content && !Array.isArray(doc.content))
    throw new PrototypeError("validation", "Invalid document children");
  for (const child of doc.content ?? []) validateDocument(child, depth + 1);
}
export function hydrateDocument(
  doc: DocumentNode,
  urls: Record<string, string>,
): DocumentNode {
  return {
    ...doc,
    ...(doc.type === "image"
      ? {
          attrs: {
            ...doc.attrs,
            src: urls[String(doc.attrs?.resourceId)] ?? "",
          },
        }
      : {}),
    ...(doc.content
      ? { content: doc.content.map((x) => hydrateDocument(x, urls)) }
      : {}),
  };
}
export function persistDocument(doc: DocumentNode): DocumentNode {
  const attrs = { ...doc.attrs };
  if (doc.type === "image") delete attrs.src;
  return {
    ...doc,
    ...(doc.attrs ? { attrs } : {}),
    ...(doc.content ? { content: doc.content.map(persistDocument) } : {}),
  };
}
export function headings(doc: DocumentNode): { title: string; id: string }[] {
  const result: { title: string; id: string }[] = [];
  function visit(n: DocumentNode) {
    if (n.type === "heading")
      result.push({
        title: documentText(n),
        id: `article-section-${result.length}`,
      });
    n.content?.forEach(visit);
  }
  visit(doc);
  return result;
}
export const emptyDocument = (): DocumentNode => ({
  type: "doc",
  content: [{ type: "paragraph" }],
});
export const paragraph = (text: string): DocumentNode => ({
  type: "paragraph",
  content: [{ type: "text", text }],
});
