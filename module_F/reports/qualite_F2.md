# Rapport de qualité (F.2)

Généré par `src/nettoyage.py` ; ne pas modifier à la main.

## 1. Volumes

- Appels d'offres avec PV : **180**, 396 lots, 1877 offres, dont 1544 avec prix.
- Période (date de référence) : du 2025-02-19 au 2026-12-03.
- Étape 1, P(admis) : 1859 offres de 180 appels d'offres, dont 273 écartées.
- Étape 2, P(gagne | admis) : **1161 offres, 159 lots, 123 appels d'offres**.
- Lignes non relues par une personne : 1426 sur 1877.

Offres utilisables à l'étape 2 :

| Catégorie | Appels d'offres | Lots | Offres |
|---|---|---|---|
| fournitures | 35 | 46 | 303 |
| fournitures médicales | 8 | 25 | 64 |
| services | 29 | 30 | 198 |
| travaux | 51 | 58 | 596 |

Par collecte (lot1 : 20 PV sur 36 choisis pour leur concurrence ; lot2 : une page entière de résultats par catégorie, sans tri ; lot3 : PV en page web, d'avril à septembre 2026) :

| Collecte | Appels d'offres | Offres | Offres à l'étape 2 | AO à l'étape 2 |
|---|---|---|---|---|
| lot1 | 36 | 399 | 180 | 26 |
| lot2 | 94 | 1027 | 662 | 59 |
| lot3 | 50 | 451 | 319 | 38 |

Les lots d'un même appel d'offres se ressemblent : l'effectif qui compte est le nombre d'appels d'offres.

## 2. Informations manquantes

| Information | Absente | Sur (AO) |
|---|---|---|
| estimation_administration | 54 | 180 |
| prix_reference | 173 | 180 |
| date_publication | 15 | 180 |
| date_ouverture | 58 | 180 |
| lieu | 2 | 180 |
| critere_attribution | 18 | 180 |

Estimation connue à l'étape 2, sur 159 lots (déduite = calculée avec le prix de référence publié) :

| Information | Lots de l'étape 2 |
|---|---|
| estimation_administration | 156 |
| estimation_deduite | 6 |

- Offres sans prix : 333. C'est normal pour un dossier écarté avant l'ouverture du prix.
- Sort non précisé dans le PV : 18 offres (cible vide, exclues des deux étapes).
- Lot visé inconnu : 6 offres.

## 3. Doublons

- Offres en double dans les PV : 0.
- Bons de commande : 1800 lignes, 2 doublons retirés, 1798 gardées, dont 293 infructueuses.

## 4. Noms d'entreprises

- PV : 1338 noms d'origine, 1303 noms unifiés.
- 41 noms unifiés regroupent plusieurs écritures (PV et bons de commande).
- 43 entreprises sont présentes dans les deux sources. Le lien repose sur le nom seul : des homonymes sont possibles.
- Groupements : 28 offres. Les membres sont séparés par « + ».

Fusions en attente de ta décision (mettre `oui` dans `data/referentiels/alias_entreprises.csv`) :

| nom_normalise | nom_canonique | justification |
|---|---|---|
| DE PROMOTION PHARMACEUTIQU | PROMOPHARM | nom tronqué dans le PV 01/2026/SAPP/GSTSM, probablement Promopharm, à confirmer sur le PDF |
| LABORATOIRE PHARMACEUTIQUE NOV | NOVOPHARMA | nom tronqué dans le PV 01/2026/SAPP/GSTSM, hypothèse à confirmer sur le PDF |

## 5. HT et TTC

- Taux supposé : 20 %, comme dans la consigne. Les PV ne donnent pas le taux.
- Produits médicaux : pas de conversion, car le taux peut être différent. `montant_ht` reste vide (150 offres).
- TTC déduite, car toutes les offres divisées par 1,20 tombent sur des dirhams entiers : 54/2026, A147/RRA/2026, 02/26/BG, 03/2026, 39/2026, 57/2026/AREP-BK, 02/AS/2026, N03/2026/CRIRSK, 03/2026/BR.
- Base inconnue, montants HT et TTC vides : 52/DRC/CI/2026, 07/2026/SAPP/GSTSM, 01/2026/SAPP/GSTSM, 01/2026/CAK, 54/2026/AREP-BK, 58/2026/AREP-BK, 53/2026/AREP-BK, 52/2026/AREP-BK, 05/2026/BG, 02/2026, 02/BG/2026, TE/22/2026, 42/26, 4/2026, 10/2026/CT, 01/2026/DRCA-RSK, 07/2026/CM, 11/2026/CM, 12/2026/CM, 01/2026/AUESS, 01/2026/DRDE/LAAYOUNE, 3/BG/2026, 01/2026.
- Pour comparer les offres **d'un même lot**, utiliser `montant_final`, toujours rempli quand il y a un prix.
- Ne pas comparer `montant_final` entre appels d'offres sans regarder `type_montant` (total, annuel, maximum de marché-cadre).

## 6. Cas particuliers

| Cas | Nombre | Traitement |
|---|---|---|
| Lots infructueux | 96 lots | gardés pour l'étape 1, exclus de l'étape 2 |
| Lots sans statut | 2 lots | exclus de l'étape 2 |
| Lots annulés | 3 lots | aucun concurrent connu, absents du jeu |
| Déposant unique | 111 lots | exclus de l'étape 2 : pas de concurrence |
| Plafond de lots par gagnant | 5 offres | exclues de l'étape 2 : elles n'ont pas perdu sur leur offre |
| Tirage au sort | 2 offres | gardées et signalées |
| Classement par note | 70 offres, 11 AO | exclues de l'étape 2 : le prix ne suffit pas |
| Prix tous identiques | 220 offres, 7 AO | exclues de l'étape 2 : départage au tirage au sort |
| Redevance (le plus haut gagne) | 2 offres, 1 AO | exclues de l'étape 2 |
| Montant douteux | 9 offres | gardées et signalées, à relire |
| Résultats définitifs sans PV | 3 appels d'offres | absents du jeu : perdants inconnus |

## 7. Montants à contrôler

Offres à plus de 20 % de la médiane de leur lot (lots de 3 candidats ou plus). Ce ne sont pas forcément des erreurs.

| Référence | Lot | Entreprise | Montant | Écart à la médiane | Statut |
|---|---|---|---|---|---|
| 01/2026/DRCA-RSK | 1 | ATLAN SERVICE | 665 236,00 | -28% | ecarte_financier |
| 49/DGPC/2026 | 1 | STE GENERAL TECH INVEST | 225 720,00 | -25% | admis_non_retenu |
| 54/2026 | 1 | MULSERV | 187 716,00 | -24% | admis_non_retenu |
| 2/DR3/2026 | 1 | CHIHABI DE TRAVAUX DIVERS | 483 840,00 | -24% | retenu |
| 27/2026/CHUMVIA | 1 | SABRUP SARL | 368 803,20 | -20% | admis_non_retenu |
| 02/2025/BTCM | 1 | TAMDINT PRESTIGE | 240 960,00 | -20% | admis_non_retenu |
| 01/2026/AUESS | 1 | SANA ENVIRONNEMENT | 280 566,00 | +20% | admis_non_retenu |
| 01/2026/AUESS | 1 | OLMAV | 280 566,00 | +20% | admis_non_retenu |
| 14/2026/ENSMR | 1 | MAGHREB PAPETERIE PRO SARL AU | 364 866,00 | +20% | admis_non_retenu |
| 54/2026 | 1 | IDEA EQUIPEMENTS | 297 204,00 | +20% | admis_non_retenu |
| 14/2026/ENSMR | 1 | SMARTPAP SARL | 364 956,00 | +20% | admis_non_retenu |
| 01/2026/SAPP/GSTSM | 4 | SOTHEMA | 528 000,00 | +23% | admis_non_retenu |
| 52/DRC/CI/2026 | 1 | SOLVACHIM | 431 161,28 | +25% | admis_non_retenu |
| 01/SRAD/2026 | 1 | ART EVENTS | 810 000,00 | +34% | admis_non_retenu |
