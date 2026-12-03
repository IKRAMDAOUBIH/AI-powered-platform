# Module B : lecture et analyse rapide du DCE

**Entrée** : archive ZIP (récursive), PDF (natif ou scanné), DOCX, DOC (via LibreOffice), images/TIFF scannés, en français et en arabe.
**Sorties** : synthèse d'une page, recommandation Go/No-Go (score 0-100), BPU et détail estimatif en JSON et CSV.

```
ZIP/PDF/DOCX/scans ─ingest─► pages (+tableaux) ─sections─► RC/CPS/CCAP/CCTP/BPU
   ├─ LLM (JSON, blocs parallèles) ─┐
   ├─ règles regex (filet) ─────────┼─► normalisation ─► vérification des sources ─► alertes
   └─ BPU : tableaux > texte > LLM ─┘                                   │
                                          Go/No-Go (profil entreprise) ◄┘ ─► synthèse ─► exports
```

## Exemple de sortie réelle
`exemples/agora_rabat/` contient les fichiers produits sur un vrai DCE (voir `LISEZMOI.md` dans ce dossier) : pratique pour connaître le contrat JSON sans rien lancer.

## Installation
```bash
pip install -r requirements.txt
# OCR : Tesseract 5 avec les paquets de langues « fra » et « ara »
# LLM local : Ollama, puis  ollama pull llama3.1:8b
#   IMPORTANT Ollama : le contexte par défaut est court. Créer un Modelfile avec « PARAMETER num_ctx 8192 »
#   (les blocs envoyés au modèle font ~10 000 caractères).
```

## Modèle de langage (non inclus dans le dépôt)
Le modèle n'est PAS dans le dépôt (4,9 Go, licence propre) : chaque poste le télécharge via Ollama.
```bash
ollama pull llama3.1:8b
ollama create dce-llama -f Modelfile      # Modelfile fourni : contexte 8192, température 0
python run.py DCE.zip --model dce-llama --workers 1
```
Mesure sur un portable (DCE de 137 pages, 12 appels) : environ 10 minutes. Autre modèle ou API compatible OpenAI : `--model`, `--base-url`, `--api-key`.

