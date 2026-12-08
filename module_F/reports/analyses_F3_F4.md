# Analyses des acheteurs, des concurrents et des prix (F.3 et F.4)

Généré par `src/analyses.py` ; ne pas modifier à la main.

**Volume : 180 appels d'offres avec au moins une offre, 396 lots, 1877 offres** (du 2025-02-19 au 2026-12-03).
Les comparaisons de prix portent sur **159 lots de 123 appels d'offres**.
Valeurs encore à relire : 1426 offres sur 1877.

> Ces résultats décrivent cet échantillon (67 AO de services, 62 AO de travaux, 51 AO de fournitures). 20 PV de la première
> collecte ont été choisis parce qu'ils avaient plusieurs concurrents ; la seconde collecte prend des pages de résultats entières,
> mais sur quelques jours seulement (mars et avril 2026) ; la troisième prend les fins de mois d'avril à septembre 2026. Ils ne représentent pas tous les marchés publics marocains.

## 1. Acheteurs

131 acheteurs, dont 97 avec un seul appel d'offres : on ne peut pas encore décrire leurs habitudes.
Voici ceux qui en ont au moins deux. La liste complète est dans `tables/acheteurs.csv`.

| Acheteur | AO | Lots | Déposants par lot | Infructueux (IC 95 %) | Le moins cher gagne |
|---|---|---|---|---|---|
| Agence Régionale d'Exécution des Projets de la Région Béni Mellal-Khénifra | 7 | 7 | 13,6 | 0/7 (0 % à 35 %) | 3 sur 6 |
| Centre Hospitalo-Universitaire Mohammed VI Marrakech | 4 | 94 | 0,8 | 38/94 (31 % à 50 %) | 7 sur 11 |
| CENTRE HOSPITALO-UNIVERSITAIRE MOHAMMED VI - AGADIR | 4 | 17 | 5,6 | 2/17 (3 % à 34 %) | 2 sur 9 |
| Direction Générale de la Sûreté Nationale | 4 | 4 | 31,0 | 0/4 (0 % à 49 %) | aucun lot comparable |
| Direction Provinciale de l'Agriculture de Tétouan | 4 | 4 | 18,2 | 0/4 (0 % à 49 %) | 0 sur 4 |
| Rabat Région Aménagement | 4 | 4 | 10,0 | 1/4 (5 % à 70 %) | 1 sur 1 |
| Groupement Sanitaire Territorial Fès-Meknès | 3 | 36 | 2,2 | 12/36 (20 % à 50 %) | 4 sur 8 |
| Société Régionale Multiservices Fès-Meknès | 3 | 8 | 1,8 | 0/8 (0 % à 32 %) | 3 sur 4 |
| Direction Générale de la Protection Civile | 3 | 4 | 8,8 | 0/4 (0 % à 49 %) | 0 sur 2 |
| Agence Nationale des Ports | 3 | 3 | 2,3 | 0/3 (0 % à 56 %) | 3 sur 3 |
| Commune de Marrakech | 3 | 3 | 12,0 | 0/3 (0 % à 56 %) | 1 sur 2 |
| Groupement Sanitaire Territorial Souss-Massa | 2 | 40 | 0,8 | 17/40 (28 % à 58 %) | 2 sur 4 |
| Direction Provinciale de l'Agriculture d'Agadir | 2 | 4 | 32,2 | 0/4 (0 % à 49 %) | 0 sur 4 |
| Agence de Développement du Haut Atlas | 2 | 2 | 1,5 | 0/2 (0 % à 66 %) | 0 sur 1 |
| AGENCE DU BASSIN HYDRAULIQUE DU GUIR-ZIZ-RHERRISS | 2 | 2 | 2,5 | 0/2 (0 % à 66 %) | 1 sur 1 |
| ANEP - Direction Régionale Marrakech-Safi | 2 | 2 | 8,5 | 0/2 (0 % à 66 %) | 0 sur 1 |
| AREP Béni Mellal-Khénifra | 2 | 2 | 1,0 | 1/2 (10 % à 90 %) | aucun lot comparable |
| AREP Fès-Meknès | 2 | 2 | 8,5 | 0/2 (0 % à 66 %) | 0 sur 1 |
| CENTRE REGIONAL DES METIERS DE L'EDUCATION ET DE FORMATION DE l'ORIENTAL | 2 | 2 | 7,5 | 0/2 (0 % à 66 %) | 0 sur 2 |
| Collectivité Territoriale de SOUK L'QOLLA | 2 | 2 | 9,0 | 0/2 (0 % à 66 %) | 0 sur 2 |
| Commune Aguinane | 2 | 2 | 7,5 | 0/2 (0 % à 66 %) | 1 sur 2 |
| Commune Ain Kansara | 2 | 2 | 8,5 | 0/2 (0 % à 66 %) | 1 sur 2 |
| Commune d'Imintanout | 2 | 2 | 1,0 | 2/2 (34 % à 100 %) | aucun lot comparable |
| Commune Ouled Ali Youssef | 2 | 2 | 9,0 | 0/2 (0 % à 66 %) | 0 sur 2 |
| Délégation Générale à l'Administration Pénitentiaire et à la Réinsertion | 2 | 2 | 17,5 | 1/2 (10 % à 90 %) | 0 sur 1 |
| Direction provinciale de l'Education nationale de Boujdour | 2 | 2 | 5,5 | 0/2 (0 % à 66 %) | aucun lot comparable |
| DIRECTION REGIONALE DE L'AGENCE NATIONALE DES EAUX ET FORETS DE DRAA-TAFILALET | 2 | 2 | 18,5 | 0/2 (0 % à 66 %) | 0 sur 2 |
| FACULTE DES SCIENCES JURIDIQUES, ECONOMIQUES ET SOCIALES AIN CHOCK- CASABLANCA | 2 | 2 | 9,0 | 0/2 (0 % à 66 %) | 0 sur 2 |
| LA SOCIETE NATIONALE DE RADIODIFFUSION ET DE TELEVISION | 2 | 2 | 2,0 | 0/2 (0 % à 66 %) | 0 sur 1 |
| Province d'Ouarzazate | 2 | 2 | 12,0 | 0/2 (0 % à 66 %) | 1 sur 2 |
| REGION CASABLANCA-SETTAT | 2 | 2 | 6,5 | 0/2 (0 % à 66 %) | 0 sur 1 |
| Société Régionale Multiservices L'Oriental | 2 | 2 | 3,0 | 0/2 (0 % à 66 %) | 2 sur 2 |
| SOCIETE REGIONALE MULTISERVICES RABAT - SALE - KENITRA SA | 2 | 2 | 1,5 | 0/2 (0 % à 66 %) | aucun lot comparable |
| SRM Laâyoune-Sakia El Hamra | 2 | 2 | 0,5 | 1/2 (10 % à 90 %) | aucun lot comparable |

