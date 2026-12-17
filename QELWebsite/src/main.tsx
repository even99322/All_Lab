import React from "react";
import ReactDOM from "react-dom/client";
import { loadSiteContent } from "./content/siteContent";
import { applyPreviewHashAlias } from "./features/auth/companion/previewAlias";
import "./styles/global.css";
import "./styles/refinements.css";
import "./styles/theme-glass.css";
import "./styles/editorial.css";
import "./styles/research-pages.css";
import "./styles/people-publications.css";
import "./styles/personnel.css";
import "./styles/news.css";
import "./styles/public-content.css";
import "./styles/design.css";
import "./styles/taste-refinement.css";
import "./styles/typography.css";

if (import.meta.env.VITE_COMPANION_PREVIEW === "1") applyPreviewHashAlias();

// Names, portraits, contact details and the bibliography come from the NAS
// website folder; load them before any page module reads them.
void loadSiteContent().then(async () => {
  const { App } = await import("./app/App");
  ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <App />
    </React.StrictMode>,
  );
});
