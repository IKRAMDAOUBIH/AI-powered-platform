/**
 * Dictionnaire français (langue principale).
 * Pour ajouter l’arabe ou l’anglais : créer `ar.ts` / `en.ts` typés `Messages`,
 * puis les enregistrer dans `lib/i18n/index.ts`.
 */
export const fr = {
  brand: {
    name: "AI-Powered Platform",
    tagline: "Gestion des dossiers d’appels d’offres",
  },
  nav: {
    features: "Fonctionnalités",
    ai: "Intelligence artificielle",
    benefits: "Avantages",
    login: "Connexion",
    register: "Inscription",
    dashboard: "Tableau de bord",
    openMenu: "Ouvrir le menu",
    closeMenu: "Fermer le menu",
  },
  sidebar: {
    overview: "Tableau de bord",
    tenders: "Appels d’offres",
    analyses: "Analyse DCE",
    modulesHeading: "Modules intelligents",
    drafting: "Rédaction",
    pricing: "Chiffrage",
    compliance: "Conformité",
    prediction: "Prédiction",
    companies: "Entreprises",
    account: "Mon compte",
    collapse: "Réduire le menu",
    expand: "Déployer le menu",
  },
  common: {
    save: "Enregistrer",
    cancel: "Annuler",
    close: "Fermer",
    search: "Rechercher",
    reset: "Réinitialiser les filtres",
    all: "Tous",
    loading: "Chargement…",
    logout: "Se déconnecter",
    previous: "Précédent",
    next: "Suivant",
    noResult: "Aucun résultat",
  },
  auth: {
    loginTitle: "Connexion",
    loginSubtitle: "Accédez à votre espace de suivi des appels d’offres.",
    registerTitle: "Créer un compte",
    registerSubtitle: "Quelques informations suffisent pour commencer.",
    email: "Adresse e-mail",
    password: "Mot de passe",
    confirmPassword: "Confirmer le mot de passe",
    fullName: "Nom complet",
    submitLogin: "Se connecter",
    submitRegister: "Créer mon compte",
    noAccount: "Pas encore de compte ?",
    hasAccount: "Vous avez déjà un compte ?",
    loginSuccess: "Connexion réussie",
    registerSuccess: "Compte créé",
    showPassword: "Afficher le mot de passe",
    hidePassword: "Masquer le mot de passe",
    passwordHint: "8 à 72 caractères.",
  },
} as const;

type DeepString<T> = { [K in keyof T]: T[K] extends string ? string : DeepString<T[K]> };

export type Messages = DeepString<typeof fr>;
