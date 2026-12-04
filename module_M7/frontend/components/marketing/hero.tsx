import { Check } from "lucide-react";
import { LinkButton } from "@/components/ui/button";

const REGISTER_ROWS = [
  { code: "RC", name: "Règlement de consultation", note: "Conditions de participation" },
  { code: "CPS", name: "Cahier des prescriptions spéciales", note: "Exigences techniques" },
  { code: "AE", name: "Acte d’engagement", note: "Engagement du candidat" },
  { code: "BPDE", name: "Bordereau des prix", note: "Détail estimatif" },
  { code: "Annexes", name: "Plans et pièces complémentaires", note: "Fichiers joints" },
];

/** Illustration : composition type d’un DCE, présentée comme un registre administratif. */
function DceRegister() {
  return (
    <figure className="relative">
      <div className="rounded-panel border border-line-strong bg-white shadow-xl shadow-marine-900/8">
        <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
          <div>
            <p className="text-sm font-semibold text-ink">Dossier de consultation</p>
            <p className="text-[13px] text-muted">Composition type d’un DCE</p>
          </div>
          <span className="rounded-full bg-royal-50 px-2.5 py-1 text-xs font-semibold text-royal-700">5 pièces</span>
        </div>
        <ul>
          {REGISTER_ROWS.map((row, index) => (
            <li
              key={row.code}
              className="flex animate-reveal items-center gap-4 border-b border-line px-5 py-3.5 last:border-b-0"
              style={{ animationDelay: `${250 + index * 140}ms` }}
            >
              <span className="w-14 shrink-0 text-sm font-semibold text-marine-900">{row.code}</span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-ink">{row.name}</p>
                <p className="truncate text-[13px] text-muted">{row.note}</p>
              </div>
              <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-ok-soft text-ok">
                <Check className="size-3.5" strokeWidth={3} aria-hidden />
              </span>
            </li>
          ))}
        </ul>
      </div>
      <figcaption className="mt-3 text-center text-[13px] text-muted">
        Illustration : les pièces habituelles d’un dossier d’appel d’offres.
      </figcaption>
    </figure>
  );
}

export function Hero() {
  return (
    <section className="border-b border-line bg-white">
      <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 py-14 sm:px-8 sm:py-20 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)] lg:gap-16 lg:py-24">
        <div>
          <h1 className="font-serif text-[2.6rem] leading-[1.08] font-medium tracking-tight text-marine-900 sm:text-5xl lg:text-[3.5rem]">
            Tous vos dossiers d’appels d’offres, au même endroit.
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-muted">
            Centralisez les dossiers de consultation, suivez les échéances de remise et préparez vos réponses depuis une
            interface unique, pensée pour les entreprises qui répondent aux marchés publics.
          </p>
          <div className="mt-9 flex flex-wrap gap-3">
            <LinkButton href="/register" size="lg">
              Créer un compte
            </LinkButton>
            <LinkButton href="/login" size="lg" variant="secondary">
              Se connecter
            </LinkButton>
          </div>
          <p className="mt-6 text-sm text-muted">Projet universitaire AI-Powered Platform, module M7 (plateforme).</p>
        </div>
        <DceRegister />
      </div>
    </section>
  );
}
