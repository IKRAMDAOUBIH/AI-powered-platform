# Module M7 — Plateforme

Module responsable du développement Frontend, Backend et de l'intégration des modules M1 à M6.

## Étapes réalisées

- 7.1 : Architecture et contrats API.
- 7.2 : Configuration de la base de données PostgreSQL.
- 7.3 : Développement du Backend avec FastAPI (en cours).

## Technologies

- Python
- FastAPI
- PostgreSQL
- SQLAlchemy
- Uvicorn


---

# Mise à jour : intégration complète du module M7

_(Le texte ci-dessus est le README d origine, conservé tel quel dans README.original.md.)_

Authentification, entreprises, appels d'offres (import du module A), documents DCE, tableau de bord.

## Prérequis
Python 3.12, Node 22, PostgreSQL 14+.

## Backend (`backend/`)
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # renseigner DATABASE_URL et SECRET_KEY (voir le fichier)
alembic upgrade head          # crée/migre le schéma (base neuve OU base créée par l'ancienne version)
uvicorn main:app --port 8000  # Swagger : http://localhost:8000/docs
```
**Migrations** (`alembic/versions`) : `0001_baseline` (users, companies – sans toucher aux tables existantes) →
`0002_m7_domain` (e-mails en minuscules, `users.is_active`, `companies.owner_id`, `tenders`, `tender_documents`).
Les entreprises existantes sans propriétaire sont rattachées au premier utilisateur. La migration refuse (sans rien modifier)
s'il existe deux comptes ne différant que par la casse de l'e-mail. Retour arrière : `alembic downgrade 0001_baseline`.

### Endpoints (tous protégés par `Authorization: Bearer <JWT>` sauf mention)
| Méthode | Route | Rôle |
|---|---|---|
| POST | `/auth/register`, `/auth/login` | Jeton JWT (public ; login limité en tentatives → 429) |
| GET/PATCH | `/auth/me` | Profil |
| POST | `/auth/change-password` | Changement de mot de passe (204) |
| GET/POST | `/companies` | Liste (`q, sort, order, page, page_size`) / création |
| GET/PATCH/DELETE | `/companies/{id}` | Détail / modification partielle / suppression |
| GET/POST | `/tenders` | Liste (`q, follow_up, type, domain, region, company_id, min_score, deadline_from/to, sort, order, page`) / création |
| GET | `/tenders/facets` | Valeurs de filtres |
| POST | `/tenders/import` | Import au format du module A (idempotent par référence, conserve suivi et notes) |
| GET/PATCH/DELETE | `/tenders/{id}` | Détail / modification / suppression (supprime les fichiers) |
| GET/POST | `/tenders/{id}/documents` | Liste / téléversement multipart (`file`, `kind` = RC, CPS, AE, BPDE, ANNEXES) |
| GET/DELETE | `/documents/{id}/download`, `/documents/{id}` | Téléchargement / suppression |
| GET | `/dashboard/stats` | Statistiques de l'utilisateur |
| GET | `/`, `/health`, `/db-check`, `/tables-check` | Supervision (publics ; 503 si échec) |

Chaque utilisateur ne voit **que ses données** (404 sinon). Variables d'environnement : voir `backend/.env.example`.

### Tests Backend (PostgreSQL réel, base dédiée dont le nom contient « test »)
```bash
pip install -r backend/requirements-dev.txt
export TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/ai_powered_platform_test
pytest tests
```

## Frontend (`frontend/`)
```bash
cd frontend
npm ci
cp .env.example .env.local     # BACKEND_URL
npm run dev                    # http://localhost:3000
npm run lint && npm run typecheck && npm test && npm run build
```
Le JWT est stocké dans un **cookie HttpOnly** posé par `/api/auth/*` ; le navigateur appelle `/api/backend/*`, un proxy serveur
(liste blanche, contrôle d'origine anti-CSRF) qui ajoute l'en-tête `Authorization`. `proxy.ts` protège `/dashboard/*`.
Aucune donnée fictive : le mode démo a été supprimé.

## Retour à la version initiale
`module_M7_INITIAL_SNAPSHOT.tar.gz` contient `module_M7` tel que reçu (hors `.env`). Voir `RAPPORT_M7.md`.
