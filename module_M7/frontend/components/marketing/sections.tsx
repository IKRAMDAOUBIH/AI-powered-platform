import {
  Building2,
  CalendarClock,
  FolderOpen,
  ScanSearch,
  ShieldCheck,
  UploadCloud,
} from "lucide-react";
import { LinkButton } from "@/components/ui/button";

const FEATURES = [
  {
    icon: FolderOpen,
    title: "Dossiers centralisés",
    text: "Réunissez le règlement de consultation, le CPS, l’acte d’engagement et les annexes d’un même appel d’offres.",
  },
  {
    icon: CalendarClock,
    title: "Suivi des échéances",
    text: "Visualisez les dates de remise et l’avancement de chaque dossier, du premier examen au dépôt.",
  },
  {
    icon: UploadCloud,
    title: "Préparation du dépôt",
    text: "Sélectionnez vos documents avec un contrôle immédiat du format et de la taille des fichiers.",
  },
  {
    icon: ScanSearch,
    title: "Résultats d’analyse",
    text: "Consultez les résultats d’analyse d’un dossier dès qu’ils sont fournis par la plateforme.",
  },
  {
    icon: Building2,
    title: "Gestion des entreprises",
    text: "Retrouvez les entreprises rattachées à votre espace avec leurs coordonnées.",
  },
  {
    icon: ShieldCheck,
    title: "Accès sécurisé",
    text: "Connexion par jeton signé, avec expiration automatique de la session au bout de 30 minutes.",
  },
];

export function Features() {
  return (
    <section id="fonctionnalites" className="scroll-mt-16 bg-canvas">
      <div className="mx-auto max-w-6xl px-5 py-16 sm:px-8 sm:py-24">
        <div className="max-w-2xl">
          <h2 className="font-serif text-3xl leading-tight font-medium tracking-tight text-marine-900 sm:text-4xl">
            Ce que vous retrouvez dans votre espace
          </h2>
          <p className="mt-4 text-lg text-muted">
            Les outils du quotidien pour préparer, suivre et déposer une réponse à un appel d’offres.
          </p>
        </div>
        <ul className="mt-12 grid border-t border-line-strong md:grid-cols-2 md:gap-x-14">
          {FEATURES.map(({ icon: Icon, title, text }) => (
            <li key={title} className="flex gap-4 border-b border-line-strong py-7">
              <Icon className="mt-1 size-6 shrink-0 text-royal-600" aria-hidden />
              <div>
                <h3 className="text-[17px] font-semibold text-ink">{title}</h3>
                <p className="mt-1.5 text-[15px] leading-relaxed text-muted">{text}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

const AI_STEPS = [
  { title: "Dépôt du dossier", text: "Vous déposez les pièces du DCE depuis votre espace." },
  { title: "Traitement par les modules d’analyse", text: "Les modules d’intelligence artificielle de l’équipe analysent les documents." },
  { title: "Consultation des résultats", text: "Cette interface affiche les résultats fournis par le Backend, pièce par pièce." },
];

export function AiSection() {
  return (
    <section id="intelligence-artificielle" className="scroll-mt-16 bg-marine-900 text-white">
      <div className="mx-auto grid max-w-6xl gap-12 px-5 py-16 sm:px-8 sm:py-24 lg:grid-cols-2 lg:gap-20">
        <div>
          <h2 className="font-serif text-3xl leading-tight font-medium tracking-tight sm:text-4xl">
            L’analyse des dossiers, portée par l’intelligence artificielle du projet
          </h2>
          <p className="mt-5 text-lg leading-relaxed text-marine-200">
            La plateforme est construite pour restituer le travail des modules d’analyse développés par l’équipe
            (M1 à M6). L’interface affiche leurs résultats dès que le Backend les expose.
          </p>
          <p className="mt-4 rounded-control border border-white/15 bg-white/5 px-4 py-3 text-[15px] text-marine-200">
            Intégration en cours : aucune analyse n’est simulée dans cette version. Tant que les résultats ne sont pas
            disponibles, les pages concernées l’indiquent clairement.
          </p>
        </div>
        <ol className="space-y-0 self-center">
          {AI_STEPS.map((step, index) => (
            <li key={step.title} className="flex gap-5 border-t border-white/15 py-6 first:border-t-0 first:pt-0">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-teal-600 text-sm font-semibold">
                {index + 1}
              </span>
              <div>
                <h3 className="text-[17px] font-semibold">{step.title}</h3>
                <p className="mt-1 text-[15px] text-marine-200">{step.text}</p>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

const BENEFITS = [
  { title: "Moins de dispersion", text: "Un seul endroit pour les pièces, les dates et l’avancement de chaque dossier." },
  { title: "Échéances toujours visibles", text: "Les remises à venir ressortent d’un coup d'œil, avec le nombre de jours restants." },
  { title: "Une interface claire", text: "Tableaux triables, filtres simples et notifications pour confirmer chaque action." },
  { title: "Prête pour plusieurs langues", text: "Interface en français, avec une structure prévue pour l’arabe et l’anglais." },
];

export function Benefits() {
  return (
    <section id="avantages" className="scroll-mt-16 bg-white">
      <div className="mx-auto max-w-6xl px-5 py-16 sm:px-8 sm:py-24">
        <h2 className="max-w-2xl font-serif text-3xl leading-tight font-medium tracking-tight text-marine-900 sm:text-4xl">
          Pourquoi centraliser vos appels d’offres
        </h2>
        <dl className="mt-12 grid gap-x-14 gap-y-10 sm:grid-cols-2">
          {BENEFITS.map((benefit) => (
            <div key={benefit.title} className="border-l-2 border-royal-600 pl-5">
              <dt className="text-[17px] font-semibold text-ink">{benefit.title}</dt>
              <dd className="mt-1.5 text-[15px] leading-relaxed text-muted">{benefit.text}</dd>
            </div>
          ))}
        </dl>

        <div className="mt-16 flex flex-col items-start justify-between gap-6 rounded-panel bg-canvas px-6 py-8 sm:flex-row sm:items-center sm:px-10">
          <div>
            <h3 className="font-serif text-2xl font-medium text-marine-900">Prêt à organiser vos dossiers ?</h3>
            <p className="mt-1 text-muted">Créez votre compte en quelques instants.</p>
          </div>
          <div className="flex flex-wrap gap-3">
            <LinkButton href="/register" size="lg">
              Créer un compte
            </LinkButton>
            <LinkButton href="/login" size="lg" variant="secondary">
              Se connecter
            </LinkButton>
          </div>
        </div>
      </div>
    </section>
  );
}