Lots infructueux : 67 sur 167 en médical, 24 sur 224 ailleurs.

![Concurrence](figures/1_concurrence.png)

## 2. Concurrents

1265 entreprises sur des lots attribués ; seulement 228 apparaissent dans au moins deux appels d'offres.
L'historique des entreprises reste donc très mince.

![Concurrents](figures/2_concurrents.png)

Un taux de 100 % ne veut pas dire que l'entreprise bat ses concurrents : souvent, elle était **seule** sur le lot.

| Entreprise | Victoires | Lots attribués | Dont lots où elle était seule |
|---|---|---|---|
| LAPROPHAN | 16 | 16 | 15 |
| SABRUP | 0 | 13 | 0 |
| SOPHIACO | 4 | 11 | 0 |
| SYNTHEMEDIC | 6 | 8 | 4 |
| SOTHEMA | 5 | 8 | 4 |
| BAYER | 7 | 7 | 7 |
| TOP MEDICAL | 3 | 7 | 1 |
| MAROC MEDICAL SERVICES | 2 | 7 | 1 |
| DIHYA | 3 | 6 | 0 |
| SMCV | 3 | 6 | 0 |
| ZINCO | 3 | 6 | 0 |
| STEPLUS | 2 | 6 | 0 |
| UNI PROTECT SERVICE | 0 | 6 | 0 |
| HABIBI ANOUAR | 5 | 5 | 5 |
| PFIZER | 5 | 5 | 3 |
| HS INFRA | 4 | 5 | 4 |
| MED MEUBLE | 0 | 5 | 0 |
| RIMA CLEAN | 0 | 5 | 0 |

## 3. Prix

### Le moins cher gagne-t-il ?

