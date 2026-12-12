# Grille d’acceptation — Jalon 26

## Portée et statut

Le plugin facultatif `examples/plugins/svg_primitive_reference/` analyse un
sous-ensemble de SVG simple et émet le JSON `svg_primitive_spec` consommé par
le synthétiseur natif `svg.synthesize.primitives`. Le chemin retour réutilise
ce contrat natif; le plugin ne duplique pas le synthétiseur. Il ne rend pas
les images, ne lit pas les pixels, ne charge pas de ressource et ne transforme
pas une description textuelle en dessin.

**Toutes les validations comportementales restent `DEFERRED_USER`.** Cette
grille est documentaire et ne contient aucun test exécutable. Aucun test,
build, install, import OWOW, CLI, runtime, handler, plugin, conversion ou
rendu SVG n’est lancé pendant le jalon. Les seules vérifications permises sont
la revue statique des fichiers et `git diff --check`.

## Contrats, ports et cardinalités

| Opération | Entrée → sortie | Attendu statique | Validation comportementale |
| --- | --- | --- | --- |
| `scene2d.analyze.svg-to-primitives` | Exactement un artefact `svg_document`, `image/svg+xml`, format `svg+xml`, port `document` → exactement un nouvel artefact `svg_primitive_spec`, `application/json`, format `json`, port `scene` | Analyse le profil ci-dessous et produit `{ "width": nombre, "height": nombre, "elements": [...] }`, avec une entrée `{ "type": forme, "attributes": attributs }` par forme, dans l’ordre source. | `DEFERRED_USER` — découverte/consentement du plugin, parsing, caps, limites et refus fail-closed. |
| `svg.synthesize.primitives` (natif) | Exactement un `svg_primitive_spec`, `application/json`, format `json`, port `scene` → exactement un nouvel artefact SVG, `image/svg+xml`, format `svg+xml` | Réutilise l’opération native existante; aucun changement au noyau ni duplication de code dans le plugin. | `DEFERRED_USER` — composition du graphe et synthèse native. |

L’analyse ne prend aucun paramètre libre et laisse l’artefact source intact. Le
plugin et son handler ne sont activés qu’avec consentement explicite. Le
format et le type ne sont pas inférés de l’extension. Les deux opérations
écrivent des artefacts nouveaux selon leurs contrats; les caps mémoire ne
constituent pas un confinement dur CPU/RSS.

## Profil XML/SVG strict

L’entrée est un buffer d’au plus 8 Mio, décodé en UTF-8 strict. Le BOM UTF-8
et les encodages UTF-16 sont refusés. Une déclaration XML initiale peut
omettre `encoding`; si l’attribut est présent, il doit annoncer UTF-8. Les
déclarations `DOCTYPE` et `ENTITY` ainsi que
les références externes sont refusées. Les références XML prédéfinies et
numériques peuvent être décodées, mais la valeur obtenue doit respecter les
règles de l’attribut concerné. Les commentaires XML sont ignorés et perdus;
la seule instruction de traitement admise est la déclaration XML initiale,
avec la même règle d’encodage (attribut omis ou valeur UTF-8). Les sections
CDATA et toute autre instruction de traitement ou déclaration sont refusées.

La racine est `svg` sans namespace ou dans le namespace SVG exact
`http://www.w3.org/2000/svg`. Tous les éléments enfants ont le même choix de
namespace que la racine; les namespaces étrangers, les namespaces mélangés et
les attributs namespacés sont refusés. La racine exige `width` et `height`
positifs, finis, sans unité et de valeur absolue au plus égale à 1 000 000.
`viewBox` est facultatif; s’il est présent, il comporte quatre nombres finis
numériquement égaux à `0 0 width height`. Tout autre attribut de racine est
refusé.

Les formes sont des enfants directs sans enfant imbriqué. Les blancs XML de
formatage entre éléments (et le texte blanc seul) sont tolérés; tout contenu
textuel significatif est refusé. Les formes sont traitées dans leur ordre
documentaire, qui est conservé dans `elements`.

| Forme | Géométrie requise | Géométrie facultative | Règles supplémentaires |
| --- | --- | --- | --- |
| `rect` | `x`, `y`, `width`, `height` | `rx`, `ry` | `width` et `height` strictement positifs; `rx`/`ry`, s’ils sont présents, non négatifs. |
| `circle` | `cx`, `cy`, `r` | — | `r` strictement positif. |
| `ellipse` | `cx`, `cy`, `rx`, `ry` | — | `rx` et `ry` strictement positifs. |
| `line` | `x1`, `y1`, `x2`, `y2` | — | Les coordonnées peuvent être signées. |
| `polygon` | `points` | — | Au moins trois paires de points. |
| `polyline` | `points` | — | Au moins deux paires de points. |

