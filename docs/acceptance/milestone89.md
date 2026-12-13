# Grille d’acceptation statique — tableaux de chaînes stricts J89

Cette grille décrit le contrat de désérialisation des neuf champs qui passent
par `_strings`. Elle sépare les constats démontrables par lecture du code et
des schémas des vérifications comportementales encore différées; elle ne
constitue pas une suite de tests.

Le futur essai concret reste soumis au plafond cumulatif de **5,00 USD tout
compris**, incluant dépenses historiques, nouveau devis et réserve. J89 ne
demande aucun devis, n’ouvre aucune instance et ne lit aucun média.

## Champs et présence

| Champ | Présence | Valeur si omis |
| --- | --- | --- |
| `Provenance.source_artifact_ids` | Requis | Aucune; l’omission reste une erreur |
| `ArtifactPort.kinds` | Requis | Aucune; l’omission reste une erreur |
| `TransformContract.capabilities` | Requis | Aucune; l’omission reste une erreur |
| `ArtifactPort.media_types` | Facultatif | Collection vide interne |
| `ArtifactPort.formats` | Facultatif | Collection vide interne |
| `Requirements.capabilities` | Facultatif | Collection vide interne |
| `Requirements.notes` | Facultatif | Collection vide interne |
| `Reversibility.losses` | Facultatif hors contrainte métier conditionnelle | Collection vide interne |
| `PluginDescriptor.capabilities` | Facultatif, type interne sans schéma dédié | Collection vide interne |

L’omission d’un champ facultatif conserve le défaut vide existant. Un champ
explicitement présent avec `null` ne compte pas comme omis et doit être rejeté.
Les listes/tuples valides restent ordonnés et leur contenu n’est ni normalisé,
ni converti.

## Critères statiques à l’intégration

- [x] `_strings` accepte uniquement une liste ou un tuple et retourne les
  chaînes qu’il contient sans conversion ni perte d’ordre.
- [x] Chaque élément doit être une chaîne Python exacte; un élément `false`, un
  nombre, `null`, un objet ou un autre type est refusé, sans `str(item)`.
- [x] Une chaîne scalaire seule, `None`/`null`, un Mapping, un set ou une autre
  séquence que list/tuple est refusé; il n’est pas transformé en tableau.
- [x] Les trois champs requis utilisent leur présence requise : omission de
  `source_artifact_ids`, `kinds` ou `TransformContract.capabilities` n’obtient
  pas silencieusement une collection vide.
- [x] Les six champs facultatifs obtiennent leur collection vide uniquement
  lorsqu’ils sont absents; un `null` explicite est transmis au contrôle strict
  et refusé.
- [x] Les champs couverts par JSON Schema restent des tableaux d’éléments de
  type chaîne; `PluginDescriptor.capabilities` demeure un champ interne sans
  schéma dédié.
- [x] Les chemins de Mapping de `Provenance`, `ArtifactPort`, `Requirements`,
  `Reversibility`, `TransformContract` et `PluginDescriptor` utilisent ce même
  contrôle, sans dépendre d’une validation JSON Schema préalable.
- [x] Les valeurs valides en liste ou tuple gardent ordre, chaînes vides et
  doublons tels qu’ils sont fournis; J89 n’ajoute ni longueur minimale/maximale
  ni contrainte d’unicité.
- [x] Aucun autre type ou coercion, schéma, stockage ou comportement métier
  n’est modifié; seuls `_strings` et les valeurs par défaut d’absence des
  callsites concernés sont ajustés.
- [x] Revue statique intégrée : les neuf callsites, présence/défauts, schémas,
  `git diff --check` et AST du module sont relus. Aucun test logiciel n’est
  ajouté ou exécuté pour J89.

## Vérifications comportementales différées

- [ ] **Différé :** fournir une liste et un tuple de chaînes, notamment une
  collection vide, des chaînes vides et des doublons, puis comparer l’ordre et
  les valeurs conservées.
- [ ] **Différé :** fournir une chaîne scalaire, `None`, un set, un Mapping, et
  des listes contenant booléens, nombres, `null` ou objets à chacun des chemins
  Mapping concernés et confirmer le refus propre.
- [ ] **Différé :** omettre chaque champ facultatif et comparer son défaut;
  omettre chaque champ requis et confirmer le refus existant; distinguer un
  champ facultatif absent d’un `null` explicite.
- [ ] **Différé :** confirmer les chemins réels de chargement via
  `TransformContract.from_dict`, `PluginRegistry.register` et les adapters,
  sans validation JSON Schema préalable.
- [ ] **Différé :** exécuter des tests, build, import/runtime OWOW, API ou
  SSH/Vast.ai, modèle, téléchargement, accès ou traitement des médias et
  instance distante; rien de cela n’est exécuté pendant J89.