L'offre gagnante est au prix le plus bas dans 69 lots sur 159, égalités comprises.

![Position du gagnant](figures/3_position_gagnant.png)

Lots où le gagnant n'est pas le moins cher (90) :

| Référence | Lot | Rang du gagnant | Écart au moins cher | Écart à la médiane | Écart à la moyenne |
|---|---|---|---|---|---|
| 01/2026/DRCA-RSK | 1 | 18 sur 25 | +40,0 % | +0,7 % | -1,7 % |
| 54/2026 | 1 | 3 sur 6 | +31,1 % | -0,3 % | +0,3 % |
| 49/DGPC/2026 | 1 | 4 sur 11 | +30,6 % | -1,7 % | -5,0 % |
| 27/2026/CHUMVIA | 1 | 17 sur 30 | +25,3 % | +0,1 % | -0,3 % |
| 02/2025/BTCM | 1 | 9 sur 24 | +24,7 % | -0,3 % | +0,0 % |
| 06/2026/DPA/1/SAHA | 2 | 11 sur 22 | +23,9 % | -0,1 % | +0,8 % |
| 04/2026/DPA/1/SAHA | 1 | 13 sur 43 | +22,6 % | -1,4 % | +1,3 % |
| 20/2026/DRANEFDT/DPANEFOZ | 1 | 11 sur 16 | +20,4 % | +0,2 % | -1,2 % |
| 06/2026/DAGI | 4 | 4 sur 5 | +18,5 % | +0,1 % | +0,3 % |
| 04/2026/INDH | 1 | 4 sur 6 | +15,1 % | +0,1 % | +3,6 % |
| AO01/2026/OFPPT/CF_BOUARFA | 6 | 2 sur 2 | +14,8 % | +6,9 % | +6,9 % |
| 02/2026 | 3 | 3 sur 7 | +11,5 % | -0,0 % | -3,8 % |
| 102/2026 | 1 | 10 sur 21 | +10,0 % | -0,6 % | -1,1 % |
| 38/SMTF/DM/BG/2026 | 1 | 2 sur 4 | +10,0 % | -0,5 % | -0,8 % |
| 20/2026/CHUMVIA | 2 | 6 sur 7 | +9,2 % | +0,7 % | -0,2 % |
| 14/2026/1909 | 1 | 11 sur 18 | +8,0 % | +0,1 % | -0,6 % |
| 02/AS/2026 | 1 | 12 sur 21 | +7,3 % | +0,1 % | -0,3 % |
| 04/2026/DPA/1/SAHA | 2 | 25 sur 45 | +6,9 % | +0,1 % | +0,3 % |
| 53/2026/AREP-BK | 1 | 41 sur 56 | +6,8 % | +0,8 % | -1,2 % |
| 18/2026/DRATTH/DDFA | 1 | 3 sur 6 | +6,4 % | -8,0 % | -6,6 % |
| 01/2026/DRCAGON | 1 | 12 sur 19 | +6,3 % | +0,8 % | -3,7 % |
| 32/AREP-FM/2026 | 1 | 4 sur 15 | +5,4 % | -2,7 % | -1,6 % |
| 14/2026/ENSMR | 1 | 14 sur 19 | +5,3 % | +0,9 % | -0,7 % |
| 07/2026/DRCALSH | 1 | 4 sur 8 | +5,3 % | -0,4 % | -2,2 % |
| 01/2026 | 1 | 5 sur 14 | +5,0 % | -11,5 % | -6,6 % |
| 4/2026 | 1 | 7 sur 14 | +4,9 % | -0,1 % | +0,4 % |
| 50/2026/AOOI/CHM6M | 1 | 2 sur 3 | +4,8 % | +0,0 % | -0,9 % |
| 01/2026/SAPP/GSTSM | 4 | 3 sur 4 | +4,6 % | +2,2 % | -2,8 % |
| 06/MSPS/2026/ANEPMS | 1 | 5 sur 10 | +4,2 % | -0,5 % | -5,2 % |
| 19/2026/DRANEFDT/DPANEFOZ | 1 | 12 sur 20 | +4,2 % | +1,1 % | -4,1 % |
| 06/2026/DPA/1/SAHA | 1 | 8 sur 16 | +4,0 % | -0,2 % | -3,2 % |
| 05/2026/BG | 1 | 9 sur 10 | +3,9 % | +0,3 % | -0,7 % |
| 20/2026/CHUMVIA | 12 | 4 sur 5 | +3,5 % | +2,0 % | +1,0 % |
| 295/2025/OFPPT | 1 | 2 sur 3 | +3,2 % | +0,0 % | -1,1 % |
| 17/2026/1909 | 1 | 15 sur 21 | +3,2 % | +0,3 % | -0,4 % |
| 01/2026/PT | 2 | 3 sur 3 | +3,2 % | +0,8 % | +1,3 % |
| 05/2026/DAGI | 7 | 2 sur 2 | +3,2 % | +1,6 % | +1,6 % |
| 05/2026/DAGI | 8 | 3 sur 3 | +3,1 % | +0,4 % | +1,2 % |
| 16/2026/CBG | 1 | 4 sur 8 | +3,1 % | -0,2 % | -1,3 % |
| 01/2026/AUESS | 1 | 14 sur 18 | +3,1 % | +1,2 % | -1,2 % |
| 06/2026 | 1 | 7 sur 9 | +2,8 % | +1,5 % | -2,4 % |
| 52/2026/AOOI/CHM6M | 3 | 2 sur 3 | +2,8 % | +0,0 % | -0,8 % |
| 04/2026 | 1 | 6 sur 12 | +2,6 % | -0,2 % | -0,2 % |
| 08FSJESAC/2026 | 1 | 7 sur 12 | +2,6 % | +0,3 % | -4,6 % |
| 33/2026/SRMFM | 1 | 2 sur 2 | +2,5 % | +1,2 % | +1,2 % |
| 02/2026 | 1 | 9 sur 13 | +2,3 % | +1,7 % | -3,0 % |
| 11/2026/INDH | 1 | 10 sur 24 | +2,3 % | -0,4 % | -0,6 % |
| 10/2026 | 1 | 9 sur 12 | +2,3 % | +1,1 % | -1,9 % |
| 09/2026/CRMEFO | 1 | 6 sur 9 | +2,2 % | +0,5 % | -3,3 % |
| 20/2026/CHUMVIA | 5 | 2 sur 3 | +2,2 % | +0,0 % | -5,3 % |
| 20/2026/CHUMVIA | 10 | 2 sur 2 | +2,1 % | +1,1 % | +1,1 % |
| 05/2026/DAGI | 3 | 4 sur 5 | +1,9 % | +0,8 % | -2,6 % |
| 04/2026/AMENAGEMENT | 1 | 8 sur 15 | +1,9 % | +0,0 % | -4,3 % |
| 07/2026/CM | 1 | 10 sur 14 | +1,9 % | +1,2 % | -2,6 % |
| 32/2026CTMA | 1 | 10 sur 12 | +1,8 % | +0,6 % | -1,1 % |
| 16/2026/DPANEF/LA | 1 | 3 sur 7 | +1,8 % | -1,3 % | -3,2 % |
| 52/2026/AOOI/CHM6M | 12 | 2 sur 2 | +1,7 % | +0,8 % | +0,8 % |
| 16/2026/1909 | 1 | 7 sur 17 | +1,6 % | -0,2 % | -1,4 % |
| 27/2026/1379 | 1 | 2 sur 4 | +1,4 % | -0,2 % | -0,4 % |
| 09/2026/AMDL | 1 | 2 sur 2 | +1,4 % | +0,7 % | +0,7 % |
| 132/2026 | 1 | 4 sur 9 | +1,4 % | -0,6 % | -4,5 % |
| 05/COAY/2026 | 1 | 9 sur 12 | +1,4 % | +0,3 % | -3,5 % |
| 54/2026/AREP-BK | 1 | 2 sur 7 | +1,3 % | -3,5 % | -4,0 % |
| 08/2026/CRMEFO | 1 | 3 sur 4 | +1,3 % | +0,6 % | -3,8 % |
| 13/2026/1909 | 1 | 9 sur 16 | +1,3 % | +0,0 % | -0,6 % |
| 11/2026 | 1 | 5 sur 6 | +1,2 % | +0,6 % | -2,5 % |
| 10/2026/DGR | 1 | 3 sur 6 | +1,2 % | -0,3 % | -0,2 % |
| 09FSJESAC/2026 | 1 | 4 sur 6 | +1,2 % | +0,0 % | -1,5 % |
| 93/2026/CM | 1 | 2 sur 9 | +1,2 % | -8,4 % | -7,2 % |
| 57/2026/AREP-BK | 1 | 7 sur 14 | +1,1 % | -0,4 % | -2,4 % |
| 08/AMDIE/2026 | 1 | 6 sur 8 | +1,0 % | +0,4 % | -0,1 % |
| 36/2026/ADHA | 1 | 2 sur 2 | +1,0 % | +0,5 % | +0,5 % |
| 07/2026 | 1 | 2 sur 2 | +0,8 % | +0,4 % | +0,4 % |
| 01/2026/SAPP/GSTSM | 28 | 2 sur 2 | +0,8 % | +0,4 % | +0,4 % |
| 96/2024 | 1 | 4 sur 8 | +0,8 % | -1,1 % | -1,3 % |
| 09/INDH/2026 | 1 | 10 sur 14 | +0,8 % | +0,3 % | -1,1 % |
| 69/DGPC/2026 | 1 | 6 sur 8 | +0,7 % | +0,1 % | -2,6 % |
| 01/2026/CAK | 1 | 4 sur 11 | +0,7 % | -0,6 % | -1,4 % |
| 13/2026 | 1 | 5 sur 9 | +0,7 % | +0,0 % | -5,6 % |
| 13/2026/C.TT | 1 | 6 sur 12 | +0,6 % | -0,0 % | -0,2 % |
| 06/COAY/2026 | 1 | 2 sur 5 | +0,6 % | -0,6 % | -0,4 % |
| 17/2026 | 1 | 2 sur 3 | +0,5 % | +0,0 % | +0,1 % |
| 02/2026 | 1 | 2 sur 3 | +0,4 % | +0,0 % | -2,1 % |
| 20/2026/CHUMVIA | 11 | 2 sur 2 | +0,4 % | +0,2 % | +0,2 % |
| 63AOM/SNRT/2026 | 1 | 2 sur 2 | +0,3 % | +0,2 % | +0,2 % |
| 03/2026/BR | 1 | 2 sur 2 | +0,3 % | +0,2 % | +0,2 % |
| 5/2026/BR | 1 | 3 sur 4 | +0,3 % | +0,1 % | -0,6 % |
| 23/2026/CHUMVIA | 1 | 3 sur 7 | +0,2 % | -0,3 % | -0,5 % |
| 03/2026/CT.I | 1 | 2 sur 4 | +0,1 % | -1,0 % | -1,4 % |
| 02/2026/BP/F | 1 | 2 sur 2 | +0,0 % | +0,0 % | +0,0 % |

