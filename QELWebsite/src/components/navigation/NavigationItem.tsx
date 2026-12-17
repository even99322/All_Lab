import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";

type NavigationItemProps = {
  to: string;
  title?: string;
  children: ReactNode;
  end?: boolean;
  onNavigate?: () => void;
};

export function NavigationItem({
  to,
  title,
  children,
  end = false,
  onNavigate,
}: NavigationItemProps) {
  return (
    <NavLink
      className={({ isActive }) =>
        `ui-navigation-item${isActive ? " is-active" : ""}`
      }
      end={end}
      onClick={onNavigate}
      to={to}
      title={title}
    >
      {children}
    </NavLink>
  );
}
