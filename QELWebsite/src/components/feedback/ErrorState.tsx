import { Button } from "../primitives/Button";

type ErrorStateProps = {
  title: string;
  description: string;
  headingLevel?: 1 | 2 | 3 | 4;
  retryLabel?: string;
  onRetry?: () => void;
};

export function ErrorState({
  title,
  description,
  headingLevel = 3,
  retryLabel = "Try again",
  onRetry,
}: ErrorStateProps) {
  const Heading = `h${headingLevel}` as "h1" | "h2" | "h3" | "h4";

  return (
    <section className="ui-error-state">
      <span aria-hidden="true" className="ui-error-state__mark">
        !
      </span>
      <div>
        <Heading>{title}</Heading>
        <p>{description}</p>
        {onRetry && (
          <Button onClick={onRetry} variant="outline">
            {retryLabel}
          </Button>
        )}
      </div>
    </section>
  );
}