### Deux règles simples

La deuxième règle choisit l'offre la plus proche de la **moyenne** des offres, sans la dépasser. Elle imite la logique du
« prix de référence » du décret, mais sans l'estimation de l'administration. La vraie règle est testée plus bas.
Une égalité de prix compte comme un tirage au sort entre les offres concernées.

![Règles](figures/4_regles.png)

| Lots | AO | Nombre de lots | Règle | Gagnant bien désigné | IC 95 % (par AO) |
|---|---|---|---|---|---|
| 2 offres | 37 | 55 | Le moins cher | 75 % | 63 % à 85 % |
| 2 offres | 37 | 55 | Le plus proche sous la moyenne | 75 % | 63 % à 85 % |
| 2 offres | 37 | 55 | Hasard | 50 % |  |
| 3 ou 4 offres | 32 | 35 | Le moins cher | 57 % | 41 % à 72 % |
| 3 ou 4 offres | 32 | 35 | Le plus proche sous la moyenne | 50 % | 34 % à 66 % |
| 3 ou 4 offres | 32 | 35 | Hasard | 30 % |  |
| 5 offres et plus | 66 | 69 | Le moins cher | 9 % | 3 % à 16 % |
| 5 offres et plus | 66 | 69 | Le plus proche sous la moyenne | 28 % | 17 % à 39 % |
| 5 offres et plus | 66 | 69 | Hasard | 10 % |  |
| Tous | 123 | 159 | Le moins cher | 42 % | 34 % à 50 % |
| Tous | 123 | 159 | Le plus proche sous la moyenne | 49 % | 40 % à 57 % |
| Tous | 123 | 159 | Hasard | 28 % |  |

