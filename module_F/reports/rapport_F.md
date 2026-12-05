# Rapport F : probabilité de gagner un appel d'offres (F.5 et F.6)

Généré par `src/modele.py` ; ne pas modifier à la main.

## 1. À retenir

- **Volume** : 180 appels d'offres (AO), 1877 offres, du 2025-02-19 au 2026-12-03. Étape 1 : 1859 offres de 180 AO. Étape 2 : 1132 offres, 156 lots, 120 AO dont l'estimation est connue.
- **La règle légale explique presque tout, après coup** : le prix de référence du décret 2-22-431 désigne le vrai gagnant dans la grande majorité des lots ([analyses F.3 et F.4](analyses_F3_F4.md)). Mais il faut pour cela les prix des concurrents, inconnus quand on répond.
- **P(admis)** : la régression logistique **ne fait pas mieux** que le taux moyen. Le modèle livré utilise donc le taux d'admission moyen (85 %).
- **P(gagne si admis), nombre d'offres inconnu** : le modèle fait un peu mieux que le taux moyen, mais l'intervalle contient zéro : **gain non prouvé**.
- **P(gagne si admis), nombre d'offres bien supposé** : le modèle fait mieux que « 1 chance sur n », et l'intervalle exclut zéro. Le gain est petit (+0,011 de log-loss).
- **Si l'hypothèse sur le nombre d'offres est fausse du simple au double**, la probabilité devient nettement moins bonne (section 3).
- **Test à l'aveugle** : une version figée du modèle a prédit 45 AO collectés après elle ([détail](test_aveugle_F.md)). La règle du décret y est confirmée, ainsi que le gain du modèle quand le nombre d'offres est bien supposé. Le modèle ne sait en revanche pas désigner le gagnant d'un lot, et il n'apporte rien quand le nombre d'offres est inconnu. Ces 45 AO ont ensuite été ajoutés à l'apprentissage du modèle décrit ici.
- **Prix gagnant estimé** : le prix gagnant est en moyenne à 4,2 points de l'estimation ; aucune méthode ne fait mieux, de façon prouvée, que l'estimation elle-même (section 5).
- **Gradient boosting** (proposé par la fiche technique) : étape 1 : un peu mieux que le taux moyen (non prouvé) ; étape 2 sans le nombre d'offres : pas mieux que le taux moyen ; avec ce nombre : mieux que 1 chance sur n (prouvé), comme le modèle de prix. En validation temporelle : un peu mieux que le taux moyen (non prouvé) sans le nombre d'offres, un peu mieux que 1 chance sur n (non prouvé) avec. Il n'apporte rien de plus que le modèle de prix, qui reste le modèle livré : il est plus simple à expliquer.
- **Validation temporelle** (apprentissage sur le passé, test sur la suite, section 6) : modèle de prix mieux que le taux moyen (prouvé) sans le nombre d'offres, mieux que 1 chance sur n (prouvé) avec.
- **Variables de l'acheteur** (type d'acheteur, historique) : voir la section 7 ; seules 7 % des offres de l'étape 2 ont un acheteur déjà vu.
- **Usage** : comparer des scénarios (prix, concurrence) et donner un ordre de grandeur. Ne pas décider de répondre ou non sur ce seul chiffre.

## 2. Méthode

1. **Étape 1, P(admis)** : toutes les offres dont le sort administratif et technique est connu.
2. **Étape 2, P(gagne si admis)** : lots attribués au prix, au moins 2 offres, estimation connue.
   - On calcule l'écart entre le prix proposé et l'estimation de l'avis.
   - On place ce prix dans des **lots passés de taille comparable**, à la place de chaque concurrent à tour de rôle, et on applique la règle du décret (articles 43 et 44). La part de lots gagnés donne les chances.
   - Une régression logistique à deux variables (ces chances, et 1/n) corrige le résultat.
   - Si le nombre d'offres n'est pas donné, on fait la moyenne sur les tailles de lots déjà vues dans la catégorie.
