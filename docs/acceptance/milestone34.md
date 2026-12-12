# Grille d’acceptation — Jalon 34 : `preserveAspectRatio="none"`

## Portée et statut

J34 étend le mapping `viewBox` vers viewport SVG par l’échelle non uniforme
`preserveAspectRatio="none"`, pour l’opération existante
`scene2d.analyze.svg-to-primitives`. Le kind, le format JSON
`{width,height,elements}`, les ports et le synthétiseur natif restent inchangés.

Cette grille consigne une revue statique seulement. Les validations de parsing,
coordonnées, géométrie, approximation et composition restent
**`DEFERRED_USER`**. Aucun test automatisé n’est ajouté ou lancé. Aucun build,
install, import OWOW, CLI, runtime, handler, plugin, conversion ou rendu SVG
n’est exécuté pendant le développement. `git diff --check` et les revues
statiques sont les seules validations de ce jalon.

## Contrat root et mapping

| Élément | Attendu statique | Validation comportementale |
| --- | --- | --- |
| `viewBox` | Quatre nombres finis : `min-x`, `min-y` signés, largeur et hauteur strictement positives. Les sources et résultats restent dans les bornes déclarées ±1 000 000. | `DEFERRED_USER` |
| `preserveAspectRatio` | `none` est accepté uniquement avec un `viewBox` et comme token unique. `none meet`, `none slice`, `none defer`, les séparateurs hors profil et les autres valeurs restent refusés. Sans valeur, J33 conserve son défaut `xMidYMid meet`. | `DEFERRED_USER` |
| Échelles | `sx = W / viewBoxWidth` et `sy = H / viewBoxHeight`, finies et strictement positives. Les dimensions root `W/H` restent les dimensions du viewport dans la sortie. | `DEFERRED_USER` |
| Translation | `tx = -min-x × sx`, `ty = -min-y × sy`. Chaque coordonnée devient `x′ = x × sx + tx` et `y′ = y × sy + ty`. | `DEFERRED_USER` |
| Mode uniforme | Si `sx == sy`, le traitement reste celui d’une échelle uniforme; les strokes gardent le comportement permis par J33. Les entrées J26–J33 gardent leurs sorties antérieures. | `DEFERRED_USER` |
| Mode anisotrope | Si `sx != sy`, la scène ne doit avoir aucun stroke visible et ne doit pas déclarer `stroke-width`, même si celui-ci vaut zéro ou si le stroke est `none`. Toute forme non représentable par l’IR échoue en entier. | `DEFERRED_USER` |
| Valeurs refusées | Une valeur source ou dérivée non finie, hors ±1 000 000, une échelle non positive, un viewBox mal formé ou `preserveAspectRatio` sans `viewBox` refuse le document entier, sans artefact partiel. | `DEFERRED_USER` |

La revue statique doit confirmer l’accord entre le handler, le manifeste, le
guide et cette grille sur la grammaire de `none`, les deux échelles, la
translation, la condition de stroke et la conservation des dimensions viewport.

## Géométries, styles et chemins

| Famille | Attendu statique | Validation comportementale |
| --- | --- | --- |
| `rect` | Transformer `x`, `width` et `rx` par `sx`, `y`, `height` et `ry` par `sy`. Quand un seul de `rx/ry` est indiqué, recopier cette valeur à l’autre axe selon SVG avant de borner les rayons à la moitié des dimensions respectives, puis appliquer le scaling par axe. | `DEFERRED_USER` |
| `circle` et `ellipse` | Transformer le centre par axe. En anisotropie, représenter un `circle` comme une `ellipse` de rayons `r × sx` et `r × sy`; transformer séparément les rayons d’une ellipse. En mode uniforme, garder la représentation circulaire existante. | `DEFERRED_USER` |
| `line`, `polygon`, `polyline` | Transformer toutes les coordonnées X par `sx` et Y par `sy`; conserver ordre, nombre de points et caractère ouvert/fermé. | `DEFERRED_USER` |
| `path` J27/J32 | Aplatir dans l’espace source avec une tolérance `0.25 / max(sx, sy)` en mode anisotrope, puis transformer chaque point par axe. L’erreur déclarée après mapping reste ≤ 0,25 unité du viewport. | `DEFERRED_USER` |
| Budgets | Garder les quotas existants de formes, points, commandes, segments, courbes Bézier (≤256 cordes, profondeur 16) et arcs (≤256 cordes). Si l’erreur ne peut être démontrée sous ces plafonds, refuser l’opération. | `DEFERRED_USER` |
| Stroke | En mode anisotrope, un stroke peint visible ou tout `stroke-width` explicite provoque un refus; les traits ne peuvent pas être conservés exactement par la largeur scalaire de l’IR. En mode uniforme, multiplier `stroke-width` par l’échelle commune comme en J33. | `DEFERRED_USER` |
| Bornes | Les coordonnées, dimensions, rayons, échelles et résultats calculés sont finis et dans ±1 000 000. Un dépassement refuse l’analyse entière. | `DEFERRED_USER` |

Les autres limites J26–J33 restent applicables : source ≤ 8 Mio, sortie JSON
≤ 8 Mio, ≤ 1 000 formes, ≤ 10 000 paires de points, profondeur XML ≤ 16; les
chemins restent bornés à 10 000 commandes, 10 000 segments source et de sortie,
256 segments par courbe Bézier, profondeur 16, et 256 cordes par arc.

## Compatibilité, pertes et exclusions

Les cas sans `viewBox`, avec `viewBox` identité et tous les documents J26–J33
acceptés doivent conserver octet pour octet leurs sorties établies. La branche
`none` est la seule extension nouvelle. Le mode uniforme ne convertit pas les
cercles en ellipses.

La scène JSON absorbe le viewBox, ses échelles et sa translation; elle ne
conserve pas la valeur source `preserveAspectRatio`, la forme `circle` sous
anisotropie, ni la graphie lexicale. Les courbes Bézier et arcs restent des
approximations polygonales/polyline; aucune équivalence visuelle arbitraire
n’est promise. Un stroke anisotrope est refusé plutôt que transformé de façon
approximative. CSS, transformations SVG explicites, imbrication, clipping,
unités physiques et rendu SVG général restent hors profil.

| Revue statique attendue | Validation comportementale |
| --- | --- |
| Le handler, le manifeste, le guide, le README et cette grille concordent sur `none`, sx/sy, translation, géométries, circle→ellipse, normalisation des rayons `rect`, strokes, bornes et refus. | `DEFERRED_USER` |
| La tolérance de chemins tient compte de l’échelle maximale; les quotas J27/J32 et toutes les bornes continuent à s’appliquer avant émission de l’artefact. | `DEFERRED_USER` |
| Toutes les entrées valides avant J34 conservent le JSON antérieur byte-for-byte; la nouvelle branche anisotrope n’altère pas le comportement uniforme. | `DEFERRED_USER` |
| Aucune dépendance ni fonction SVG non déclarée n’est introduite. | `DEFERRED_USER` |

La référence de sémantique est [W3C SVG2 — viewports et
`preserveAspectRatio`](https://www.w3.org/TR/SVG/coords.html). Aucune
dépendance, aucun code ni asset externe n’est repris. La revue BrowserOS est
sans objet : J34 ne modifie pas une interface utilisateur.

Les conversions SVG et la composition avec le synthétiseur natif restent
**`DEFERRED_USER`** jusqu’à l’achèvement du développement et une demande
ultérieure.
