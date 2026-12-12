# Grille d’acceptation — Jalon 47 : translations SVG bornées

## Portée et statut

J47 étend le profil du pont SVG avec une seule opération de translation `translate()`
par attribut `transform`, sur les primitives prises en charge et les groupes `<g>`.
Elle déplace la géométrie en coordonnées utilisateur avant le mapping `viewBox`;
elle n’ajoute pas de moteur de transformations générales.

Cette grille décrit des critères à confirmer par revue statique. Toute validation
comportementale reste **`DEFERRED_USER`** jusqu’à l’achèvement du framework et
une demande ultérieure. Le cahier des charges interdit avant cette phase les
tests, builds, imports et toute exécution du projet, du plugin ou du handler.
Aucune conversion SVG ou aucun rendu n’est lancé. Les seules vérifications
permises sont la revue statique, la lecture JSON et `git diff --check`; aucune
suite automatisée n’est créée ou exécutée.

## Grammaire et bornes

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Emplacement | Autoriser `transform` seulement sur une primitive admise ou un groupe `<g>`; la racine `svg` ne l’accepte pas. | `DEFERRED_USER` |
| Fonction | Accepter exactement un appel par attribut `transform`; le nom ASCII est sensible à la casse et vaut exactement `translate` en minuscules, avec `(` immédiatement adjacent au nom. Aucun espace n'est permis entre les deux. L'attribut peut être entouré d'espaces XML SP, TAB, CR ou LF, qui sont rognés. | `DEFERRED_USER` |
| Argument unique | `translate(x)` est équivalent à `translate(x,0)`. | `DEFERRED_USER` |
| Liste d’arguments | Dans les parenthèses, les espaces XML SP, TAB, CR ou LF peuvent être rognés autour de la liste d’arguments. Deux nombres sont séparés par un ou plusieurs de ces espaces, ou par une virgule éventuellement entourée de ces espaces. Aucun autre espace, notamment FF, n’est admis. | `DEFERRED_USER` |
| Nombres | Les arguments sont des nombres ASCII complets, sans unité, finis et chacun dans `[-1 000 000, 1 000 000]`; respecter les limites lexicales du parseur numérique partagé. | `DEFERRED_USER` |
| Offset cumulé | Après ajout des décalages de groupes ancêtres et de l’attribut de la feuille, chaque composante cumulée reste finie et dans `[-1 000 000, 1 000 000]`. | `DEFERRED_USER` |
| Coordonnées déplacées | Toute coordonnée source après translation, et toute coordonnée après mapping `viewBox`, doit respecter la finitude et les bornes numériques existantes. | `DEFERRED_USER` |
| Fonction absente | Sans attribut `transform`, garder exactement la normalisation, l’ordre et la sortie JSON admis avant J47. | `DEFERRED_USER` |

## Composition et géométrie

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Groupe unique | Appliquer la translation du groupe à toutes ses primitives descendantes. | `DEFERRED_USER` |
| Groupes imbriqués | Ajouter les offsets des groupes ancêtres puis celui de chaque groupe descendant; ajouter ensuite la translation locale éventuelle de la primitive. | `DEFERRED_USER` |
| Ordre avec `viewBox` | Résoudre la translation en coordonnées d’utilisateur avant le mapping `viewBox`; continuer d’appliquer au résultat les vérifications existantes du mapping. | `DEFERRED_USER` |
| Rectangle | Déplacer `x` et `y`; ne modifier ni `width`, ni `height`, ni les rayons `rx`/`ry`. | `DEFERRED_USER` |
| Cercle et ellipse | Déplacer leur centre; conserver `r`, `rx` et `ry`, et garder un cercle comme cercle. | `DEFERRED_USER` |
| Ligne | Déplacer les deux extrémités. | `DEFERRED_USER` |
| Polygone et polyligne | Déplacer chaque paire de coordonnées en conservant l’ordre des points. | `DEFERRED_USER` |
| Path | Après l’aplatissement existant des commandes prises en charge, déplacer chaque paire de points et conserver l’ordre des sous-chemins. | `DEFERRED_USER` |
| Présentations | Ne pas transformer les valeurs de paint ni modifier la résolution `fill`/`stroke`/`stroke-width`/`opacity` de J46. | `DEFERRED_USER` |

