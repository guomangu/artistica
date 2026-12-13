# Grille d’acceptation statique — validation stricte des politiques de ressources J63

Cette grille suit uniquement l’alignement contractuel et la revue statique de
J63. Elle n’ajoute ni ne lance de test logiciel. Les cases de code et de
documentation restent décochées jusqu’à l’intégration croisée; les vérifications
comportementales restent différées.

Le futur test média de l’artiste reste plafonné à **5,00 USD tout compris**.
J63 ne calcule pas la facture du média et n’autorise aucun lancement distant.

## Contrat et validation statique

- [x] `ResourcePolicy.from_dict` refuse les clés inconnues et les objets de
  policy de type incorrect; les erreurs sont des erreurs d’entrée compréhensibles.
- [x] Les booléens attendent les booléens JSON exacts (`true`/`false`); une
  chaîne comme `"false"`, un nombre ou `null` ne peut pas activer réseau/GPU.
- [x] Les entiers attendent des valeurs entières exactes et non booléennes;
  chaînes, booléens et valeurs décimales/flottantes ne sont pas coercés.
- [x] Les limites correspondent au schéma strict : `max_memory_mb >= 128`,
  `max_cpu_threads` de 1 à 128, `max_external_cost_minor_units >= 0`.
- [x] `currency` est absente ou une chaîne correspondant à `[A-Z]{3}`; une
  valeur nulle, mal typée ou hors motif est refusée.
- [x] Les défauts sont appliqués seulement aux champs omis. Les clés explicites
  avec `null` sont refusées, y compris les champs optionnels qui ont un état
  d’absence défini.
- [x] `route_priorities` reste facultative à l’omission; si elle est fournie,
  elle est une liste non vide de 1 à 6 valeurs exactes, connues et uniques.
- [x] La construction directe `ResourcePolicy(...)` applique les mêmes types
  stricts, bornes et règles de priorités que `from_dict`, sans conversion
  `bool()`/`int()` silencieuse.
- [x] Le schéma `resourcePolicy`, `ProjectStore._validate_resource_policy`,
  `ResourcePolicy.from_dict`, `__post_init__` et `--policy-json` concordent sur
  les propriétés, types, nulls, défauts, limites, motif devise et enums.
- [x] `OperatorService.plan` utilise un `--policy-json {}` explicitement fourni
  comme policy vide avec ses défauts; il ne retombe pas silencieusement sur le
  manifeste. L’absence de `--policy-json` continue d’utiliser la policy du
  manifeste.
- [x] Un manifeste historique sans `route_priorities` ou autres champs
  facultatifs demeure valide; toute clé inconnue, valeur coercitive ou null
  explicite est refusée avant la planification.
- [x] Le rapport/erreur CLI ne présente pas une policy mal typée comme prête et
  ne permet pas à une coercition d’autoriser réseau ou GPU.

## Documentation et revue

- [x] README et guides expliquent les clés autorisées, types exacts, bornes,
  défauts à l’omission, refus de `null` et l’usage partagé du parseur par
  `--policy-json` et les manifestes.
- [x] Le benchmark conceptuel cite le Strict Mode de Pydantic et sa licence MIT
  vérifiée; aucune dépendance ni code n’est repris.
- [x] La revue intégrée utilise seulement `git diff --check`, AST/JSON/enum et
  lecture statique; elle ne revendique aucun résultat comportemental.
- [x] Les changements J63 sont fusionnés séquentiellement, les quatre worktrees
  canoniques sont propres/synchronisés et le démon demeure arrêté.

## Vérifications comportementales différées

- [ ] **Différé :** `"false"`, `0`, `null`, listes et objets fournis dans les
  champs booléens sont refusés; aucune policy mal typée ne donne accès au réseau
  ou au GPU.
- [ ] **Différé :** chaînes numériques, booléens, flottants, entiers hors limites
  ou valeurs nulles explicites ne passent ni la construction directe ni
  `--policy-json`.
- [ ] **Différé :** clés inconnues, motif devise incorrect, priorités vides,
  inconnues, dupliquées, mal typées ou dépassant six valeurs sont refusées.
- [ ] **Différé :** policy absente, objet vide, manifestes historiques et
  overrides explicites suivent les règles de sélection attendues.
- [ ] **Différé :** tests logiciels, build, import/runtime OWOW, API/Vast, SSH,
  modèle, traitement média ou lancement d’instance; ces actions restent hors du
  développement de J63.
