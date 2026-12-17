/** Only a title candidate is extracted. Author, degree, dates and subject are not inferred. */
export type CoverTextItem = {
  str: string;
  transform: number[];
  height: number;
};

type Line = { text: string; size: number; y: number; x: number };

const genericLine =
  /(?:university|department|graduate institute|college|學系|大學|研究所|學院|學位論文|碩士論文|博士論文|畢業專題|專題報告|指導教授|指導老師|研究生|學號|student\s*(?:id|name)|advisor|supervisor|submitted|partial fulfil|master of|doctor of|bachelor of|中華民國|學年度|copyright|all rights|abstract|摘要|致謝|目錄)/i;

export function usefulMetadataTitle(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const title = value.replace(/\s+/g, " ").trim();
  if (
    title.length < 5 ||
    title.length > 350 ||
    /^(?:untitled|document|thesis|dissertation|論文|碩士論文|博士論文|未命名)(?:\s*\d*)?$/i.test(
      title,
    ) ||
    /(?:microsoft (?:word|powerpoint)|\.docx?$|\.pdf$|^https?:|^file:|[\\/]|\ufffd)/i.test(
      title,
    )
  ) {
    return null;
  }
  return title;
}

function plausibleLine(line: Line): boolean {
  const letters = line.text.match(/[\p{L}\p{N}]/gu)?.length ?? 0;
  return (
    letters >= 6 &&
    line.text.length <= 350 &&
    !genericLine.test(line.text) &&
    !/^(?:[\d\s./年年月日-]+|by\b.*|author\b.*|作者.*|姓名.*)$/i.test(
      line.text,
    ) &&
    !/\ufffd/.test(line.text)
  );
}

function joinText(left: string, right: string): string {
  return /[\p{Script=Han}]$/u.test(left) && /^[\p{Script=Han}]/u.test(right)
    ? left + right
    : `${left} ${right}`;
}

export function coverTitleCandidates(items: CoverTextItem[]): string[] {
  const lines: Line[] = [];
  const sorted = items
    .filter((item) => item.str.trim())
    .map((item) => ({
      text: item.str.replace(/\s+/g, " ").trim(),
      y: item.transform[5] ?? 0,
      x: item.transform[4] ?? 0,
      size: Math.max(1, Math.abs(item.height || item.transform[3] || 12)),
    }))
    .sort((a, b) => b.y - a.y || a.x - b.x);
  for (const item of sorted) {
    const line = lines.find(
      (candidate) =>
        Math.abs(candidate.y - item.y) < Math.max(2, item.size * 0.2),
    );
    if (line) {
      line.text = joinText(line.text, item.text);
      line.size = Math.max(line.size, item.size);
    } else {
      lines.push(item);
    }
  }
  const valid = lines.filter(plausibleLine);
  const candidates: { text: string; score: number }[] = [];
  for (const [index, line] of valid.entries()) {
    let text = line.text;
    // Join consecutive title lines only; a university/author/date line breaks the group.
    const position = lines.indexOf(line);
    for (let offset = 1; offset < 3; offset++) {
      const previous = lines[position + offset - 1];
      const next = lines[position + offset];
      if (
        !next ||
        !previous ||
        !plausibleLine(next) ||
        Math.abs(next.size - line.size) > line.size * 0.2 ||
        previous.y - next.y > line.size * 2.1 ||
        text.length + next.text.length > 350
      )
        break;
      text = joinText(text, next.text);
    }
    // Large cover text is a useful heuristic, not a claim of perfect identification.
    candidates.push({
      text,
      score: line.size * 4 + Math.min(text.length, 100) * 0.08 - index * 0.1,
    });
  }
  return [
    ...new Set(
      candidates.sort((a, b) => b.score - a.score).map((item) => item.text),
    ),
  ].slice(0, 4);
}
