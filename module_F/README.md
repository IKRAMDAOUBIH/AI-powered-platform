# Module F : intelligence stratégique (membre M6)

Ce module aide une entreprise à décider si elle répond à un appel d'offres public marocain, et à quel prix.

Il donne :

- **la probabilité de gagner** un appel d'offres, avec ce qui la fait monter ou baisser ;
- **un prix gagnant estimé**, avec une fourchette ;
- **les statistiques d'un acheteur public** : nombre de marchés, concurrence, délai de jugement, offres écartées, prix gagnants ;
- **les concurrents récurrents**, par catégorie ou par acheteur.

Tout repose sur de vrais procès-verbaux d'ouverture des plis publiés sur le portail des marchés publics (marchespublics.gov.ma).

## Démarrer en 3 minutes

Il faut Python 3.10 ou plus (testé avec 3.10 et 3.12). Le modèle et les données sont déjà dans le dépôt : rien à recalculer.

```bash
cd module_F
python -m venv .venv
# Windows :
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn api:app --app-dir src --port 8000
# Linux ou macOS :
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn api:app --app-dir src --port 8000
```

Ouvrir ensuite http://127.0.0.1:8000/docs. Chaque route s'essaie avec « Try it out », puis « Execute ».

Lancer les tests (68 tests) :

```bash
python -m pytest tests
```

## Ce que fait l'API

| Route | Rôle |
|---|---|
| `POST /predict` | Probabilité de gagner, explication, niveau de confiance, scénarios de concurrence, prix gagnant estimé, limites |
| `GET /stats/acheteur/{nom}` | Statistiques d'un acheteur ; même réponse sous `GET /buyers/{nom}/stats`, le nom prévu par la fiche technique |
| `GET /concurrents` | Concurrents récurrents, toutes catégories ou une seule (`?categorie=travaux`) |
| `GET /sante` | État du service et version du modèle |

### Exemple

Demande. Seuls `categorie` et `prix_propose` sont obligatoires, mais sans `estimation` le résultat est peu utile.

```json
{
  "acheteur": "Commune de Marrakech",
  "categorie": "fournitures",
  "estimation": 1000000,
  "prix_propose": 950000,
  "nb_offres_suppose": 4,
  "entreprise": {"ao_participes": 6, "ao_gagnes": 2}
}
```

Réponse (extrait) :

```json
{
  "probabilite_gagne": 0.36,
  "probabilite_admis": 0.853,
  "probabilite_gagne_si_admis": 0.422,
  "taux_moyen_gagne": 0.118,
  "confiance": "moyenne",
  "explication": [
    {"facteur": "concurrence supposée (4 offres)", "effet_points": 17.4},
    {"facteur": "prix à -5,0 % de l'estimation", "effet_points": 11.0}
  ],
  "scenarios": [{"nb_offres": 2, "probabilite_gagne": 0.577}, {"nb_offres": 7, "probabilite_gagne": 0.126}],
  "prix_gagnant_estime": {"prix_median": 999218.75, "fourchette": [975012.53, 1022005.19]},
  "limites": ["Le calcul suppose que l'acheteur applique le prix de référence. ..."]
}
```

Lecture : avec 4 offres en concurrence, ce prix a environ 36 % de chances de gagner. La moyenne est de 12 %.

## Pour l'intégration dans la plateforme (M7)

- Les schémas JSON sont dans [`src/schemas.py`](src/schemas.py). Les noms des champs restent à accorder avec le contrat commun :
  c'est le seul fichier à modifier.
- `estimation` et `prix_propose` doivent être dans la même base, TTC ou HT.
- **Toujours afficher** `scenarios`, `confiance`, `limites` et `taux_moyen_gagne` à côté de la probabilité, jamais un chiffre seul.
- `nb_offres_suppose` n'est connu de personne avant l'ouverture des plis : c'est l'utilisateur qui le suppose.
- `acheteur` sert seulement à afficher un contexte : il n'entre pas dans le calcul.
- Erreurs : un champ inconnu ou une valeur incorrecte renvoie 422 ; un acheteur absent ou ambigu renvoie 404, avec `noms_proches`.
- L'API n'a ni authentification ni CORS : la plateforme s'en charge. Ne pas l'exposer seule sur Internet.

## Comment le modèle calcule

1. **Le dossier sera-t-il admis ?** Le modèle utilise le taux moyen d'admission observé, 85 %. Les modèles plus complexes n'ont pas fait mieux.
2. **Le prix gagnera-t-il ?** Le décret n° 2-22-431 (article 44) fixe la règle : l'offre gagnante est la plus proche, par en dessous,
   d'un prix de référence calculé à partir de l'estimation et de la moyenne des offres. Le modèle rejoue cette règle sur des lots
   passés de taille comparable, en mettant votre prix à la place de chaque concurrent. Une petite régression logistique corrige le résultat.
3. **Probabilité de gagner** = probabilité d'être admis × probabilité de gagner si admis.

Le modèle n'utilise jamais les prix des concurrents de l'appel d'offres à prédire, car ils sont inconnus au moment de répondre.
Des tests le vérifient.

## Résultats

Données : 185 appels d'offres avec procès-verbal et 1 877 offres, de février 2025 à décembre 2026.
Le modèle de prix repose sur 156 lots de 120 appels d'offres.

| Constat | Chiffre |
|---|---|
| La règle du décret retrouve le vrai gagnant, une fois les prix connus | 141 lots sur 156 (90 %) |
| Le moins cher gagne avec 2 offres / avec 5 offres ou plus | 75 % / 9 % |
| AUC du modèle quand le nombre d'offres est bien supposé | 0,82 |
| Calibration (le modèle annonce 41 %, on observe 41 %) | bonne si le nombre d'offres est connu |
| Écart moyen entre le prix gagnant et l'estimation | 4 points |