Sur tous les lots : le moins cher 42 %, le plus proche sous la moyenne
49 %, le hasard 28 %. **Ce sont les repères à battre en F.5.**
Attention : la règle de la moyenne demande de connaître les prix des concurrents. C'est une analyse après coup, pas une entrée du modèle.

Par catégorie, et selon le critère écrit dans le PV :

| Groupe | AO | Lots | Offres par lot (médiane) | Le moins cher | Sous la moyenne | Hasard |
|---|---|---|---|---|---|---|
| fournitures | 42 | 69 | 3 | 42 % | 59 % | 33 % |
| services | 30 | 32 | 3.5 | 42 % | 48 % | 29 % |
| travaux | 51 | 58 | 6.5 | 42 % | 36 % | 22 % |
| autre critère | 115 | 147 | 4 | 37 % | 48 % | 28 % |
| critère écrit : moins-disant | 8 | 12 | 2.5 | 100 % | 58 % | 37 % |

Le critère est recopié du PV. Pour s'en servir dans le modèle, il faudra le lire dans le règlement de consultation, avant l'ouverture.

### Le prix de référence

Le décret n° 2-22-431 (Bulletin officiel n° 7184 du 6 avril 2023, articles 43 et 44) fixe la règle pour les travaux, les fournitures et
les services autres que les études : **P = (E + moyenne des offres retenues) / 2**, où E est l'estimation du maître d'ouvrage.
Gagne l'offre la plus proche de P par en dessous ; si aucune n'est sous P, la plus proche au-dessus.
Le texte a été relevé sur sgg.gov.ma ; les éventuelles modifications de l'article 23 depuis 2023 n'ont pas été vérifiées.

