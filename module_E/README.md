# Module E : contrôle de conformité anti-rejet (membre M5)

Vérifie qu'un dossier de candidature contient toutes les pièces exigées par le DCE, que leurs dates sont valides à la date limite de remise, que la caution bancaire correspond au DCE, puis produit une checklist (conforme / à corriger / manquante), un rapport DOCX/PDF et une feuille de route de dépôt.

Entrée : le `result.json` du module B + les justificatifs de l'entreprise (PDF ou images).

## Installation (Python 3.12)

1. Tesseract 5 avec le français et l'arabe
   - Windows : installateur UB-Mannheim, cocher « French » et « Arabic », et ajouter au PATH
2. `cd module_E && python -m venv .venv`, activer, puis `pip install -r requirements.txt`

## Utilisation

```bash
python -m pytest                                   # 39 tests
python src/outils_tests.py data/exemples/justificatifs_demo
python src/run.py --dce data/exemples/agora_rabat/result_module_b.json \
       --dossier data/exemples/justificatifs_demo --sortie reports/generes --aujourdhui 2026-10-10 --tout-au-depot
python src/evaluation.py 30 42                     # rappel / précision sur dossiers incomplets
uvicorn api:app --app-dir src --port 8005          # http://127.0.0.1:8005/docs
```

## Routes

| Route | Rôle |
|---|---|
| `GET /health` | état du service |
| `POST /compliance/pieces` | E.1 : pièces exigées (corps = JSON du module B) |
| `POST /compliance/check` | E.3 à E.6 avec justificatifs décrits en JSON |
| `POST /compliance/upload` | chaîne complète : JSON du module B + fichiers (OCR) |
| `GET /compliance/{id}` · `/rapport.docx` · `/rapport.pdf` | résultat et rapports |

Nommer les fichiers `attestation_cnss.pdf`, `caution_provisoire.pdf`... (sinon le type est deviné d'après le contenu).
