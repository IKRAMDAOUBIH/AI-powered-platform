# Rapport M7

## Terminé et testé
- **Backend** : auth protégée (JWT, `/auth/me`, profil, mot de passe), CRUD entreprises, CRUD appels d'offres + filtres/tri/pagination,
  import du module A (testé avec ses 2 vrais fichiers : 13 appels d'offres, 0 erreur), documents DCE (type, signature, taille), dashboard,
  migrations Alembic (testées : base d'origine, base vierge, aller-retour, refus propre sur doublons). **40 tests pytest passent** (PostgreSQL réel).
- **Frontend** : connexion/inscription, entreprises, appels d'offres (import, détail, suivi), dossier DCE, tableau de bord réel, compte, état du Backend.
  **33 tests Vitest passent** ; `lint`, `typecheck`, `build` sans erreur.
- **Intégration réelle** (Backend + `next start`, via curl) : cookie HttpOnly, pages protégées, CRUD, import, téléversement 24 Mo, rejet 26 Mo,
  intégrité du téléchargement, isolation entre utilisateurs, 401 → cookie purgé, 429, 502 Backend arrêté, CSRF refusé, connexion de l'ancien utilisateur.

## Corrections du Backend d'origine
Démarrage impossible sans `psycopg` (dépendances non épinglées) ; login sensible à la casse ; HTTP 500 si mot de passe > 72 octets ;
routes non protégées ; pas de `/auth/me` ; `/db-check` renvoyait 200 en erreur et exposait le message d'exception ; `python-jose`/`passlib`
remplacés par PyJWT/bcrypt ; `.env` présent dans l'archive (changez `SECRET_KEY` et le mot de passe PostgreSQL si elle a été partagée).

## Non testé / bloqué
- **Aucun test dans un vrai navigateur** (téléchargement de Chromium impossible ici) : l'interface est vérifiée par tests jsdom, build et SSR, pas visuellement.
- Rédaction, chiffrage, conformité, prédiction, résultats d'analyse : bloqués (voir `BACKEND_NEEDS.md`).
- `register` renvoie maintenant 201 (au lieu de 200).
