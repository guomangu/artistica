# J159 — réconcilier la readiness avec la validation J158

## Portée

J159 corrige la chronologie de `docs/acceptance/framework-readiness.md` : les
paragraphes J132/J133 décrivaient correctement l'état à la clôture de J133,
mais leur formulation au présent était devenue obsolète après J158. Le jalon
met à jour uniquement la documentation de readiness et cette grille; il ne
change ni code, ni schéma, ni manifeste, ni comportement d'archive.

La revue est documentaire et statique. Aucun test, build, import OWOW, runtime,
commande d'archive, lecture média, appel fournisseur/Vast.ai, SSH, modèle,
téléchargement ou GPU n'est autorisé. Toute preuve de comportement reste
**`DEFERRED_USER`**.

## Critères d'acceptation statiques

| Critère | État attendu | Revue statique |
| --- | --- | --- |
| Faits historiques | J130 publie le schéma; à la clôture de J132, son usage par `archive-stage` n'était pas intégré; à la clôture de J133, l'extra optionnel servait au plan et à l'inventaire, mais pas au manifeste d'archive. Ces assertions sont explicitement datées comme historiques. | Vérifier que les formulations J132/J133 sont au passé et ne sont pas présentées comme l'état actuel. |
| État J158 actuel | Le texte indique que le validateur local de `remote-media-archive-manifest.schema.json` est appelé pour le manifeste existant, le candidat fusionné et le manifeste concurrent relu après collision, avant la décision idempotente ou la publication concernée. | Comparer `framework-readiness.md` avec `milestone158.md` et `storage_security_audit.md`; revue seulement, sans exécuter l'archive. |
| Contrôles complémentaires | JSON Schema vérifie la forme; `_validate_manifest_and_files` et les contrôles filesystem conservent les invariants métier, relations entre champs et vérifications des fichiers. Un échec ou une indisponibilité du validateur est décrit comme fermé et générique. | Vérifier que le texte ne prétend pas que le schéma remplace les contrôles existants. |
| Portée de confiance | Schéma conforme, hashes et contrôles filesystem ne sont présentés ni comme signature ni comme preuve d'auteur, d'origine distante ou d'authenticité. | Comparer readiness, audit stockage, J158, README et BENCHMARKS; aucune revendication d'attestation. |
| Versions et limites | Le schéma manifeste reste versionné `1.0.0`, les plans 1.1.0–1.3.0 restent couverts, les `maxItems` restent locaux à chaque tableau et le plafond cumulatif de 10 000 `files` demeure une règle du handler. | Vérifier la cohérence de la description des limites et qu'aucune évolution de contrat n'est insinuée. |
| Readiness et budget | Les sept conditions restent **Non évalué**, le gate reste fermé, la validation comportementale reste **`DEFERRED_USER`**, et le plafond cumulatif approuvé pour le clip reste **5,00 USD**. | Comparer les sept lignes, le gate et la mention de budget avant/après; aucune condition n'est cochée ni reclassée. |
| Validation autorisée | Revue documentaire et `git diff --check` uniquement. | Examiner les changements textuels et le diff-check; ne pas lancer de test, build, import ou runtime. |

## Limites de conclusion

La correction de chronologie rend les documents cohérents avec le jalon J158;
elle ne constitue pas une nouvelle validation de code ni une preuve que les
chemins d'archive fonctionnent à l'exécution. La revue indépendante de J159 et
toute validation comportementale demeurent respectivement statique et
**`DEFERRED_USER`**.