Chaque forme doit porter sa géométrie requise afin que le JSON soit accepté
par le synthétiseur natif. Les attributs géométriques étrangers à la forme
et tous les attributs inconnus sont refusés. Les seules présentations admises
sont les attributs directs `fill`, `stroke`, `stroke-width` et `opacity`.
`fill`/`stroke` acceptent seulement `none`, `black`, `white`, `red`, `green`,
`blue`, `transparent` ou une couleur `#RRGGBB`. `stroke-width` doit être
strictement positif et `opacity` doit appartenir à `[0, 1]`. Les formes du
profil sont donc compatibles avec les contrôles du synthétiseur natif.

Les valeurs numériques sont des tokens décimaux complets, éventuellement
signés ou en notation exponentielle, finis, sans unité, et d’une valeur
absolue au plus égale à 1 000 000. `NaN`, les infinis et une valeur non nulle
qui sous-déborde à zéro sont refusés. `points` est converti en tableau JSON
plat de nombres organisé en paires `[x1, y1, x2, y2, ...]`. Les tokens de
`points` sont séparés par un ou plusieurs espaces XML (SP, TAB, LF ou CR), ou
par une virgule unique éventuellement entourée de ces espaces; les virgules
consécutives ou finales sont refusées. Le compte total est au plus 10 000
paires. Le document est limité à 1 000 formes et 1 001 nœuds XML éléments
(racine incluse), avec profondeur de parsing au plus 16.

Sont refusés : éléments imbriqués/groupes, tags ou attributs inconnus, unités,
CSS, `style`, `class`, présentation héritée, références externes, `path`,
texte visible, scripts, transformations, filtres, animations, et toute autre
construction hors profil. Une construction refusée n’est jamais supprimée
silencieusement pour produire une sortie partielle.

## JSON, pertes et composition

La sortie contient exactement `width`, `height` et `elements`; chaque forme
contient exactement son `type` et son objet `attributes`, selon le port du
synthétiseur natif. L’analyse vérifie et borne la sérialisation JSON complète
à 8 Mio avant de rendre le résultat visible. Le handler n’écrit pas dans le
fichier source.

L’ordre des formes est conservé, mais les lexèmes numériques, espaces,
commentaires, déclaration XML, fins de ligne, ordre lexical des attributs et
préfixes de namespace ne le sont pas. Le synthétiseur émet un nouveau document
SVG de primitives; aucun aller-retour octet par octet ni rendu identique dans
tous les lecteurs SVG n’est promis. Les styles hérités, ressources, formes et
sémantiques hors IR sont refusés, pas omis. L’analyse est déclarée à perte
(`known_loss`), avec `svg.synthesize.primitives` comme contrat inverse
composable uniquement sur ce sous-ensemble.

| Revue statique attendue | Validation comportementale |
| --- | --- |
| Le manifeste et le handler concordent sur l’ID, `analyze`, les ports/kinds/MIME/formats, cardinalités, paramètres et sortie nouvelle. | `DEFERRED_USER` |
| Le JSON émis est exactement le format attendu par `svg.synthesize.primitives`; les types, attributs et contraintes numériques correspondent statiquement à son contrat. | `DEFERRED_USER` |
| Le décodage UTF-8, le rejet des BOM/DTD/ENTITY/PI, les namespaces, le profil des éléments, points et styles, les caps et erreurs contrôlées sont relus sans lancer de parser. | `DEFERRED_USER` |
| Les formes restent ordonnées, les pertes lexicales sont déclarées, et aucune ressource hors profil n’est traitée ou éliminée en silence. | `DEFERRED_USER` |
| README, guide, manifeste, handler et cette grille décrivent le même sous-ensemble; le plugin reste optionnel et sans dépendance multimédia/IA. | `DEFERRED_USER` |

Aucune validation comportementale ou automatisée n’est marquée réussie. La
revue statique et `git diff --check` ne prouvent ni le parsing réel ni la
composition d’un plan. Les fichiers sources restent inchangés jusqu’à une
demande ultérieure de l’utilisateur pour tester ou exécuter le projet.
