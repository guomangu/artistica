# Grille d’acceptation — Jalon 49 : échelles SVG anisotropes bornées

## Portée et statut

J49 étend l’attribut `transform` du profil SVG borné avec la mise à l’échelle
indépendante `scale(sx,sy)`. L’appel uniforme `scale(s)` de J48 reste pris en
charge avec `sy=sx`, de même que les translations J47. Les transformations
acceptées sont absorbées dans la géométrie normalisée avant le mapping
`viewBox`; le payload JSON `svg_primitive_spec` et ses consommateurs ne changent
pas.

Cette grille décrit des critères à confirmer par revue statique. Toute
validation comportementale reste **`DEFERRED_USER`** jusqu’à l’achèvement du
framework et une demande ultérieure. Le cahier des charges interdit avant cette
phase les tests, builds, imports et toute exécution du projet, du plugin ou du
handler. Aucune conversion SVG ou aucun rendu n’est lancé. Les seules
vérifications permises sont la revue statique, la lecture JSON et
`git diff --check`; aucune suite automatisée n’est créée ou exécutée.

## Grammaire et bornes

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Emplacement | Autoriser `transform` seulement sur une primitive admise ou un groupe `<g>`; refuser l’attribut sur la racine `svg`. | `DEFERRED_USER` |
| Fonction unique | Autoriser exactement un appel par attribut: un unique `translate(...)` ou `scale(...)`; plusieurs fonctions/liste dans le même attribut restent refusées. Des appels sur des ancêtres distincts peuvent se composer. | `DEFERRED_USER` |
| Nom et parenthèse | Les noms sont ASCII sensibles à la casse et valent exactement `translate` ou `scale` en minuscules; `(` suit immédiatement le nom. L’attribut peut être entouré des seuls espaces XML SP, TAB, CR ou LF, rognés. | `DEFERRED_USER` |
| Arguments de scale | Accepter un facteur `scale(s)` ou deux facteurs `scale(sx,sy)`. Si le second manque, `sy=sx`. | `DEFERRED_USER` |
| Séparateurs | Pour deux facteurs, accepter une virgule éventuellement entourée de SP/TAB/CR/LF, ou un ou plusieurs de ces espaces XML; rejeter les virgules ou arguments vides. | `DEFERRED_USER` |
| Facteurs | Chaque facteur est un nombre ASCII complet, unitless, fini, strictement positif et ≤1 000 000; zéro, facteur négatif ou valeur hors plage sont refusés. Respecter le parseur numérique partagé et rejeter le sous-débordement non nul vers zéro. | `DEFERRED_USER` |
| Facteurs cumulés | Composer les facteurs X/Y des groupes ancêtres et de l’élément courant; chaque produit cumulé doit rester fini, strictement positif et ≤1 000 000. Tout produit dérivé non représentable ou sous-débordant est refusé. | `DEFERRED_USER` |
| Fonction absente | Sans `transform`, conserver exactement les normalisations, ordre et sortie admis avant J49. Les cas J47 et J48 restent compatibles. | `DEFERRED_USER` |

## Composition et géométrie

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Ordre CTM | Composer la matrice du parent à gauche de la transformation locale (`CTM parent × transform local`). Pour `M=(sx,sy,tx,ty)`, la composition produit `sx=sx_parent×sx_local`, `sy=sy_parent×sy_local`, `tx=sx_parent×tx_local+tx_parent`, `ty=sy_parent×ty_local+ty_parent`. | `DEFERRED_USER` |
| Groupe imbriqué | Combiner chaque transformation de groupe dans l’ordre d’ascendance, puis celle de la primitive. Un scale parent multiplie la translation de l’enfant sur chaque axe correspondant. | `DEFERRED_USER` |
| Coordonnées | Appliquer `x'=sx×x+tx` et `y'=sy×y+ty` aux positions de l’espace utilisateur. | `DEFERRED_USER` |
| Rectangle | Multiplier `x`, `width` et `rx` par `sx`; multiplier `y`, `height` et `ry` par `sy`; conserver les règles positives/non négatives et vérifier les bords calculés. | `DEFERRED_USER` |
| Cercle et ellipse | Un cercle devient une ellipse si l’échelle cumulée de l’élément ou le mapping `viewBox` est anisotrope (`rx=sx×r`, `ry=sy×r`); il reste cercle lorsque les deux mappings sont uniformes. Appliquer séparément `sx`/`sy` aux rayons d’une ellipse. | `DEFERRED_USER` |
| Ligne, polygone et polyligne | Transformer chaque coordonnée X avec `sx` et chaque coordonnée Y avec `sy`, en préservant l’ordre des extrémités et paires de points. | `DEFERRED_USER` |
| Path | Après l’aplatissement existant, transformer chaque paire de points par axe et préserver le nombre, le type et l’ordre des primitives émises tant que les quotas sont respectés. | `DEFERRED_USER` |
| Tolérance des paths | Diviser la tolérance source déjà ajustée par le `viewBox` par `max(sx_cumulé, sy_cumulé)`, afin que l’erreur des Béziers et arcs après toutes les transformations reste ≤0,25 unité du viewport. | `DEFERRED_USER` |
| Mapping `viewBox` | Appliquer les échelles/offsets d’élément en espace utilisateur avant le mapping `viewBox`; vérifier ensuite finitude, limites et gardes existants du mapping. | `DEFERRED_USER` |
| Présentations | Garder les couleurs, `fill`, `stroke` et `opacity` sans transformation; appliquer les restrictions anisotropes de trait ci-dessous. | `DEFERRED_USER` |

