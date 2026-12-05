# Test à l'aveugle du modèle (F.6)

Généré par `src/evaluation_aveugle.py` ; ne pas modifier à la main.

Le modèle a été figé le 04/12/2026, **avant** la lecture de ces PV. Rien n'a été réglé sur eux.
Nouveaux PV : 45 appels d'offres (AO), dont 35 utilisables à l'étape 2 (44 lots, 296 offres), ouverts du 2026-04-30 au 2026-09-30.
Les lignes avec * utilisent les prix des concurrents : repères après coup.

## Étape 1 : P(admis)

Le modèle annonce 86 % pour tout le monde. Observé : 340 offres admises sur 409, soit 83 % (IC 95 % : 76 % à 90 %, 45 AO).

## Étape 2, nombre d'offres inconnu

Taux de victoire observé : 15 % ; taux d'apprentissage : 13 %.

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| Taux global | 0,50 | 0,421 | 0,127 | référence |
| Taux par catégorie | 0,51 (0,43 à 0,58) | 0,442 | 0,133 | -0,020 (-0,050 à +0,013) |
| Règle et prix | 0,53 (0,42 à 0,62) | 0,437 | 0,133 | -0,016 (-0,049 à +0,020) |

## Étape 2, nombre d'offres supposé

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| 1 chance sur n | 0,74 (0,68 à 0,78) | 0,368 | 0,111 | référence |
| Règle et prix, n juste | 0,78 (0,73 à 0,80) | 0,356 | 0,109 | +0,012 (+0,005 à +0,020) |
| Règle et prix, n deux fois trop grand | 0,79 (0,73 à 0,82) | 0,396 | 0,119 | -0,028 (-0,047 à -0,016) |
| Règle et prix, n deux fois trop petit | 0,74 (0,68 à 0,77) | 0,419 | 0,133 | -0,051 (-0,075 à -0,032) |

## L'offre la mieux notée du lot est-elle la gagnante ?

| Méthode | 2 offres (11 lots) | 3 ou 4 (10 lots) | 5 et plus (23 lots) | Tous (44 lots) |
|---|---|---|---|---|
| Hasard | 50 % | 28 % | 12 % | 25 % |
| Règle et prix, n juste | 55 % | 40 % | 9 % | 27 % |
| Règle et prix, n inconnu | 55 % | 40 % | 4 % | 25 % |
| Le moins-disant gagne * | 55 % | 40 % | 0 % | 23 % |
| Règle du décret * | 82 % | 100 % | 96 % | 93 % |

## Calibration, nombre d'offres bien supposé

| Annoncé | Observé | IC 95 % | Offres |
|---|---|---|---|
| 4,2 % | 2,9 % | 0 % à 5 % | 69 |
| 5,8 % | 4,0 % | 0 % à 10 % | 50 |
| 10,5 % | 11,9 % | 7 % à 17 % | 59 |
| 17,7 % | 20,3 % | 16 % à 26 % | 59 |
| 36,8 % | 35,6 % | 29 % à 44 % | 59 |

## Lots où la règle du décret ne désigne pas le gagnant (3 sur 44)

| reference | lot | n | critere | estimation | prix_reference_calcule | offre_attendue | offre_gagnante |
|---|---|---|---|---|---|---|---|
| 63AOM/SNRT/2026 | 1 | 2 | Offre avantageuse. | 323628.0 | 342777.75 | 361362.0 | 362492.99 |
| AO01/2026/OFPPT/CF_BOUARFA | 6 | 2 | l'offre présenté par la société est le mieux disant / l'offre présenté par la société WORLD TIJARA est la mieux disante. / La société adam extra a présentée l'offre la mieux disante. | 159750.0 | 166400.0 | 161100.0 | 185000.0 |
| 09/2026/CRMEFO | 1 | 9 | MIEUX DISANT | 264000.0 | 270301.33 | 270000.0 | 267384.0 |
