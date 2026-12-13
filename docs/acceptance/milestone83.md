# Grille d’acceptation statique — résumé des textes opérationnels J83

Cette grille consigne uniquement la revue statique du README, du runbook et du
schéma existant. Elle n’ajoute ni ne revendique de test comportemental.

Le futur clip reste plafonné à **5,00 USD tout compris**. J83 ne change ni ce
budget ni le comportement du prévol, et ne lit aucun média ni n’utilise de
fournisseur ou d’instance.

## Contrat et revue statique

- [x] Le résumé J82 est placé après les règles du `job_brief`, des critères et
  des métadonnées d’artefact dans le README principal.
- [x] Le README rappelle qu’en 1.3.0,
  `local_preparation[].description` et
  `stages[].checkpoints[].reason` doivent contenir un caractère non blanc, et
  que `stages[].prompts[].text` est non vide et non blanc.
- [x] Le texte uniquement blanc est décrit comme une erreur de schéma/code `2`;
  le résumé n’ajoute aucun blocker ni check ID.
- [x] Le README indique que les textes valides sont conservés sans trim, y
  compris leurs espaces périphériques.
- [x] Les listes `local_preparation`, `stages[].checkpoints` et
  `stages[].prompts` peuvent rester vides selon le schéma, sous réserve des
  contrôles métier existants de préparation locale et de checkpoints.
- [x] Les règles sont indiquées comme limitées à 1.3.0; la compatibilité des
  plans 1.1.0/1.2.0 reste inchangée.
- [x] Le README fournit le lien détaillé
  [`docs/usage/remote-media-workflow.md#préparer-le-travail-localement`](../usage/remote-media-workflow.md#préparer-le-travail-localement).
- [x] Le diff du README ajoute uniquement le résumé demandé; le plafond
  existant `5.00`/`5,00 USD` reste inchangé.
- [x] Cette vérification est statique uniquement; aucun scénario d’exécution
  n’est déclaré passé.

## Vérifications comportementales différées

- [ ] **Différé :** textes blancs rejetés en schéma 1.3.0 et classés code `2`.
- [ ] **Différé :** espaces périphériques conservés sans trim.
- [ ] **Différé :** listes locales/checkpoints/prompts vides acceptées par la
  forme du schéma, avec contrôles métier préexistants maintenus.
- [ ] **Différé :** compatibilité effective des plans legacy 1.1.0/1.2.0.
- [ ] **Différé :** tests logiciels, build, import/runtime OWOW, API/Vast,
  SSH, modèle, téléchargement, lecture ou génération média et instance cloud;
  ces validations restent hors de J83.
