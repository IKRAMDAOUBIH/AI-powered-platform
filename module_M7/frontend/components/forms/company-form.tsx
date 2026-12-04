"use client";

import { useState, type FormEvent } from "react";
import { Mail } from "lucide-react";
import { TextAreaField, TextField } from "@/components/ui/fields";
import { Button } from "@/components/ui/button";
import { validateOptionalEmail } from "@/lib/validation";
import type { Company } from "@/types/api";

export interface CompanyDraft {
  name: string;
  email: string;
  description: string;
}

type Errors = Partial<Record<keyof CompanyDraft, string>>;

/**
 * Champs = colonnes du modèle `companies` (name, email, description).
 * `serverErrors` affiche les erreurs renvoyées par l’API (ex. nom déjà utilisé).
 */
export function CompanyForm({
  formId,
  initial,
  serverErrors,
  onSubmit,
}: {
  formId: string;
  initial?: Company | null;
  serverErrors?: Errors;
  onSubmit: (draft: CompanyDraft) => void;
}) {
  const [values, setValues] = useState<CompanyDraft>({
    name: initial?.name ?? "",
    email: initial?.email ?? "",
    description: initial?.description ?? "",
  });
  const [errors, setErrors] = useState<Errors>({});

  const set = (key: keyof CompanyDraft) => (value: string) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
  };

  const shown: Errors = { ...serverErrors, ...errors };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const next: Errors = {};
    const name = values.name.trim();
    if (!name) next.name = "Saisissez le nom de l’entreprise.";
    else if (name.length < 2) next.name = "Le nom doit contenir au moins 2 caractères.";
    else if (name.length > 150) next.name = "Le nom est trop long (150 caractères maximum).";
    const emailError = validateOptionalEmail(values.email);
    if (emailError) next.email = emailError;
    if (values.description.length > 5000) next.description = "La description est trop longue (5 000 caractères maximum).";
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    onSubmit({ name, email: values.email.trim(), description: values.description.trim() });
  };

  return (
    <form id={formId} onSubmit={handleSubmit} noValidate className="space-y-4">
      <TextField
        label="Nom de l’entreprise"
        required
        value={values.name}
        onChange={(event) => set("name")(event.target.value)}
        error={shown.name}
        maxLength={150}
        autoComplete="organization"
        placeholder="Ex. Atlas Bâtiment & Travaux"
      />
      <TextField
        label="Adresse e-mail"
        type="email"
        value={values.email}
        onChange={(event) => set("email")(event.target.value)}
        error={shown.email}
        icon={<Mail className="size-4" aria-hidden />}
        hint="Facultatif."
        placeholder="contact@entreprise.ma"
      />
      <TextAreaField
        label="Description"
        value={values.description}
        onChange={(event) => set("description")(event.target.value)}
        error={shown.description}
        hint="Facultatif. Domaine d’activité, références…"
      />
    </form>
  );
}

export function CompanyFormActions({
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
        {editing ? "Enregistrer" : "Ajouter l’entreprise"}
      </Button>
    </>
  );
}
