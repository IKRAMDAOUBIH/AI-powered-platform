"use client";

import { CircleCheck, CircleX, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { useApiQuery } from "@/lib/hooks/use-api-query";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

function reasonMessage(reason: unknown): string {
  return reason instanceof Error ? reason.message : "Erreur inconnue.";
}

function Line({ ok, label, detail }: { ok: boolean; label: string; detail: string }) {
  const Icon = ok ? CircleCheck : CircleX;
  return (
    <li className="flex items-start gap-3 py-3">
      <Icon className={cn("mt-0.5 size-[18px] shrink-0", ok ? "text-ok" : "text-danger")} aria-hidden />
      <div className="min-w-0">
        <p className="text-sm font-medium text-ink">{label}</p>
        <p className="text-[13px] break-words text-muted">{detail}</p>
      </div>
    </li>
  );
}

/** État réel du Backend : GET /health, GET /db-check et GET /tables-check (version de migration incluse). */
export function SystemStatus() {
  const { data, loading, reload } = useApiQuery(
    (signal) =>
      Promise.allSettled([api.health(signal), api.dbCheck(signal), api.tablesCheck(signal)]),
    [],
  );

  const [health, db, tables] = data ?? [];

  return (
    <Panel aria-labelledby="system-status-title">
      <PanelHeader
        id="system-status-title"
        title="État du Backend"
        description="Vérification en direct de l’API, de PostgreSQL et du schéma de base."
        action={
          <Button
            variant="secondary"
            size="sm"
            icon={<RefreshCw className="size-3.5" aria-hidden />}
            onClick={reload}
            disabled={loading}
          >
            Actualiser
          </Button>
        }
      />
      <div className="px-5">
        {loading || !health || !db || !tables ? (
          <div className="space-y-4 py-4" aria-busy="true">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : (
          <ul className="divide-y divide-line">
            <Line
              ok={health.status === "fulfilled" && health.value.status === "ok"}
              label="API FastAPI"
              detail={health.status === "fulfilled" ? "Le service répond (GET /health)." : reasonMessage(health.reason)}
            />
            <Line
              ok={db.status === "fulfilled" && db.value.database === "connected"}
              label="Base de données PostgreSQL"
              detail={db.status === "fulfilled" ? "Connexion établie (GET /db-check)." : reasonMessage(db.reason)}
            />
            <Line
              ok={tables.status === "fulfilled" && tables.value.up_to_date}
              label="Schéma de la base"
              detail={
                tables.status === "fulfilled"
                  ? tables.value.up_to_date
                    ? `Tables présentes : ${tables.value.tables.join(", ")}. Migration ${tables.value.migration ?? "inconnue"} (GET /tables-check).`
                    : `Tables manquantes : ${tables.value.missing.join(", ")}. Exécutez « alembic upgrade head » dans module_M7/backend.`
                  : reasonMessage(tables.reason)
              }
            />
          </ul>
        )}
      </div>
    </Panel>
  );
}
