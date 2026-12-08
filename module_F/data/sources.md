# Sources des données (F.1)

État au 04/12/2026. Les volumes ci-dessous sont petits : ils servent à construire et tester la méthode,
pas à tirer des conclusions générales sur les marchés publics marocains.

## 1. Origine

| Source | Contenu | Volume | Usage |
|---|---|---|---|
| `raw/pv/` | extraits de PV du portail marchespublics.gov.ma (PDF) | lot 1 : 36 appels d'offres, 208 lots ; lot 2 : 99 appels d'offres, 111 lots | analyses et modèle |
| `raw/resultats_definitifs/` | résultats définitifs (PDF) | 8, dont 5 recoupent un PV | contrôle |
| `raw/index_PV_examines.csv` | liste des PV examinés, publiés le 03/12/2026 | 50 | mesure du biais de sélection |
| `raw/index_PV_lot2_travaux_services.csv` | liste des 100 PV du lot 2 (50 travaux, 50 services) | suivi de la collecte |
| `raw/pv_html/` | extraits de PV enregistrés en page web depuis le portail le 04/12/2026 (contacts retirés) | lot 3 : 50 appels d'offres, 77 lots | analyses et modèle |
| `raw/estimations/` | estimations TTC relevées sur les fiches du portail, avec lien et date de mise en ligne | 105 lots de 78 appels d'offres ; 3 non trouvés | modèle de prix |
| `raw/index_PV_lot3_html.csv`, `raw/PV_ecartes_lot3.csv` | index des 50 PV (avec estimations par lot) et liste des 66 consultations écartées, avec la raison | 50 et 66 | suivi de la collecte, estimations des AO à plusieurs lots |
| `raw/bons_commande/` | résultats de bons de commande | 1 800 lignes (25/11 au 03/12/2026) | analyse des acheteurs et des prix seulement |
| `raw/agreges/` | agrégats Tenderly | 2 versions | contexte seulement |

`raw/manifeste.csv` donne pour chaque fichier le nom d'origine, la provenance et l'empreinte SHA-256.
Les PDF viennent des archives fournies par l'équipe. Aucun téléchargement automatique du portail n'a été fait :
le portail a refusé l'accès automatisé, la collecte s'est donc arrêtée là.
Les 100 PV du lot 2 viennent de l'archive `PV_lot2_travaux_services_2026-12-03.zip` fournie par l'équipe.
Cinq PV livrés en ZIP et un en TIF ont été convertis en PDF ; deux PV sont en Word (`.doc`, `.docx`).

