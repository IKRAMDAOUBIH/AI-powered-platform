"""F.6 - Rédaction de reports/rapport_F.md à partir des mesures calculées par modele.py."""
import pandas as pd

import modele as m
import prediction
import regle
from nettoyage import tableau


def n(x, d=3) -> str:
    return "-" if pd.isna(x) else f"{x:.{d}f}".replace(".", ",")


def s(x, d=3) -> str:
    return f"{x:+.{d}f}".replace(".", ",")


def pc(x) -> str:
    return f"{100 * x:.0f} %"


def table_mesures(t: pd.DataFrame, reference: str) -> str:
    return tableau(pd.DataFrame(
        [[r.methode, n(r.auc, 2) + (f" ({n(r.auc_bas, 2)} à {n(r.auc_haut, 2)})" if pd.notna(r.auc_bas) else ""),
          n(r.log_loss), n(r.brier), "référence" if r.methode == reference else
          f"{s(r.gain_log_loss)} ({s(r.gain_bas)} à {s(r.gain_haut)})"] for r in t.itertuples()],
        columns=["Méthode", "AUC (IC 95 %)", "Log-loss", "Brier", "Gain de log-loss (IC 95 %)"]))


def verdict(mesures: pd.DataFrame, nom: str, repere: str) -> str:
    r = mesures.set_index("methode").loc[nom]
    if r.gain_bas > 0:
        return f"fait mieux que {repere}, et l'intervalle exclut zéro"
    if r.gain_log_loss > 0:
        return f"fait un peu mieux que {repere}, mais l'intervalle contient zéro : **gain non prouvé**"
    return f"**ne fait pas mieux** que {repere}"


def court(mesures: pd.DataFrame, nom: str, repere: str) -> str:
    r = mesures.set_index("methode").loc[nom]
    if r.gain_bas > 0:
        return f"mieux que {repere} (prouvé)"
    return f"un peu mieux que {repere} (non prouvé)" if r.gain_log_loss > 0 else f"pas mieux que {repere}"


def table_calibration(y, p, g) -> str:
    t = m.calibration(y, p)
    bas, haut = m.ic_classes(y, p, g)
    return tableau(pd.DataFrame([[n(100 * r.annonce, 1) + " %", n(100 * r.observe, 1) + " %", f"{pc(b)} à {pc(h)}", r.offres]
                                 for r, b, h in zip(t.itertuples(), bas, haut)],
                                columns=["Annoncé", "Observé", "IC 95 %", "Offres"]))


def table_gagnants(prix) -> str:
    lots, taille = prix["d"].id_lot.to_numpy(), prix["d"].groupby("id_lot").size()
    groupes = [("2 offres", taille == 2), ("3 ou 4", taille.between(3, 4)), ("5 et plus", taille >= 5), ("Tous", taille > 0)]
    lignes = []
    for nom, p in (("Hasard", prix["avec"]["1 chance sur n"]), ("Règle et prix, n juste", prix["avec"]["Règle et prix, n juste"]),
                   ("Le moins-disant gagne *", prix["avec"]["Le moins-disant gagne *"])):
        b = m.bon_gagnant(lots, prix["y"], p)
        lignes.append([nom, *(pc(b[masque].mean()) for _, masque in groupes)])
    return tableau(pd.DataFrame(lignes, columns=["Méthode", *(f"{k} ({int(q.sum())} lots)" for k, q in groupes)]))


def table_seuils(e1, prix) -> str:
    lignes = [["Étape 1 : repérer une offre écartée", "Régression logistique",
               *m.seuil(e1["y"], e1["sorties"]["Régression logistique"], 0), 1 - e1["y"].mean()]]
    for nom, p in (("Règle et prix, n inconnu", prix["sans"]["Règle et prix"]), ("1 chance sur n", prix["avec"]["1 chance sur n"]),
                   ("Règle et prix, n juste", prix["avec"]["Règle et prix, n juste"])):
        lignes.append(["Étape 2 : repérer l'offre gagnante", nom, *m.seuil(prix["y"], p), prix["y"].mean()])
    return tableau(pd.DataFrame([[a, b, *(pc(v) for v in r)] for a, b, *r in lignes],
                                columns=["But", "Méthode", "Offres signalées", "Précision", "Rappel", "Précision au hasard"]))


