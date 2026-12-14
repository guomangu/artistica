# J172 — préserver les octets du snapshot des paramètres

## Critères d’acceptation statiques

Au moment du snapshot, les octets JSON canoniques temporaires servent au calcul
exact du SHA-256 de chaque map de paramètres. `_parameter_hashes` associe ces
digests déjà calculés aux étapes sans recanoniser les paramètres. La table
`sequence → sha256` demeure un index interne/local au `RuntimeEngine`; aucun
nouveau champ persisté, rapport ou API publique ne l’expose. La liste complète
`parameter_hashes` conserve ses usages et sa persistance historiques, sans
nouveau champ.

`RuntimeEngine` prend un nouveau snapshot au moment de l’exécution. Si l’objet
`ExecutionRequest` a été muté après sa construction, les données relues et leur
empreinte sont recalculées ensemble à partir du snapshot courant; aucun hash
obsolète du snapshot antérieur n’est réutilisé. Le comportement demeure
identique pour les entrées ordinaires : le champ absent équivaut au mapping vide
`{}`, les tuples se canonisent en tableaux JSON et les clés d’objet doivent
être des chaînes exactes, sans conversion implicite.

La table privée `sequence → sha256` est dérivée des empreintes déjà calculées et
réutilisée pour les approbations, `_execute_step`, `_restored_steps` ainsi que
les vérifications de cache associées au `run_id`. La liste complète des
empreintes reste disponible aux chemins de planification, de checkpoint et de
contexte persisté. Ces chemins du `RuntimeEngine` utilisent l’index plutôt que
de recalculer l’empreinte des paramètres à chaque étape ou de reconstruire une
table parallèle. Le hash autonome des paramètres effectué par
`store.prepare_transform_run` pour son cache persisté reste inchangé et hors du
périmètre J172.

La revue confirme que les hashes historiques, l’ordre des séquences et les
valeurs par défaut restent inchangés, y compris pour le no-op et les chemins de
reprise/restauration. Aucun champ persisté, format de rapport ou API publique
ne change.

Revue documentaire/statique uniquement : aucun test, build, import du projet,
CLI, runtime, média, réseau, fournisseur, Vast.ai, SSH, modèle, téléchargement
ou GPU. Le comportement reste **`DEFERRED_USER`**; la maturité demeure
**Non évalué**, le gate reste fermé et le budget cumulatif du clip reste
**5,00 USD**.
