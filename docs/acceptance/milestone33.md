# Grille d’acceptation — Jalon 33 : mapping SVG `viewBox` vers viewport

## Portée et statut

J33 étend l’opération existante `scene2d.analyze.svg-to-primitives` pour
projeter le repère d’un `viewBox` root dans le viewport défini par `width` et
`height`. Le kind, le format JSON `{width,height,elements}`, les ports et le
synthétiseur SVG natif restent inchangés.

Cette grille décrit une revue statique seulement. Les validations de parsing,
coordonnées, géométrie, approximation et composition restent
**`DEFERRED_USER`**. Aucun test automatisé n’est ajouté ou lancé. Aucun build,
install, import OWOW, CLI, runtime, handler, plugin, conversion ou rendu SVG
n’est exécuté pendant ce jalon. Les seules validations permises sont les
opérations Git statiques et `git diff --check`.

## Contrat root et mapping

| Élément | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Opération | `scene2d.analyze.svg-to-primitives`, un SVG `image/svg+xml`/`svg+xml` en entrée et un nouvel artefact `svg_primitive_spec`/JSON en sortie. Aucun paramètre ni nouveau format/port. | `DEFERRED_USER` |
| Dimensions viewport | `width` et `height` restent requis, positifs, finis, unitless et ≤ 1 000 000; ils restent `width` et `height` de l’IR JSON. | `DEFERRED_USER` |
| `viewBox` | Absent ou exactement quatre nombres SVG admis et finis : `min-x`, `min-y` signés, largeur et hauteur strictement positives. Les nombres et résultats intermédiaires respectent les limites déclarées. | `DEFERRED_USER` |
| `preserveAspectRatio` | Absent ou présent uniquement avec `viewBox`; valeur par défaut `xMidYMid meet`. Les neuf combinaisons xMin/xMid/xMax et YMin/YMid/YMax sont admises, avec `meet` implicite ou explicite. `none`, `slice`, `defer` et toute autre valeur sont refusés. | `DEFERRED_USER` |
| Échelle uniforme | Pour le viewBox `(vx, vy, vw, vh)` et le viewport `(W,H)`, `s = min(W/vw, H/vh)`. L’échelle est finie et strictement positive; l’aspect ratio est conservé. | `DEFERRED_USER` |
| Alignement | `dx = W - vw*s`, `dy = H - vh*s`; l’alignement choisit les facteurs `ax, ay` dans `{0, 0.5, 1}`. Le mapping vaut `x′ = s*x - s*vx + ax*dx`, `y′ = s*y - s*vy + ay*dy`. `xMidYMid` est centré par défaut. | `DEFERRED_USER` |
| Attributs incohérents | Un `preserveAspectRatio` sans `viewBox`, un viewBox mal formé, des dimensions non positives, des valeurs non finies ou un mode hors profil refusent le document entier; aucune sortie partielle. | `DEFERRED_USER` |

La revue statique doit confirmer l’accord entre le calcul du handler, le
manifeste, le guide et cette grille : dimensions de sortie du viewport,
échelle uniforme, offsets d’alignement et politique de rejet.

## Géométries, styles et chemins

| Famille | Attendu statique | Validation comportementale |
| --- | --- | --- |
| `rect` | Transformer `x/y`, dimensions et rayons `rx/ry` par le mapping. Les dimensions/rayons restent compatibles avec les règles positives/non négatives existantes. | `DEFERRED_USER` |
| `circle`, `ellipse` | Transformer les centres; multiplier chaque rayon par `s`, en gardant un cercle circulaire et des rayons d’ellipse positifs. | `DEFERRED_USER` |
| `line`, `polygon`, `polyline` | Transformer chaque coordonnée et préserver ordre, nombres de points et types. | `DEFERRED_USER` |
| `stroke-width` | Multiplier par l’échelle uniforme `s`; peinture, opacity et autres attributs restent régis par le profil existant. | `DEFERRED_USER` |
| Chemins Bézier J27 | La tolérance de flattening dans le repère source tient compte de `s`; après mapping, l’écart maximal déclaré reste ≤ 0,25 unité du viewport. | `DEFERRED_USER` |
| Arcs J32 | Le pas des cordes tient compte de `s`; après mapping, l’erreur maximale reste ≤ 0,25 unité du viewport, avec maximum 256 segments par arc et limites J27/J32 conservées. | `DEFERRED_USER` |
| Bornes | Les coordonnées, tailles, rayons, stroke-width et résultats calculés sont finis; les valeurs géométriques finales restent dans ±1 000 000. Tout dépassement rejette l’analyse entière. | `DEFERRED_USER` |

Les formes directes, primitives, styles simples et chemins conservent leurs
plafonds antérieurs : SVG source ≤ 8 Mio, sortie JSON ≤ 8 Mio, ≤ 1 000 formes,
≤ 10 000 paires de points, profondeur XML ≤ 16; chemins J27/J32 ≤ 10 000
commandes, ≤ 10 000 segments source et de sortie, Béziers ≤ 256 segments par
courbe/profondeur 16, arcs ≤ 256 cordes. Les limites exactes restent alignées
au handler et au manifeste.

## Compatibilité et limites

Les entrées sans `viewBox`, ainsi que les viewBox identité `0 0 width height`,
doivent conserver les valeurs et sérialisations J26–J32 byte-for-byte; la
revue doit confirmer que le cas identité ne réécrit pas inutilement les
nombres ou les chemins. Le noyau, le kind et le format du scene IR ne changent
pas.

J33 ne prend pas en charge les unités physiques, CSS, `slice`, `none`,
clipPaths, transformations explicites, imbrication ou SVG général. Il ne
restitue pas le `viewBox` ni la graphie lexicale source dans le JSON. Les
constructions inconnues sont refusées au lieu d’être ignorées. Aucune
équivalence de rendu indépendante n’est affirmée.

| Revue statique attendue | Validation comportementale |
| --- | --- |
| Le manifeste, le guide, le README, le handler et cette grille concordent sur les attributs root, le défaut xMidYMid meet, les neuf alignements, le mapping, scaling des géométries/styles, quotas et exclusions. | `DEFERRED_USER` |
| Les formes, stroke-width, chemins Bézier et arcs sont transformés une seule fois; la tolérance de sortie reste ≤0,25; les valeurs dérivées non finies/hors ±1e6 échouent sans artefact partiel. | `DEFERRED_USER` |
| Les documents sans viewBox et les viewBox identité gardent les sorties J26–J32 byte-for-byte; les branches précédentes et caps demeurent inchangés. | `DEFERRED_USER` |
| Aucune dépendance, aucun moteur de rendu, chemin CSS, unité physique, clipping ou transformation générale n’est ajouté implicitement. | `DEFERRED_USER` |

Les comparaisons conceptuelles sont [W3C SVG2 — viewports et
preserveAspectRatio](https://www.w3.org/TR/SVG/coords.html) et
[svgelements (MIT)](https://github.com/meerk40t/svgelements), qui annonce un
mapping de viewport et preserveAspectRatio. Aucun code, texte, asset ou
dépendance n’est repris. La revue BrowserOS est sans objet : J33 n’ajoute
aucune interface utilisateur.

Les conversions SVG et la composition avec le synthétiseur natif restent
**`DEFERRED_USER`** jusqu’à la fin du développement et une demande ultérieure.
