import { Alert } from "./alert";
import { Button } from "./button";
import type { ApiError } from "@/lib/api";

/** Erreur de chargement d’une liste, avec action « Réessayer ». */
export function QueryError({
  error,
  onRetry,
  title = "Chargement impossible",
}: {
  error: ApiError;
  onRetry: () => void;
  title?: string;
}) {
  return (
    <Alert
      tone="error"
      title={title}
      action={
        <Button variant="secondary" size="sm" onClick={onRetry}>
          Réessayer
        </Button>
      }
    >
      {error.message}
    </Alert>
  );
}
