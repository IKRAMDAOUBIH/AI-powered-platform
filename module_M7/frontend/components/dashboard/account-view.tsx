"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Check, LogOut } from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { PageHeader } from "@/components/ui/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Alert } from "@/components/ui/alert";
import { PasswordField, TextField } from "@/components/ui/fields";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { ApiError, api } from "@/lib/api";
import { LOCALES, type Locale } from "@/lib/i18n";
import { initials } from "@/lib/utils";
import { validateFullName, validateLoginPassword, validateNewPassword } from "@/lib/validation";

const ROLE_LABELS: Record<string, string> = { user: "Utilisateur", admin: "Administrateur" };

const dateFormat = new Intl.DateTimeFormat("fr-FR", { dateStyle: "long" });

function ProfileForm() {
  const { user, updateProfile } = useAuth();
  const { notify } = useToast();
  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [error, setError] = useState<string | undefined>();
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  if (!user) return null;
  const unchanged = fullName.trim() === user.full_name;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    const validation = validateFullName(fullName);
    setError(validation);
    if (validation) return;
    setSaving(true);
    try {
      await updateProfile(fullName);
      notify({ tone: "success", title: "Profil mis à jour" });
    } catch (caught) {
      if (caught instanceof ApiError) {
        setFormError(caught.message);
        setError(caught.fieldErrors.full_name);
      } else setFormError("Une erreur inattendue est survenue.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-4 px-5 py-5">
      {formError ? <Alert tone="error">{formError}</Alert> : null}
      <TextField
        label="Nom complet"
        name="full_name"
        autoComplete="name"
        value={fullName}
        onChange={(event) => {
          setFullName(event.target.value);
          setError(undefined);
        }}
        error={error}
        required
      />
      <TextField label="Adresse e-mail" value={user.email} readOnly disabled hint="L’adresse e-mail n’est pas modifiable." />
      <Button type="submit" loading={saving} disabled={unchanged}>
        Enregistrer
      </Button>
    </form>
  );
}

function PasswordForm() {
  const { notify } = useToast();
  const [values, setValues] = useState({ current: "", next: "" });
  const [errors, setErrors] = useState<{ current?: string; next?: string }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    const next = {
      current: validateLoginPassword(values.current),
      next: validateNewPassword(values.next),
    };
    setErrors(next);
    if (next.current || next.next) return;
    setSaving(true);
    try {
      await api.changePassword({ current_password: values.current, new_password: values.next });
      setValues({ current: "", next: "" });
      notify({ tone: "success", title: "Mot de passe modifié" });
    } catch (caught) {
      if (caught instanceof ApiError) {
        setFormError(caught.message);
        if (caught.fieldErrors.new_password) setErrors({ next: caught.fieldErrors.new_password });
      } else setFormError("Une erreur inattendue est survenue.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-4 px-5 py-5">
      {formError ? <Alert tone="error">{formError}</Alert> : null}
      <PasswordField
        label="Mot de passe actuel"
        autoComplete="current-password"
        value={values.current}
        onChange={(event) => {
          setValues((v) => ({ ...v, current: event.target.value }));
          setErrors((e) => ({ ...e, current: undefined }));
        }}
        error={errors.current}
        showLabel="Afficher le mot de passe"
        hideLabel="Masquer le mot de passe"
        required
      />
      <PasswordField
        label="Nouveau mot de passe"
        autoComplete="new-password"
        value={values.next}
        onChange={(event) => {
          setValues((v) => ({ ...v, next: event.target.value }));
          setErrors((e) => ({ ...e, next: undefined }));
        }}
        error={errors.next}
        hint="8 caractères minimum, 72 octets maximum."
        showLabel="Afficher le mot de passe"
        hideLabel="Masquer le mot de passe"
        required
      />
      <Button type="submit" loading={saving}>
        Changer le mot de passe
      </Button>
    </form>
  );
}

export function AccountView() {
  const { user, logout } = useAuth();
  const { notify } = useToast();
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);

  if (!user) return null;

  const handleLogout = async () => {
    await logout();
    notify({ tone: "info", title: "Vous êtes déconnecté" });
    router.replace("/login");
  };

  return (
    <>
      <PageHeader title="Mon compte" description="Votre profil, la sécurité de votre accès et vos préférences d’affichage." />

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-3">
          <Panel aria-labelledby="profile-title">
            <PanelHeader id="profile-title" title="Profil" description="Informations enregistrées dans la base de données." />
            <div className="flex items-center gap-4 border-b border-line px-5 py-5">
              <span className="flex size-14 items-center justify-center rounded-full bg-marine-900 text-lg font-semibold text-white">
                {initials(user.full_name)}
              </span>
              <div className="min-w-0">
                <p className="truncate text-base font-semibold text-ink">{user.full_name}</p>
                <p className="truncate text-sm text-muted">{user.email}</p>
              </div>
            </div>
            <dl className="divide-y divide-line border-b border-line text-sm">
              <div className="flex justify-between gap-4 px-5 py-3.5">
                <dt className="text-muted">Rôle</dt>
                <dd>
                  <Badge tone="info" dot={false}>
                    {ROLE_LABELS[user.role] ?? user.role}
                  </Badge>
                </dd>
              </div>
              {user.created_at ? (
                <div className="flex justify-between gap-4 px-5 py-3.5">
                  <dt className="text-muted">Compte créé le</dt>
                  <dd className="font-medium text-ink">{dateFormat.format(new Date(user.created_at))}</dd>
                </div>
              ) : null}
            </dl>
            <ProfileForm />
          </Panel>

          <Panel aria-labelledby="security-title">
            <PanelHeader
              id="security-title"
              title="Sécurité"
              description="Votre session est protégée par un cookie sécurisé et expire automatiquement."
            />
            <PasswordForm />
            <div className="border-t border-line px-5 py-4">
              <Button variant="secondary" icon={<LogOut className="size-4" aria-hidden />} onClick={() => setConfirming(true)}>
                Se déconnecter
              </Button>
            </div>
          </Panel>
        </div>

        <Panel className="self-start lg:col-span-2" aria-labelledby="language-title">
          <PanelHeader id="language-title" title="Langue" description="L’interface est prête à accueillir d’autres langues." />
          <ul className="divide-y divide-line">
            {(Object.keys(LOCALES) as Locale[]).map((code) => {
              const locale = LOCALES[code];
              return (
                <li key={code} className="flex items-center justify-between gap-3 px-5 py-3.5">
                  <span lang={code} dir={locale.dir} className="text-sm font-medium text-ink">
                    {locale.label}
                  </span>
                  {locale.available ? (
                    <span className="inline-flex items-center gap-1.5 text-[13px] font-medium text-ok">
                      <Check className="size-4" aria-hidden />
                      Active
                    </span>
                  ) : (
                    <Badge tone="muted" dot={false}>
                      Bientôt
                    </Badge>
                  )}
                </li>
              );
            })}
          </ul>
        </Panel>
      </div>

      <ConfirmDialog
        open={confirming}
        onClose={() => setConfirming(false)}
        onConfirm={handleLogout}
        title="Se déconnecter ?"
        confirmLabel="Se déconnecter"
      >
        Votre session sera fermée sur cet appareil. Vous devrez saisir à nouveau vos identifiants pour revenir.
      </ConfirmDialog>
    </>
  );
}
