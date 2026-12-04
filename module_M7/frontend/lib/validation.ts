/** Règles alignées sur app/schemas.py (UserRegister / UserLogin / PasswordChange). */

/** bcrypt (Backend) refuse au-delà de 72 octets : on compte des octets UTF-8, pas des caractères. */
const utf8Length = (value: string) => new TextEncoder().encode(value).length;

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export function validateEmail(value: string): string | undefined {
  const email = value.trim();
  if (!email) return "Saisissez votre adresse e-mail.";
  if (email.length > 150) return "L’adresse e-mail est trop longue (150 caractères maximum).";
  if (!EMAIL_PATTERN.test(email)) return "Saisissez une adresse e-mail valide, par exemple nom@entreprise.ma.";
  return undefined;
}

export function validateFullName(value: string): string | undefined {
  const name = value.trim();
  if (!name) return "Saisissez votre nom complet.";
  if (name.length < 2) return "Le nom doit contenir au moins 2 caractères.";
  if (name.length > 150) return "Le nom est trop long (150 caractères maximum).";
  return undefined;
}

export function validateLoginPassword(value: string): string | undefined {
  if (!value) return "Saisissez votre mot de passe.";
  return undefined;
}

export function validateNewPassword(value: string): string | undefined {
  if (!value) return "Choisissez un mot de passe.";
  if (value.length < 8) return "Le mot de passe doit contenir au moins 8 caractères.";
  if (utf8Length(value) > 72) return "Le mot de passe est trop long (72 octets maximum ; les accents comptent double).";
  return undefined;
}

export function validatePasswordConfirmation(
  password: string,
  confirmation: string,
): string | undefined {
  if (!confirmation) return "Confirmez votre mot de passe.";
  if (password !== confirmation) return "Les deux mots de passe ne correspondent pas.";
  return undefined;
}

export function validateOptionalEmail(value: string): string | undefined {
  return value.trim() ? validateEmail(value) : undefined;
}