def table_prix_gagnant(t: pd.DataFrame) -> str:
    return tableau(pd.DataFrame(
        [[r.methode, n(100 * r.erreur_moyenne, 1), n(100 * r.erreur_mediane, 1),
          "référence" if r.methode == m.PRIX_GAGNANT[0] else f"{s(100 * r.gain, 2)} ({s(100 * r.gain_bas, 2)} à {s(100 * r.gain_haut, 2)})",
          "-" if pd.isna(r.dans_fourchette) else pc(r.dans_fourchette)] for r in t.itertuples()],
        columns=["Méthode", "Erreur moyenne (points)", "Erreur médiane (points)", "Gain (points, IC 95 %)", "Prix gagnant dans la fourchette"]))


def verdict_prix(t: pd.DataFrame) -> str:
    r = t.set_index("methode").drop(m.PRIX_GAGNANT[0])
    if (r.gain_bas > 0).any():
        return f"« {r.gain_bas.idxmax()} » fait mieux que l'estimation seule, et l'intervalle exclut zéro"
    return "aucune méthode ne fait mieux, de façon prouvée, que l'estimation elle-même"


def section_temporelle(t) -> str:
    if t is None:
        return "Non calculée."
    e1, e2 = t["etape1"], t["etape2"]
    return f"""Demandée par la fiche technique (section 10). Le modèle apprend sur les AO ouverts **avant le {t['coupure']}**, et il est
testé sur ceux d'après ({e2['periode_test'][0]} au {e2['periode_test'][1]}). Un seul découpage : c'est moins stable que la validation croisée,
mais c'est la situation réelle, où l'on prédit le futur avec le passé.

**Étape 1** : apprentissage {e1['ao'][0]} AO ({e1['offres'][0]} offres), test {e1['ao'][1]} AO ({e1['offres'][1]} offres).
Taux d'admission : {pc(e1['taux'][0])} avant, {pc(e1['taux'][1])} après.

{table_mesures(e1['mesures'], 'Taux global')}

**Étape 2** : apprentissage {e2['ao'][0]} AO ({e2['lots'][0]} lots), test {e2['ao'][1]} AO ({e2['lots'][1]} lots, {e2['offres'][1]} offres).
Taux de victoire : {pc(e2['taux'][0])} avant, {pc(e2['taux'][1])} après. Probabilité moyenne annoncée sur le test : {pc(e2['annonce'][0])} si le nombre
d'offres est inconnu, {pc(e2['annonce'][1])} s'il est bien supposé.

Nombre d'offres inconnu : le modèle de prix {verdict(e2['sans'], 'Règle et prix', 'le taux moyen')}.

{table_mesures(e2['sans'], 'Taux global')}

Nombre d'offres bien supposé : le modèle de prix {verdict(e2['avec'], 'Règle et prix, n juste', '« 1 chance sur n »')}.

{table_mesures(e2['avec'], '1 chance sur n')}

Prix gagnant estimé : {verdict_prix(e2['prix_gagnant'])}.

{table_prix_gagnant(e2['prix_gagnant'])}

**Lecture**

- Les gains de prix gagnant se comptent en centièmes de point : ils ne changent rien en pratique.
- Le taux d'admission et le taux de victoire ne sont pas les mêmes avant et après la coupure : l'échantillon change d'une collecte à l'autre.
  Quand le nombre d'offres est inconnu, la probabilité annoncée ({pc(e2['annonce'][0])}) est loin du taux observé ({pc(e2['taux'][1])}) : il faut
  donner un nombre d'offres supposé.
- Le résultat sans nombre d'offres diffère du [test à l'aveugle](test_aveugle_F.md), où le modèle n'apportait rien : les preuves sont
  donc partagées, et ce gain reste à confirmer sur de nouvelles collectes."""


