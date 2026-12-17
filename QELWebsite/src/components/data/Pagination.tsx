import { Button } from "../primitives/Button";

type PaginationProps = {
  page: number;
  pageCount: number;
  onPageChange: (page: number) => void;
  label?: string;
};

export function Pagination({
  page,
  pageCount,
  onPageChange,
  label = "Pagination",
}: PaginationProps) {
  if (pageCount < 1) return null;
  const safePage = Math.min(Math.max(page, 1), pageCount);
  const start = Math.max(1, Math.min(safePage - 1, pageCount - 4));
  const pages = Array.from(
    { length: Math.min(5, pageCount) },
    (_, index) => start + index,
  );
  return (
    <nav aria-label={label} className="ui-pagination">
      <Button
        disabled={safePage === 1}
        onClick={() => onPageChange(safePage - 1)}
        variant="outline"
      >
        Previous
      </Button>
      <div>
        {pages.map((number) => (
          <Button
            aria-current={number === safePage ? "page" : undefined}
            aria-label={`Page ${number}`}
            key={number}
            onClick={() => onPageChange(number)}
            size="small"
            variant={number === safePage ? "primary" : "ghost"}
          >
            {number}
          </Button>
        ))}
      </div>
      <Button
        disabled={safePage === pageCount}
        onClick={() => onPageChange(safePage + 1)}
        variant="outline"
      >
        Next
      </Button>
    </nav>
  );
}
