import { afterEach, describe, expect, it } from "vitest";
import { safeNextPath } from "@/lib/navigation";

function setSearch(search: string) {
  window.history.replaceState({}, "", `/login${search}`);
}

describe("safeNextPath (anti redirection ouverte)", () => {
  afterEach(() => setSearch(""));

  it("renvoie la valeur par défaut sans paramètre", () => {
    setSearch("");
    expect(safeNextPath()).toBe("/dashboard");
  });

  it("accepte uniquement les chemins internes de l’espace connecté", () => {
    setSearch("?next=%2Fdashboard%2Fentreprises");
    expect(safeNextPath()).toBe("/dashboard/entreprises");
    for (const bad of ["https://evil.example", "//evil.example", "/login", "/dashboard\\..\\x", "javascript:alert(1)"]) {
      setSearch(`?next=${encodeURIComponent(bad)}`);
      expect(safeNextPath(), bad).toBe("/dashboard");
    }
  });
});
