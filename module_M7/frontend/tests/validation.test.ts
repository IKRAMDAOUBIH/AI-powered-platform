import { describe, expect, it } from "vitest";
import {
  validateEmail,
  validateFullName,
  validateNewPassword,
  validateOptionalEmail,
  validatePasswordConfirmation,
} from "@/lib/validation";

describe("validation (alignée sur le Backend)", () => {
  it("valide les e-mails", () => {
    expect(validateEmail("")).toBeDefined();
    expect(validateEmail("pas-un-email")).toBeDefined();
    expect(validateEmail("nom@entreprise.ma")).toBeUndefined();
    expect(validateEmail(`${"a".repeat(150)}@x.ma`)).toBeDefined();
    expect(validateOptionalEmail("   ")).toBeUndefined();
    expect(validateOptionalEmail("mauvais")).toBeDefined();
  });

  it("valide le nom complet (2 à 150 caractères)", () => {
    expect(validateFullName("A")).toBeDefined();
    expect(validateFullName("Al")).toBeUndefined();
    expect(validateFullName("x".repeat(151))).toBeDefined();
  });

  it("compte les octets UTF-8 du mot de passe (bcrypt : 72 octets maximum)", () => {
    expect(validateNewPassword("court")).toBeDefined();
    expect(validateNewPassword("motdepasse1")).toBeUndefined();
    expect(validateNewPassword("a".repeat(72))).toBeUndefined();
    expect(validateNewPassword("a".repeat(73))).toBeDefined();
    // 40 caractères accentués = 80 octets : refusé alors que 40 < 72 caractères
    expect(validateNewPassword("é".repeat(40))).toBeDefined();
    expect(validateNewPassword("é".repeat(36))).toBeUndefined();
  });

  it("vérifie la confirmation du mot de passe", () => {
    expect(validatePasswordConfirmation("abc12345", "")).toBeDefined();
    expect(validatePasswordConfirmation("abc12345", "autre")).toBeDefined();
    expect(validatePasswordConfirmation("abc12345", "abc12345")).toBeUndefined();
  });
});
