# Grille d’acceptation statique — résumé budgétaire README J104

Cette grille consigne la revue statique du résumé budgétaire ajouté au
README. Le plafond absolu actuellement approuvé reste **5,00 USD cumulatif**;
ce document ne consulte pas le compte fournisseur et ne garantit aucun plafond
de dépense côté Vast.

## Revue statique

- [x] Le README distingue `cost_plan.hard_cap_usd` et le garde budgétaire
  local, limités aux montants déclarés du job, d’un plafond fournisseur ou
  d’un plafond de compte réellement imposé.
- [x] Le README précise qu’une estimation de job seule, même inférieure ou
  égale à 5,00 USD, ne garantit pas que la dépense totale du compte respecte ce
  montant.
- [x] Tant que 5,00 USD demeure le plafond absolu approuvé, le README ferme le
  gate et interdit de créer une instance si le plafond fournisseur applicable
  n’est pas vérifiable ou si l’exposition des charges/ressources partagées
  n’est pas bornée.
- [x] Le README indique que l’acceptation du risque seule ne modifie pas le
  plafond; seul un ordre ultérieur explicite de l’utilisateur, consignant un
  nouveau montant et sa date/contexte, peut modifier l’approbation.
- [x] Le README contient des liens directs vers le [runbook de workflow
  distant](../usage/remote-media-workflow.md) et la [fiche locale de prévol
  de facturation du compte](../templates/remote-media-account-preflight.md);
  les deux fichiers existent.
- [x] Le résumé reste cohérent avec le workflow et la fiche : estimation locale
  du job, revue de compte distincte et plafond absolu inchangé sans instruction
  utilisateur explicite.
- [x] La contribution frontend J104 ne modifie que `README.md`; la grille
  d’acceptation est le seul autre fichier ajouté par le jalon. Aucun code,
  schéma, plan, test exécutable, intégration fournisseur ou contenu média n’a
  été modifié.
- [x] `git diff --check` passe sur le résumé intégré et la présente grille.

## Vérifications différées à l’utilisateur

- [ ] **DEFERRED_USER :** avant tout lancement futur, consulter le compte réel
  et confirmer le plafond fournisseur applicable ainsi que le bornage des
  ressources et charges partagées; sinon conserver le gate fermé à 5,00 USD.
- [ ] **DEFERRED_USER :** évaluer la readiness du framework et autoriser la
  phase comportementale selon le cahier des charges; J104 ne constitue pas
  cette preuve et ne lance aucun test ni traitement média.