## Rejets obligatoires

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Racine | Refuser `transform` sur `svg`, y compris quand il contient un `viewBox`. | `DEFERRED_USER` |
| Liste de fonctions | Refuser plusieurs fonctions dans un même attribut, notamment `translate(...) translate(...)` ou une combinaison avec une autre fonction. | `DEFERRED_USER` |
| Autres fonctions | Refuser `rotate`, `scale`, `matrix`, `skewX`, `skewY` et tout nom non pris en charge. | `DEFERRED_USER` |
| Syntaxe CSS | Refuser la propriété `transform` dans le style inline J46 ainsi que toute feuille ou règle CSS; J47 ne modifie pas l’allowlist du style. | `DEFERRED_USER` |
| Unités et lexèmes | Refuser arguments avec unités, tokens numériques incomplets, non ASCII, non finis, hors limites ou suffixés de texte. | `DEFERRED_USER` |
| Arity, nom et séparateurs | Refuser zéro ou plus de deux arguments, argument vide, virgule initiale/finale/répétée, séparateur manquant, parenthèses mal formées, nom avec une casse différente ou espace avant `(`. | `DEFERRED_USER` |
| Coordonnées hors bornes | Refuser si le cumul ou une coordonnée déplacée excède les limites, devient non finie ou dépasse les bornes après mapping; ne pas clamp. | `DEFERRED_USER` |
| Aucun résultat partiel | Toute déclaration `transform` invalide ou opération hors limites fait échouer l’analyse entière, sans forme ni artefact JSON partiels. | `DEFERRED_USER` |

## Compatibilité des profils antérieurs

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| J33–J36 — viewBox et longueurs | Le mapping du viewport et la conversion des unités gardent leurs règles; la translation s’applique avant le mapping et ne relâche aucune borne. | `DEFERRED_USER` |
| J34 — mapping anisotrope | Conserver le refus des traits visibles et de `stroke-width` explicite sous `preserveAspectRatio="none"` anisotrope. | `DEFERRED_USER` |
| J37 — paths multiples | Conserver l’exigence d’un `fill` effectif explicitement `none` et d’une opacité absente ou exactement égale à 1. | `DEFERRED_USER` |
| J41/J42/J45 — opacity et couleurs | Garder les parseurs, conversions et refus précédents, notamment RGB/HSL en pourcentage, limites, absence de clamp et sous-débordements. | `DEFERRED_USER` |
| J43/J44 — groupes | Préserver l’ordre documentaire, l’aplatissement préfixe, l’héritage des trois paints et les plafonds de groupes et profondeur. | `DEFERRED_USER` |
| J46 — style inline | Préserver la grammaire bornée, la cascade par élément et l’héritage fill/stroke/stroke-width; CSS `transform` reste hors liste. | `DEFERRED_USER` |
| Budgets | Préserver les plafonds existants d’entrée/sortie, groupes, primitives, nœuds XML, profondeur, points, commandes et segments de path. | `DEFERRED_USER` |

## Revue statique et alignement

La revue compare le parseur du handler, le manifeste JSON, le README, le guide
`svg-primitive-bridge.md` et cette grille. Elle vérifie l’emplacement permis de
`transform`, la grammaire exacte de `translate`, la composition des offsets,
leur application avant `viewBox`, les bornes et la conservation des dimensions,
ainsi que tous les refus et les gardes précédents. Le manifeste doit rester du
JSON valide et ne déclarer aucune dépendance nouvelle.

Aucun test automatisé n’est ajouté ou lancé. Aucun build, import, exécution de
projet/plugin/handler, conversion ou rendu n’est effectué. Les résultats
comportementaux demeurent **`DEFERRED_USER`** jusqu’à l’achèvement du framework
et une demande ultérieure.
