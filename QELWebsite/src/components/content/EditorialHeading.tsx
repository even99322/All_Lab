type Props = {
  eyebrow?: string;
  title: string;
  summary?: string;
  id?: string;
  align?: "left" | "right";
};
export function EditorialHeading({
  eyebrow,
  title,
  summary,
  id,
  align = "left",
}: Props) {
  return (
    <header
      className={"editorial-heading editorial-heading--" + align}
      data-reveal
    >
      {eyebrow && <p className="eyebrow">{eyebrow}</p>}
      <h2 id={id}>{title}</h2>
      {summary && <p className="editorial-heading__summary">{summary}</p>}
    </header>
  );
}
