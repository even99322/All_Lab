import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import type { ReactElement } from "react";
import { I18nProvider } from "../i18n/I18nProvider";
import { AppRoutes } from "../routes/AppRoutes";
import { ThemeProvider } from "../theme/ThemeProvider";

export function renderAt(path: string, ui: ReactElement = <AppRoutes />) {
  // Existing route/content fixtures explicitly exercise the Chinese edition.
  // Production-default tests mount App or I18nProvider directly without this fixture.
  if (!window.localStorage.getItem("qel-language")) {
    window.localStorage.setItem("qel-language", "zh-TW");
  }
  return render(
    <ThemeProvider>
      <I18nProvider>
        <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
      </I18nProvider>
    </ThemeProvider>,
  );
}
