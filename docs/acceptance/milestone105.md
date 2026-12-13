# Grille d’acceptation statique — crosswalk des contrats de plugins J105

Revue statique des schémas `adapter-manifest`/`transform-contract`,
`adapters/base.py`, `graph/types.py`, `graph/registry.py` et du guide
`plugin-development.md`. Les cases cochées attestent les constats de revue,
pas une conformité comportementale.

Aucun test, build, installation, import/runtime OWOW, plugin, API, connexion
Vast, GPU ou média n’a été exécuté.

## Constats statiques

- [x] Le manifeste décrit une racine fermée/versionnée, ses opérations et
  l’état d’implémentation; une opération référence un contrat, des capacités,
  dépendances et limites d’entrée.
- [x] `TransformContract` relie direction, plugin/version, ports d’entrée et
  sortie, capacités, requirements, coût, pertes/réversibilité et profil
  d’exécution à `graph/types.py` et `TransformRegistry`.
- [x] Le guide décrit la découverte sans import, l’activation et le
  consentement explicites liés au fingerprint, les dépendances, la
  confidentialité et les limites déclarées. Le handler n’a pas été chargé.
- [x] Les rapports backend/DB constatent des écarts au regard des schémas :
  `PluginRequirement.from_dict`/`_requirements` ne valident pas assez le type et
  la longueur de `version_constraint` et `purpose`; ces champs peuvent être
  perdus/mal typés, et ne sont pas validés par JSON Schema.
- [x] `version_constraint` n’est pas appliquée à la résolution/runtime;
  `network/gpu=optional` a des sémantiques différentes entre planner et
  runtime; des formats/capacités du manifeste peuvent rester sans opération.
- [x] D’autres contraintes de `transform-contract.schema.json` ne sont pas
  toutes revérifiées par le parser (types, longueurs, nulls, listes/unicité,
  versions et URI). Aucun de ces écarts n’est corrigé dans J105; une correction
  éventuelle relève d’un jalon de code séparé J106.
- [x] Pluggy sert uniquement de comparaison conceptuelle : `hookspec`,
  `hookimpl` et caller, avec contrôle des noms/signatures, ne sont pas
  équivalents au parsing des descripteurs OWOW et au binding explicite des
  handlers. Licence MIT vérifiée; aucun code ni dépendance n’est repris et le
  noyau n’intègre pas Pluggy.
- [x] La readiness reste **NON ÉVALUÉE** et le gate fermé. Les métadonnées ou
  leur parsing ne prouvent pas le respect du contrat par le handler, ses
  sorties, effets de bord, exigences ou erreurs réelles.

## Vérifications différées

- [ ] **DEFERRED_USER :** valider le chargement, la signature et le comportement
  des plugins, ainsi que sorties, exigences, erreurs et effets de bord, après
  ouverture autorisée de la phase de tests.
- [ ] **DEFERRED_USER :** évaluer la readiness sur des preuves datées et
  référencées; J105 ne change pas l’état de `framework-readiness.md`.