Dans les 9 lots où E et P sont tous deux connus, P recalculé est à moins de 10 DH du P publié dans 8 cas.

**La règle désigne le vrai gagnant dans 141 lots sur 156 (90 %).**

| Lots | AO | Nombre de lots | Règle du décret | IC 95 % (par AO) |
|---|---|---|---|---|
| 2 offres | 35 | 52 | 94 % | 86 % à 100 % |
| 3 ou 4 offres | 32 | 35 | 86 % | 74 % à 97 % |
| 5 offres et plus | 64 | 67 | 90 % | 82 % à 96 % |
| Tous | 120 | 156 | 90 % | 85 % à 95 % |

Les 15 exceptions (détail de tous les lots dans `tables/prix_reference.csv`). Dans 6 cas, le PV dit que le marché va au moins-disant :

| Référence | Lot | Offres admises | Critère écrit dans le PV | Estimation | P calculé | Offre attendue | Offre gagnante |
|---|---|---|---|---|---|---|---|
| 11/AOO/DPP/DG/ANP/2026 | 1 | 2 | offre économiquement la plus avantageuse | 1 896 000,00 | 1 768 500,00 | 1 758 000,00 | 1 524 000,00 |
| PX3128911 | 3 | 3 | deuxième moins-disant conforme (lot 3) | 398 750,00 | 329 440,56 | 273 940,00 | 250 453,36 |
| 10012038 | 1 | 3 | moins-disant conforme | 972 000,00 | 895 500,00 | 828 000,00 | 729 000,00 |
| 52/DRC/CI/2026 | 1 | 3 | moins-disant | 360 000,00 | 363 715,21 | 344 802,00 | 326 328,00 |
| 49/DGPC/2026 | 1 | 10 | offre économiquement la plus avantageuse | 297 000,00 | 304 284,76 | 300 000,24 | 294 840,00 |
| 02/2026 | 2 | 3 | offre la mieux-disante et la plus proche du prix de référence | 6 889 644,00 | 7 172 817,50 | 7 144 260,00 | 6 996 564,00 |
| 02/2026 | 3 | 7 | offre la mieux-disante et la plus proche du prix de référence | 3 697 272,00 | 3 768 129,00 | 3 716 064,00 | 3 694 656,00 |
| 60/2026/SRMFM | 6 | 3 |  | 4 000 524,62 | 4 086 157,71 | 4 030 422,00 | 3 807 072,00 |
| 26/2026 | 1 | 6 | moins-disant | 15 071 880,00 | 15 302 856,56 | 14 759 892,08 | 13 444 116,96 |
| 01/SRAD/2026 | 1 | 9 | offre la plus avantageuse | 697 800,00 | 657 806,67 | 621 000,00 | 498 600,00 |
| 2/DR3/2026 | 1 | 8 | moins-disant | 600 000,00 | 615 550,80 | 587 520,00 | 483 840,00 |
| 3/DR5/2026 | 1 | 5 | moins-disant | 780 000,00 | 724 934,16 | 703 560,00 | 615 420,00 |
| 63AOM/SNRT/2026 | 1 | 2 | Offre avantageuse. | 323 628,00 | 342 777,75 | 361 362,00 | 362 492,99 |
| AO01/2026/OFPPT/CF_BOUARFA | 6 | 2 | l'offre présenté par la société est le mieux disant / l'offre présenté par la société WORLD TIJARA est la mieux disante. / La société adam extra a présentée l'offre la mieux disante. | 159 750,00 | 166 400,00 | 161 100,00 | 185 000,00 |
| 09/2026/CRMEFO | 1 | 9 | MIEUX DISANT | 264 000,00 | 270 301,33 | 270 000,00 | 267 384,00 |

