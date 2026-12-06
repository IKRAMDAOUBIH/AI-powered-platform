# Module D — Chiffrage et Devis Intelligent (Membre 4)

Module autonome et prêt à être intégré au backend global (Membre 7) pour le **chiffrage, le contrôle, la simulation de scénarios et la vérification réglementaire** des devis dans les marchés publics.

## Fonctionnalités implémentées

1. **Lecture du BPU et du détail estimatif** (`module_D/parsers.py`)
   - Formats supportés : `.xlsx`, `.csv` (`;`, `,`, `\t`), `.pdf` (extraction de tableaux via `pdfplumber`), `.json`.
   - Détection flexible des colonnes (`N° Prix`, `Désignation`, `Unité`, `Quantité`, `Prix Unitaire HT`, `Montant HT`, `Lot`, `Catégorie`, `Coût de revient`, `TVA`).
2. **Calcul des prix unitaires et des montants totaux** (`module_D/calculator.py`)
   - Résolution automatique du PU HT (saisi directement, calculé depuis `cout_revient + frais_generaux + marge`, ou complété via le référentiel).
   - Calcul des sous-totaux par lot, remise globale, TVA et Total TTC.
   - Contrôle de cohérence BPU / Détail Estimatif (détection des écarts entre `quantité × PU` et `montant_ht_declare`).
3. **Comparaison avec les prix de référence** (`module_D/reference.py`)
   - Rapprochement exact et flou (désignation + unité) avec `data/reference_prices.json` (remplaçable par PostgreSQL chez Membre 7).
   - Classification : `CONFORME`, `SOUS_EVALUE`, `SUR_EVALUE`, `PRIX_ANORMALEMENT_BAS`, `PRIX_EXCESSIF`, `NON_REFERENCE`.
4. **Simulation de différents scénarios de prix** (`module_D/simulator.py`)
   - Simulation multi-scénarios (variations globales, ajustements par catégorie, marges, remises) et recommandation automatique du scénario le plus compétitif conforme aux seuils.
5. **Vérification des seuils réglementaires configurés** (`module_D/thresholds.py`)
   - Règles configurables dans `data/regulatory_thresholds.json` : plafonds de procédures, seuils d'offre anormalement basse / excessive (`-20%` / `+20%`), plafond de remise.

## Structure du projet

```text
.
├── data/
│   ├── reference_prices.json         # Référentiel des prix (mock local prêt pour BDD)
│   ├── regulatory_thresholds.json    # Seuils réglementaires configurables
│   └── samples/                      # Jeux de données de test (CSV, XLSX, PDF)
├── scripts/
│   └── generate_samples.py           # Script de régénération des fichiers d'exemple
├── module_D/
│   ├── config.py
│   ├── schemas.py                    # Contrats Pydantic (pour Membre 2 & Membre 7)
│   ├── parsers.py
│   ├── calculator.py
│   ├── reference.py
│   ├── simulator.py
│   ├── thresholds.py
│   ├── service.py                    # Façade métier réutilisable
│   ├── router.py                     # APIRouter FastAPI (/api/v1/chiffrage/...)
│   └── main.py                       # App FastAPI autonome
└── tests/                            # Suite de tests pytest (unitaires + API)
```

## Installation et exécution

```powershell
# 1. Créer et activer l'environnement virtuel (si pas encore fait)
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. (Optionnel) Régénérer les fichiers de test dans data/samples/
.\.venv\Scripts\python.exe scripts\generate_samples.py

# 3. Lancer les tests
.\.venv\Scripts\pytest.exe

# 4. Lancer l'API FastAPI autonome (Swagger UI sur http://127.0.0.1:8000/docs)
# Depuis la racine du dépôt AI-powered-platform
.\.venv\Scripts\uvicorn.exe module_D.main:app --reload
```

## Intégration pour Membre 7 (Backend FastAPI) & Membre 2 (Module B)

* **Côté Membre 7 :** il suffit d'importer et monter le routeur dans l'application FastAPI principale :
  ```python
  from module_D.router import router as chiffrage_router

  app.include_router(chiffrage_router)
  ```
* **Côté Membre 2 (Module B) :** si le Module B extrait déjà les lignes d'un DCE, il peut envoyer directement un `DocumentBPU` JSON vers `POST /api/v1/chiffrage/analyser`, ou envoyer les fichiers BPU/DQE bruts vers `POST /api/v1/chiffrage/importer-et-analyser`.
