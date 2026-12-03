# Exemple de sortie réelle du module B

DCE analysé : appel d'offres ouvert n°008/2026, Académie du Royaume du Maroc, « Agora de Rabat », lot 3 Fluides
(avis + règlement de consultation + CPS, 137 pages). Document public, non inclus dans le dépôt.

Commande : `python run.py DCE.zip --model dce-llama --workers 1 --now 2026-09-29 --no-summary`
(Llama 3.1 8B via Ollama, sans profil entreprise : le score Go/No-Go est donc **indicatif**).

| Fichier | Contenu |
|---|---|
| `result.json` | contrat JSON complet (`schemas.py`) : champs, page source, extrait, confiance, `verified`, Go/No-Go, alertes |
| `synthese.md` / `synthese.docx` | synthèse d'une page |
| `bpu.csv` / `bpu.json` | 214 postes (numéro, désignation, unité, prix unitaire vide) |
| `detail_estimatif.csv` / `.json` | mêmes postes avec quantités (prix à renseigner par le candidat) |

Les CSV utilisent `;` et la virgule décimale (ouverture directe dans Excel français).
Ces fichiers servent d'exemple de contrat aux modules C, D, E, F et à la plateforme (module 7).
Mesure : lecture ≈ 36 s ; extraction par le LLM ≈ 10 min la première fois (12 appels), 0 s avec le cache.
