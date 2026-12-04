"use client";

import { useState, type FormEvent } from "react";
import { SelectField, TextAreaField, TextField } from "@/components/ui/fields";
import { Button } from "@/components/ui/button";
import { FOLLOW_UP_LABELS, FOLLOW_UP_ORDER, TENDER_TYPE_LABELS } from "@/lib/labels";
import type { Company, FollowUp, Tender, TenderPayload, TenderType } from "@/types/api";

interface Draft {
  reference: string;
  title: string;
  buyer: string;
  region: string;
  execution_location: string;
  type: TenderType | "";
  domain: string;
  estimated_budget: string;
  deadline: string; // AAAA-MM-JJTHH:mm
  source: string;
  url: string;
  relevance_score: string;
  follow_up: FollowUp;
  company_id: string;
  notes: string;
}

type Errors = Partial<Record<keyof Draft, string>>;

/**
 * Les échéances sont traitées comme l’heure affichée par le portail (stockées en UTC sans conversion),
 * comme pour l’import du module A : on saisit et on relit donc la même heure.
 */
function toInput(iso: string | null): string {
  return iso ? iso.slice(0, 16) : "";
}

function toDraft(tender: Tender | null | undefined): Draft {
  return {
    reference: tender?.reference ?? "",
    title: tender?.title ?? "",
    buyer: tender?.buyer ?? "",
    region: tender?.region ?? "",
    execution_location: tender?.execution_location ?? "",
    type: tender?.type ?? "",
    domain: tender?.domain ?? "",
    estimated_budget: tender?.estimated_budget != null ? String(Number(tender.estimated_budget)) : "",
    deadline: toInput(tender?.deadline ?? null),
    source: tender?.source ?? "",
    url: tender?.url ?? "",
    relevance_score: tender?.relevance_score != null ? String(tender.relevance_score) : "",
    follow_up: tender?.follow_up ?? "a_etudier",
    company_id: tender?.company_id != null ? String(tender.company_id) : "",
    notes: tender?.notes ?? "",
  };
}

