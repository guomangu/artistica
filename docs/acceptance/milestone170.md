# J170 — borner les entrées de requête Runtime

## Critères d’acceptation statiques

La revue vérifie que le runtime détache et valide `parameters_by_step`,
`resource_policy` et les décisions d’approbation avant toute lecture
d’artefacts, accès au registre, activation de plugin ou appel de handler. La
validation de `ResourcePolicy` précède la lecture des artefacts source. Une
approbation passée au chemin service est consommée une seule fois et
prévalidée avant l’accès au registre; l’appel direct au runtime garde sa propre
validation bornée.

Les formes ordinaires acceptées sont : `parameters_by_step` sous forme de
`dict` builtin exact indexé par des `int` non-bool ≥ 0, dont chaque valeur est
un `dict` builtin exact à clés chaîne et contenu JSON; `resource_policy` comme
instance `ResourcePolicy` ou mapping JSON builtin exact; et des décisions
d’approbation au runtime sous forme de `dict` builtin exact digest → booléen
exact. Pour l’entrée service, les approbations sont un itérable consommé une
seule fois dont chaque élément est une chaîne builtin exacte, digest SHA-256 de
64 caractères hexadécimaux minuscules; sa présence signifie l’accord.

Dans les paramètres et la politique, les objets imbriqués n’acceptent que des
conteneurs builtin exacts `dict`, `list` et `tuple`; les tuples conservent la
canonisation historique en tableaux. Les clés des paramètres restent des
chaînes et ne sont pas stringifiées. Les conteneurs personnalisés dans ces
arbres, cycles, valeurs non JSON, indexes invalides, clés non chaîne, items
d’approbation incorrects et erreurs d’itération sont refusés génériquement,
sans réutiliser les objets mutables de l’appelant ni inclure leurs valeurs ou
messages libres dans l’erreur. L’itérable d’approbation du service reste admis
mais ses éléments sont validés un par un et bornés.

`parameters_by_step` et `resource_policy` partagent le budget de requête J169 :
100 000 nœuds, profondeur 32, texte UTF-8 cumulé maximal de 8 Mio et somme des
octets canoniques des maps ≤ 8 Mio. Le nombre d’approbations est plafonné à
49 999 par le budget de 100 000 nœuds, calculé sur la racine et deux nœuds par
décision (clé et valeur); le chemin service consomme au plus un 50 000e élément
de lookahead pour détecter un dépassement. Pour un mapping direct, les
décisions comptent dans le budget structurel de la requête, hors somme des
octets canoniques. Les doublons sont consommés/comptés et dédupliqués selon la
sémantique historique de construction du mapping. La revue vérifie que les
snapshots validés sont ceux utilisés pour les digests, le stockage et les
handlers, et que les
digests/canonisation historiques des paramètres JSON ordinaires restent
identiques. Les paramètres et approvals n’ajoutent aucun schéma, stockage ou
migration.

Cette grille ne demande pas de test comportemental. Les preuves restent
**`DEFERRED_USER`**; la maturité demeure **Non évalué**, le gate reste fermé et
le budget cumulatif du clip reste **5,00 USD**. Seuls la revue statique,
`git diff --check` et l’analyse AST sans import sont autorisés.
