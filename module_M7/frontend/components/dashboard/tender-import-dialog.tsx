"use client";

import { useRef, useState } from "react";
import { FileJson, Upload } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { SelectField } from "@/components/ui/fields";
import { ApiError, api } from "@/lib/api";
import type { Company, TenderImportResult } from "@/types/api";

const MAX_FILE_BYTES = 5 * 1024 * 1024;

/**
 * Import d’un fichier JSON produit par le module A (`enriched_tenders.json`,
 * `live_enriched_tenders.json`). Le fichier est lu dans le navigateur puis envoyé à POST /tenders/import.
 */
export function TenderImportDialog({
  open,
  onClose,
  companies,
  onImported,
}: {
  open: boolean;
  onClose: () => void;
  companies: Company[];
  onImported: (result: TenderImportResult) => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [items, setItems] = useState<unknown[] | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [companyId, setCompanyId] = useState("");
  const [onConflict, setOnConflict] = useState<"update" | "skip">("update");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<TenderImportResult | null>(null);

  const reset = () => {
    setItems(null);
    setFileName(null);
    setError(null);
    setResult(null);
    setBusy(false);
    if (inputRef.current) inputRef.current.value = "";
  };
  const close = () => {
    if (busy) return;
    reset();
    onClose();
  };

  const readFile = async (file: File | undefined) => {
    setError(null);
    setResult(null);
    setItems(null);
    setFileName(null);
    if (!file) return;
    if (file.size > MAX_FILE_BYTES) {
      setError("Fichier trop volumineux (5 Mo maximum).");
      return;
    }
    try {
      const parsed: unknown = JSON.parse((await file.text()).replace(/^\uFEFF/, ""));
      if (!Array.isArray(parsed) || parsed.length === 0 || !parsed.every((item) => item && typeof item === "object")) {
        setError("Le fichier doit contenir une liste non vide d’appels d’offres au format du module A.");
        return;
      }
      if (parsed.length > 1000) {
        setError("1 000 appels d’offres maximum par import.");
        return;
      }
      setItems(parsed);
      setFileName(file.name);
    } catch {
      setError("Fichier JSON illisible. Vérifiez qu’il provient bien du module A.");
    }
  };

  const submit = async () => {
    if (!items) return;
    setBusy(true);
    setError(null);
    try {
      const outcome = await api.importTenders(items, {
        company_id: companyId ? Number(companyId) : null,
        on_conflict: onConflict,
      });
      setResult(outcome);
      onImported(outcome);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Une erreur inattendue est survenue.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={close}
      title="Importer des appels d’offres"
      description="Fichier JSON du module A (veille et scoring)."
      footer={
        result ? (
          <Button onClick={close}>Terminer</Button>
        ) : (
          <>
            <Button variant="secondary" onClick={close} disabled={busy}>
              Annuler
            </Button>
            <Button onClick={submit} loading={busy} disabled={!items} icon={<Upload className="size-4" aria-hidden />}>
              Importer{items ? ` (${items.length})` : ""}
            </Button>
          </>
        )
      }
    >
      <div className="space-y-4">
        {error ? <Alert tone="error">{error}</Alert> : null}

        {result ? (
          <div className="space-y-3">
            <Alert tone={result.errors.length ? "warning" : "success"} title="Import terminé">
              {result.created} créé{result.created > 1 ? "s" : ""}, {result.updated} mis à jour, {result.skipped} ignoré
              {result.skipped > 1 ? "s" : ""}
              {result.errors.length ? `, ${result.errors.length} en erreur` : ""}.
            </Alert>
            {result.errors.length ? (
              <section aria-label="Éléments refusés">
                <h3 className="text-sm font-semibold text-ink">Éléments refusés</h3>
                <ul className="mt-1.5 max-h-40 space-y-1 overflow-y-auto text-[13px] text-danger">
                  {result.errors.slice(0, 50).map((issue) => (
                    <li key={`${issue.index}-${issue.message}`}>
                      #{issue.index + 1}
                      {issue.reference ? ` (${issue.reference})` : ""} : {issue.message}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
            {result.warnings.length ? (
              <section aria-label="Avertissements">
                <h3 className="text-sm font-semibold text-ink">Avertissements</h3>
                <ul className="mt-1.5 max-h-32 space-y-1 overflow-y-auto text-[13px] text-muted">
                  {result.warnings.slice(0, 50).map((issue) => (
                    <li key={`${issue.index}-${issue.message}`}>
                      {issue.reference ?? `#${issue.index + 1}`} : {issue.message}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
          </div>
        ) : (
          <>
            <div>
              <label
                htmlFor="import-file"
                className="flex cursor-pointer flex-col items-center gap-2 rounded-panel border border-dashed border-line-strong bg-canvas/60 px-4 py-8 text-center hover:bg-royal-50/40"
              >
                <FileJson className="size-7 text-marine-500" aria-hidden />
                <span className="text-sm font-medium text-ink">{fileName ?? "Choisir un fichier .json"}</span>
                <span className="text-[13px] text-muted">
                  {items ? `${items.length} appel${items.length > 1 ? "s" : ""} d’offres détecté${items.length > 1 ? "s" : ""}` : "5 Mo maximum, 1 000 appels d’offres"}
                </span>
              </label>
              <input
                id="import-file"
                ref={inputRef}
                type="file"
                accept="application/json,.json"
                className="sr-only"
                onChange={(event) => readFile(event.target.files?.[0])}
              />
            </div>
            <SelectField label="Rattacher à une entreprise" value={companyId} onChange={(e) => setCompanyId(e.target.value)} hint="Facultatif.">
              <option value="">Aucune</option>
              {companies.map((company) => (
                <option key={company.id} value={company.id}>
                  {company.name}
                </option>
              ))}
            </SelectField>
            <SelectField
              label="Si une référence existe déjà"
              value={onConflict}
              onChange={(e) => setOnConflict(e.target.value as "update" | "skip")}
              hint="Votre suivi et vos notes sont toujours conservés."
            >
              <option value="update">Mettre à jour les données de la source</option>
              <option value="skip">Ignorer</option>
            </SelectField>
          </>
        )}
      </div>
    </Dialog>
  );
}