function validate(values: Draft): Errors {
  const errors: Errors = {};
  const title = values.title.trim();
  if (!title) errors.title = "Saisissez l’intitulé de l’appel d’offres.";
  else if (title.length < 3) errors.title = "L’intitulé doit contenir au moins 3 caractères.";
  if (values.estimated_budget.trim()) {
    const budget = Number(values.estimated_budget.replace(",", "."));
    if (!Number.isFinite(budget) || budget < 0) errors.estimated_budget = "Saisissez un montant positif.";
  }
  if (values.relevance_score.trim()) {
    const score = Number(values.relevance_score.replace(",", "."));
    if (!Number.isFinite(score) || score < 0 || score > 100) errors.relevance_score = "Le score doit être compris entre 0 et 100.";
  }
  if (values.url.trim() && !/^https?:\/\//i.test(values.url.trim())) errors.url = "Le lien doit commencer par http:// ou https://.";
  return errors;
}

function toPayload(values: Draft): TenderPayload {
  const text = (value: string) => value.trim() || null;
  return {
    reference: text(values.reference),
    title: values.title.trim(),
    buyer: text(values.buyer),
    region: text(values.region),
    execution_location: text(values.execution_location),
    type: values.type || null,
    domain: text(values.domain),
    estimated_budget: values.estimated_budget.trim() ? Number(values.estimated_budget.replace(",", ".")) : null,
    deadline: values.deadline ? `${values.deadline}:00Z` : null,
    source: text(values.source),
    url: text(values.url),
    relevance_score: values.relevance_score.trim() ? Number(values.relevance_score.replace(",", ".")) : null,
    follow_up: values.follow_up,
    company_id: values.company_id ? Number(values.company_id) : null,
    notes: text(values.notes),
  };
}

export function TenderForm({
  formId,
  initial,
  companies,
  serverErrors,
  onSubmit,
}: {
  formId: string;
  initial?: Tender | null;
  companies: Company[];
  serverErrors?: Errors;
  onSubmit: (payload: TenderPayload) => void;
}) {
  const [values, setValues] = useState<Draft>(() => toDraft(initial));
  const [errors, setErrors] = useState<Errors>({});

  const set = <K extends keyof Draft>(key: K) => (value: Draft[K]) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
  };
  const shown: Errors = { ...serverErrors, ...errors };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const next = validate(values);
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    onSubmit(toPayload(values));
  };

  return (
    <form id={formId} onSubmit={handleSubmit} noValidate className="space-y-4">
      <TextField
        label="Intitulé"
        required
        value={values.title}
        onChange={(e) => set("title")(e.target.value)}
        error={shown.title}
        maxLength={2000}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="Référence"
          value={values.reference}
          onChange={(e) => set("reference")(e.target.value)}
          error={shown.reference}
          hint="Unique pour votre compte."
          maxLength={120}
        />
        <TextField label="Acheteur public" value={values.buyer} onChange={(e) => set("buyer")(e.target.value)} error={shown.buyer} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField label="Type" value={values.type} onChange={(e) => set("type")(e.target.value as TenderType | "")}>
          <option value="">Non précisé</option>
          {(Object.keys(TENDER_TYPE_LABELS) as TenderType[]).map((type) => (
            <option key={type} value={type}>
              {TENDER_TYPE_LABELS[type]}
            </option>
          ))}
        </SelectField>
        <TextField label="Domaine" value={values.domain} onChange={(e) => set("domain")(e.target.value)} placeholder="BTP, Informatique…" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="Région" value={values.region} onChange={(e) => set("region")(e.target.value)} />
        <TextField label="Lieu d’exécution" value={values.execution_location} onChange={(e) => set("execution_location")(e.target.value)} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="Budget estimé (MAD)"
          type="number"
          inputMode="decimal"
          min={0}
          step="0.01"
          value={values.estimated_budget}
          onChange={(e) => set("estimated_budget")(e.target.value)}
          error={shown.estimated_budget}
        />
        <TextField
          label="Date limite de remise"
          type="datetime-local"
          value={values.deadline}
          onChange={(e) => set("deadline")(e.target.value)}
          error={shown.deadline}
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField label="Suivi" value={values.follow_up} onChange={(e) => set("follow_up")(e.target.value as FollowUp)}>
          {FOLLOW_UP_ORDER.map((status) => (
            <option key={status} value={status}>
              {FOLLOW_UP_LABELS[status]}
            </option>
          ))}
        </SelectField>
        <SelectField label="Entreprise concernée" value={values.company_id} onChange={(e) => set("company_id")(e.target.value)}>
          <option value="">Aucune</option>
          {companies.map((company) => (
            <option key={company.id} value={company.id}>
              {company.name}
            </option>
          ))}
        </SelectField>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="Source" value={values.source} onChange={(e) => set("source")(e.target.value)} placeholder="marchespublics.gov.ma" />
        <TextField
          label="Score de pertinence (0–100)"
          type="number"
          inputMode="decimal"
          min={0}
          max={100}
          step="0.1"
          value={values.relevance_score}
          onChange={(e) => set("relevance_score")(e.target.value)}
          error={shown.relevance_score}
        />
      </div>
      <TextField
        label="Lien de la consultation"
        type="url"
        value={values.url}
        onChange={(e) => set("url")(e.target.value)}
        error={shown.url}
        placeholder="https://…"
      />
      <TextAreaField label="Notes" value={values.notes} onChange={(e) => set("notes")(e.target.value)} error={shown.notes} hint="Facultatif. Visibles uniquement par vous." />
    </form>
  );
}

export function TenderFormActions({
  formId,
  onCancel,
  saving,
  editing,
}: {
  formId: string;
  onCancel: () => void;
  saving: boolean;
  editing: boolean;
}) {
  return (
    <>
      <Button variant="secondary" onClick={onCancel} disabled={saving}>
        Annuler
      </Button>
      <Button type="submit" form={formId} loading={saving}>
        {editing ? "Enregistrer" : "Ajouter l’appel d’offres"}
      </Button>
    </>
  );
}
