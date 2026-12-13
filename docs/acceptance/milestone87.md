# Grille d’acceptation statique — résolution implicite des adapters J87

Cette grille porte sur la sélection par défaut d’une version dans
`AdapterRegistry`. Elle sépare les constats vérifiables par lecture du code et
des schémas des comparaisons comportementales qui restent différées. Elle ne
constitue pas une suite de tests.

Le futur essai concret reste soumis au plafond cumulatif de **5,00 USD tout
compris**, incluant les dépenses historiques, le nouveau devis et la réserve.
J87 ne demande aucun devis et n’ouvre aucune instance.

## Critères statiques à l’intégration

- [x] `AdapterRegistry.get(adapter_id, version=None)` réutilise le comparateur
  interne de J86 au lieu de dupliquer sa logique ou de trier lexicalement.
- [x] La sélection implicite reste déterministe et indépendante de l’ordre
  d’enregistrement; elle retient la version de précédence la plus élevée,
  puis applique le départage lexical J86.
- [x] Quand `version` est fourni, `AdapterRegistry.get` garde la recherche
  exacte de la clé `(adapter_id, version)`, sans fallback sur une autre version.
- [x] Le comportement d’enregistrement et de validation du manifeste ne change
  pas; le comparateur ne rejette ni ne normalise des chaînes déjà admises.
- [x] `adapter-manifest.schema.json` conserve le motif de version J86, identique
  à celui de `transform-contract.schema.json`; aucun schéma n’est modifié.
- [x] Les limites J86 restent valides : cœur numérique; préversions avant
  release; identifiants numériques comparés comme nombres, avant les identifiants
  texte; identifiants texte en ordre lexical; préversion la plus courte après
  préfixe égal; metadata `+build` ignorée pour la précédence; chaîne complète
  d’origine en départage lexical.
- [x] Les zéros initiaux restent permis et sont numériques pour la précédence.
  Les deux schémas admettent un suffixe optionnel unique `-...` OU `+...`, pas
  la combinaison `-pre+build`; des segments vides issus des points, tels que
  `-.`, `-a..b` et `+.`, restent acceptés et triables de façon déterministe.
- [x] `AdapterRegistry.activation_fingerprint`,
  `activate_plugin_explicitly`, `load_plugin_explicitly` et `native_handler`
  continuent à être appelés avec une version explicite. Le consentement,
  l’activation, les handlers et le chargement ne changent pas.
- [x] `PluginRegistry`, `TransformRegistry`, `inverse_for`, les contrats et la
  sémantique des transformations ne sont pas modifiés par J87.
- [x] Aucun nouveau schéma, stockage, dépendance ou validation n’est ajouté;
  les changements se limitent au partage du comparateur, à la sélection
  implicite de `AdapterRegistry` et à la documentation.
- [x] Revue statique intégrée : le code, les deux motifs de schéma, les appels
  explicites et les guides sont concordants; les contrôles exécutés sont
  `git diff --check`, parsing AST de `registry.py` et `base.py`, et parsing JSON
  des deux schémas. Aucun test logiciel n’est exécuté.

## Vérifications comportementales différées

- [ ] **Différé :** comparer des versions enregistrées dans différents ordres,
  notamment `1.9.0` et `1.10.0`, et confirmer le même choix implicite.
- [ ] **Différé :** comparer les préversions, releases, metadata build, zéros
  initiaux et suffixes atypiques acceptés par les schémas.
- [ ] **Différé :** vérifier la recherche exacte avec `version=`, l’empreinte,
  l’activation explicite, le consentement, le chargement, les handlers et les
  transformations.
- [ ] **Différé :** ajouter/exécuter des tests, build, import/runtime OWOW,
  API ou SSH/Vast.ai, téléchargements, modèles, accès ou traitement des médias
  et instance distante; rien de cela n’est exécuté pendant J87.
