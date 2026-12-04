import Link from "next/link";
import { Logo } from "@/components/layout/logo";

export function Footer() {
  return (
    <footer className="bg-marine-950 text-marine-300">
      <div className="mx-auto grid max-w-6xl gap-10 px-5 py-12 sm:px-8 md:grid-cols-[1.4fr_1fr_1fr]">
        <div>
          <Logo inverted />
          <p className="mt-4 max-w-xs text-sm leading-relaxed">
            Gestion et suivi des dossiers d’appels d’offres pour les entreprises.
          </p>
        </div>
        <nav aria-label="Plateforme">
          <h2 className="text-sm font-semibold text-white">Plateforme</h2>
          <ul className="mt-4 space-y-2.5 text-sm">
            <li><a href="#fonctionnalites" className="hover:text-white">Fonctionnalités</a></li>
            <li><a href="#intelligence-artificielle" className="hover:text-white">Intelligence artificielle</a></li>
            <li><a href="#avantages" className="hover:text-white">Avantages</a></li>
          </ul>
        </nav>
        <nav aria-label="Accès">
          <h2 className="text-sm font-semibold text-white">Votre espace</h2>
          <ul className="mt-4 space-y-2.5 text-sm">
            <li><Link href="/login" className="hover:text-white">Connexion</Link></li>
            <li><Link href="/register" className="hover:text-white">Inscription</Link></li>
          </ul>
        </nav>
      </div>
      <div className="border-t border-white/10">
        <p className="mx-auto max-w-6xl px-5 py-5 text-[13px] sm:px-8">
          Projet universitaire AI-Powered Platform, module M7 (plateforme : Frontend, Backend et intégration).
        </p>
      </div>
    </footer>
  );
}
