# SVG simple ↔ primitives JSON

Le plugin facultatif `examples/plugins/svg_primitive_reference/` ajoute une
opération d'analyse standard-library qui projette un petit profil de SVG dans
le port `scene` du synthétiseur natif `svg.synthesize.primitives`. Ce parcours
est explicite :

```text
SVG simple (svg+xml) → svg_primitive_spec (JSON) → nouveau SVG (svg+xml)
```

L'inverse réutilise le contrat natif; le plugin ne duplique pas son code. Cette
projection n'est ni un lecteur SVG général, ni un moteur de rendu, ni une
interprétation de texte en dessin. Elle ne lit pas les pixels, ne résout pas
les polices et ne charge pas de ressource.

## Contrat et port

| Opération | Entrée | Sortie |
| --- | --- | --- |
| `scene2d.analyze.svg-to-primitives` | Un artefact `svg_document`, `image/svg+xml`, format `svg+xml` | Un nouvel artefact `svg_primitive_spec`, `application/json`, format `json` |
| `svg.synthesize.primitives` (natif) | `svg_primitive_spec`, `application/json`, format `json` | Un nouvel artefact SVG, `image/svg+xml`, format `svg+xml` |

Le document source reste intact et verrouillé. Le JSON a exactement la forme
`{"width": nombre, "height": nombre, "elements": [...]}`. Chaque entrée de
`elements` est `{"type": forme, "attributes": attributs}`. Les types sont
`rect`, `circle`, `ellipse`, `line`, `polygon` et `polyline`. Les attributs
`points` deviennent une liste JSON plate de nombres, organisée en paires
`[x1, y1, x2, y2, ...]`. L'ordre des formes directes est conservé dans cette
liste, y compris leur ordre de superposition.

Le plugin est optionnel : l'inspection et la planification ne le chargent pas.
Pour obtenir ce chemin, l'opérateur doit explicitement consentir au fingerprint
du plugin et demander les opérations concernées. Aucun paquet, outil, modèle,
réseau ou GPU n'est requis ou installé; aucun coût externe n'est déclaré. Les
caps d'entrée sont des plafonds vérifiés par le handler, pas un confinement
strict du CPU ou du RSS d'un processus Python.

## Profil XML accepté

L'entrée est un document XML UTF-8 strict de 8 Mio au plus. Un BOM UTF-8 et
UTF-16 sont refusés. Une déclaration XML est facultative; si elle existe, elle
ne peut apparaître qu'au début du document. Son attribut `encoding` peut être
omis; s'il est présent, seule la valeur UTF-8 est admise. Les instructions de
traitement et les sections CDATA sont refusées; les commentaires XML bien
formés sont admis puis perdus. Les déclarations `DOCTYPE` et `ENTITY` sont
refusées. Les références prédéfinies XML et numériques sont décodées par le
parseur, puis la valeur résultante doit respecter les mêmes règles que toute
autre valeur. Aucun accès externe n'est effectué.

La racine est `svg`, sans namespace ou dans le namespace SVG exact
`http://www.w3.org/2000/svg`. Toutes les formes doivent utiliser le même choix
de namespace; les namespaces étrangers, les mélanges et les attributs
namespacés sont refusés. La racine exige `width` et `height`, positifs, finis,
sans unité et d'une valeur absolue au plus égale à 1 000 000. `viewBox` est
facultatif; s'il est présent, il contient exactement quatre nombres finis
numériquement égaux à `0 0 width height`. Tout autre attribut de racine est
refusé.

Les seuls éléments enfants sont des formes directes, sans enfant propre :

| Forme | Attributs géométriques requis | Attributs géométriques facultatifs |
| --- | --- | --- |
| `rect` | `x`, `y`, `width`, `height` | `rx`, `ry` (si présents, ≥0) |
| `circle` | `cx`, `cy`, `r` | — |
| `ellipse` | `cx`, `cy`, `rx`, `ry` | — |
| `line` | `x1`, `y1`, `x2`, `y2` | — |
| `polygon` | `points` avec au moins 3 paires | — |
| `polyline` | `points` avec au moins 2 paires | — |

`width`, `height` du rectangle et `r` du cercle doivent être strictement
positifs; `rx`/`ry` de rectangle, quand ils sont présents, doivent être ≥0.
Les rayons `rx` et `ry` de l'ellipse doivent être strictement positifs. Les
autres nombres géométriques peuvent être signés. Chaque forme doit porter au
moins un attribut géométrique. Les seules présentations admises
sont les attributs directs `fill`, `stroke`, `stroke-width` et `opacity`;
`style`, `class`, l'héritage CSS et les feuilles de style ne sont pas pris en
charge. `fill`/`stroke` acceptent seulement `none`, `black`, `white`, `red`,
`green`, `blue`, `transparent` ou une couleur `#RRGGBB`. `stroke-width` est
strictement positif; `opacity` appartient à `[0, 1]`.

Tous les nombres sont des décimaux finis (notation signée ou exposant admise),
avec valeur absolue ≤1 000 000. `NaN`, les infinis et un sous-débordement non
nul vers zéro sont refusés. Les nombres de `points` sont séparés par une ou
plusieurs espaces XML (SP, TAB, LF ou CR), ou par une virgule éventuellement
entourée de ces espaces. Le total est plafonné à 10 000 paires de points.
Le document peut contenir au plus 1 000 formes et profondeur XML 16.

Les blancs de formatage entre les formes sont ignorés. Un contenu textuel non
blanc, les tags ou attributs inconnus, les unités, namespaces étrangers,
groupes et tout nesting, `path`, texte visible, script, transformation,
filtre, animation et autre construction SVG non déclarée sont refusés. Les
commentaires et les blancs de mise en forme n'entrent pas dans l'IR. La limite
d'octets reste 8 Mio même si un document a peu de formes.

## Pertes et limites

L'IR conserve les dimensions, les formes dans leur ordre source, leurs
attributs géométriques et les présentations admises. Elle ne conserve pas les
commentaires, lexèmes d'origine, espaces XML, déclaration, préfixes ou ordre
lexical des attributs. Les styles hérités, références externes et formes hors
profil sont refusés; ils ne sont pas supprimés silencieusement. La synthèse
native écrit un nouveau document SVG et ne restitue pas la représentation
XML source octet par octet. Aucun trajet ne promet de préserver des
constructions qui ne figurent pas dans l'IR.

La revue de code et de documentation est statique. Aucune conversion SVG,
opération native, validation fonctionnelle ou rendu n'a été exécuté pour ce
jalon. Toutes ces validations restent **`DEFERRED_USER`** jusqu'à une demande
ultérieure de l'utilisateur.
