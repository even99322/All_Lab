import { BrowserRouter } from "react-router-dom";
import { AppErrorBoundary } from "../components/feedback/AppErrorBoundary";
import { AppRoutes } from "../routes/AppRoutes";
import { I18nProvider } from "../i18n/I18nProvider";
import { ThemeProvider } from "../theme/ThemeProvider";

export function App() {
  return (
    <ThemeProvider>
      <I18nProvider>
        <AppErrorBoundary>
          <div className="app-shell">
            <BrowserRouter>
              <AppRoutes />
            </BrowserRouter>
          </div>
        </AppErrorBoundary>
      </I18nProvider>
    </ThemeProvider>
  );
}
