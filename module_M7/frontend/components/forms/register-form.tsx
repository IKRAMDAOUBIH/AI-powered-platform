"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Mail, UserRound } from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { useMessages } from "@/components/providers/i18n-provider";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { PasswordField, TextField } from "@/components/ui/fields";
import { ApiError } from "@/lib/api";
import { safeNextPath } from "@/lib/navigation";
import {
  validateEmail,
  validateFullName,
  validateNewPassword,
  validatePasswordConfirmation,
} from "@/lib/validation";

interface Values {
  fullName: string;
  email: string;
  password: string;
  confirmation: string;
}

type Errors = Partial<Record<keyof Values, string>>;

export function RegisterForm() {
  const m = useMessages();
  const { register } = useAuth();
  const { notify } = useToast();
  const router = useRouter();

  const [values, setValues] = useState<Values>({ fullName: "", email: "", password: "", confirmation: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const update = (key: keyof Values) => (value: string) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    const next: Errors = {
      fullName: validateFullName(values.fullName),
      email: validateEmail(values.email),
      password: validateNewPassword(values.password),
      confirmation: validatePasswordConfirmation(values.password, values.confirmation),
    };
    setErrors(next);
    if (Object.values(next).some(Boolean)) return;

    setLoading(true);
    try {
      await register({
        full_name: values.fullName,
        email: values.email,
        password: values.password,
      });
      notify({
        tone: "success",
        title: m.auth.registerSuccess,
        description: "Bienvenue ! Vous êtes connecté à votre espace.",
      });
      router.replace(safeNextPath());
    } catch (error) {
      if (error instanceof ApiError) {
        setFormError(error.message);
        const mapped: Errors = {};
        if (error.fieldErrors.full_name) mapped.fullName = error.fieldErrors.full_name;
        if (error.fieldErrors.email) mapped.email = error.fieldErrors.email;
        if (error.fieldErrors.password) mapped.password = error.fieldErrors.password;
        // Le Backend renvoie 400 « Email déjà utilisé » : on le rattache au champ concerné.
        if (error.status === 400) mapped.email = error.message;
        setErrors((current) => ({ ...current, ...mapped }));
      } else {
        setFormError("Une erreur inattendue est survenue. Réessayez.");
      }
      setLoading(false);
    }
  };

  return (
    <div>
      <h1 className="font-serif text-[2rem] leading-tight font-medium tracking-tight text-marine-900">{m.auth.registerTitle}</h1>
      <p className="mt-2 text-[15px] text-muted">{m.auth.registerSubtitle}</p>

      <form onSubmit={handleSubmit} noValidate className="mt-8 space-y-5">
        {formError ? <Alert tone="error" title="Inscription impossible">{formError}</Alert> : null}

        <TextField
          label={m.auth.fullName}
          name="full_name"
          autoComplete="name"
          required
          maxLength={150}
          value={values.fullName}
          onChange={(event) => update("fullName")(event.target.value)}
          onBlur={() => values.fullName && setErrors((c) => ({ ...c, fullName: validateFullName(values.fullName) }))}
          error={errors.fullName}
          icon={<UserRound className="size-4" aria-hidden />}
          placeholder="Prénom Nom"
        />

        <TextField
          label={m.auth.email}
          type="email"
          name="email"
          autoComplete="email"
          inputMode="email"
          required
          value={values.email}
          onChange={(event) => update("email")(event.target.value)}
          onBlur={() => values.email && setErrors((c) => ({ ...c, email: validateEmail(values.email) }))}
          error={errors.email}
          icon={<Mail className="size-4" aria-hidden />}
          placeholder="nom@entreprise.ma"
        />

        <PasswordField
          label={m.auth.password}
          name="password"
          autoComplete="new-password"
          required
          maxLength={72}
          value={values.password}
          onChange={(event) => update("password")(event.target.value)}
          onBlur={() => values.password && setErrors((c) => ({ ...c, password: validateNewPassword(values.password) }))}
          error={errors.password}
          hint={m.auth.passwordHint}
          showLabel={m.auth.showPassword}
          hideLabel={m.auth.hidePassword}
        />

        <PasswordField
          label={m.auth.confirmPassword}
          name="confirm_password"
          autoComplete="new-password"
          required
          maxLength={72}
          value={values.confirmation}
          onChange={(event) => update("confirmation")(event.target.value)}
          error={errors.confirmation}
          showLabel={m.auth.showPassword}
          hideLabel={m.auth.hidePassword}
        />

        <Button type="submit" size="lg" className="w-full" loading={loading}>
          {loading ? "Création du compte…" : m.auth.submitRegister}
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-muted">
        {m.auth.hasAccount}{" "}
        <Link href="/login" className="font-semibold text-royal-700 hover:underline">
          {m.auth.loginTitle}
        </Link>
      </p>
    </div>
  );
}