## Traits sous anisotropie

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Scale élément anisotrope | Si l’échelle cumulée des groupes/primitive a `sx != sy`, refuser toute peinture `stroke` visible ainsi que tout `stroke-width` explicite ou hérité. | `DEFERRED_USER` |
| `viewBox` anisotrope | Si le mapping `viewBox` a des facteurs différents X/Y, conserver le refus J34 des traits visibles et de tout `stroke-width` explicite, y compris si le scale de l’élément est uniforme. | `DEFERRED_USER` |
| Trait invisible | `stroke="none"`, `stroke="transparent"` ou un `opacity` effectif normalisé à zéro rend la peinture stroke invisible; le garde ne refuse pas le stroke invisible à lui seul. | `DEFERRED_USER` |
| Largeur explicite | Refuser `stroke-width` explicite sous anisotropie même si `stroke` est `none`/`transparent` ou `opacity=0`; l’IR ne représente pas une largeur de trait scalaire transformée différemment selon l’axe. | `DEFERRED_USER` |
| Trait uniforme | Lorsque scale d’élément et mapping `viewBox` sont tous deux uniformes, garder la règle J48 qui multiplie `stroke-width` effectif par l’échelle cumulée uniforme. | `DEFERRED_USER` |

## Rejets obligatoires

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Racine | Refuser `transform` sur `svg`, avec ou sans `viewBox`. | `DEFERRED_USER` |
| Fonction | Refuser listes, plusieurs fonctions dans un attribut, `rotate`, `matrix`, `skewX`, `skewY` et noms non pris en charge. | `DEFERRED_USER` |
| Facteurs hors profil | Refuser `scale(0)`, tout facteur négatif, deux facteurs nuls/incomplets et valeurs de scale hors plage. | `DEFERRED_USER` |
| Syntaxe CSS | Refuser `transform` dans le style inline J46; ne pas élargir l’allowlist `style`, les feuilles de style ou les règles CSS. | `DEFERRED_USER` |
| Arguments | Refuser unités, pourcentages, `calc()`, argument vide/excédentaire, séparateurs invalides, parenthèses/noms mal formés, casse différente ou espace avant `(`. | `DEFERRED_USER` |
| Valeurs dérivées | Refuser produit cumulatif, translation, coordonnée, dimension, rayon, bord ou largeur de trait non fini, sous-débordé ou hors limites ±1 000 000; ne pas clamper. | `DEFERRED_USER` |
| Budgets | Garder les quotas existants d’entrée/sortie, groupes, primitives, points, commandes/segments de paths et profondeur. Si le raffinement requis des courbes dépasse un quota, faire échouer l’analyse entière. | `DEFERRED_USER` |
| Aucun résultat partiel | Toute transformation invalide ou opération hors limites échoue sans géométrie ni artefact JSON partiels. | `DEFERRED_USER` |

## Compatibilité des profils antérieurs

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| J33–J36 — `viewBox` et unités | Garder le mapping et la conversion des unités; appliquer d’abord les transformations d’élément en espace utilisateur. | `DEFERRED_USER` |
| J34 — mapping anisotrope | Maintenir le refus des traits visibles et de `stroke-width` explicite dès que le mapping `viewBox` est anisotrope. | `DEFERRED_USER` |
| J37 — paths multiples | Maintenir `fill="none"` effectif explicitement défini et une opacité absente ou exactement égale à 1. | `DEFERRED_USER` |
| J41/J42/J45 — opacité et couleurs | Garder parseurs, conversions et refus précédents, notamment RGB/HSL en pourcentage, limites, absence de clamp et sous-débordements. | `DEFERRED_USER` |
| J43/J44 — groupes | Préserver l’ordre documentaire, l’aplatissement préfixe, l’héritage des trois paints et plafonds de groupes/profondeur. | `DEFERRED_USER` |
| J46 — style inline | Préserver la grammaire bornée, la cascade par élément et l’héritage de `fill`/`stroke`/`stroke-width`; `transform` CSS reste hors allowlist. | `DEFERRED_USER` |
| J47 — translation | Garder le profil exact de `translate()`; les translations enfant sont affectées séparément par les échelles X/Y parent selon l’ordre CTM. | `DEFERRED_USER` |
| J48 — scale uniforme | Garder `scale(s)` avec `sx=sy`, y compris la mise à l’échelle de `stroke-width` et la tolérance de path; sans anisotropie, préserver les sorties J48. | `DEFERRED_USER` |
| IR et consommateurs | Conserver `{width,height,elements}` et le contrat `svg_primitive_spec`; synthétiseur SVG natif et consommateur PDF inchangés. Les échelles sont absorbées dans les coordonnées et dimensions. | `DEFERRED_USER` |

## Revue statique et alignement

La revue compare le parseur, le manifeste JSON, le README, le guide
`svg-primitive-bridge.md` et cette grille. Elle vérifie la grammaire et les séparateurs,
composition parent × local, transformations par axe, cercle/ellipse, limites
de trait, tolérance de path, bornes et compatibilité J34/J47/J48. Le manifeste
doit rester du JSON valide; aucune dépendance ni modification du contrat natif
n’est ajoutée.

Aucun test automatisé n’est ajouté ou lancé. Aucun build, import, exécution de
projet/plugin/handler, conversion ou rendu n’est effectué. Les résultats
comportementaux demeurent **`DEFERRED_USER`** jusqu’à l’achèvement du framework
et une demande ultérieure.
