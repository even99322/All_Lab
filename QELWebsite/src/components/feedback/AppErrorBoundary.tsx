import { Component, type ReactNode } from "react";
import { useI18n } from "../../i18n/useI18n";
import { ErrorState } from "./ErrorState";

type BoundaryProps = {
  children: ReactNode;
  title: string;
  description: string;
};

type BoundaryState = {
  hasError: boolean;
};

class Boundary extends Component<BoundaryProps, BoundaryState> {
  state: BoundaryState = { hasError: false };

  static getDerivedStateFromError(): BoundaryState {
    return { hasError: true };
  }

  render() {
    if (!this.state.hasError) return this.props.children;

    return (
      <main className="app-error-boundary" role="alert">
        <ErrorState
          description={this.props.description}
          headingLevel={1}
          title={this.props.title}
        />
      </main>
    );
  }
}

export function AppErrorBoundary({ children }: { children: ReactNode }) {
  const { t } = useI18n();

  return (
    <Boundary
      description={t("common.applicationErrorDescription")}
      title={t("common.applicationErrorTitle")}
    >
      {children}
    </Boundary>
  );
}