Conséquence pratique : avec beaucoup de concurrents, il faut viser juste sous P, pas le prix le plus bas. Mais P dépend des prix des autres,
inconnus au moment de répondre.
Avec au moins 5 offres, la moitié des gagnants sont à moins de 0.5 % de la médiane des offres (69 lots).

### Prix tous identiques

7 marchés de nettoyage et de gardiennage ont reçu 220 offres, presque toutes au même prix au centime près.
Plusieurs PV disent que le gagnant a été tiré au sort. Aucun modèle ne peut prédire ce résultat : la probabilité est 1 / nombre d'offres admises.
Ces lots sont exclus des comparaisons de prix.

### Offres très basses

Offres à plus de 20 % sous la médiane (lots d'au moins 3 offres) : 6, dont 1 gagnante(s).
MULSERV (54/2026, -24 %); STE GENERAL TECH INVEST (49/DGPC/2026, -25 %); TAMDINT PRESTIGE (02/2025/BTCM, -20 %); ATLAN SERVICE (01/2026/DRCA-RSK, -28 %); CHIHABI DE TRAVAUX DIVERS (2/DR3/2026, -24 %); SABRUP SARL (27/2026/CHUMVIA, -20 %).
Ce seuil est un choix d'analyse, pas le seuil légal.

### Écart à l'estimation

Estimation connue pour 156 offres gagnantes : écart de -37.2 % à +19.8 %,
médiane +0.1 %. La moitié des gagnants sont entre -1.0 % et +2.0 % de l'estimation.

## 4. Bons de commande

1798 résultats publiés en quelques jours (2026-11-25 au 2026-12-03), 600 par catégorie avant retrait des doublons.

| Catégorie | Résultats | Infructueux | Devis (médiane) | Montant TTC (médiane) |
|---|---|---|---|---|
| Fournitures | 600 | 18 % | 14 | 21 606 MAD |
| Services | 600 | 13 % | 13 | 17 999 MAD |
| Travaux | 598 | 18 % | 17 | 49 412 MAD |

## 5. Tendances nationales

![Tendances](figures/5_tendances.png)

- Appels d'offres : 2023-08 à 2026-09 ; bons de commande : 2023-09 à 2026-09.
- Les hausses d'avis publiés peuvent venir d'une meilleure collecte et non d'une vraie augmentation. L'autre version des
  fichiers donne des nombres très différents : cette courbe est à prendre avec prudence.
- Pour les bons de commande, les deux versions sont presque identiques.

## 6. Conséquences pour le modèle (F.5)

1. Séparer les lots à un seul déposant des lots avec un vrai choix.
2. Comparer le modèle au hasard et au moins-disant, en groupant par appel d'offres.
3. Ne pas supposer que baisser le prix augmente toujours la probabilité de gagner.
4. Utiliser l'estimation : elle entre dans le calcul du prix de référence, et l'avis la publie avant l'ouverture (article 23 du décret).
5. Traiter à part les marchés à prix identiques (nettoyage, gardiennage) : chances égales pour tous.
6. Les règles simples ci-dessus utilisent les prix des concurrents : le modèle, qui ne les voit pas, peut très bien faire moins bien.
