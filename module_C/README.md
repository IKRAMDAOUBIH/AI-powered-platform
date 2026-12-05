# Module C – Génération intelligente de Mémoires Techniques (RAG)

Branche de développement isolée : `feature/module-c-generation`.

## Avancement

- **Phase 4 (terminée)** :
  - `integration_b.py` : lecture et validation du contrat réel `DCEExtraction` (`module_B/schemas.py`) sans modifier `module_B/`, normalisation en `TenderContext` + `NormalizedRequirement[]` routés vers les 9 sections du Mémoire Technique avec traçabilité complète (`file`, `page`, `excerpt`, `verified`).
  - `ingestion/` (**C.1**) : validation sécurisée PDF/DOCX (extension, taille, signature magique, SHA-256), extraction texte + tableaux page par page (PyMuPDF + pdfplumber + OCR Tesseract optionnel), classification métier en 8 catégories, extraction de métadonnées et anonymisation PII marocaines configurable.
- **Phase 5 (terminée)** :
  - `indexing/` (**C.2**) : chunking structuré préservant titres, pagination et tableaux (avec répétition automatique de l'en-tête sur les grands tableaux), fournisseurs d'embeddings multilingues (`OllamaEmbeddingProvider` pour `bge-m3` / OpenAI-compatible et `SentenceTransformerEmbeddingProvider` pour `multilingual-e5-base`), stockage persistant `PgVectorStore` (PostgreSQL + `pgvector` + FTS français) et `LocalPersistentVectorStore` (JSON + NumPy).
  - Intégration base M7 : 7 nouvelles tables ajoutées dans `module_M7/backend/app/models.py` (sans toucher aux 4 tables existantes) et migration réversible `module_M7/backend/alembic/versions/0003_module_c.py` (`CREATE EXTENSION IF NOT EXISTS vector`, index HNSW cosinus + GIN `tsvector`).
- **Phase 6 (terminée)** :
  - `retrieval/` (**C.3**) : `HybridRetriever` combinant recherche sémantique et plein texte français par **Reciprocal Rank Fusion (RRF)**, construction automatique de requêtes contextualisées depuis Module B (`section_mapping.py`), filtrage strict par `owner_id`, `company_id`, `doc_type`, `min_year`, certifications et langue, porte anti-bruit (rejet des résultats hors sujet), diversité par document et numérotation des citations `[S1..Sn]`.
  - `evaluation/eval_retrieval.py` : benchmark objectif mesurant Recall@K, Precision@K, MRR, taux de rejet du bruit et latence (sémantique seul vs hybride RRF).
- **Phase 7 (terminée)** :
  - `generation/` (**C.4 & C.5**) : prompts structurés spécialisés pour les 9 sections du Mémoire Technique (`prompts.py`) avec budget de tokens contrôlé, client LLM compatible Ollama (`/api/chat`, `num_ctx=8192`) et OpenAI (`/v1/chat/completions`) sans clé en dur (`llm.py`), et pipeline RAG complet (`generator.py`) imposant les citations `[Sx]`, générant une trame `[INFORMATION MANQUANTE : ...]` sans appel LLM risqué lorsqu'aucune preuve n'existe, et prenant en charge l'édition manuelle (`apply_user_edit`).
- **Phase 8 (terminée)** :
  - `verification/` (**C.6**) : contrôle qualité en deux couches (`verifier.py`) évaluant la couverture des exigences Module B (`covered` / `partial` / `uncovered`), la cohérence des délais avec le DCE, les citations invalides, les certifications/montants/quantités/cellules de tableaux non sourcés, les `[INFORMATION MANQUANTE]`, les alertes Module B et un audit sémantique LLM optionnel.
  - `evaluation/eval_generation.py` : évaluation globale de couverture, fidélité aux sources, validité des citations, résistance aux hallucinations et latence (`--mode offline` ou `--mode ollama`).
- **Phase 9 (terminée)** :
  - `export/` (**C.7**) : génération Word (`.docx`) professionnelle via `python-docx` (`docx_builder.py`) incluant page de garde, sommaire automatique Word (champ XML TOC + `updateFields`), synthèse de conformité C.6, 9 sections formatées (titres, tableaux stylés, listes, encadrés ambre pour `[INFORMATION MANQUANTE]`), annexe de traçabilité des sources et pagination en pied de page ; plus gestionnaire de versions (`versioning.py`) avec instantanés JSON/DOCX, empreinte SHA-256 et restauration.
- **Phase 10 (terminée)** :
  - Intégration API REST complète dans `module_M7/backend/` (**C.8**) : routeurs `/company-documents` et `/proposals` + `/tenders/{id}/dce-analysis*` protégés par JWT + isolation `owner_id` (404 sinon), pont lecture seule vers Module B (`module_b_bridge.py` : import `result.json`, API HTTP ou pipeline local), orchestration `module_c_service.py` avec `BackgroundTasks` et PostgreSQL/`pgvector`.
  - Tests d'intégration HTTP réels (`module_M7/tests/test_module_c_documents.py` et `test_module_c_proposals.py`) + documentation OpenAPI (`/docs`).
- **Phase 11 (terminée)** :
  - Intégration Frontend Next.js dans `module_M7/frontend/` : proxy serveur `/api/backend/[...path]` étendu aux routes `company-documents` et `proposals`, types TypeScript (`types/api.ts`) et client API typé (`lib/api.ts`), vue complète `RedactionView` + 5 onglets (`redaction-view.tsx`, `redaction-tabs.tsx`, `app/dashboard/redaction/page.tsx`) couvrant les exigences DCE Module B, le corpus entreprise & recherche hybride, l'édition/génération des 9 sections, le contrôle qualité C.6 et l'export/versioning DOCX C.7.
  - Tests UI Vitest (`tests/redaction-view.test.tsx`), `typecheck`, `lint` et build de production Next.js validés.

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
