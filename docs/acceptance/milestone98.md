# Grille d’acceptation statique — `PluginDescriptor` J98

Cette grille décrit les cas attendus pour le mapping de `PluginDescriptor`. Elle
est documentaire et ne constitue pas une suite de tests. J98 ne change pas de
schéma et ne modifie pas les constructions directes.

## Clés de premier niveau

| Cas | Résultat attendu |
| --- | --- |
| `plugin_id` et `version` présents; propriétés optionnelles conformes | `PluginDescriptor.from_dict` accepte le mapping. |
| `capabilities`, `entrypoint`, `enabled` ou `metadata` omis | Les valeurs par défaut actuelles sont conservées. |
| Présence de `plugin_id`, `version`, `capabilities`, `entrypoint`, `enabled` et `metadata` | Les six noms sont admis au premier niveau. |
| Présence d’une autre clé au premier niveau, par exemple `enabled_typo` | Le mapping est rejeté au lieu d’ignorer silencieusement la clé. |

`metadata` reste une zone extensible : sa valeur doit toujours être un mapping
à clés texte, selon la validation déjà appliquée. J98 ne ferme pas ses clés
internes et ne valide pas ses valeurs. Les propriétés inconnues à côté de
`metadata` ne deviennent pas des métadonnées et restent rejetées.

La construction directe de `PluginDescriptor` conserve son comportement actuel;
la règle de clés inconnues ne concerne que le chemin `from_dict` utilisé par le
registre lorsqu’il reçoit un mapping.

## Vérifications comportementales différées

- [ ] Confirmer que le mapping valide est accepté par `PluginDescriptor.from_dict`
  et transmis par `TransformRegistry.register`.
- [ ] Ajouter successivement une propriété inconnue au premier niveau et
  confirmer le rejet, notamment pour une faute de frappe de `enabled`.
- [ ] Confirmer que des clés et valeurs personnalisées dans `metadata` restent
  préservées, sous réserve de la validation existante du mapping à clés texte.
- [ ] Confirmer que les constructions directes et l’enregistrement d’un
  `PluginDescriptor` déjà construit gardent leur comportement.

Aucun test automatisé, build, import/runtime OWOW, API ou traitement média n’a
été exécuté dans J98. Le gate de maturité demeure non évalué; les validations
comportementales restent reportées à la phase de tests. Le futur budget média
reste strictement plafonné à **5,00 USD cumulatif, tout compris**.
