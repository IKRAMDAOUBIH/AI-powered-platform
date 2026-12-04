"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Mail } from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { useMessages } from "@/components/providers/i18n-provider";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { PasswordField, TextField } from "@/components/ui/fields";
import { ApiError } from "@/lib/api";
import { safeNextPath } from "@/lib/navigation";
import { validateEmail, validateLoginPassword } from "@/lib/validation";

interface Errors {
  email?: string;
  password?: string;
}

export function LoginForm() {
  const m = useMessages();
  const { login } = useAuth();
  const { notify } = useToast();
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    const next: Errors = {
      email: validateEmail(email),
      password: validateLoginPassword(password),
    };
    setErrors(next);
    if (next.email || next.password) return;

    setLoading(true);
    try {
      await login({ email: email.trim(), password });
      notify({ tone: "success", title: m.auth.loginSuccess });
      router.replace(safeNextPath());
    } catch (error) {
      if (error instanceof ApiError) {
        setFormError(error.message);
        setErrors((current) => ({ ...current, ...error.fieldErrors }));
      } else {
        setFormError("Une erreur inattendue est survenue. Réessayez.");
      }
      setLoading(false);
    }
  };

  return (
    <div>
      <h1 className="font-serif text-[2rem] leading-tight font-medium tracking-tight text-marine-900">{m.auth.loginTitle}</h1>
      <p className="mt-2 text-[15px] text-muted">{m.auth.loginSubtitle}</p>

      <form onSubmit={handleSubmit} noValidate className="mt-8 space-y-5">
        {formError ? <Alert tone="error" title="Connexion impossible">{formError}</Alert> : null}

        <TextField
          label={m.auth.email}
          type="email"
          name="email"
          autoComplete="email"
          inputMode="email"
          required
          value={email}
          onChange={(event) => {
            setEmail(event.target.value);
            setErrors((current) => ({ ...current, email: undefined }));
          }}
          onBlur={() => email && setErrors((current) => ({ ...current, email: validateEmail(email) }))}
          error={errors.email}
          icon={<Mail className="size-4" aria-hidden />}
          placeholder="nom@entreprise.ma"
        />

        <PasswordField
          label={m.auth.password}
          name="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(event) => {
            setPassword(event.target.value);
            setErrors((current) => ({ ...current, password: undefined }));
          }}
          error={errors.password}
          showLabel={m.auth.showPassword}
          hideLabel={m.auth.hidePassword}
        />

        <Button type="submit" size="lg" className="w-full" loading={loading}>
          {loading ? "Connexion en cours…" : m.auth.submitLogin}
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-muted">
        {m.auth.noAccount}{" "}
        <Link href="/register" className="font-semibold text-royal-700 hover:underline">
          {m.auth.registerTitle}
        </Link>
      </p>
    </div>
  );
}
