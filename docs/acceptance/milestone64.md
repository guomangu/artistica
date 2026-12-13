# Grille d’acceptation statique — validation stricte des cibles J64

Cette grille suit le contrat de validation des `ArtifactTarget` et des objets
JSON passés à `--target-json` / `--policy-json`. Elle ne crée ni ne lance de
tests logiciels. Les critères statiques restent décochés jusqu’à l’intégration
et la revue croisée; les comportements restent différés.

Le futur test média de l’artiste conserve un plafond de **5,00 USD tout compris**.
J64 n’analyse aucun média et n’autorise aucune exécution distante.

## Contrat et revue statique

- [ ] `ArtifactTarget.from_dict` n’effectue aucune coercition: `kind` et les
  champs fournis doivent avoir les types JSON exacts attendus; aucun `str()`,
  conversion ou filtrage silencieux ne transforme une entrée invalide.
- [ ] L’objet cible accepte uniquement les clés définies par le contrat. Une
  clé inconnue, une valeur explicite `null` ou une valeur d’un type incorrect
  est rejetée; les champs facultatifs omis gardent leurs valeurs par défaut.
- [ ] `kind` est obligatoire, non vide et respecte la longueur maximale du
  schéma. Les autres chaînes fournies respectent également les bornes du
  schéma; les champs omis ne sont pas assimilés à `null`.
- [ ] `required_capabilities` est une liste JSON de chaînes non vides et
  bornées, sans doublons. Les types des éléments sont exacts et aucune
  coercition de liste, chaîne ou valeur n’est effectuée.
- [ ] Les valeurs de `format` et `role` restent extensibles: toute chaîne
  satisfaisant le type et les longueurs du contrat est acceptée, même si sa
  valeur n’est pas connue du cœur.
- [ ] La construction directe d’un `ArtifactTarget` applique les mêmes
  contraintes de type, valeurs nulles, longueurs et unicité que
  `from_dict`; elle ne permet pas de contourner le contrat.
- [ ] Le parseur commun `_json_object` refuse les clés JSON dupliquées et les
  constantes non standard `NaN`, `Infinity` et `-Infinity`. Cette règle
  s’applique à `--target-json` et `--policy-json`.
- [ ] Les erreurs d’argument restent compréhensibles et ne révèlent pas le
  contenu brut de l’objet fourni. Aucune entrée invalide ne déclenche de
  fallback permissif.
- [ ] Le schéma `artifactTarget`, `ArtifactTarget.from_dict`, la validation de
  construction directe et la documentation concordent sur clés, types,
  défauts à l’omission, nulls, longueurs et capacités uniques.
- [ ] Le benchmark conceptuel cite le Strict Mode de Pydantic et sa licence MIT
  vérifiée; aucune dépendance ni portion de code n’est reprise.
- [ ] La revue intégrée utilise seulement `git diff --check`, lecture statique et
  parsing JSON/AST pertinents; elle ne revendique pas de résultat comportemental.

## Vérifications comportementales différées

- [ ] **Différé :** objets cibles valides et invalides, champs absents/null,
  types incorrects, clés inconnues, limites de longueur et capacités dupliquées
  sont exercés sur le parseur et le constructeur direct.
- [ ] **Différé :** `format` / `role` inconnus mais valides restent acceptés,
  tandis que les chaînes vides ou trop longues sont refusées conformément au
  schéma.
- [ ] **Différé :** JSON avec clés dupliquées, `NaN` ou infinis est refusé pour
  les deux options; les erreurs restent propres sans fuite d’entrée.
- [ ] **Différé :** suite de tests, build, import/runtime OWOW, API/Vast, SSH,
  modèles, traitement média ou lancement d’instance. Ces actions sont hors du
  périmètre de développement de J64.