3. **P(gagne)** = P(admis) x P(gagne si admis).
4. **Validation** : `GroupKFold` à 5 plis par AO, répétée sur 20 découpages. Un AO n'est jamais à la fois dans l'apprentissage et dans le test.
5. **Comparaison** : un gradient boosting peu profond (150 arbres de profondeur 2, réglages fixés à l'avance) reçoit les mêmes
   informations : nature du marché, montant, historique de l'entreprise, écart à l'estimation, et le nombre d'offres s'il est supposé.
6. **Validation temporelle** : apprentissage sur le passé, test sur la suite (section 6).
7. **Intervalles à 95 %** : 2000 tirages d'AO entiers. Ils ne comptent pas tout l'aléa du réapprentissage : la vraie incertitude est un peu plus large.

**Fuites évitées**

- Les prix des concurrents de l'AO à prédire ne sont jamais lus. Seuls servent les prix de lots passés, d'autres AO. Des tests le vérifient.
- L'estimation est connue avant l'ouverture : l'avis doit la publier (article 23 du décret). Chaque estimation relevée sur le portail a une date de mise en ligne antérieure à l'ouverture des plis.
- Le montant est exclu de l'étape 1 : les PV ne donnent presque jamais le prix d'un dossier écarté, donc son absence révélerait le résultat.
- L'historique d'une entreprise ne compte que les AO dont le résultat était déjà publié.
- **Le nombre d'offres n'est connu qu'à l'ouverture.** Les mesures « n juste » supposent une hypothèse exacte : c'est le meilleur cas.

## 3. Résultats

Lecture : AUC 0,5 = hasard, 1 = parfait. Log-loss et Brier : plus c'est bas, mieux c'est. Gain positif = mieux que la référence.
Les lignes avec * utilisent les prix des concurrents : ce sont des repères après coup.

### Étape 1 : P(admis), taux moyen 85 %

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| Taux global | 0,50 | 0,422 | 0,126 | référence |
| Taux par catégorie | 0,57 (0,47 à 0,65) | 0,411 | 0,123 | +0,011 (-0,007 à +0,029) |
| Régression logistique | 0,51 (0,32 à 0,63) | 0,424 | 0,127 | -0,002 (-0,009 à +0,005) |
| Logistique calibrée (Platt) | 0,42 (0,30 à 0,54) | 0,428 | 0,128 | -0,006 (-0,009 à -0,003) |
| Arbre (profondeur 3) | 0,56 (0,32 à 0,67) | 0,428 | 0,126 | -0,006 (-0,030 à +0,015) |
| Gradient boosting | 0,62 (0,47 à 0,70) | 0,406 | 0,123 | +0,015 (-0,010 à +0,041) |

### Étape 2, nombre d'offres inconnu : taux moyen 14 %

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| Taux global | 0,50 | 0,403 | 0,119 | référence |
| Taux par catégorie | 0,55 (0,48 à 0,61) | 0,399 | 0,118 | +0,004 (-0,007 à +0,014) |
| Logistique sans estimation | 0,56 (0,47 à 0,63) | 0,398 | 0,118 | +0,005 (-0,007 à +0,018) |
| Règle et prix | 0,58 (0,52 à 0,64) | 0,396 | 0,118 | +0,007 (-0,005 à +0,019) |
| Gradient boosting | 0,60 (0,50 à 0,68) | 0,408 | 0,123 | -0,005 (-0,035 à +0,026) |

### Étape 2, avec un nombre d'offres supposé

La référence est ici « 1 chance sur n », avec le vrai n. Les lignes « n deux fois trop grand » et « trop petit » montrent l'effet d'une mauvaise hypothèse.

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| 1 chance sur n | 0,79 (0,76 à 0,81) | 0,328 | 0,099 | référence |
| Règle et prix, n juste | 0,82 (0,79 à 0,84) | 0,317 | 0,095 | +0,011 (+0,005 à +0,018) |
| Règle et prix, n deux fois trop grand | 0,82 (0,79 à 0,84) | 0,352 | 0,105 | -0,023 (-0,035 à -0,014) |
| Règle et prix, n deux fois trop petit | 0,80 (0,77 à 0,82) | 0,365 | 0,113 | -0,037 (-0,054 à -0,024) |
| Gradient boosting, n juste | 0,82 (0,79 à 0,84) | 0,315 | 0,095 | +0,013 (+0,002 à +0,026) |
| Le moins-disant gagne * | 0,77 (0,74 à 0,80) | 0,316 | 0,092 | +0,013 (-0,004 à +0,030) |

L'AUC élevée vient surtout du nombre d'offres : la référence l'atteint déjà presque seule. L'apport du prix se lit dans la dernière colonne et dans le tableau suivant.

**L'offre la mieux notée du lot est-elle la gagnante ?**

| Méthode | 2 offres (54 lots) | 3 ou 4 (35 lots) | 5 et plus (67 lots) | Tous (156 lots) |
|---|---|---|---|---|
| Hasard | 50 % | 30 % | 10 % | 29 % |
| Règle et prix, n juste | 74 % | 53 % | 20 % | 46 % |
| Le moins-disant gagne * | 74 % | 57 % | 11 % | 43 % |

Avec 2 offres, le modèle apprend surtout que la moins chère gagne souvent. Avec 5 offres et plus, les prix se serrent autour de l'estimation : sans connaître ceux des autres, on ne peut presque pas désigner le gagnant. **Sur les PV du test à l'aveugle, ce choix n'a pas fait mieux que le hasard.** Le modèle sert à reconnaître un prix mal placé, pas à trouver le gagnant.

### Les deux étapes réunies

Test de la structure en deux étapes, sans estimation, sur toutes les offres des lots avec concurrence (1340 offres, 123 AO).
Le prix des dossiers écartés étant inconnu, le modèle de prix ne peut pas être évalué sur eux.

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| Taux global | 0,50 | 0,366 | 0,105 | référence |
| Deux étapes | 0,54 (0,46 à 0,61) | 0,364 | 0,104 | +0,002 (-0,005 à +0,010) |
| Taux d'admission x étape 2 | 0,55 (0,48 à 0,62) | 0,362 | 0,104 | +0,004 (-0,004 à +0,013) |
| Modèle direct | 0,55 (0,48 à 0,62) | 0,362 | 0,104 | +0,004 (-0,003 à +0,011) |

Les deux étapes ne font pas mieux qu'un modèle direct. Elles sont gardées parce qu'elles séparent deux questions utiles : mon dossier passera-t-il, et mon prix gagnera-t-il ?

### Précision et rappel

Une offre est signalée quand sa probabilité dépasse la moyenne.

| But | Méthode | Offres signalées | Précision | Rappel | Précision au hasard |
|---|---|---|---|---|---|
| Étape 1 : repérer une offre écartée | Régression logistique | 44 % | 15 % | 45 % | 15 % |
| Étape 2 : repérer l'offre gagnante | Règle et prix, n inconnu | 40 % | 19 % | 56 % | 14 % |
| Étape 2 : repérer l'offre gagnante | 1 chance sur n | 30 % | 32 % | 69 % | 14 % |
| Étape 2 : repérer l'offre gagnante | Règle et prix, n juste | 30 % | 33 % | 73 % | 14 % |

## 4. Calibration

Une probabilité est bien calibrée si, parmi les offres annoncées à 20 %, environ 20 % gagnent.

![Calibration](figures/6_calibration.png)

Nombre d'offres inconnu :

| Annoncé | Observé | IC 95 % | Offres |
|---|---|---|---|
| 7,7 % | 8,4 % | 5 % à 12 % | 227 |
| 11,0 % | 16,8 % | 12 % à 24 % | 226 |
| 11,8 % | 5,3 % | 3 % à 11 % | 226 |
| 18,7 % | 20,4 % | 15 % à 27 % | 226 |
| 22,8 % | 18,1 % | 13 % à 26 % | 227 |

Nombre d'offres bien supposé :

| Annoncé | Observé | IC 95 % | Offres |
|---|---|---|---|
| 3,3 % | 1,7 % | 0 % à 3 % | 229 |
| 5,0 % | 4,9 % | 3 % à 7 % | 224 |
| 6,4 % | 6,6 % | 5 % à 8 % | 226 |
| 12,8 % | 14,6 % | 12 % à 17 % | 226 |
| 41,3 % | 41,0 % | 38 % à 44 % | 227 |

La correction logistique de l'étape 2 sert de calibration. À l'étape 1, la calibration de Platt a été testée et n'améliore pas le modèle.

## 5. Ce que le modèle dit du prix

![Courbes](figures/7_courbes_prix.png)

Lots observés par niveau de concurrence : 2 offres : 54, 3 ou 4 offres : 35, 5 à 9 offres : 31, 10 offres et plus : 36. Les courbes sont lissées ; leur détail n'est pas fiable.

### Exemples (marché de travaux inventé, estimation 1 000 000 DH)

| Prix proposé | Offres supposées | P(gagne) | Explication (points) | Confiance |
|---|---|---|---|---|
| 900 000 | inconnu | 9 % | prix proposé et concurrence habituelle de la catégorie -3,2 | faible |
| 900 000 | 2 | 62 % | concurrence supposée (2 offres) +36,7; prix à -10,0 % de l'estimation +22,4 | moyenne |
| 900 000 | 7 | 16 % | concurrence supposée (7 offres) +0,5; prix à -10,0 % de l'estimation +3,9 | moyenne |
| 1 000 000 | inconnu | 9 % | prix proposé et concurrence habituelle de la catégorie -2,7 | faible |
| 1 000 000 | 2 | 47 % | concurrence supposée (2 offres) +36,7; prix à +0,0 % de l'estimation +5,0 | moyenne |
| 1 000 000 | 7 | 14 % | concurrence supposée (7 offres) +0,5; prix à +0,0 % de l'estimation +2,0 | moyenne |
| 1 100 000 | inconnu | 5 % | prix proposé et concurrence habituelle de la catégorie -7,8 | faible |
| 1 100 000 | 2 | 37 % | concurrence supposée (2 offres) +36,7; prix à +10,0 % de l'estimation -6,7 | moyenne |
| 1 100 000 | 7 | 5 % | concurrence supposée (7 offres) +0,5; prix à +10,0 % de l'estimation -8,8 | moyenne |

Quand le nombre d'offres est donné, taux moyen + effet de la concurrence + effet du prix = P(gagne si admis).

### Prix gagnant estimé

La fiche technique demande un prix gagnant estimé. Méthode : on prend les prix gagnants de lots passés comparables (même nombre
d'offres s'il est supposé, sinon même catégorie), exprimés en écart à l'estimation. Le prix annoncé est la médiane ; la fourchette va
du premier au troisième quartile. Mesure sur 156 lots, avec les mêmes découpages par AO que plus haut :

| Méthode | Erreur moyenne (points) | Erreur médiane (points) | Gain (points, IC 95 %) | Prix gagnant dans la fourchette |
|---|---|---|---|---|
| Estimation (écart 0) | 4,2 | 1,7 | référence | - |
| Médiane de tous les lots | 4,2 | 1,7 | -0,02 (-0,05 à +0,01) | - |
| Médiane, même catégorie | 4,1 | 1,5 | +0,02 (-0,06 à +0,13) | 47 % |
| Médiane, même nombre d'offres | 4,2 | 1,6 | -0,02 (-0,06 à +0,02) | 47 % |

Conclusion : aucune méthode ne fait mieux, de façon prouvée, que l'estimation elle-même. Les prix gagnants se serrent autour de l'estimation, et l'écart de chaque lot dépend
surtout des prix des concurrents, inconnus avant l'ouverture. Le prix gagnant estimé donne donc un ordre de grandeur et une fourchette,
pas un prix à viser au dirham près.

## 6. Validation temporelle

Demandée par la fiche technique (section 10). Le modèle apprend sur les AO ouverts **avant le 2026-07-01**, et il est
testé sur ceux d'après (2026-07-31 au 2026-12-03). Un seul découpage : c'est moins stable que la validation croisée,
mais c'est la situation réelle, où l'on prédit le futur avec le passé.

**Étape 1** : apprentissage 120 AO (1284 offres), test 60 AO (575 offres).
Taux d'admission : 88 % avant, 79 % après.

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| Taux global | 0,50 | 0,536 | 0,170 | référence |
| Régression logistique | 0,52 (0,40 à 0,64) | 0,545 | 0,177 | -0,009 (-0,088 à +0,079) |
| Gradient boosting | 0,50 (0,38 à 0,62) | 0,623 | 0,214 | -0,087 (-0,231 à +0,064) |

**Étape 2** : apprentissage 76 AO (88 lots), test 44 AO (68 lots, 328 offres).
Taux de victoire : 11 % avant, 21 % après. Probabilité moyenne annoncée sur le test : 12 % si le nombre
d'offres est inconnu, 21 % s'il est bien supposé.

Nombre d'offres inconnu : le modèle de prix fait mieux que le taux moyen, et l'intervalle exclut zéro.

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| Taux global | 0,50 | 0,551 | 0,174 | référence |
| Règle et prix | 0,62 (0,53 à 0,70) | 0,527 | 0,168 | +0,024 (+0,002 à +0,048) |
| Gradient boosting | 0,62 (0,50 à 0,70) | 0,541 | 0,168 | +0,010 (-0,037 à +0,051) |

Nombre d'offres bien supposé : le modèle de prix fait mieux que « 1 chance sur n », et l'intervalle exclut zéro.

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| 1 chance sur n | 0,77 (0,73 à 0,79) | 0,428 | 0,136 | référence |
| Règle et prix, n juste | 0,81 (0,77 à 0,83) | 0,410 | 0,131 | +0,018 (+0,007 à +0,030) |
| Gradient boosting, n juste | 0,79 (0,73 à 0,83) | 0,427 | 0,137 | +0,001 (-0,039 à +0,036) |

Prix gagnant estimé : « Médiane, même catégorie » fait mieux que l'estimation seule, et l'intervalle exclut zéro.

| Méthode | Erreur moyenne (points) | Erreur médiane (points) | Gain (points, IC 95 %) | Prix gagnant dans la fourchette |
|---|---|---|---|---|
| Estimation (écart 0) | 4,5 | 1,6 | référence | - |
| Médiane de tous les lots | 4,5 | 1,6 | +0,00 (-0,02 à +0,03) | - |
| Médiane, même catégorie | 4,5 | 1,5 | +0,08 (+0,01 à +0,15) | 44 % |
| Médiane, même nombre d'offres | 4,5 | 1,5 | +0,02 (-0,03 à +0,07) | 49 % |

**Lecture**

- Les gains de prix gagnant se comptent en centièmes de point : ils ne changent rien en pratique.
- Le taux d'admission et le taux de victoire ne sont pas les mêmes avant et après la coupure : l'échantillon change d'une collecte à l'autre.
  Quand le nombre d'offres est inconnu, la probabilité annoncée (12 %) est loin du taux observé (21 %) : il faut
  donner un nombre d'offres supposé.
- Le résultat sans nombre d'offres diffère du [test à l'aveugle](test_aveugle_F.md), où le modèle n'apportait rien : les preuves sont
  donc partagées, et ce gain reste à confirmer sur de nouvelles collectes.

