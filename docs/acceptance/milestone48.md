# Grille d’acceptation — Jalon 48 : mise à l’échelle SVG uniforme bornée

## Portée et statut

J48 étend l’attribut `transform` du profil SVG borné avec une seule fonction
`scale(s)` uniforme et positive, en complément de `translate()`. Une primitive
prise en charge ou un groupe `<g>` peut porter exactement une opération de
transformation; les matrices générales et les listes de fonctions ne sont pas
prises en charge. La géométrie normalisée absorbe la transformation avant le
mapping `viewBox`; le contrat JSON `svg_primitive_spec` ne change pas.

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
| Fonction unique | Autoriser exactement un appel par attribut: un unique `translate(...)` ou un unique `scale(...)`, jamais les deux dans le même attribut. Les opérations peuvent être imbriquées sur différents éléments. | `DEFERRED_USER` |
| Nom et parenthèse | Les noms sont ASCII sensibles à la casse et valent exactement `translate` ou `scale` en minuscules; `(` doit suivre immédiatement le nom, sans espace. L’attribut peut être entouré d’espaces XML SP, TAB, CR ou LF rognés. | `DEFERRED_USER` |
| Arguments de `scale` | Exiger un seul argument `s`; aucune forme à deux axes n’est admise. Dans les parenthèses, les blancs XML SP, TAB, CR ou LF peuvent être rognés autour de l’argument. | `DEFERRED_USER` |
| Facteur | `s` est un nombre ASCII complet et unitless, fini, strictement positif et ≤1 000 000; il suit le parseur numérique partagé, notamment le refus de tout sous-débordement non nul vers zéro. | `DEFERRED_USER` |
| Facteur cumulé | Composer les facteurs des ancêtres et de l’élément courant; le produit doit rester fini, strictement positif et ≤1 000 000. Tout facteur dérivé non représentable ou sous-débordant est refusé. | `DEFERRED_USER` |
| Fonction absente | Sans `transform`, conserver exactement la normalisation, l’ordre et la sortie JSON admis avant J48. Un `translate()` seul conserve la sémantique J47. | `DEFERRED_USER` |

## Composition et géométrie

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Ordre CTM | Composer la matrice du parent à gauche de la transformation locale (`CTM parent × transform local`). Une échelle héritée multiplie donc la translation des groupes descendants et de la primitive. | `DEFERRED_USER` |
| Groupe imbriqué | Combiner chaque transformation de groupe dans l’ordre d’ascendance, puis la transformation locale éventuelle de la primitive. Un seul appel reste permis par élément. | `DEFERRED_USER` |
| Coordonnées | Pour l’échelle cumulée `s` et la translation composée `(tx, ty)`, transformer les coordonnées par `x' = s × x + tx` et `y' = s × y + ty`. | `DEFERRED_USER` |
| Dimensions et rayons | Multiplier par `s` les largeurs, hauteurs, rayons et rayons d’arrondi; préserver les contraintes positives/non négatives après transformation. Un cercle uniforme reste un cercle. | `DEFERRED_USER` |
| Trait | Multiplier `stroke-width` effectif par `s`; ne pas modifier la peinture, `opacity`, ni les autres valeurs de présentation. | `DEFERRED_USER` |
| Points et lignes | Appliquer la transformation à chaque extrémité de ligne et paire de points, dans l’ordre d’origine. | `DEFERRED_USER` |
| Path | Appliquer la transformation aux points des sous-chemins après l’aplatissement existant; conserver le nombre, le type et l’ordre des primitives émises tant que les mêmes budgets sont respectés. | `DEFERRED_USER` |
| Mapping `viewBox` | Normaliser la géométrie puis appliquer la matrice cumulée en espace utilisateur avant le mapping `viewBox`; valider ensuite les coordonnées/résultats du mapping comme auparavant. | `DEFERRED_USER` |
| Tolérance des paths | Diviser la tolérance d’aplatissement liée au `viewBox` par l’échelle cumulée, afin que l’erreur des Béziers et arcs après transformation reste ≤0,25 unité du viewport. | `DEFERRED_USER` |

