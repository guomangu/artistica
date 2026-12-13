# Grille d’acceptation statique — livrables générés J72

Cette grille prépare la revue statique du contrat des livrables. Elle n’ajoute
ni ne lance de tests logiciels. Les critères de code restent décochés jusqu’à
la revue après intégration; tous les scénarios comportementaux restent
différés.

Le futur test média de l’artiste reste bloqué pendant le développement. Son
budget total, modèles, licences, téléchargements, transferts, revue et
corrections inclus, reste limité à **5,00 USD tout compris**. Aucun fichier
média ni aucune sortie réelle n’est inspecté.

## Contrat et critères d’acceptation

- [x] Un draft peut conserver une liste `artifacts` vide selon le JSON Schema;
  le prévol sémantique exige au moins un artifact avec `role="deliverable"`.
- [x] Sans aucun artifact de rôle `deliverable`, le prévol retourne le blocker
  actionnable `deliverable_artifact_missing`.
- [x] Chaque artifact `deliverable` doit avoir un `artifact_id` unique et un
  `produced_by_stage` non vide qui résout un seul stage; ce stage doit inclure
  cet `artifact_id` dans `output_artifact_ids`.
- [x] Tout producteur absent, invalide ou ambigu, tout artifact dupliqué, ou
  une sortie non listée dans `output_artifact_ids` produit le blocker
  actionnable `deliverable_artifact_not_generated`.
- [x] Le check `deliverables` n’est passé que s’il existe au moins un
  livrable et si les exigences de producteur unique et de sortie concordante
  passent pour chacun.
- [x] Le schéma garde `role` ouvert aux chaînes personnalisées non vides; la
  règle sémantique spéciale concerne uniquement le rôle littéral
  `deliverable`.
- [x] Le schéma permet qu’un brouillon soit formellement valide même si la
  validation sémantique du prévol le bloque. Aucun mappage automatique entre
  `deliverable_acceptance_criteria` textuel et IDs d’artefacts n’est annoncé.
- [x] Le contrat et les guides indiquent que les blockers J72 s’ajoutent aux
  contrôles existants de producteur et de références. Les chemins d’archive
  locaux sûrs restent vérifiés séparément par `_archive_valid`.
- [x] Le prévol conserve les validations distinctes d’IDs, références,
  producteurs et d’archive; un chemin de sortie local non sûr reste bloqué par
  `_archive_valid`, indépendamment du check `deliverables`.
- [x] `deliverable_artifact_missing` et `deliverable_artifact_not_generated`
  sont allowlistés comme blockers actionnables code 1; la partition erreurs /
  actions reste exhaustive et disjointe, et le check ID `deliverables` est
  aligné entre prévol et CLI.
- [x] Revue statique intégrée du prévol, du CLI, du schéma/template, README et
  runbook; aucun comportement à l’exécution n’est revendiqué.
- [x] Les critères précédents J67–J71 demeurent distincts et préservés; le
  plafond du futur clip reste **5,00 USD tout compris**.

## Vérifications comportementales différées

- [ ] **Différé :** absence de rôle `deliverable` retourne
  `deliverable_artifact_missing`; rôle personnalisé sans autre anomalie ne
  déclenche pas ce blocker.
- [ ] **Différé :** un livrable sans producteur, avec producteur introuvable ou
  ambigu, avec ID dupliqué, ou non listé dans les sorties du stage déclenche
  `deliverable_artifact_not_generated`.
- [ ] **Différé :** tous les livrables ont un seul stage producteur valide qui
  les liste dans ses sorties; alors le check `deliverables` peut passer.
- [ ] **Différé :** un draft peut être schema-valide mais bloqué au prévol;
  les contrôles d’archive restent indépendants et un chemin local dangereux
  continue d’être refusé.
- [ ] **Différé :** aucun critère textuel d’acceptation n’est relié
  automatiquement à un artifact, et aucun test de système de fichiers n’est
  revendiqué.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/Vast,
  SSH, modèle, téléchargement, média, conversion ou instance; ces actions
  restent hors du développement de J72.