Ce que le modèle **ne fait pas bien**, et qu'il faut dire aux utilisateurs :

- sans nombre d'offres supposé, il apporte peu ;
- il ne sait pas désigner le gagnant d'un lot ;
- le prix gagnant estimé ne fait pas mieux que l'estimation de l'administration : c'est un ordre de grandeur.

Le modèle a aussi été testé à l'aveugle sur 45 appels d'offres qu'il n'avait jamais vus, puis validé par date (apprentissage sur le
passé, test sur la suite). Il a été comparé au gradient boosting et à des variables de l'acheteur : ni l'un ni les autres n'ont fait mieux.

Détails : [rapport du modèle](reports/rapport_F.md), [test à l'aveugle](reports/test_aveugle_F.md),
[analyses des acheteurs et des prix](reports/analyses_F3_F4.md), [qualité des données](reports/qualite_F2.md).

## Livrables du module

| Tâche | Livrable | Où le trouver |
|---|---|---|
| F.1 Collecter les historiques | Jeu historique | [`data/processed/appels_offres_lots.csv`](data/processed/appels_offres_lots.csv), [`offres_soumissionnaires.csv`](data/processed/offres_soumissionnaires.csv), [`data/sources.md`](data/sources.md) |
| F.2 Nettoyer les données | Jeu propre | [`data/processed/jeu_propre.csv`](data/processed/jeu_propre.csv), [rapport de qualité](reports/qualite_F2.md) |
| F.3 Analyser acheteurs et concurrents | Statistiques | [`reports/tables/`](reports/tables), [analyses](reports/analyses_F3_F4.md) |
| F.4 Tendances et prix gagnants | Analyses | [analyses](reports/analyses_F3_F4.md), [notebook](notebooks/analyses_F3_F4.ipynb), [`reports/figures/`](reports/figures) |
| F.5 Modèle prédictif explicable | Modèle | [`models/modele_F.joblib`](models), [`src/prediction.py`](src/prediction.py) |
| F.6 Calibrer et évaluer | Rapport F | [`reports/rapport_F.md`](reports/rapport_F.md), [`reports/test_aveugle_F.md`](reports/test_aveugle_F.md) |
| F.7 API et tests | API et tests | [`src/api.py`](src/api.py), [`src/schemas.py`](src/schemas.py), [`tests/`](tests) |

## Organisation des dossiers

```
module_F/
├── src/                       code
│   ├── api.py                 API FastAPI
│   ├── schemas.py             schémas JSON de l'API
│   ├── prediction.py          prédiction et explication (utilisé par l'API)
│   ├── acheteurs.py           statistiques des acheteurs et concurrents (utilisé par l'API)
│   ├── regle.py               règle du prix de référence du décret 2-22-431
│   ├── variables.py           variables du modèle, toutes connues avant l'ouverture des plis
│   ├── modele.py              entraînement et évaluation
│   ├── rapport_modele.py      rédaction du rapport du modèle
│   ├── evaluation_aveugle.py  test à l'aveugle
│   ├── analyses.py            statistiques et graphiques (F.3, F.4)
│   ├── nettoyage.py           nettoyage (F.2)
│   └── construire_tables.py, lire_pv_html.py, transcription.py   lecture des PV (F.1)
├── tests/                     68 tests pytest
├── models/                    modèle livré, et copie figée qui a servi au test à l'aveugle
├── data/
│   ├── processed/             tables construites et nettoyées
│   ├── raw/                   estimations du portail, index des PV, statistiques nationales (Tenderly), manifeste des sources
│   ├── referentiels/          noms d'entreprises unifiés, régions, seuils du décret (decret_2_22_431.json)
│   └── sources.md             sources, dictionnaire des colonnes, limites
├── reports/                   rapports, tableaux et graphiques
└── notebooks/                 notebook des analyses
```

## Données non publiées ici

Le dépôt est public. Ces fichiers sont restés sur l'ordinateur de M6 :

| Fichiers | Raison |
|---|---|
| PDF des procès-verbaux (182 Mo) | trop volumineux ; chacun est listé avec son empreinte dans [`data/raw/manifeste.csv`](data/raw/manifeste.csv) |
| Pages web des procès-verbaux, textes OCR bruts | contiennent des numéros de téléphone et des adresses e-mail |
| Bons de commande | contiennent des noms de personnes |

Conséquences :

- l'API, le modèle et les tests marchent sans ces fichiers ;
- `src/modele.py` peut réentraîner le modèle à partir de `jeu_propre.csv` (environ 45 minutes) ;
- reconstruire les tables depuis les procès-verbaux (`transcription.py`, `construire_tables.py`, `nettoyage.py`) et relancer
  `analyses.py` demande ces fichiers.

Les noms d'entreprises viennent de procès-verbaux publiés officiellement. Certains sont des noms de personnes (auto-entrepreneurs) :
ne pas les réutiliser hors de la plateforme.

## Règles suivies

- **Aucune donnée inventée.** Les données fictives servent seulement aux tests (préfixe `SYN_`).
- **Pas de fuite de données** : les prix des concurrents ne sont jamais des entrées du modèle.
- **Évaluation honnête** : validation groupée par appel d'offres, comparaison à des repères simples, intervalles de confiance.
- **Relecture humaine** : toute valeur lue sur un scan est marquée `a_verifier`. La liste est dans
  [`data/processed/a_verifier.csv`](data/processed/a_verifier.csv), et sa relecture n'est pas terminée.
