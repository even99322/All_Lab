import type { ReactNode } from "react";

export type BreadcrumbItem = { label: string; href?: string };
type BreadcrumbProps = {
  label: string;
  items: BreadcrumbItem[];
  renderLink?: (href: string, children: ReactNode) => ReactNode;
};

export function Breadcrumb({
  label,
  items,
  renderLink = (href, children) => <a href={href}>{children}</a>,
}: BreadcrumbProps) {
  return (
    <nav aria-label={label} className="ui-breadcrumb">
      <ol>
        {items.map((item, index) => (
          <li key={`${item.label}-${index}`}>
            {item.href && index < items.length - 1 ? (
              renderLink(item.href, item.label)
            ) : (
              <span
                aria-current={index === items.length - 1 ? "page" : undefined}
              >
                {item.label}
              </span>
            )}
            {index < items.length - 1 && (
              <span aria-hidden="true" className="ui-breadcrumb__separator">
                /
              </span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}
