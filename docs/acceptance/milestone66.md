# Grille d’acceptation statique — préparation locale J66

Cette grille porte sur le contrat entre le prévol local, le schéma du plan et
la documentation opérateur. Les cases cochées indiquent une revue statique de
la source intégrée; elles ne prouvent pas le comportement à l’exécution.

Le futur test média de l’artiste reste bloqué pendant le développement. Son
budget total, y compris modèles, transferts, revue et corrections, reste limité
à **5,00 USD tout compris**. J66 ne vérifie aucun fichier local et n’autorise
aucune exécution distante.

## Contrat et classification du prévol

- [x] Une tâche `local_preparation` a un statut strictement déclaré `planned`
  ou `ready`; le prévol n’accepte comme prête une préparation que si chaque
  tâche est explicitement `ready`.
- [x] Un plan de statut `draft` ou `blocked`, valide selon le schéma mais
  contenant au moins une tâche `planned`, reçoit le blocker actionnable
  `local_preparation_incomplete`.
- [x] Quand toutes les tâches sont `ready`, le rapport inclut le contrôle
  `local_preparation` dans `checks_passed` et n’ajoute pas ce blocker.
- [x] Une liste `local_preparation` vide reste valide et satisfait le contrôle
  `local_preparation` sans blocker, par vacuité.
- [x] Un plan qui déclare `status: preflight_ready` tout en gardant une tâche
  `planned` est rejeté par le conditionnel JSON Schema; il reste une erreur de
  schéma/code CLI `2`, distincte du blocker actionnable/code `1` d’un brouillon
  ou plan bloqué schema-valide.
- [x] `ready` est une attestation explicite de l’opérateur. Ni le schéma ni le
  prévol ne sondent le système de fichiers, l’existence des scripts, les
  versions installées ou le contenu des sorties annoncées.
- [x] `local_preparation_incomplete` appartient uniquement à la classification
  actionnable du CLI; les erreurs JSON, de forme, de schéma et d’infrastructure
  restent dans la classification d’erreur. Les deux ensembles J60 demeurent
  exhaustifs, disjoints et égaux à l’allowlist des blockers.

## Contrats et documentation

- [x] Le conditionnel du schéma exige `status: ready` pour chaque tâche locale
  d’un plan `preflight_ready`; les plans brouillon peuvent conserver
  `planned`, et une liste vide reste permise.
- [x] Le template reste un brouillon avec ses préparations `planned` et
  indique l’attestation nécessaire avant qu’un prévol puisse être prêt.
- [x] README et runbook distinguent le blocker actionnable d’un plan
  schema-valide des erreurs de schéma pour un document déjà déclaré
  `preflight_ready`, et ne promettent pas une vérification des fichiers.
- [x] La revue s’appuie sur les contrats source, schéma, template, docs et
  `git diff --check`/parsing statique seulement; aucun comportement n’est
  présenté comme exécuté.
- [x] Airflow sert d’inspiration conceptuelle pour attendre l’état prêt des
  dépendances amont; licence Apache-2.0 vérifiée, aucun code ni dépendance
  repris.

## Vérifications comportementales différées

- [ ] **Différé :** exécuter le prévol sur un brouillon valide avec une tâche
  `planned`, confirmer le blocker, le rapport filtré et le code `1`.
- [ ] **Différé :** confirmer que toutes les tâches `ready` (ou une liste vide)
  passent ce contrôle, et qu’un plan complet peut obtenir le statut
  `ready_for_operator_review`.
- [ ] **Différé :** valider réellement que `preflight_ready` avec une tâche
  `planned` échoue au schéma et donne le code `2`, sans reclassification en
  blocker actionnable.
- [ ] **Différé :** confirmer que `ready` ne déclenche aucune inspection du
  système de fichiers et qu’un échec ou une absence de fichier ne change pas
  cette sémantique d’attestation.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/provider,
  SSH, modèle, téléchargement, média ou instance; ces actions restent hors du
  développement de J66.