## Utilisation
```bash
python run.py DCE.zip --pages-only                                   # diagnostic : pages, OCR, sections
python run.py DCE.zip --no-llm --profile profil_exemple.json         # sans LLM (tableaux + règles)
python run.py DCE.zip --model llama3.1:8b --profile profil_exemple.json --out-dir sortie
uvicorn api:app --reload                                             # API REST
pytest -q                                                            # tests
```
Fichiers produits dans `--out-dir` : `result.json` (contrat complet), `synthese.md` et `synthese.docx`,
`bpu.csv` / `bpu.json`, `detail_estimatif.csv` / `detail_estimatif.json` (CSV en `;` et virgule décimale, UTF-8 BOM : s'ouvre dans Excel FR ; options `--csv-sep`, `--csv-decimal`).

## Intégration avec le module A (dépôt `AI-powered-platform`)
Placer `module_B/` à côté de `module_A/` (même niveau), et lancer les commandes **depuis `module_B/`** (imports à plat).
```bash
cd module_B
python integration_a.py --tenders ../module_A/data/processed/module_b_tenders.json \
    --company ../module_A/data/company_profile.json --dce-dir dce --out-dir sortie --no-llm
```
- Le module A fournit les avis (`module_b_tenders.json`) et le profil (`company_profile.json`) mais **ne télécharge pas les DCE** : il n'enregistre que `dce_url` et `dce_size`. Il faut donc déposer chaque DCE dans `dce/` sous le nom `<refConsultation>.zip|pdf` (ex. `1051597.zip`, `refConsultation` figure dans `url`/`dce_url`), ou `<référence assainie>.zip`, ou dans un dossier du même nom. Les avis sans DCE sont listés `DCE_MANQUANT` dans `sortie/resume_lot.csv` avec leur `dce_url`.
- Identifiant de sortie : `refConsultation` (les références comme `91/2026/DR9/C` contiennent des `/` et ne sont pas uniques).
- Le profil de A est converti (capital, CA annuel, qualifications, domaines, régions, fourchette de budget). A ne fournit ni références ni capacité de caution : ces facteurs sont ignorés.
- Recoupement avis/DCE : référence, date limite, caution, estimation (écart HT/TTC de 20 % toléré : l'estimation de A est TTC). Les valeurs absentes du DCE sont reprises de l'avis (source « avis portail », confiance 0,7) et signalées.
- Les dates du portail (`MER 06 JAN 2027 10:00`) sont lues et converties en ISO.

## Go/No-Go
Score = moyenne pondérée de facteurs explicables (poids renormalisés sur ceux qui sont calculables) :
qualifications/agréments 30, capacité financière 25, risque contractuel 15, fiabilité de l'analyse 10, délai avant remise 10,
caution 10, références 10, secteur 10, budget visé 10, région 5. Un **bloquant** (qualification exigée absente, CA minimum non atteint, date limite dépassée)
plafonne le score à 39. Décision : ≥ 70 GO ; 50-69 GO conditionnel ; < 50 NO-GO. Sans profil entreprise le score est **indicatif**.
Seuils et poids : constantes en tête de `gonogo.py` (à valider avec le jeu de test, tâche T0).

## Essai sur un vrai DCE (AOO 008/2026, Académie du Royaume du Maroc, lot 3 Fluides)
Avis scanné (1 page), RC (23 p.), CPS (113 p., BPU aux pages 102-113). Lancé **sans LLM**, avec poppler/pdfplumber/Tesseract « eng » à la place de PyMuPDF et Tesseract « fra+ara » (absents du sandbox de test) :
- trouvés : référence, acheteur, estimation 15 186 656,40 MAD **TTC**, caution 227 800 MAD, date limite 22/10/2026 11h, délai 16 mois (480 j), 3 clauses éliminatoires, **214 postes de BPU** (quantités, unités ; prix vides, à remplir par le candidat) ;
- non trouvés sans LLM : mode de jugement, pièces exigées, qualifications, pénalités (le score est donc plafonné sous le seuil GO) ;
- incohérences réelles signalées dans le DCE : visite des lieux le 05/10 (RC) ou le 12/10 (avis) ; note technique éliminatoire « quatre-vingt (< 70) ».
- Un ZIP « décision d'annulation » d'un autre marché (commune d'Izemmouren) est détecté et signalé si on le met dans le même dossier.
Les extraits de ce DCE servent de tests de non-régression (`tests/test_real_dce.py`).

## Retours d'un essai réel avec Llama 3.1 8B (corrigés)
- PyMuPDF `find_tables()` a déformé un BPU (numéros `311 . .`, quantités ×100) : les tableaux sont désormais lus avec **pdfplumber** (`pip install pdfplumber`) et une alerte signale toute lecture dégradée.
- Le modèle a recopié des valeurs d'exemple du prompt (`CA minimum 0`), mis un nom de fichier en « référence », cité de fausses clauses éliminatoires : ces valeurs sont filtrées, les pièces exigées sont lues dans la structure du RC, les pénalités chiffrées par règle, et une valeur non vérifiée ne peut plus bloquer le Go/No-Go.
- Les réponses du LLM sont mises en cache dans `out/llm_cache/` (supprimer le dossier pour forcer de nouveaux appels).

## Fichiers
| Fichier | Rôle |
|---|---|
| `schemas.py` | Contrat JSON commun (Pydantic) : champs sourcés, BPU, Go/No-Go, profil |
| `ingest.py` | ZIP sécurisé, PDF natif/OCR par lots, tableaux PDF/DOCX, images, .doc |
| `sections.py` | Découpage par pièces du DCE (titres FR/AR) |
| `extract.py` | Client LLM, sélection/découpage des pages, appels parallèles, fusion, normalisation, validation tolérante |
| `rules.py` | Extraction par règles (caution, estimation, délai, date limite) |
| `bpu.py` | BPU et détail estimatif : tableaux, repli texte, totaux HT/TVA/TTC |
| `verify.py` | Extrait retrouvé dans la page citée, alertes de cohérence |
| `gonogo.py` | Score 0-100 explicable |
| `synthese.py` | Synthèse d'une page (MD/DOCX) |
| `export.py` / `pipeline.py` / `run.py` / `api.py` | Sorties, orchestration, CLI, API |

## État réel et limites (à lire)
- **Testé** (42 tests, sans dépendances lourdes) : dézippage sécurisé, découpage, vérification des extraits, nombres et dates françaises, BPU par tableaux (avec suite de tableau et totaux), repli texte, fusion/normalisation, règles, Go/No-Go, synthèse.
- **Jamais exécuté** : appels réels PyMuPDF, Tesseract, python-docx sur de vrais DCE, client OpenAI/Ollama, FastAPI, et la validation Pydantic de bout en bout (test `TestPipeline`, ignoré si pydantic absent). Premier travail : `pytest -q`, puis `run.py --pages-only` sur un vrai DCE.
- **Délai de 2 min pour 200 pages** : non mesuré. L'OCR (CPU) et un LLM local 8B sont les goulots ; les blocs LLM sont parallélisés (`--workers`) et le texte est filtré par sections/mots-clés, mais il faudra mesurer, éventuellement avec GPU ou API.
- Texte arabe issu de PDF natifs : l'ordre des mots peut être inversé selon la police ; l'OCR est alors plus fiable (le repli automatique ne se déclenche que si le texte est vide ou illisible).
- Les poids/seuils du Go/No-Go, la plage de caution (0,1-5 %) et la TVA à 20 % sont des paramètres à valider (Décret 2-22-431, texte en vigueur).
- Lecture des BPU par tableaux : dépend des en-têtes reconnus (`bpu._role`) ; à enrichir sur le corpus annoté. Sur scan, la lecture par texte est heuristique et signalée en alerte.
- Les DOCX n'ont pas de pagination : « page N » = page logique (saut de page ou ~3 500 caractères).
