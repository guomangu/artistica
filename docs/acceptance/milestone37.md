# Grille d’acceptation — Jalon 37 : sous-chemins SVG vers primitives

## Portée et statut

J37 étend l’opération existante `scene2d.analyze.svg-to-primitives` pour
représenter plusieurs sous-chemins dans un même élément `<path d>`. Chaque
sous-chemin devient une primitive JSON `polygon` ou `polyline` indépendante,
dans l’ordre source. Le format reste `{width,height,elements}` et aucun
nouveau kind ni type IR n’est introduit.

Cette grille consigne une revue statique seulement. Les validations de
parsing, géométrie, styles, budgets et composition restent
**`DEFERRED_USER`**. Aucun test automatisé n’est ajouté ou lancé. Aucun build,
install, import OWOW, CLI, runtime, handler, plugin, conversion ou rendu SVG
n’est exécuté pendant le développement. `git diff --check` et les revues
statiques sont les seules validations de ce jalon.

## Grammaire et décomposition

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Début du chemin | `d` commence par `M/m`; un chemin vide ou sans sous-chemin valide est refusé. | `DEFERRED_USER` |
| Départ ultérieur | Une commande `M/m` ultérieure termine le sous-chemin courant et en ouvre un autre. Les paires supplémentaires après un même `M/m` restent des segments `L/l` implicites. | `DEFERRED_USER` |
| Coordonnées relatives | `m` ultérieur se base sur le point courant du chemin; après `Z/z`, le point courant est le départ du sous-chemin fermé précédent. | `DEFERRED_USER` |
| Ordre | L’ordre des sous-chemins et des formes est conservé; les primitives d’un `<path>` remplacent cet élément à sa position dans `elements`. | `DEFERRED_USER` |
| Primitive fermée | Un sous-chemin terminé par `Z/z` devient un `polygon`; le point initial répété en fin de liste est retiré. | `DEFERRED_USER` |
| Primitive ouverte | Un sous-chemin sans `Z/z` devient un `polyline`. | `DEFERRED_USER` |
| Minimum de points | Une polyline possède au moins deux paires après normalisation; un polygon en possède au moins trois après retrait d’un éventuel point terminal égal au départ. | `DEFERRED_USER` |
| Sous-chemin vide | Un départ sans segment, deux `M/m` consécutifs ou une fermeture qui ne produit pas assez de points est refusé; aucune géométrie vide n’est ignorée silencieusement. | `DEFERRED_USER` |
| Après fermeture | `Z/z` ferme le sous-chemin courant. La fin du chemin est admise; sinon, seul un nouveau `M/m` peut suivre. Toute continuation par un autre token ou une autre commande est refusée. | `DEFERRED_USER` |

Les commandes admises pour chaque sous-chemin restent celles de J27/J32 :
`M/m`, `L/l`, `H/h`, `V/v`, `C/c`, `S/s`, `Q/q`, `T/t`, `A/a` et `Z/z`.
Les répétitions implicites de paramètres, le lexique numérique, les flags
accolés des arcs, les corrections de rayons et l’aplatissement déterministe
conservent leurs règles. Les commandes et séparateurs hors profil restent
refusés.

## Conditions de décomposition et styles

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Un seul sous-chemin | Il garde le type, les attributs, les points et la sérialisation JSON établis avant J37, byte-for-byte. | `DEFERRED_USER` |
| Plusieurs sous-chemins : remplissage | L’attribut direct `fill="none"` est requis explicitement. L’absence de `fill`, qui utiliserait la peinture de remplissage par défaut, ne satisfait pas cette condition. | `DEFERRED_USER` |
| Plusieurs sous-chemins : opacité | `opacity` doit être absente ou analyser exactement à `1`; les valeurs de groupe semi-transparent, y compris `0`, sont refusées après décomposition. | `DEFERRED_USER` |
| Styles stroke | Les attributs directs `stroke` et `stroke-width` admis sont recopiés sur chaque primitive de sous-chemin, dans le même ordre de peinture. Les contraintes J34 restent applicables aux viewports anisotropes. | `DEFERRED_USER` |
| Remplissage composé | Les sous-chemins remplis, les trous et la sémantique `fill-rule` restent hors profil : séparer les contours ne doit pas changer silencieusement leur remplissage combiné. | `DEFERRED_USER` |
| Opacité de groupe | Une opacité différente de 1 peut changer le résultat lorsqu’un chemin composé est peint comme plusieurs éléments; elle reste refusée pour plusieurs sous-chemins. | `DEFERRED_USER` |

## Budgets, bornes et atomicité