def section_acheteur(a) -> str:
    if a is None:
        return "Non calculée."
    libelles = {"etablissement": "établissement ou société publique", "collectivite": "collectivité", "etat": "État", "sante": "santé"}
    types = ", ".join(f"{libelles[k]} : {v}" for k, v in a["types"].items())
    e1, e2, t = a["etape1"], a["etape2"], a["temporel"]
    noms = ["Taux par type d'acheteur", "Logistique + acheteur", "Règle et prix, n habituel de l'acheteur"]
    prouve = [r.methode for tab in (e1, e2) for r in tab.itertuples() if r.methode in noms and r.gain_bas > 0]
    conclusion = (f"gain prouvé en validation croisée pour : {', '.join(prouve)}. À confirmer avant de l'ajouter au modèle livré"
                  if prouve else "les variables de l'acheteur n'apportent pas de gain prouvé. Elles ne sont pas ajoutées au modèle livré")
    return f"""La fiche technique propose des variables de l'acheteur. Testées ici, sans fuite de données :

- **type d'acheteur**, lu dans son nom : santé, collectivité, administration de l'État, établissement ou société publique ({types} AO) ;
- **historique de l'acheteur**, calculé seulement sur ses AO déjà jugés avant celui qu'on prédit : nombre d'AO, offres admises par
  lot, part des offres écartées. Seules {pc(a['connus'][0])} des offres de l'étape 1 et {pc(a['connus'][1])} de l'étape 2 ont un acheteur
  déjà vu : la plupart des acheteurs n'apparaissent qu'une fois dans les données.

À l'étape 2, « n habituel de l'acheteur » remplace le nombre d'offres inconnu par celui de ses AO passés, quand il en a.

**Étape 1, validation croisée** : la logistique avec l'acheteur : {court(e1, 'Logistique + acheteur', 'le taux moyen')}.

{table_mesures(e1, 'Taux global')}

**Étape 2, nombre d'offres inconnu, validation croisée** : la logistique avec l'acheteur : {court(e2, 'Logistique + acheteur', 'le taux moyen')} ;
le n habituel : {court(e2, "Règle et prix, n habituel de l'acheteur", 'le taux moyen')}.

{table_mesures(e2, 'Taux global')}

**Validation temporelle** (même coupure qu'en section 6), étape 1 :

{table_mesures(t['etape1'], 'Taux global')}

Étape 2, nombre d'offres inconnu :

{table_mesures(t['etape2'], 'Taux global')}

Conclusion : {conclusion}. Il faudra les retester quand chaque acheteur aura plusieurs AO dans les données. L'API montre quand même les statistiques de l'acheteur
(`/stats/acheteur`), à côté de la probabilité."""


def table_exemples(fiche) -> str:
    lignes = []
    for prix_propose in (900_000, 1_000_000, 1_100_000):
        for nb in (None, 2, 7):
            r = prediction.predire("travaux", prix_propose, estimation=1_000_000, nb_offres=nb, fiche=fiche)
            lignes.append([f"{prix_propose:,}".replace(",", " "), nb or "inconnu", pc(r["probabilite_gagne"]),
                           "; ".join(f"{f['facteur']} {s(f['effet_points'], 1)}" for f in r["explication"]), r["confiance"]])
    return tableau(pd.DataFrame(lignes, columns=["Prix proposé", "Offres supposées", "P(gagne)", "Explication (points)", "Confiance"]))