## 7. Variables de l'acheteur

La fiche technique propose des variables de l'acheteur. Testées ici, sans fuite de données :

- **type d'acheteur**, lu dans son nom : santé, collectivité, administration de l'État, établissement ou société publique (établissement ou société publique : 91, collectivité : 42, État : 32, santé : 15 AO) ;
- **historique de l'acheteur**, calculé seulement sur ses AO déjà jugés avant celui qu'on prédit : nombre d'AO, offres admises par
  lot, part des offres écartées. Seules 10 % des offres de l'étape 1 et 7 % de l'étape 2 ont un acheteur
  déjà vu : la plupart des acheteurs n'apparaissent qu'une fois dans les données.

À l'étape 2, « n habituel de l'acheteur » remplace le nombre d'offres inconnu par celui de ses AO passés, quand il en a.

**Étape 1, validation croisée** : la logistique avec l'acheteur : un peu mieux que le taux moyen (non prouvé).

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| Taux global | 0,50 | 0,422 | 0,126 | référence |
| Régression logistique | 0,51 (0,32 à 0,63) | 0,424 | 0,127 | -0,002 (-0,009 à +0,005) |
| Taux par type d'acheteur | 0,58 (0,46 à 0,67) | 0,417 | 0,125 | +0,005 (-0,015 à +0,023) |
| Logistique + acheteur | 0,58 (0,40 à 0,68) | 0,417 | 0,126 | +0,005 (-0,006 à +0,015) |

