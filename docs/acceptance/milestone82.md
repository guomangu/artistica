# Grille d’acceptation statique — textes opérationnels non blancs J82

Cette grille consigne une revue statique du schéma, du classement CLI et des
guides opérateur. Elle n’ajoute ni ne revendique de test comportemental.

Le futur clip reste bloqué pendant le développement. Son plafond global,
instance, téléchargements, traitement, transferts, revue et corrections inclus,
reste **5,00 USD tout compris**. J82 n’utilise aucun média, fournisseur ou
instance.

## Contrat et revue statique

- [x] Dans le conditionnel `schema_version=1.3.0`,
  `local_preparation[].description` et
  `stages[].checkpoints[].reason` reçoivent `pattern: "\\S"`; leur contrainte
  globale `minLength: 1` continue de refuser les chaînes vides.
- [x] Dans ce même conditionnel, `stages[].prompts[].text` reste une chaîne et
  reçoit `minLength: 1` plus `pattern: "\\S"`. Un prompt vide ou blanc est une
  erreur de schéma/code CLI `2`, sans nouveau blocker ou check ID.
- [x] Les motifs ne rognent ni ne normalisent les textes. Les valeurs Unicode
  comportant un caractère non blanc et les espaces périphériques restent
  possibles et sont préservés.
- [x] Les conditions sont limitées à la version 1.3.0; les règles de schéma
  historiques 1.1.0/1.2.0 ne changent pas.
- [x] Les listes `local_preparation`, `stages[].checkpoints`,
  `stages[].prompts` et `artifacts` restent schema-valides lorsqu’elles sont
  vides. Les contrôles sémantiques préexistants s’appliquent séparément : par
  exemple un stage sans checkpoint déclenche `stage_checkpoint_missing`; la
  liste racine `stages` elle-même garde sa contrainte `minItems: 1`.
- [x] Le chemin existant `schema_validation_failed` demeure classé comme erreur
  d’entrée au code `2`; aucun blocker ou check ID J82 n’est ajouté. La partition
  CLI reste de **13 erreurs + 73 actions** disjointe, et les **16 check IDs**
  restent inchangés.
- [x] La revue statique conserve les règles J76–J81 et les guides décrivent les
  contraintes, le code `2`, l’absence de normalisation, les versions legacy et
  les listes vides. Le plafond de **5,00 USD** est conservé.
- [x] Aucun scénario comportemental n’est déclaré exécuté.

## Vérifications comportementales différées

- [ ] **Différé :** descriptions vides ou uniquement blanches dans
  `local_preparation` et raisons de checkpoint rejetées au schéma 1.3.0.
- [ ] **Différé :** texte de prompt vide ou uniquement blanc rejeté au schéma
  1.3.0 et classé code `2`.
- [ ] **Différé :** texte Unicode non blanc accepté et espaces périphériques
  préservés pour les trois champs ciblés.
- [ ] **Différé :** listes vides autorisées par la forme du schéma, avec les
  blockers métier préexistants conservés, et schémas 1.1.0/1.2.0 inchangés.
- [ ] **Différé :** tests logiciels, build, import/runtime OWOW, API/provider,
  SSH, modèle, téléchargement, média, conversion ou instance cloud; ces actions
  restent hors du développement de J82.
