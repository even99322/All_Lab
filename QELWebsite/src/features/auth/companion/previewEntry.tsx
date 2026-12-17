import { Link, useLocation } from "react-router-dom";
import "./companion-preview.css";

/** Small floating link so the review page is one tap away in the preview. */
export function PreviewBadge() {
  const { pathname } = useLocation();
  if (pathname === "/companions-preview") return null;
  return (
    <Link className="preview-badge" to="/companions-preview">
      角色預覽
    </Link>
  );
}