**Étape 2, nombre d'offres inconnu, validation croisée** : la logistique avec l'acheteur : pas mieux que le taux moyen ;
le n habituel : pas mieux que le taux moyen.

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| Taux global | 0,50 | 0,403 | 0,119 | référence |
| Règle et prix | 0,58 (0,52 à 0,64) | 0,396 | 0,118 | +0,007 (-0,005 à +0,019) |
| Règle et prix, n habituel de l'acheteur | 0,58 (0,52 à 0,64) | 0,404 | 0,122 | -0,001 (-0,023 à +0,016) |
| Logistique + acheteur | 0,57 (0,49 à 0,64) | 0,437 | 0,128 | -0,034 (-0,114 à +0,013) |

**Validation temporelle** (même coupure qu'en section 6), étape 1 :

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| Taux global | 0,50 | 0,536 | 0,170 | référence |
| Taux par type d'acheteur | 0,48 (0,34 à 0,59) | 0,601 | 0,178 | -0,065 (-0,148 à +0,023) |
| Logistique + acheteur | 0,45 (0,33 à 0,58) | 0,562 | 0,176 | -0,026 (-0,078 à +0,032) |

Étape 2, nombre d'offres inconnu :

| Méthode | AUC (IC 95 %) | Log-loss | Brier | Gain de log-loss (IC 95 %) |
|---|---|---|---|---|
| Taux global | 0,50 | 0,551 | 0,174 | référence |
| Règle et prix | 0,62 (0,53 à 0,70) | 0,527 | 0,168 | +0,024 (+0,002 à +0,048) |
| Règle et prix, n habituel de l'acheteur | 0,59 (0,50 à 0,68) | 0,538 | 0,172 | +0,012 (-0,022 à +0,043) |
| Logistique + acheteur | 0,59 (0,50 à 0,66) | 0,524 | 0,167 | +0,027 (-0,010 à +0,066) |

Conclusion : les variables de l'acheteur n'apportent pas de gain prouvé. Elles ne sont pas ajoutées au modèle livré. Il faudra les retester quand chaque acheteur aura plusieurs AO dans les données. L'API montre quand même les statistiques de l'acheteur
(`/stats/acheteur`), à côté de la probabilité.

## 8. Limites

- **Peu de données** : 120 AO à l'étape 2, donc de grands intervalles.
- **Plusieurs versions essayées sur les mêmes données** (règle seule, règle par catégorie, écart à l'estimation dans la régression, règle et 1/n, lissage). Les résultats de ce rapport peuvent donc être un peu optimistes ; ceux du [test à l'aveugle](test_aveugle_F.md) ne le sont pas, mais portent sur peu de lots.
- **Tous les acheteurs n'appliquent pas le prix de référence** : certains PV disent « moins-disant ». Le modèle ne le sait pas. L'utilisateur doit lire le règlement de consultation.
- **Hors du modèle** : études (attribuées à la note), marchés à prix identiques (tirage au sort), lots à un seul candidat.
- **Estimations** : relevées avec l'aide d'un assistant sur les fiches du portail, avec leur lien. Elles ont été recoupées avec 6 estimations déduites des PV (5 à quelques dirhams près, 1 à 20 000 DH près), mais pas relues une par une.
- **Lecture des PV** : 813 des 1132 offres de l'étape 2 viennent de scans et n'ont pas encore été relues par une personne (`data/processed/a_verifier.csv`).
- **Échantillon non représentatif** : la première collecte favorise les AO disputés, la deuxième couvre quelques semaines, la troisième prend les fins de mois d'avril à septembre 2026.
- **Seuils du décret** : lus dans `data/referentiels/decret_2_22_431.json`, à mettre à jour si le texte change.
- **Le décret a été lu dans sa version de 2023.** Aucune modification des articles 43 et 44 n'a été trouvée, mais l'article 23 n'a pas été vérifié dans la version consolidée.

## 9. Recommandations

1. **Refaire un test à l'aveugle** à chaque nouvelle collecte, avant de réentraîner.
2. **Continuer la collecte en pages web** du portail : elles contiennent l'estimation et se lisent sans OCR.
3. **Prévoir le nombre d'offres** (catégorie, acheteur, montant, région) : c'est l'information qui manque le plus.
4. **Enregistrer le critère d'attribution** du règlement de consultation, pour distinguer moins-disant et prix de référence.
5. Dans l'interface, montrer les **scénarios de concurrence**, la confiance et les limites, jamais un chiffre seul.