| Ressource | Plafond ou règle | Validation comportementale |
| --- | --- | --- |
| Entrée SVG | 8 Mio maximum. | `DEFERRED_USER` |
| Formes XML source | 1 000 au plus, avant expansion des chemins. | `DEFERRED_USER` |
| Primitives JSON émises | 1 000 au plus au total, après expansion de tous les sous-chemins. | `DEFERRED_USER` |
| Commandes de chemin | 10 000 au plus au total. Les `M/m` ultérieurs comptent dans ce budget. | `DEFERRED_USER` |
| Segments source | 10 000 au plus au total. | `DEFERRED_USER` |
| Segments aplatis émis | 10 000 au plus au total, arcs et courbes inclus. | `DEFERRED_USER` |
| Points | 10 000 paires au plus au total après normalisation de tous les sous-chemins et primitives. | `DEFERRED_USER` |
| Courbes Bézier | 256 cordes maximum par courbe et profondeur de subdivision 16; tolérance viewport J27/J34 conservée. | `DEFERRED_USER` |
| Arcs elliptiques | 256 cordes maximum par arc avec la tolérance viewport J32/J34 conservée. | `DEFERRED_USER` |
| Sortie JSON | 8 Mio maximum. | `DEFERRED_USER` |
| Dépassement ou erreur | L’analyse entière échoue avant l’artefact final; aucun sous-chemin ni préfixe de scène partiel n’est publié. | `DEFERRED_USER` |

Chaque source ou résultat calculé reste fini et dans les bornes numériques
existantes. Les caps sont agrégés sur le document, et non réinitialisés à
chaque `<path>` ou sous-chemin.

## Compatibilité et interaction avec J26–J36

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Cas historiques | Tout chemin à sous-chemin unique conserve les sorties J26–J36, y compris les chemins ouverts/fermés, les courbes et arcs aplatis. | `DEFERRED_USER` |
| Courbes et arcs | Chaque sous-chemin réutilise les règles et budgets J27/J32; les limites ne sont ni multipliées par sous-chemin ni par forme. | `DEFERRED_USER` |
| Viewport J33/J34 | Tous les points des primitives séparées passent par le mapping existant `viewBox`; les conditions de strokes en `preserveAspectRatio="none"` anisotrope restent inchangées. | `DEFERRED_USER` |
| Unités J35/J36 | La géométrie déjà normalisée conserve ses longueurs en px user-space avant mapping; `path d` reste numérique et sans suffixe. | `DEFERRED_USER` |
| Nouvelles entrées hors profil | Les contours multiples remplis, `fill-rule`, sous-chemins vides, continuation non-M/m après fermeture et styles non admis sont refusés explicitement. | `DEFERRED_USER` |
| Contrat public | L’opération, les ports, les caps globaux, le format JSON et le synthétiseur natif ne changent pas. | `DEFERRED_USER` |

La revue statique doit confirmer l’accord entre le handler, le manifeste, le
README, le guide SVG et cette grille sur la grammaire des `M/m`, la sortie par
sous-chemin, les règles `fill`/`opacity`, les styles, les quotas, les refus et
la compatibilité singleton.

| Revue statique attendue | Validation comportementale |
| --- | --- |
| Le cas singleton conserve sa structure/sérialisation existante; les chemins multiples sortent un élément `polygon`/`polyline` par sous-chemin et gardent l’ordre. | `DEFERRED_USER` |
| Les contraintes `fill="none"` explicite et `opacity` absente ou égale à 1 sont appliquées seulement aux chemins décomposés. | `DEFERRED_USER` |
| Les quotas sont agrégés au document et contrôlés après expansion; toute erreur empêche la production de l’artefact entier. | `DEFERRED_USER` |
| Les limites J26–J36, les budgets des arcs/courbes, les unités et les règles de viewport restent en vigueur. | `DEFERRED_USER` |
| Aucune dépendance ou sémantique de remplissage non déclarée n’est introduite. | `DEFERRED_USER` |

La référence normative est [W3C SVG2 — chemins et données de chemin](https://www.w3.org/TR/SVG2/paths.html), qui définit les `M/m` ultérieurs comme départs de sous-chemins et la sémantique des chemins composés. [`svgelements`](https://github.com/meerk40t/svgelements), publié sous licence MIT, sert de comparaison conceptuelle pour l’accès aux sous-chemins; aucun code, texte, asset ou dépendance n’est repris. La revue BrowserOS est sans objet : J37 ne modifie pas une interface utilisateur.

Les conversions SVG et la composition avec le synthétiseur natif restent
**`DEFERRED_USER`** jusqu’à l’achèvement du développement et une demande
ultérieure.
