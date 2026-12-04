# Besoins non couverts (hors périmètre M7 actuel)

Les pages **Rédaction, Chiffrage, Conformité, Prédiction** et les **résultats d'analyse DCE** n'ont pas de Backend :
elles dépendent de moteurs IA (modules M1–M6) qui n'ont pas été fournis. Le Frontend affiche « non connecté », sans données simulées.

Contrat d'intégration proposé quand ces modules seront livrés (à valider avec leurs responsables) :
- `POST /tenders/{id}/analyses` → lance l'analyse des documents DCE ; `GET /tenders/{id}/analyses/{aid}` → résultat
  (résumé, exigences, éligibilité, pièces obligatoires, délais, vigilance) ; les fichiers sont déjà disponibles côté M7.
- Rédaction, chiffrage, conformité, prédiction : un endpoint par module, protégé par le même JWT.

Améliorations techniques à prévoir :
- Rate limiting de `/auth/login` en mémoire : passer à Redis si plusieurs instances.
- Pas de refresh token (session = durée du JWT, 30 min par défaut) ni de réinitialisation de mot de passe par e-mail.
- Pas de rôles administrateur exploités (le champ `role` existe, `require_admin` est prêt).
- Stockage des fichiers sur disque local (`UPLOAD_DIR`) : prévoir un volume persistant ou un stockage objet.
- `module_A` n'expose pas d'API : l'import se fait en envoyant ses fichiers JSON à `POST /tenders/import`.
