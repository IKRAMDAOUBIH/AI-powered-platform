# Module C – Génération intelligente de Mémoires Techniques (RAG)

Branche de développement isolée : `feature/module-c-generation`.

## Avancement

- **Phase 4 (terminée)** :
  - `integration_b.py` : lecture et validation du contrat réel `DCEExtraction` (`module_B/schemas.py`) sans modifier `module_B/`, normalisation en `TenderContext` + `NormalizedRequirement[]` routés vers les 9 sections du Mémoire Technique avec traçabilité complète (`file`, `page`, `excerpt`, `verified`).
  - `ingestion/` (**C.1**) : validation sécurisée PDF/DOCX (extension, taille, signature magique, SHA-256), extraction texte + tableaux page par page, classification métier en 8 catégories, extraction de métadonnées (titre, années, certifications ISO/normes, langue, mots-clés) et anonymisation PII marocaines configurable (email, téléphone `+212`/05-06-07, CIN, RIB/IBAN, CNSS, date de naissance, adresse) tout en préservant les noms et qualifications des intervenants par défaut.

## Lancer les tests

Depuis la racine du dépôt :

```bash
pytest -q module_C/tests
```

## Variables d'environnement principales (`MODULE_C_*`)

Aucune clé API n'est codée en dur. Voir `module_C/config.py` pour la liste complète :
- `MODULE_C_MAX_FILE_MB` (défaut `25`)
- `MODULE_C_ENABLE_OCR` (défaut `false`)
- `MODULE_C_EMBED_PROVIDER` (`ollama` | `sentence_transformers`), `MODULE_C_EMBED_MODEL` (`bge-m3`)
- `MODULE_C_LLM_MODEL` (`qwen2.5:7b`), `MODULE_C_LLM_BASE_URL` (`http://localhost:11434/v1`), `MODULE_C_LLM_API_KEY`
- `MODULE_B_API_URL` (optionnel)