À confirmer : la source et la date exactes de `agreges/version_zip_donnee`. Ses totaux diffèrent de ceux de la
version Hugging Face (https://huggingface.co/datasets/tenderly-ma/morocco-public-procurement, CC BY 4.0, mise à jour du 03/10/2026 ; 160 916 contre 123 493 appels d'offres) : **ne pas mélanger les deux versions**.

## 2. Période et filtres

- Lot 1 : ouverture des plis du 09/06/2026 au 23/11/2026 (quand elle est connue), achèvement du 12/11/2026 au 03/12/2026.
- Lot 2 : ouverture surtout de janvier à avril 2026 (un PV de février 2025), achèvement jusqu'au 13/04/2026.
- Lot 2 : la page de résultats n° 120 de chaque catégorie, prise en entier, sans trier selon le résultat. Le PV SERV_13 est
  une copie de SERV_12 : il n'est compté qu'une fois.
- Lot 3 : ouverture d'avril à septembre 2026, 5 fournitures, 1 ou 2 services et travaux par mois, pris dans l'ordre de la liste à partir du
  dernier jour du mois. Écartées : 39 sans PV publié, 24 fournitures médicales, 3 PV vides. Deux marchés médicaux (FOUR_13, FOUR_15) sont
  passés à travers le filtre et ont été gardés : les retirer après coup aurait été un choix sur les données.
- Lot 1 : 20 des 36 PV ont été choisis parce qu'ils avaient au moins 3 concurrents.
- Non importés volontairement : décisions d'exclusion, devis et bons de commande contenant RIB, téléphones ou e-mails,
  et données simulées.

## 3. Méthode

PV en page web (`raw/pv_html/`) : `src/lire_pv_html.py` lit directement les tables de la page, sans OCR ni saisie ; `a_verifier` vaut 0.
Il s'arrête sur tout cas imprévu. Les services dont l'objet parle d'étude sont classés `note` (article 43 du décret). Estimations : `construire_tables.py` les ajoute sans jamais
remplacer celle d'un PV, et refuse une estimation mise en ligne après l'ouverture des plis. Relevés faits sur le portail :
la colonne `remarque` signale les dates qui ne concordent pas.

PV en PDF :

1. `src/transcription.py` extrait le texte des PDF, par OCR français si la page est scannée.
2. Les valeurs sont lues sur l'image des pages, puis saisies dans `processed/saisie_pv.txt` (lot 1) et `processed/saisie_pv_lot2.txt` (lot 2).
3. `src/construire_tables.py` contrôle la saisie (un seul gagnant par lot, gagnant avec prix, minimum inférieur au
   maximum, tous les PV saisis) et produit les tables.
4. Chaque montant est recherché dans le texte OCR. S'il n'y est pas, il passe en priorité haute dans `a_verifier.csv`.

La lecture a été faite par l'assistant IA. **Elle reste à valider par une personne** : `a_verifier` vaut 1 tant que
la ligne n'a pas été relue.

### Relire

Ouvrir `processed/a_verifier.csv` et comparer au PDF de `fichier_source`.
Mettre `oui` dans `verifie` si la ligne est juste ; sinon écrire le bon montant dans `montant_corrige`.
Fermer Excel et relancer `construire_tables.py` : la relecture est conservée et appliquée.
Une erreur de nom, de statut ou de date se corrige dans le fichier de saisie du lot concerné.

## 4. Dictionnaire des colonnes

Fichiers CSV en UTF-8, séparateur `;`, décimales avec un point, dates AAAA-MM-JJ. Une case vide signifie « absent du document ».

### `appels_offres_lots.csv` : une ligne par lot

| Colonne | Sens |
|---|---|
| `id_lot`, `id_ao` | identifiants internes ; `id_ao` est le nom du PDF et sert à grouper la validation croisée |
| `reference`, `acheteur`, `objet`, `categorie`, `lieu` | tels que publiés, `objet` parfois abrégé ; catégorie : travaux, fournitures, services |
| `procedure` | AOO ouvert, AOOI ouvert international, AOOS ouvert simplifié, CA consultation architecturale, NEGOCIE marché négocié |
| `lot`, `nb_lots` | numéro du lot et nombre de lots de l'appel d'offres |
| `date_publication`, `date_limite_remise`, `date_ouverture`, `date_achevement` | dates du PV |
| `nb_deposants`, `nb_ecartes`, `nb_admis`, `nb_avec_prix` | comptés **par lot** dans la table des offres ; vides sans PV |
| `nb_deposants_minimum` | 1 si des concurrents visent des lots non indiqués : les comptes du lot sont alors des minimums |
| `statut` | attribue, infructueux, annule, non_precise |
| `attributaire`, `montant_retenu`, `base_montant_retenu` | gagnant, montant, TTC / HT / non_precise |
| `type_montant` | total, annuel, maximum marché-cadre, fourniture avec maintenance à part, taux d'honoraires en %, redevance |
| `classement` | prix ; note (note technique) ; prix_identiques (départage sans lien avec le prix) ; redevance (le plus haut gagne) |
| `collecte` | lot1 ou lot2, pour mesurer le biais de sélection |
| `estimation_administration` | estimation publiée par l'acheteur |
| `estimation_source` | `pv` (écrite dans le PV) ou `portail` (fiche de la consultation, toujours TTC) |
| `estimation_deduite` | estimation **calculée** : 2 × prix de référence − moyenne des offres admises ; deux valeurs viennent d'indications du PV ; jamais mélangée à l'estimation publiée |
| `prix_reference` | prix de référence du PV : **ce n'est pas l'estimation** |
| `critere_attribution`, `motif_statut` | critère annoncé ; motif d'un lot infructueux |
| `source`, `fichier_source` | `pv` ou `resultats_definitifs` (gagnant connu, perdants inconnus) |
| `doute`, `a_verifier` | problème repéré ; 1 = non relu par une personne |

### `offres_soumissionnaires.csv` : une ligne par entreprise et par lot

| Colonne | Sens |
|---|---|
| `id_lot`, `id_ao`, `lot` | lien avec la table des lots ; `lot` = `?` si le PV ne dit pas quel lot était visé |
| `entreprise` | nom du PV ; seules quelques variantes évidentes ont été unifiées, le reste est prévu en F.2 |
| `montant_avant`, `montant_apres` | avant et après rectification ; maximum pour un marché-cadre |
| `montant_min_avant`, `montant_min_apres` | montant minimum d'un marché-cadre |
| `montant_annexe` | maintenance annuelle (appel d'offres 11/AOO/DPP/DG/ANP/2026) |
| `base` | TTC, HT ou non_precise |
| `statut` | retenu, admis_non_retenu, ecarte_admin, ecarte_technique, ecarte_financier, non_precise |
| `motif`, `gagnant` | motif s'il est donné ; 1 = attributaire du lot |
| `doute`, `a_verifier` | comme ci-dessus |

## 5. Limites

- **Volume encore limité** : 185 appels d'offres, 396 lots. Les comparaisons de prix portent sur 159 lots de 123 appels d'offres. La consigne visait 300 PV.
- **Lots non indépendants** : quelques appels d'offres médicaux représentent plus de la moitié des lots du lot 1.
  La vraie taille de l'échantillon est le nombre d'appels d'offres.
- **Peu de vraie concurrence** : 121 des 297 lots attribués n'ont qu'une offre avec prix.
- **Deux collectes différentes** : le lot 1 favorise les PV avec plusieurs concurrents et les fournitures ; le lot 2 ne contient que
  des travaux et des services, publiés sur quelques jours. Comparer les deux périodes revient aussi à comparer les catégories.
- **Estimation** : connue pour 136 appels d'offres : 78 relevés à part sur le portail, les autres avec le PV. Elle manque pour la plupart des lots sans concurrence,
  qui ne servent pas à l'étape 2.
- **Historique mince** : 230 entreprises sur 1303 apparaissent dans au moins deux appels d'offres.
- **Bons de commande** : le gagnant est connu mais pas les perdants ; inutilisables pour le modèle de victoire.

## 6. Anomalies des documents

- **29/AOO/DPJR/ANP/2026** : offre de 424 122,41 TTC, mais montant retenu de 1 867 712,09 HT. Ne pas utiliser ce montant sans explication.
- **51/2026/AOOI/CHM6M, lot 25** : minimum écrit « 1 512 00,00 » ; 1 512 000,00 retenu par déduction.
- **102/2026** : 4 entreprises admises au dossier administratif disparaissent ensuite du PV.
- **PX3128911, lots 1 et 2** : aucun attributaire ni mention « infructueux » : statut `non_precise`.
- **01/2026/SAPP/GSTSM** : bord droit du PDF coupé, listes de lots incomplètes.
- **128/2026/CL, lots 7 et 8** : infructueux ; le motif (plafond de 3 lots par gagnant) est une déduction.
- **06/2026/ORH/SEQ/CD** : « 39/10/2026 » dans le PV ; 29/10/2026 pris dans le résultat définitif.
- **Dates incohérentes** : 132/2026 et 41/DGPC/2026 (publication, laissée vide), 07/2026/DAGI (achèvement après la signature).
- **17/2026/1909** : le PV nomme ASIMATCO comme retenu, mais le montant et le classement sont ceux d'ENREG BT, saisi comme gagnant.
- **02/2025/BTCM** : deux montants très changés par la vérification (JANBAR, ATMANI FORAGE) ; la moyenne des montants rectifiés redonne bien le prix de référence publié.
- **37/2026/ADHA** : la première table reprend le montant d'un autre appel d'offres ; 146 374,80 retenu.
- **07, 08 et 09/2025/DGSN** : une entreprise par PV dépose un pli puis disparaît ; considérée comme écartée au stade administratif.
- **3/BG/2026 (Chichaoua)** : le PV porte le numéro 02/BG/2026.
- **Années mal écrites** (2025 au lieu de 2026) : 01/2026/PT, 118/2025/MEF, 10/2025/DGSN.
- **Index des 50 PV** : certains nombres de concurrents étaient faux (49/DGPC : 18 et non 20 ; 05/DAGI : 15 et non 16 ; 06/DAGI : 22 et non 15). Les tables utilisent les PV.
- **Index du lot 2** : plusieurs nombres de concurrents sont trop bas (01/2026/DRDE/LAAYOUNE : 66 et non 10). Même règle.

## 7. Jeu nettoyé (F.2)

`src/nettoyage.py` produit `processed/jeu_propre.csv` : une ligne par entreprise et par lot, avec les colonnes de F.1
inchangées (`statut` devient `statut_offre`, `doute` devient `doute_offre`) et les colonnes ci-dessous.
Les chiffres sont dans [reports/qualite_F2.md](../reports/qualite_F2.md).

| Colonne | Sens |
|---|---|
| `entreprise_unifiee` | nom sans accents, ponctuation ni forme juridique ; membres d'un groupement séparés par ` + ` |
| `acheteur_unifie`, `region` | nom d'acheteur normalisé ; région déduite de `lieu` par `referentiels/regions.csv` |
| `estimation_comparable` | estimation ramenée en HT (20 %) si elle vient du portail et que les offres sont HT |
| `classement` | passe à `note` quand le critère du PV parle d'une note (études, article 43 du décret) |
| `groupement`, `medical`, `deposant_unique` | 1 si oui |
| `date_reference`, `date_reference_origine` | ouverture des plis, sinon date limite, sinon achèvement |
| `montant_final` | montant après rectification, sinon avant ; dans la base du PV |
| `base_retenue`, `base_deduite` | HT, TTC ou non_precise ; 1 si la base a été déduite des montants |
| `montant_ttc`, `montant_ht`, `conversion_tva` | conversion à 20 % ; jamais pour le médical ni si la base est inconnue |
| `moins_disant_annonce` | 1 si le critère recopié du PV contient « moins-disant » ; utilisable dans le modèle seulement si l'information est lue avant l'ouverture |
| `elimine_par_plafond`, `tirage_au_sort`, `montant_douteux` | cas particuliers, 1 si oui |
| `statut_lot` | statut du lot ; `lot_inconnu` si le PV ne dit pas quel lot était visé |
| `cible_admis` | étape 1 : 1 si le dossier administratif et technique est accepté (même si le prix est refusé ensuite) |
| `cible_gagne` | étape 2 : 1 si l'offre gagne ; vide hors des lignes utilisables |
| `nb_candidats_lot`, `utilisable_etape2` | offres comparables du lot ; 1 si le lot est attribué au prix (`classement` = prix) avec au moins 2 candidats |

**Connu seulement après la remise des offres, donc interdit comme entrée du modèle :** `statut_offre`, `statut_lot`,
`motif`, `gagnant`, `montant_apres`, `montant_min_apres`, `montant_final`, `montant_ttc` et `montant_ht` (après rectification),
`elimine_par_plafond`, `tirage_au_sort`, `deposant_unique`, `nb_candidats_lot`, `utilisable_etape2`, `date_achevement`,
`prix_reference`, `estimation_deduite` (calculée avec les prix des concurrents), `classement` = prix_identiques et les colonnes `doute_offre`, `montant_douteux`, `a_verifier`. Le prix proposé par l'entreprise
est `montant_avant`.

`bons_commande_propres.csv` : `date_publication`, `montant_ttc_num`, `entreprise_unifiee`, `acheteur_unifie`, `attribue`.
Ce fichier contient des noms de personnes physiques attributaires : ne pas le diffuser.

`correspondance_entreprises.csv` : nom d'origine, nom unifié, source et méthode. Une fusion manuelle s'ajoute dans
`referentiels/alias_entreprises.csv` et ne s'applique que si `valide` vaut `oui`.
