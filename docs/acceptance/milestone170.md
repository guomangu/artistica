# J170 — borner les entrées de requête Runtime

## Critères d’acceptation statiques

La revue vérifie que la construction de `ExecutionRequest` détache et valide
`parameters_by_step`, `resource_policy` et les approbations; `OperatorService`
répète le préflight avant découverte d’adaptateurs/plugins et accès au
registre. `RuntimeEngine` refait son propre snapshot avant lecture d’artefact
ou appel de handler; son registre est déjà injecté à ce point. Pour un parcours
avec étapes, la validation de `ResourcePolicy` précède la lecture des artefacts
source; le no-op historique n’utilise pas cette politique. Une entrée invalide
à la construction de la requête ou au préflight service lève une `ValueError`
générique. Si l’enveloppe est altérée après construction, le snapshot du runtime
renvoie un `ExecutionResult` `blocked` générique; aucune règle n’affirme que
toute erreur d’appel direct passe par ce résultat.

Les formes ordinaires acceptées sont :

- `parameters_by_step` est un `dict` builtin exact indexé par des `int`
  non-bool ≥ 0; chaque valeur est un `dict` builtin exact à clés chaîne et
  contenu JSON.
- `resource_policy` est une instance `ResourcePolicy` exacte clonée/revalidée,
  ou un mapping JSON builtin exact. Si `route_priorities` est présent, sa
  valeur est une `list` builtin exacte.
- Les approbations au runtime sont un `dict` builtin exact digest → booléen
  exact. Pour l’entrée service, elles forment un itérable consommé une seule
  fois; chaque élément est une chaîne builtin exacte, digest SHA-256 de 64
  caractères hexadécimaux minuscules. Sa présence signifie l’accord.

Dans les paramètres et la politique, les objets imbriqués n’acceptent que des
conteneurs builtin exacts `dict`, `list` et `tuple`; les tuples conservent la
canonisation historique en tableaux. Les clés des paramètres restent des
chaînes et ne sont pas stringifiées. Les conteneurs personnalisés dans ces
arbres, cycles, valeurs non JSON, indexes invalides, clés non chaîne, items
d’approbation incorrects et erreurs d’itération sont refusés génériquement,
sans réutiliser les objets mutables de l’appelant ni inclure leurs valeurs ou
messages libres dans l’erreur. L’itérable d’approbation du service reste admis
mais ses éléments sont validés un par un et bornés.

Les paramètres, la politique et le mapping des approbations partagent le
budget de requête J169 : 100 000 nœuds, profondeur 32, texte UTF-8 cumulé
maximal de 8 Mio et somme des octets canoniques des paramètres par étape,
approbations et politique ≤ 8 Mio. Le nombre d’approbations est plafonné à
49 999 par le budget de 100 000 nœuds (deux racines réservées et deux nœuds par
décision: `(100000 - 2) // 2`); paramètres et politique peuvent réduire la marge.
Le chemin service consomme au plus un 50 000e élément de lookahead pour détecter
un dépassement. Les doublons sont consommés/comptés puis dédupliqués
selon la sémantique historique de construction du mapping. Une erreur sur des
approbations inconnues ou hors séquence n’expose que le compte, jamais les
digests. La revue vérifie que les snapshots validés sont ceux utilisés pour les
digests, le stockage et les handlers, et que la canonisation/digest historiques
des paramètres JSON ordinaires restent identiques. Les paramètres et approvals
n’ajoutent aucun schéma, stockage ou migration.

Cette grille ne demande pas de test comportemental. Les preuves restent
**`DEFERRED_USER`**; la maturité demeure **Non évalué**, le gate reste fermé et
le budget cumulatif du clip reste **5,00 USD**. Seuls la revue statique,
`git diff --check` et l’analyse AST sans import sont autorisés.
