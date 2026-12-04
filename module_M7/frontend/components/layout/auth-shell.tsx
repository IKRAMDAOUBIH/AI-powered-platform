"use client";

import { useEffect, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ClipboardCheck, FolderOpen, ShieldCheck } from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { Spinner } from "@/components/ui/spinner";
import { Logo } from "./logo";

const POINTS = [
  { icon: FolderOpen, text: "Tous les dossiers de consultation réunis dans un seul espace." },
  { icon: ClipboardCheck, text: "Un suivi clair des échéances de remise et de l’avancement." },
  { icon: ShieldCheck, text: "Un accès protégé par authentification sécurisée." },
];

/** Page d’authentification en deux volets ; redirige vers le tableau de bord si une session existe. */
export function AuthShell({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "authenticated") router.replace("/dashboard");
  }, [status, router]);

  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <aside className="hidden flex-col justify-between bg-marine-900 p-10 text-white lg:flex xl:p-14">
        <Logo inverted />
        <div className="max-w-md">
          <p className="font-serif text-4xl leading-tight font-medium tracking-tight">
            Chaque appel d’offres, du dossier à la remise.
          </p>
          <ul className="mt-10 space-y-5">
            {POINTS.map(({ icon: Icon, text }) => (
              <li key={text} className="flex gap-3.5 text-[15px] text-marine-200">
                <Icon className="mt-0.5 size-5 shrink-0 text-royal-200" aria-hidden />
                {text}
              </li>
            ))}
          </ul>
        </div>
        <p className="text-sm text-marine-300">Projet universitaire AI-Powered Platform, module M7.</p>
      </aside>

      <main className="flex flex-col bg-white">
        <div className="flex items-center justify-between px-5 py-5 sm:px-10 lg:justify-end">
          <Logo className="lg:hidden" />
          <Link href="/" className="rounded-md text-sm font-medium text-muted hover:text-ink">
            Retour au site
          </Link>
        </div>
        <div className="flex flex-1 items-center justify-center px-5 pt-4 pb-14 sm:px-10">
          <div className="w-full max-w-sm">
            {status === "authenticated" ? (
              <p className="flex items-center gap-2 text-sm text-muted">
                <Spinner /> Redirection vers votre tableau de bord…
              </p>
            ) : (
              children
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
