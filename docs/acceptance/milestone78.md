# Grille d’acceptation statique — critères non blancs J78

Cette grille consigne la revue statique du schéma, du prévol, du classement CLI
et des supports opérateur. Elle ne contient pas de test logiciel et ne revendique
aucune validation à l’exécution.

Le futur clip reste bloqué pendant le développement. Son plafond total, instance,
téléchargements, traitements, transferts, revue et corrections inclus, est de
**5,00 USD tout compris**. Aucun média, fournisseur ou instance n’est utilisé
par J78.

## Contrat et revue statique

- [x] Pour les critères structurés en `1.3.0`, le champ `description` est une
  chaîne d’au moins un caractère et le schéma exige en plus `pattern: "\\S"`;
  une description composée uniquement d’espaces/tabulations/sauts de ligne est
  ainsi rejetée par validation de schéma, donc classée comme erreur d’entrée
  (code CLI `2`), sans nouveau blocker sémantique.
- [x] La contrainte `\\S` n’impose aucune langue ni alphabet : un texte Unicode
  contenant un caractère non blanc, par exemple `Livraison vidéo française 🎬`,
  satisfait la règle de non-blancheur.
- [x] Le schéma indique que la valeur d’origine est préservée; ni le schéma ni
  le contrôle de couverture des critères ne demandent de trim ou de
  normalisation. Un texte valide avec des espaces périphériques n’est donc pas
  réécrit par cette règle.
- [x] En `1.3.0`, `deliverable_acceptance_criteria: []` reste valide selon le
  schéma : aucune contrainte `minItems` n’a été ajoutée à cette liste. Le
  prévol conserve le blocker actionnable `deliverable_criteria_missing` et
  n’ajoute pas de check ID.
- [x] Les critères legacy des plans `1.1.0` et `1.2.0` gardent leur forme
  historique de chaînes et restent lisibles par leurs schémas conditionnels;
  le prévol continue d’exiger la migration avec
  `deliverable_criteria_migration_required`.
- [x] J78 n’ajoute ni ne renomme de blocker ni de check ID. Les listes CLI
  gardent une partition de **13 erreurs + 73 actions**, disjointe et exhaustive,
  et les **16 check IDs** restent alignés entre le prévol et le CLI.
- [x] Revue statique des changements livrés dans les worktrees : README, guide
  de workflow et guide opérateur décrivent la règle non-blanche, le rejet au
  code `2`, l’absence de trim, les versions legacy, et conservent le plafond
  **5,00 USD**.
- [x] La revue de ce jalon est limitée au code source/schema et à la
  documentation; aucun scénario comportemental n’est déclaré exécuté.

## Vérifications comportementales différées

- [ ] **Différé :** descriptions vides ou uniquement blanches sont rejetées
  par le schéma et donnent le classement d’erreur d’entrée (code `2`).
- [ ] **Différé :** une description contenant du texte Unicode non blanc passe
  la contrainte `\\S`.
- [ ] **Différé :** une description valide avec espaces périphériques conserve
  exactement la valeur saisie, sans trim ni normalisation.
- [ ] **Différé :** une liste `deliverable_acceptance_criteria: []` est
  schema-valide, puis reçoit le blocker existant `deliverable_criteria_missing`
  (code `1`) au prévol.
- [ ] **Différé :** les plans legacy `1.1.0`/`1.2.0` restent lisibles mais
  reçoivent `deliverable_criteria_migration_required` (code `1`); la forme
  historique des chaînes n’est pas changée par J78.
- [ ] **Différé :** les erreurs de schéma, blockers et check IDs sont assainis
  sans détails bruts, avec les mêmes partition et codes de sortie.
- [ ] **Différé :** tests logiciels, build, import/runtime OWOW, fournisseur/API,
  SSH, modèle, téléchargement, lecture ou génération média et instance cloud;
  ces validations restent hors du développement de J78.