def rediger(jeu, e1, prix, combine, fiche, temporel=None, acheteur=None) -> str:
    log, deploye = "Régression logistique", "Taux d'admission x étape 2"
    d, sans, avec = prix["d"], prix["mesures_sans"], prix["mesures_avec"]
    juste = avec.set_index("methode").loc["Règle et prix, n juste"]
    tailles = d.drop_duplicates("id_lot").n
    par_classe = pd.Series(regle.classe_n(tailles)).value_counts().sort_index()
    non_relues = int(jeu[jeu.index.isin(d.index)].a_verifier.sum())
    pg = prix["prix_gagnant"].set_index("methode")
    erreur = pg.erreur_moyenne[m.PRIX_GAGNANT[0]]
    gb = (f"étape 1 : {court(e1['mesures'], 'Gradient boosting', 'le taux moyen')} ; étape 2 sans le nombre d'offres : "
          f"{court(sans, 'Gradient boosting', 'le taux moyen')} ; avec ce nombre : {court(avec, 'Gradient boosting, n juste', '1 chance sur n')}, "
          f"comme le modèle de prix")
    if temporel is not None:
        t2 = temporel["etape2"]
        gb += (f". En validation temporelle : {court(t2['sans'], 'Gradient boosting', 'le taux moyen')} sans le nombre d'offres, "
               f"{court(t2['avec'], 'Gradient boosting, n juste', '1 chance sur n')} avec")
    c1 = ("Le modèle livré utilise donc le taux d'admission moyen" if not fiche["etapes"]["admis"]["utiliser_modele"]
          else "Le modèle livré l'utilise")
    return f"""# Rapport F : probabilité de gagner un appel d'offres (F.5 et F.6)

Généré par `src/modele.py` ; ne pas modifier à la main.

## 1. À retenir

- **Volume** : {jeu.id_ao.nunique()} appels d'offres (AO), {len(jeu)} offres, du {fiche['periode'][0]} au {fiche['periode'][1]}. Étape 1 : {len(e1['y'])} offres de {e1['d'].id_ao.nunique()} AO. Étape 2 : {len(d)} offres, {d.id_lot.nunique()} lots, {d.id_ao.nunique()} AO dont l'estimation est connue.
- **La règle légale explique presque tout, après coup** : le prix de référence du décret 2-22-431 désigne le vrai gagnant dans la grande majorité des lots ([analyses F.3 et F.4](analyses_F3_F4.md)). Mais il faut pour cela les prix des concurrents, inconnus quand on répond.
- **P(admis)** : la régression logistique {verdict(e1['mesures'], log, "le taux moyen")}. {c1} ({pc(e1['y'].mean())}).
- **P(gagne si admis), nombre d'offres inconnu** : le modèle {verdict(sans, 'Règle et prix', 'le taux moyen')}.
- **P(gagne si admis), nombre d'offres bien supposé** : le modèle {verdict(avec, 'Règle et prix, n juste', '« 1 chance sur n »')}. Le gain est petit ({s(juste.gain_log_loss)} de log-loss).
- **Si l'hypothèse sur le nombre d'offres est fausse du simple au double**, la probabilité devient nettement moins bonne (section 3).
- **Test à l'aveugle** : une version figée du modèle a prédit 45 AO collectés après elle ([détail](test_aveugle_F.md)). La règle du décret y est confirmée, ainsi que le gain du modèle quand le nombre d'offres est bien supposé. Le modèle ne sait en revanche pas désigner le gagnant d'un lot, et il n'apporte rien quand le nombre d'offres est inconnu. Ces 45 AO ont ensuite été ajoutés à l'apprentissage du modèle décrit ici.
- **Prix gagnant estimé** : le prix gagnant est en moyenne à {n(100 * erreur, 1)} points de l'estimation ; {verdict_prix(prix['prix_gagnant'])} (section 5).
- **Gradient boosting** (proposé par la fiche technique) : {gb}. Il n'apporte rien de plus que le modèle de prix, qui reste le modèle livré : il est plus simple à expliquer.
- **Validation temporelle** (apprentissage sur le passé, test sur la suite, section 6) : {"non calculée" if temporel is None else
  f"modèle de prix {court(temporel['etape2']['sans'], 'Règle et prix', 'le taux moyen')} sans le nombre d'offres, "
  f"{court(temporel['etape2']['avec'], 'Règle et prix, n juste', '1 chance sur n')} avec"}.
- **Variables de l'acheteur** (type d'acheteur, historique) : {"non testées" if acheteur is None else
  f"voir la section 7 ; seules {pc(acheteur['connus'][1])} des offres de l'étape 2 ont un acheteur déjà vu"}.
- **Usage** : comparer des scénarios (prix, concurrence) et donner un ordre de grandeur. Ne pas décider de répondre ou non sur ce seul chiffre.

## 2. Méthode

1. **Étape 1, P(admis)** : toutes les offres dont le sort administratif et technique est connu.
2. **Étape 2, P(gagne si admis)** : lots attribués au prix, au moins 2 offres, estimation connue.
   - On calcule l'écart entre le prix proposé et l'estimation de l'avis.
   - On place ce prix dans des **lots passés de taille comparable**, à la place de chaque concurrent à tour de rôle, et on applique la règle du décret (articles 43 et 44). La part de lots gagnés donne les chances.
   - Une régression logistique à deux variables (ces chances, et 1/n) corrige le résultat.
   - Si le nombre d'offres n'est pas donné, on fait la moyenne sur les tailles de lots déjà vues dans la catégorie.
3. **P(gagne)** = P(admis) x P(gagne si admis).
4. **Validation** : `GroupKFold` à {m.PLIS} plis par AO, répétée sur {m.REPETITIONS} découpages. Un AO n'est jamais à la fois dans l'apprentissage et dans le test.
5. **Comparaison** : un gradient boosting peu profond (150 arbres de profondeur 2, réglages fixés à l'avance) reçoit les mêmes
   informations : nature du marché, montant, historique de l'entreprise, écart à l'estimation, et le nombre d'offres s'il est supposé.
6. **Validation temporelle** : apprentissage sur le passé, test sur la suite (section 6).
7. **Intervalles à 95 %** : {m.TIRAGES} tirages d'AO entiers. Ils ne comptent pas tout l'aléa du réapprentissage : la vraie incertitude est un peu plus large.

**Fuites évitées**

- Les prix des concurrents de l'AO à prédire ne sont jamais lus. Seuls servent les prix de lots passés, d'autres AO. Des tests le vérifient.
- L'estimation est connue avant l'ouverture : l'avis doit la publier (article 23 du décret). Chaque estimation relevée sur le portail a une date de mise en ligne antérieure à l'ouverture des plis.
- Le montant est exclu de l'étape 1 : les PV ne donnent presque jamais le prix d'un dossier écarté, donc son absence révélerait le résultat.
- L'historique d'une entreprise ne compte que les AO dont le résultat était déjà publié.
- **Le nombre d'offres n'est connu qu'à l'ouverture.** Les mesures « n juste » supposent une hypothèse exacte : c'est le meilleur cas.

## 3. Résultats

Lecture : AUC 0,5 = hasard, 1 = parfait. Log-loss et Brier : plus c'est bas, mieux c'est. Gain positif = mieux que la référence.
Les lignes avec * utilisent les prix des concurrents : ce sont des repères après coup.

### Étape 1 : P(admis), taux moyen {pc(e1['y'].mean())}

{table_mesures(e1['mesures'], 'Taux global')}

### Étape 2, nombre d'offres inconnu : taux moyen {pc(prix['y'].mean())}

{table_mesures(sans, 'Taux global')}

### Étape 2, avec un nombre d'offres supposé

La référence est ici « 1 chance sur n », avec le vrai n. Les lignes « n deux fois trop grand » et « trop petit » montrent l'effet d'une mauvaise hypothèse.

{table_mesures(avec, '1 chance sur n')}

L'AUC élevée vient surtout du nombre d'offres : la référence l'atteint déjà presque seule. L'apport du prix se lit dans la dernière colonne et dans le tableau suivant.

**L'offre la mieux notée du lot est-elle la gagnante ?**

{table_gagnants(prix)}

Avec 2 offres, le modèle apprend surtout que la moins chère gagne souvent. Avec 5 offres et plus, les prix se serrent autour de l'estimation : sans connaître ceux des autres, on ne peut presque pas désigner le gagnant. **Sur les PV du test à l'aveugle, ce choix n'a pas fait mieux que le hasard.** Le modèle sert à reconnaître un prix mal placé, pas à trouver le gagnant.

### Les deux étapes réunies

Test de la structure en deux étapes, sans estimation, sur toutes les offres des lots avec concurrence ({len(combine['y'])} offres, {combine['d'].id_ao.nunique()} AO).
Le prix des dossiers écartés étant inconnu, le modèle de prix ne peut pas être évalué sur eux.

{table_mesures(combine['mesures'], 'Taux global')}

Les deux étapes ne font pas mieux qu'un modèle direct. Elles sont gardées parce qu'elles séparent deux questions utiles : mon dossier passera-t-il, et mon prix gagnera-t-il ?

### Précision et rappel

Une offre est signalée quand sa probabilité dépasse la moyenne.

{table_seuils(e1, prix)}

## 4. Calibration

Une probabilité est bien calibrée si, parmi les offres annoncées à 20 %, environ 20 % gagnent.

![Calibration](figures/6_calibration.png)

Nombre d'offres inconnu :

{table_calibration(prix['y'], prix['sans']['Règle et prix'], prix['g'])}

Nombre d'offres bien supposé :

{table_calibration(prix['y'], prix['avec']['Règle et prix, n juste'], prix['g'])}

La correction logistique de l'étape 2 sert de calibration. À l'étape 1, la calibration de Platt a été testée et n'améliore pas le modèle.

## 5. Ce que le modèle dit du prix

![Courbes](figures/7_courbes_prix.png)

Lots observés par niveau de concurrence : {', '.join(f"{regle.NOMS_N[k]} : {v}" for k, v in par_classe.items())}. Les courbes sont lissées ; leur détail n'est pas fiable.

### Exemples (marché de travaux inventé, estimation 1 000 000 DH)

{table_exemples(fiche)}

Quand le nombre d'offres est donné, taux moyen + effet de la concurrence + effet du prix = P(gagne si admis).

### Prix gagnant estimé

La fiche technique demande un prix gagnant estimé. Méthode : on prend les prix gagnants de lots passés comparables (même nombre
d'offres s'il est supposé, sinon même catégorie), exprimés en écart à l'estimation. Le prix annoncé est la médiane ; la fourchette va
du premier au troisième quartile. Mesure sur {prix['lots_prix_gagnant']} lots, avec les mêmes découpages par AO que plus haut :

{table_prix_gagnant(prix['prix_gagnant'])}

Conclusion : {verdict_prix(prix['prix_gagnant'])}. Les prix gagnants se serrent autour de l'estimation, et l'écart de chaque lot dépend
surtout des prix des concurrents, inconnus avant l'ouverture. Le prix gagnant estimé donne donc un ordre de grandeur et une fourchette,
pas un prix à viser au dirham près.

## 6. Validation temporelle

{section_temporelle(temporel)}

## 7. Variables de l'acheteur

{section_acheteur(acheteur)}

## 8. Limites

- **Peu de données** : {d.id_ao.nunique()} AO à l'étape 2, donc de grands intervalles.
- **Plusieurs versions essayées sur les mêmes données** (règle seule, règle par catégorie, écart à l'estimation dans la régression, règle et 1/n, lissage). Les résultats de ce rapport peuvent donc être un peu optimistes ; ceux du [test à l'aveugle](test_aveugle_F.md) ne le sont pas, mais portent sur peu de lots.
- **Tous les acheteurs n'appliquent pas le prix de référence** : certains PV disent « moins-disant ». Le modèle ne le sait pas. L'utilisateur doit lire le règlement de consultation.
- **Hors du modèle** : études (attribuées à la note), marchés à prix identiques (tirage au sort), lots à un seul candidat.
- **Estimations** : relevées avec l'aide d'un assistant sur les fiches du portail, avec leur lien. Elles ont été recoupées avec 6 estimations déduites des PV (5 à quelques dirhams près, 1 à 20 000 DH près), mais pas relues une par une.
- **Lecture des PV** : {non_relues} des {len(d)} offres de l'étape 2 viennent de scans et n'ont pas encore été relues par une personne (`data/processed/a_verifier.csv`).
- **Échantillon non représentatif** : la première collecte favorise les AO disputés, la deuxième couvre quelques semaines, la troisième prend les fins de mois d'avril à septembre 2026.
- **Seuils du décret** : lus dans `data/referentiels/decret_2_22_431.json`, à mettre à jour si le texte change.
- **Le décret a été lu dans sa version de 2023.** Aucune modification des articles 43 et 44 n'a été trouvée, mais l'article 23 n'a pas été vérifié dans la version consolidée.

## 9. Recommandations

1. **Refaire un test à l'aveugle** à chaque nouvelle collecte, avant de réentraîner.
2. **Continuer la collecte en pages web** du portail : elles contiennent l'estimation et se lisent sans OCR.
3. **Prévoir le nombre d'offres** (catégorie, acheteur, montant, région) : c'est l'information qui manque le plus.
4. **Enregistrer le critère d'attribution** du règlement de consultation, pour distinguer moins-disant et prix de référence.
5. Dans l'interface, montrer les **scénarios de concurrence**, la confiance et les limites, jamais un chiffre seul.
"""
