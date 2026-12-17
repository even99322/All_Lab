import { useBlobUrls } from "./blob-urls";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  EditorContent,
  useEditor,
  type Editor,
  type JSONContent,
} from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import Image from "@tiptap/extension-image";
import Mathematics from "@tiptap/extension-mathematics";
import katex from "katex";
import ReactMarkdown, { defaultUrlTransform } from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import "katex/dist/katex.min.css";
import { Dialog } from "../../components/feedback/Dialog";
import { Button } from "../../components/primitives/Button";
import type { DocumentNode } from "./types";
import { safeUrl, hydrateDocument, persistDocument, headings } from "./content";
import { OperationError } from "./shared";
import { useCopy, usePrototype } from "./prototype-data";

const LocalImage = Image.extend({
  addAttributes() {
    return {
      ...this.parent?.(),
      resourceId: { default: null },
      alt: { default: "" },
    };
  },
});
const mathOptions = {
  trust: false,
  maxExpand: 100,
  maxSize: 20,
  strict: "error" as const,
  throwOnError: false,
};
function extensions(
  onMath?: (latex: string, pos: number, block: boolean) => void,
) {
  return [
    StarterKit.configure({
      link: { openOnClick: false, isAllowedUri: (url) => safeUrl(url, true) },
      heading: { levels: [2, 3] },
    }),
    LocalImage.configure({ allowBase64: false }),
    Mathematics.configure({
      katexOptions: mathOptions,
      inlineOptions: {
        onClick: (node, pos) => onMath?.(String(node.attrs.latex), pos, false),
      },
      blockOptions: {
        onClick: (node, pos) => onMath?.(String(node.attrs.latex), pos, true),
      },
    }),
  ];
}
export function ArticleBody({
  doc,
  fileIds,
}: {
  doc: DocumentNode;
  fileIds: string[];
}) {
  const urls = useBlobUrls(fileIds),
    { copy } = useCopy();
  const editor = useEditor({
    extensions: extensions(),
    editable: false,
    content: hydrateDocument(doc, urls) as JSONContent,
    editorProps: {
      attributes: {
        class: "wp-rich-body",
        "aria-label": copy("Article content", "文章內容"),
      },
    },
  });
  useEffect(() => {
    if (!editor) return;
    editor.commands.setContent(hydrateDocument(doc, urls) as JSONContent, {
      emitUpdate: false,
    });
    const nodes = editor.view.dom.querySelectorAll("h2,h3");
    headings(doc).forEach((h, i) => nodes[i]?.setAttribute("id", h.id));
  }, [editor, doc, urls]);
  return <EditorContent editor={editor} />;
}
export function RichEditor({
  doc,
  fileIds,
  onChange,
  onFiles,
}: {
  doc: DocumentNode;
  fileIds: string[];
  onChange: (doc: DocumentNode) => void;
  onFiles: (ids: string[]) => void;
}) {
  const { copy } = useCopy(),
    { state } = usePrototype(),
    urls = useBlobUrls(fileIds),
    [tool, setTool] = useState<"" | "link" | "math" | "image">(""),
    [value, setValue] = useState(""),
    [alt, setAlt] = useState(""),
    [problem, setProblem] = useState(""),
    [mathPosition, setMathPosition] = useState<{
      pos: number;
      block: boolean;
    } | null>(null);
  const openMath = useCallback((latex: string, pos: number, block: boolean) => {
    setMathPosition({ pos, block });
    setValue(latex);
    setProblem("");
    setTool("math");
  }, []);
  const editor = useEditor({
    extensions: extensions(openMath),
    content: hydrateDocument(doc, urls) as JSONContent,
    editorProps: {
      attributes: {
        role: "textbox",
        "aria-label": copy("Article body editor", "文章內容編輯器"),
        "aria-multiline": "true",
        class: "wp-rich-editor",
      },
    },
    onUpdate: ({ editor: current }) =>
      onChange(persistDocument(current.getJSON() as DocumentNode)),
  });
  useEffect(() => {
    if (!editor) return;
    const current = editor.getJSON() as DocumentNode;
    const enriched = hydrateDocument(current, urls);
    if (JSON.stringify(current) !== JSON.stringify(enriched))
      editor.commands.setContent(enriched as JSONContent, {
        emitUpdate: false,
      });
  }, [editor, urls]);
  const close = useCallback(() => {
    setTool("");
    setProblem("");
  }, []);
  const buttons: {
    label: string;
    command: (e: Editor) => void;
    active?: string;
  }[] = [
    {
      label: copy("Paragraph", "段落"),
      command: (e) => e.chain().focus().setParagraph().run(),
    },
    {
      label: copy("Heading 2", "二級標題"),
      command: (e) => e.chain().focus().toggleHeading({ level: 2 }).run(),
      active: "heading",
    },
    {
      label: copy("Heading 3", "三級標題"),
      command: (e) => e.chain().focus().toggleHeading({ level: 3 }).run(),
    },
    {
      label: copy("Bold", "粗體"),
      command: (e) => e.chain().focus().toggleBold().run(),
      active: "bold",
    },
    {
      label: copy("Italic", "斜體"),
      command: (e) => e.chain().focus().toggleItalic().run(),
      active: "italic",
    },
    {
      label: copy("Bulleted list", "項目清單"),
      command: (e) => e.chain().focus().toggleBulletList().run(),
    },
    {
      label: copy("Numbered list", "編號清單"),
      command: (e) => e.chain().focus().toggleOrderedList().run(),
    },
    {
      label: copy("Code block", "程式碼區塊"),
      command: (e) => e.chain().focus().toggleCodeBlock().run(),
    },
    {
      label: copy("Undo", "復原"),
      command: (e) => e.chain().focus().undo().run(),
    },
    {
      label: copy("Redo", "重做"),
      command: (e) => e.chain().focus().redo().run(),
    },
  ];
  return (
    <div className="wp-editor-shell">
      <div
        className="wp-editor-toolbar"
        role="toolbar"
        aria-label={copy("Article formatting", "文章格式")}
      >
        {buttons.map((b) => (
          <button
            key={b.label}
            type="button"
            aria-pressed={b.active ? editor?.isActive(b.active) : undefined}
            onClick={() => editor && b.command(editor)}
          >
            {b.label}
          </button>
        ))}
        {(["link", "math", "image"] as const).map((t) => (
          <button
            type="button"
            key={t}
            onClick={() => {
              setValue("");
              setAlt("");
              setProblem("");
              setMathPosition(null);
              setTool(t);
            }}
          >
            {t === "link"
              ? copy("Link", "超連結")
              : t === "math"
                ? copy("LaTeX equation", "LaTeX 公式")
                : copy("Local image", "本機圖片")}
          </button>
        ))}
        <button
          type="button"
          onClick={() => editor?.chain().focus().unsetLink().run()}
        >
          {copy("Remove link", "移除連結")}
        </button>
      </div>
      <EditorContent editor={editor} />
      <p className="wp-muted">
        {copy(
          "Rich text is saved as structured Tiptap JSON. Select text before adding a link. Images must be registered local resources.",
          "富文字以 Tiptap 結構化 JSON 儲存。加入連結前請先選取文字；圖片必須來自已登錄的本機資源。",
        )}
      </p>
      <Dialog
        open={!!tool}
        onClose={close}
        title={
          tool === "link"
            ? copy("Insert link", "插入連結")
            : tool === "math"
              ? copy("LaTeX equation", "LaTeX 公式")
              : copy("Insert local image", "插入本機圖片")
        }
        closeLabel={copy("Close dialog", "關閉對話框")}
        className="wp-dialog"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            e.stopPropagation();
            if (!editor) return;
            setProblem("");
            if (tool === "link") {
              if (!safeUrl(value, true)) {
                setProblem(
                  copy(
                    "Use a valid HTTPS, HTTP, mailto or internal URL.",
                    "請使用有效的 HTTPS、HTTP、mailto 或站內網址。",
                  ),
                );
                return;
              }
              editor.chain().focus().setLink({ href: value }).run();
            } else if (tool === "math") {
              try {
                katex.renderToString(value, {
                  ...mathOptions,
                  throwOnError: true,
                });
              } catch (e) {
                setProblem(
                  copy("Invalid LaTeX: ", "LaTeX 格式錯誤：") +
                    (e instanceof Error ? e.message : ""),
                );
                return;
              }
              if (mathPosition) {
                const m = mathPosition;
                const chain = editor.chain().setNodeSelection(m.pos);
                if (m.block)
                  chain.updateBlockMath({ latex: value }).focus().run();
                else chain.updateInlineMath({ latex: value }).focus().run();
              } else
                editor.chain().focus().insertBlockMath({ latex: value }).run();
            } else {
              const image = state?.files.find(
                (f) => f.id === value && f.kind === "image",
              );
              if (!image) {
                setProblem(
                  copy(
                    "Register an image in the resource library first.",
                    "請先在資源庫登錄圖片。",
                  ),
                );
                return;
              }
              onFiles([...new Set([...fileIds, value])]);
              editor
                .chain()
                .focus()
                .insertContent({
                  type: "image",
                  attrs: {
                    src: urls[value] ?? "",
                    resourceId: value,
                    alt: alt || image.name,
                  },
                })
                .run();
            }
            close();
          }}
        >
          {tool === "image" ? (
            <>
              <label className="wp-field">
                <span>{copy("Image resource", "圖片資源")}</span>
                <select
                  aria-label={copy("Image resource", "圖片資源")}
                  required
                  value={value}
                  onChange={(e) => setValue(e.target.value)}
                >
                  <option value="">{copy("Choose image", "選擇圖片")}</option>
                  {state?.files
                    .filter((f) => f.kind === "image")
                    .map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.name}
                      </option>
                    ))}
                </select>
              </label>
              <label className="wp-field">
                <span>{copy("Alternative text", "替代文字")}</span>
                <input
                  value={alt}
                  maxLength={240}
                  onChange={(e) => setAlt(e.target.value)}
                />
              </label>
            </>
          ) : (
            <label className="wp-field">
              <span>{tool === "math" ? "LaTeX" : copy("URL", "網址")}</span>
              <textarea
                aria-label={tool === "math" ? "LaTeX" : copy("URL", "網址")}
                required
                maxLength={tool === "math" ? 4000 : 2000}
                rows={4}
                value={value}
                onChange={(e) => setValue(e.target.value)}
              />
            </label>
          )}
          {problem && (
            <p role="alert" className="wp-error">
              {problem}
            </p>
          )}
          <div className="wp-dialog-actions">
            <Button variant="outline" onClick={close}>
              {copy("Cancel", "取消")}
            </Button>
            <Button type="submit">
              {copy("Insert / apply", "插入／套用")}
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
export function MarkdownBody({
  value,
  fileIds = [],
}: {
  value: string;
  fileIds?: string[];
}) {
  const urls = useBlobUrls(fileIds),
    { copy } = useCopy();
  const plugins = useMemo(() => [remarkGfm, remarkMath], []);
  return (
    <div className="wp-markdown">
      <ReactMarkdown
        remarkPlugins={plugins}
        rehypePlugins={[[rehypeKatex, mathOptions]]}
        skipHtml
        urlTransform={(url) =>
          url.startsWith("qel-file:") ? url : defaultUrlTransform(url)
        }
        components={{
          a: ({ href, children }) =>
            href && safeUrl(href, true) ? (
              <a
                href={href}
                target={href.startsWith("/") ? undefined : "_blank"}
                rel="noreferrer"
              >
                {children}
              </a>
            ) : (
              <span>{children}</span>
            ),
          img: ({ src, alt }) => {
            const url = urls[String(src).replace(/^qel-file:/, "")];
            return url ? (
              <img src={url} alt={alt ?? ""} />
            ) : (
              <span className="wp-muted">
                {copy("Local image unavailable", "本機圖片無法使用")} · {alt}
              </span>
            );
          },
          span: ({ className, children, ...props }) => (
            <span
              {...props}
              className={className}
              role={className?.includes("katex-error") ? "alert" : undefined}
            >
              {className?.includes("katex-error")
                ? copy("LaTeX error: ", "LaTeX 格式錯誤：")
                : null}
              {children}
            </span>
          ),
        }}
      >
        {value}
      </ReactMarkdown>
    </div>
  );
}
export function SaveFeedback() {
  return <OperationError />;
}