## Rejets obligatoires

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Racine | Refuser `transform` sur `svg`, avec ou sans `viewBox`. | `DEFERRED_USER` |
| Fonction | Refuser les listes, plusieurs fonctions dans le même attribut, les autres opérations et noms inconnus, notamment `rotate`, `matrix`, `skewX` et `skewY`. | `DEFERRED_USER` |
| Échelle hors profil | Refuser `scale(0)`, toute valeur négative, `scale(sx,sy)` et `scale(sx sy)`, même si les deux facteurs sont égaux. | `DEFERRED_USER` |
| Syntaxe CSS | Refuser `transform` dans le style inline J46; ne pas élargir l’allowlist `style`, les feuilles de style ou les règles CSS. | `DEFERRED_USER` |
| Arguments | Refuser unités, pourcentages, valeurs `calc()`, argument vide ou excédentaire, séparateurs invalides, parenthèses/noms mal formés, casse différente ou espace avant `(`. | `DEFERRED_USER` |
| Résultats dérivés | Refuser tout produit cumulatif, coordonnée, dimension, rayon, épaisseur de trait ou bord calculé non fini, sous-débordé ou hors des limites ±1 000 000; ne pas clamper. | `DEFERRED_USER` |
| Budgets | Garder les quotas existants d’entrée, groupes, primitives, points, commandes/segments de path et sortie. Si le raffinement requis des courbes dépasse un plafond, faire échouer l’analyse entière. | `DEFERRED_USER` |
| Aucun résultat partiel | Toute transformation invalide ou opération hors limites échoue sans géométrie ni artefact JSON partiels. | `DEFERRED_USER` |

## Compatibilité des profils antérieurs

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| J33–J36 — `viewBox` et unités | Garder le mapping et la conversion des unités; appliquer d’abord l’échelle/translation élémentaire en espace utilisateur. | `DEFERRED_USER` |
| J34 — mapping anisotrope | Maintenir le refus des traits visibles et de `stroke-width` explicite sous `preserveAspectRatio="none"` anisotrope. | `DEFERRED_USER` |
| J37 — paths multiples | Maintenir `fill="none"` effectif explicitement défini et une opacité absente ou exactement égale à 1. | `DEFERRED_USER` |
| J41/J42/J45 — opacité et couleurs | Garder les parseurs, conversions et refus précédents, notamment RGB/HSL en pourcentage, limites, absence de clamp et sous-débordements. | `DEFERRED_USER` |
| J43/J44 — groupes | Préserver l’ordre documentaire, l’aplatissement préfixe, l’héritage des trois paints et les plafonds de groupes et profondeur. | `DEFERRED_USER` |
| J46 — style inline | Préserver la grammaire bornée, la cascade par élément et l’héritage de `fill`/`stroke`/`stroke-width`; `transform` CSS reste hors allowlist. | `DEFERRED_USER` |
| J47 — translation | Garder le profil exact de `translate()`; les translations imbriquées sont multipliées par l’échelle cumulée du parent selon l’ordre CTM. | `DEFERRED_USER` |
| IR et consommateurs | Conserver `{width,height,elements}` et le contrat `svg_primitive_spec`; le synthétiseur SVG natif et le consommateur PDF ne changent pas. Les échelles sont absorbées dans la géométrie. | `DEFERRED_USER` |

## Revue statique et alignement

La revue compare le parseur, le manifeste JSON, le README, le guide
`svg-primitive-bridge.md` et cette grille. Elle vérifie la grammaire de
`scale(s)`, l’ordre de composition des matrices imbriquées, l’échelle des
coordonnées, dimensions, rayons et traits, la tolérance des paths, les limites
et tous les refus. Le manifeste doit rester un JSON valide; aucune dépendance
ni modification du contrat natif n’est ajoutée.

Aucun test automatisé n’est ajouté ou lancé. Aucun build, import, exécution de
projet/plugin/handler, conversion ou rendu n’est effectué. Les résultats
comportementaux demeurent **`DEFERRED_USER`** jusqu’à l’achèvement du framework
et une demande ultérieure.
