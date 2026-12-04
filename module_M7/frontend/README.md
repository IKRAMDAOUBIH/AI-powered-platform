# Frontend M7 (Next.js 16, React 19, TypeScript, Tailwind 4)

Le README du squelette d'origine (`create-next-app`) est conservé dans `_scaffold_originals/README.md.orig.txt`.

## Lancement
```bash
npm ci
cp .env.example .env.local   # BACKEND_URL (défaut : http://127.0.0.1:8000)
npm run dev                  # http://localhost:3000
```
Le Backend (`../backend`, voir `../README.md`) doit tourner et sa base être migrée (`alembic upgrade head`).

## Contrôles
`npm run lint` · `npm run typecheck` · `npm test` (Vitest, jsdom) · `npm run build`

## Architecture
- `app/api/auth/{login,register,logout}` : déposent/suppriment le JWT dans un **cookie HttpOnly** (le navigateur ne le voit jamais).
- `app/api/backend/[...path]` : proxy serveur vers le Backend (liste blanche de routes, contrôle d'origine, ajoute `Authorization: Bearer`).
- `proxy.ts` : protège `/dashboard/*` (redirige vers `/login?next=…`).
- `lib/api.ts` : **seul** client API (endpoints réels du Backend, gestion d'erreurs 401/409/422/429/5xx). `types/api.ts` : contrats.
- `components/dashboard/*` : pages (tableau de bord, entreprises, appels d'offres + import module A, dossier DCE, compte).
- Aucune donnée fictive. Rédaction, chiffrage, conformité, prédiction : « non connecté » (voir `../BACKEND_NEEDS.md`).
- Fichiers d'origine du squelette remplacés (sauvegardés dans `_scaffold_originals/`) : `app/page.tsx`, `app/layout.tsx`, `app/globals.css`,
  `next.config.ts`, `package.json`, `package-lock.json`, `.gitignore`.
