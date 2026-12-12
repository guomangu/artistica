# SVG simple ↔ primitives JSON

Le plugin facultatif `examples/plugins/svg_primitive_reference/` analyse un
profil étroit de SVG et projette le résultat dans le port `scene` du
synthétiseur natif `svg.synthesize.primitives`. J26 couvre les formes
primitives; J27 ajoute un sous-ensemble des tracés `<path>`, complété par les
arcs elliptiques J32. J33 mappe un `viewBox` borné avec `meet`; J34 ajoute le
mapping non uniforme `preserveAspectRatio="none"`; J35 convertit les unités
absolues des dimensions racine vers les pixels CSS; J36 étend ces unités aux
longueurs des primitives et à `stroke-width`; J37 sépare les sous-chemins
admis en primitives distinctes; J41 étend le profil borné de `opacity`, J42
ajoute les canaux RGB en pourcentage, J43 permet un niveau de groupes `<g>`,
J44 étend l'héritage de présentation limité aux groupes imbriqués, J46
accepte des déclarations `style` inline strictement bornées, J47 ajoute une
translation `translate()` bornée, J48 une mise à l'échelle `scale(s)` uniforme
positive et J49 son extension anisotrope `scale(sx,sy)` sur les groupes et
primitives. Le
parcours reste explicite :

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
`elements` est `{"type": forme, "attributes": attributs}`. Les formes J26
restent `rect`, `circle`, `ellipse`, `line`, `polygon` et `polyline`. Un
`<path>` J27 devient une primitive `polyline` ouverte ou un `polygon` fermé.
Les attributs `points` deviennent une liste JSON plate de nombres, organisée
en paires `[x1, y1, x2, y2, ...]`. L'ordre des formes directes est conservé
dans cette liste, y compris les formes d'un groupe aplati à la position du
groupe source.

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
`http://www.w3.org/2000/svg`. Tous les groupes et toutes les formes doivent
utiliser le même choix de namespace; les namespaces étrangers, les mélanges et
les attributs namespacés sont refusés. La racine exige `width` et `height`, positifs, finis,
et d'une valeur absolue au plus égale à 1 000 000. Depuis J35, chaque dimension
peut être un nombre unitless ou un nombre suivi immédiatement d'une unité
absolue admise; voir « Dimensions racine J35 » ci-dessous. `viewBox` est
facultatif et suit les règles de mapping J33–J36. Tout attribut racine hors de
`width`, `height`, `viewBox` et `preserveAspectRatio` est refusé.

## Dimensions racine J35 : unités absolues

Les dimensions root `width` et `height` acceptent les nombres unitless
historiques ou les unités absolues CSS suivantes. Les suffixes sont
insensibles à la casse ASCII et doivent être accolés au nombre, sans espace :

| Suffixe | Conversion vers les pixels CSS |
| --- | --- |
| `px` | 1 px = 1 px |
| `in` | 1 in = 96 px |
| `cm` | 1 cm = 96/2,54 px |
| `mm` | 1 mm = 1/10 cm |
| `Q` | 1 Q = 1/40 cm |
| `pt` | 1 pt = 1/72 in |
| `pc` | 1 pc = 1/6 in |

Chaque valeur source et chaque dimension convertie doit rester finie,
strictement positive et bornée à 1 000 000 en valeur absolue. Un nombre
non nul qui sous-déborde vers zéro est refusé. Les formes unitless gardent
leur chemin de parsing et leurs sorties JSON historiques octet pour octet.
Les dimensions qui portent une unité sont converties en nombres de pixels CSS
unitless avant le mapping `viewBox`; elles ne conservent donc ni le suffixe ni
la graphie lexicale d'origine. Le JSON de sortie expose toujours des nombres
`width` et `height` en pixels CSS.

`viewBox`, `points` et les nombres du `path d` restent unitless. J36 accepte
les unités absolues sur les attributs de longueur des primitives décrits dans
la section suivante. Les pourcentages, unités relatives ou dépendantes du
contexte (`em`, `rem`, `ex`, unités de viewport), `calc()`, espaces entre
nombre et unité, unités inconnues et autres constructions sont refusés.

## Longueurs des primitives J36 : unités absolues

J36 accepte les suffixes et facteurs CSS de la section « Dimensions racine
J35 » sur les attributs de longueur ci-dessous. Les suffixes sont insensibles
à la casse ASCII et doivent être accolés au nombre, sans espace.

| Primitive | Attributs qui acceptent un nombre unitless ou une unité absolue |
| --- | --- |
| `rect` | `x`, `y`, `width`, `height`, `rx`, `ry` |
| `circle` | `cx`, `cy`, `r` |
| `ellipse` | `cx`, `cy`, `rx`, `ry` |
| `line` | `x1`, `y1`, `x2`, `y2` |
| Toutes les primitives prises en charge | `stroke-width` |

Une valeur portant une unité est normalisée en pixels CSS de l'espace
utilisateur avant l'application éventuelle du mapping `viewBox`. Les nombres
unitless continuent d'employer le parseur historique et conservent les sorties
JSON des versions précédentes. Les règles de signe ne changent pas : largeur,
hauteur et rayon de cercle/ellipse sont positifs; les rayons de rectangle sont
positifs ou nuls; les coordonnées et `stroke-width` suivent le profil déjà
déclaré. `opacity` suit les formes unitless et pourcentage de J41; les valeurs
de `points`, les nombres dans `path d` et les quatre valeurs de `viewBox`
restent des nombres sans suffixe.

La valeur source et sa conversion doivent rester finies et bornées à
±1 000 000; les sous-débordements non nuls vers zéro sont refusés. Les
pourcentages dans les longueurs géométriques, unités relatives/contextuelles
(`em`, `rem`, `ex`, unités de viewport), `calc()`, espaces entre nombre et
unité et suffixes inconnus sont refusés. L'exception `opacity` est limitée à
J41. Les transformations locales J47–J49 agissent sur les valeurs normalisées
en espace utilisateur avant le mapping `viewBox`. La translation déplace les
coordonnées; les échelles J48/J49 multiplient coordonnées, dimensions, rayons
et traits par axe. J34/J49 refusent tout `stroke-width` explicite sous échelle
anisotrope, même s'il porte une unité absolue.

## Mapping J33–J36 : `viewBox` vers viewport

J33 accepte un `viewBox` de quatre nombres finis `min-x min-y largeur hauteur`,
de valeur absolue ≤ 1 000 000. `min-x` et `min-y` peuvent être signés; largeur
et hauteur doivent être strictement positives. Le viewport reste celui des
attributs root `width` et `height`, déjà normalisés en pixels CSS par J35 et
bornés à 1 000 000. Les longueurs des formes et le `stroke-width` qui portent
une unité sont normalisés vers les pixels de l'espace utilisateur par J36
avant ce mapping.
Sans `viewBox`, la scène conserve le mapping J26–J32 et `preserveAspectRatio`
est refusé.

Quand `viewBox` est présent, `preserveAspectRatio` est absent ou contient
l'un des neuf alignements `xMin|xMid|xMax` × `YMin|YMid|YMax`, suivi
facultativement de `meet`. Sa valeur par défaut est `xMidYMid meet`. Pour
`meet`, le mapping utilise l'échelle uniforme
`s = min(width / viewBoxWidth, height / viewBoxHeight)`, puis place le contenu
selon l'alignement choisi dans l'espace restant du viewport. Pour l'axe X,
`offset-x` vaut 0, la moitié ou tout l'espace horizontal restant pour
`xMin`, `xMid` ou `xMax`; l'axe Y applique la même règle à `yMin`, `yMid` ou
`yMax`.

J34 accepte également la valeur seule `preserveAspectRatio="none"`. Elle
étire le `viewBox` sur tout le viewport, sans conserver son rapport d'aspect :
`sx = width / viewBoxWidth` et `sy = height / viewBoxHeight`, avec des offsets
nuls après soustraction de `min-x` et `min-y`. Ainsi
`x' = (x - min-x) × sx` et `y' = (y - min-y) × sy`. Les dimensions et rayons
sur X utilisent `sx`; ceux sur Y utilisent `sy`. Le viewport de sortie garde
`width` et `height`. Aucun alignement ni token `meet`, `slice` ou `defer` ne
peut suivre `none`; ces formes, `none` sans `viewBox` et toute valeur hors
profil sont refusés.

Si l'échelle du viewBox est anisotrope, seule une scène sans trait visible
est représentable : une valeur `stroke` autre que `none` ou `transparent`
fait refuser le document si
l'opacité globale effective est non nulle (lorsqu'elle est absente, elle vaut
1). En revanche, tout `stroke-width` explicite est refusé, quelle que soit
l'opacité, même si sa valeur comporte une unité J36. L'IR ne possède qu'une
largeur de trait scalaire et ne peut donc pas
conserver un contour déformé différemment sur les deux axes. Un `circle`
devient une `ellipse` dont les deux rayons sont transformés séparément. Cette
conversion vaut aussi pour les échelles locales anisotropes ajoutées par J49.
Pour
un `rect`, si un seul de `rx` ou `ry` est indiqué,
sa valeur est d'abord reprise par le rayon manquant selon les règles SVG, puis
chaque rayon est transformé sur son axe. Si `sx == sy`, le traitement et la
prise en charge des traits restent ceux de l'échelle uniforme J33.

Pour les paths J27/J32, la tolérance de flattening dans les coordonnées source
est divisée par le facteur maximal d'échelle cumulée X/Y, en plus du facteur
du viewBox; l'erreur après tous les mappings reste ≤ 0,25 unité du viewport.
Les plafonds de courbes, segments, points et formes restent applicables. Les
échelles, translations, coordonnées, dimensions, rayons et
épaisseurs de trait calculées doivent rester finies et bornées à ±1 000 000;
sinon toute l'opération est refusée.

Les ajouts J34, J35 et J36 n'altèrent pas les sorties précédemment admises par
J26–J35 lorsque les longueurs des formes et les dimensions racine sont
unitless. Ces entrées conservent leurs sorties JSON octet pour octet. Sans
`viewBox` ou avec le `viewBox` identité
`0 0 width height`, les dimensions déjà converties restent le viewport de
sortie. Le profil ne prend pas en charge les unités relatives/contextuelles
sur les formes enfants, `slice`, les feuilles de style et règles CSS,
`clipPath`, transformations SVG autres que `translate()` J47 et `scale()`
J48/J49,
groupes hors du sous-ensemble J43/J44 ou autres viewports imbriqués. Chaque
attribut `transform` de primitive ou de groupe contient un seul `translate()`
ou `scale()` positif (uniforme `scale(s)` ou anisotrope `scale(sx,sy)`), avant
le mapping du viewBox; les autres fonctions de transformation SVG restent hors
profil.

Les formes prises en charge peuvent être enfants directs de `svg` ou
descendants de groupes J43/J44. Une forme ne contient jamais d'enfant propre :

| Forme | Attributs géométriques requis | Attributs géométriques facultatifs |
| --- | --- | --- |
| `rect` | `x`, `y`, `width`, `height` | `rx`, `ry` (si présents, ≥0) |
| `circle` | `cx`, `cy`, `r` | — |
| `ellipse` | `cx`, `cy`, `rx`, `ry` | — |
| `line` | `x1`, `y1`, `x2`, `y2` | — |
| `polygon` | `points` avec au moins 3 paires | — |
| `polyline` | `points` avec au moins 2 paires | — |
| `path` (J27/J32/J37) | `d` non vide, grammaire du profil ci-dessous | Aucune autre donnée de tracé |

## Groupes de présentation J43/J44

J43 permet un élément `<g>` comme enfant direct de `svg`, avec des formes
primitives directes. J44 permet à ces groupes de contenir d'autres groupes `<g>`
ou les primitives du tableau ci-dessus. Toute la hiérarchie respecte la
profondeur XML maximale de 16, racine comprise; les groupes vides sont refusés.
Un groupe peut porter comme attributs de présentation uniquement `fill`,
`stroke` et `stroke-width`; il peut aussi porter un seul `transform` avec le
`translate()` J47 ou `scale()` J48/J49. Ces valeurs sont héritées à chaque
niveau: un groupe
descendant remplace les valeurs correspondantes de ses ancêtres, puis ses
attributs et déclarations inline les remplacent dans cet ordre. À la primitive,
les attributs remplacent les valeurs héritées, puis son style inline a priorité.
Le parseur applique aux valeurs effectives les mêmes normalisations et
garde-fous que pour les attributs de forme.

Les primitives issues des groupes sont aplaties en préordre documentaire, à
la position du premier groupe qui les contient; l'ordre des frères et la
superposition du document sont conservés. Un `fill="none"` provenant de
n'importe quel ancêtre compte comme valeur effective pour le garde J37 des
paths à plusieurs sous-chemins si aucun groupe descendant, attribut ou style de
la primitive ne le remplace. Les gardes J34/J37/J41/J42/J43/J44, ainsi que les
plafonds globaux de formes, groupes, nœuds XML, sorties, points et segments,
restent applicables après héritage. Les SVG sans groupe conservent leurs
sorties JSON antérieures.

Le document source peut contenir au plus 1 000 primitives feuilles, 1 000
groupes `<g>` et 2 001 nœuds XML au total, racine `svg` comprise. La profondeur
XML maximale reste 16. Après décomposition des chemins, le JSON de sortie reste
plafonné à 1 000 primitives.

L'attribut `opacity` de groupe est refusé: l'opacité de groupe est appliquée au
rendu composé et ne peut pas être remplacée par la même opacité sur chaque
forme séparément. Les transformations de groupe autres que le `translate()`
J47 et le `scale()` J48/J49, les classes, autres attributs et références
restent refusés. Les
commentaires sont perdus; seuls les blancs XML de formatage sont admis entre les enfants; tout texte non blanc est
refusé. Un groupe sans attribut de présentation autorisé peut contenir des
groupes ou formes et est simplement aplati.

## Déclarations `style` inline J46

Une primitive peut porter un attribut `style` vide ou whitespace-only, ou un
bloc d'au plus 8 déclarations et 4 096 caractères. Les déclarations sont
séparées par `;` et contiennent un seul `:`; un unique `;` terminal est permis,
mais les déclarations vides intérieures ou répétées sont refusées. Seuls les
espaces ASCII SP, TAB, CR, LF et FF sont admis autour des séparateurs, noms et
valeurs. Les noms doivent correspondre à `[A-Za-z-]+`; ils sont insensibles à
la casse ASCII et se limitent à `fill`, `stroke`, `stroke-width` et `opacity`.
Les valeurs sont trimées, puis validées et normalisées par les mêmes parseurs
et garde-fous que les attributs de présentation. Le plafond de 8 compte les
déclarations avant déduplication: si une propriété figure plusieurs fois,
toutes ses valeurs doivent être valides et la dernière déclaration gagne.

Le style inline de l'élément l'emporte sur ses attributs de présentation. Pour
un groupe, l'héritage reçu des groupes ancêtres est d'abord remplacé par ses
attributs, puis par ses déclarations inline. À la primitive, les valeurs
héritées sont remplacées par ses attributs, puis par son style. Seuls `fill`,
`stroke` et `stroke-width` sont hérités; `opacity` reste propre à la primitive
et n'est jamais admise sur un groupe, y compris dans son style inline. L'ordre
préfixe et les plafonds globaux continuent de s'appliquer après cette
résolution.

Le profil refuse `class`, `!important`, les feuilles de style et règles CSS,
les échappements, commentaires, fonctions ou URL hors des grammaires de valeurs
déjà admises, les propriétés inconnues et les déclarations mal formées. Un
style inline ne rend pas les autres syntaxes CSS ou SVG disponibles.

Cette limite suit les propriétés héritées de [SVG 2 du W3C](https://www.w3.org/TR/SVG/single-page.html)
et les distingue de l'opacité appliquée au groupe. Le support des groupes et
des valeurs héritées de [`svgelements`](https://github.com/meerk40t/svgelements)
(MIT) a été comparé; aucune dépendance ni aucun code n'est repris.

## Translation bornée J47

Une primitive prise en charge ou un groupe `<g>` peut porter un attribut
`transform` égal à une seule fonction `translate(x)` ou `translate(x,y)`. Le
premier argument est requis; sans second argument, le décalage vertical vaut
zéro. Les arguments sont des nombres ASCII unitless, finis et bornés à
±1 000 000. Le nom est sensible à la casse ASCII et doit être exactement
`translate` en minuscules, avec `(` immédiatement après; `Translate` et tout
espace entre le nom et la parenthèse sont refusés. L'attribut peut être
entouré des espaces XML SP, TAB, CR et LF, qui sont rognés. Dans les parenthèses,
ces mêmes espaces XML peuvent être rognés autour de la liste d'arguments. Ce
sont les seuls espaces permis dans cette grammaire. Deux arguments sont
séparés par une virgule, éventuellement entourée de ces espaces, ou par un ou
plusieurs espaces XML. La grammaire reprend les nombres décimaux signés et
exposants admis par le profil géométrique. Plusieurs fonctions dans un même
attribut, `rotate()`, `scale(sx,sy)` (hors profil antérieur à J49),
`matrix()`, `skewX()`/`skewY()`, valeurs
avec unités et la propriété CSS `transform` dans `style` restent refusés;
`transform` est également refusé sur la racine `svg`.

Les décalages des groupes ancêtres et du groupe courant s'additionnent; la
translation locale de la primitive s'ajoute ensuite. Le décalage cumulé est
appliqué aux coordonnées de la forme dans l'espace utilisateur avant le
mapping `viewBox`. Pour un path, la translation s'applique aux points
linéarisés. Elle déplace les coordonnées sans modifier largeur, hauteur, rayons
ou épaisseur de trait; un cercle reste un cercle. Les décalages et les
coordonnées résultantes avant comme après le mapping doivent rester finis et
bornés à ±1 000 000. Les quotas, ordre documentaire et gardes J34/J37/J41–J48
restent applicables; toute erreur fait échouer l'analyse entière. Sans attribut
`transform`, les sorties JSON antérieures sont conservées.

## Mise à l'échelle uniforme bornée J48

Sur une primitive prise en charge ou un groupe `<g>`, l'attribut `transform`
peut contenir exactement un appel `scale(s)`, à la place de `translate()`. Le
nom est ASCII, sensible à la casse et doit être exactement `scale` en minuscules,
avec `(` immédiatement après; `Scale` ou un espace avant la parenthèse sont
refusés. L'attribut peut être entouré des espaces XML SP, TAB, CR et LF; ces
mêmes espaces sont permis autour de l'argument. L'unique argument est un nombre
ASCII sans unité, fini, strictement positif et ≤1 000 000. La forme
`scale(sx,sy)` n'était pas admis dans le profil initial J48 (il est ajouté par
J49); zéro, les valeurs négatives/hors plage, unités, listes de fonctions et
toute fonction autre que `translate()`/`scale()` sont refusés.
Un attribut `transform` ne contient qu'un seul appel; la propriété CSS
`transform` dans `style` et l'attribut sur la racine `svg` restent refusés.

Les transformations imbriquées se composent dans l'ordre SVG CTM parent ×
transform local. Une échelle héritée multiplie donc également les translations
des groupes descendants et de la primitive. Avant le mapping `viewBox`, une
coordonnée est transformée en `s*x + tx` ou `s*y + ty`; largeur, hauteur, rayons
et `stroke-width` sont multipliés par l'échelle cumulée. Les paints et
l'opacité ne changent pas, et un cercle reste un cercle. Pour les paths, le
facteur cumulé est inclus dans la tolérance d'aplatissement: la tolérance source
est divisée par l'échelle cumulée après ajustement au `viewBox`, de sorte que
l'erreur maximale après mapping reste ≤0,25 unité viewport. Les facteurs,
coordonnées, dimensions, rayons, traits et bornes calculés restent finis et dans
±1 000 000; les sous-débordements qui effacent une valeur non nulle sont
refusés, sans clamp. Tous les budgets de paths et de formes restent en vigueur
et l'analyse échoue entièrement si une borne ou un budget est dépassé.

Sans `transform`, les sorties antérieures sont inchangées; un `translate()` J47
seul garde son comportement. Le payload `svg_primitive_spec` n'ajoute aucun
attribut : transformations acceptées sont absorbées dans les nombres de
géométrie consommés par le synthétiseur natif et le pont PDF.

## Mise à l'échelle anisotrope bornée J49

Sur une primitive prise en charge ou un groupe `<g>`, `transform` peut contenir
un seul appel `scale(sx,sy)`. Le nom ASCII minuscule est exactement `scale` et
est immédiatement suivi de `(`. Les facteurs sont des nombres ASCII sans
unité, finis, strictement positifs et ≤1 000 000. Un seul facteur `scale(s)`
reste admis et équivaut à `sx=sy`. Deux facteurs sont séparés par une virgule
ou un ou plusieurs blancs XML SP, TAB, CR ou LF; ces blancs peuvent aussi
entourer l'appel et les arguments. Il n'y a qu'un appel par attribut. Le
`transform` sur la racine, les listes, valeurs nulles ou négatives, unités,
rotations, matrices, cisaillements et la propriété CSS `transform` restent
refusés.

Les transformations des ancêtres et l'appel local se composent dans l'ordre
CTM parent × transform local. Les échelles de chaque axe se multiplient; elles
multiplient aussi les translations descendantes sur leur axe. Avant le mapping
du `viewBox`, `x`, `width` et `rx` utilisent l'échelle X, tandis que `y`,
`height` et `ry` utilisent l'échelle Y. Les points et chemins sont transformés
axe par axe. Un cercle devient une ellipse si l'échelle cumulée de l'élément
ou celle du `viewBox` est anisotrope. Les rectangles reprennent d'abord le
rayon manquant selon les règles SVG, puis appliquent chaque facteur au rayon
de son axe.

Les chemins sont aplatis avec une tolérance divisée par l'échelle cumulée
maximale X/Y, en plus du facteur du `viewBox`, pour garder une erreur finale
≤0,25 unité du viewport. Si l'échelle cumulée de l'élément ou celle du
`viewBox` est anisotrope, toute peinture de trait visible est refusée, et tout
`stroke-width` explicite est refusé même si la peinture est invisible. Une
opacité effective égale à zéro rend la peinture invisible pour le premier
contrôle, sans lever le refus d'un `stroke-width` explicite. Les paints et
opacités admis sont préservés.

Les facteurs, coordonnées, dimensions, rayons et bords calculés doivent rester
finis et dans les bornes existantes; aucune valeur géométrique requise positive
ne peut devenir nulle par sous-débordement. Les budgets de document, groupes,
formes, points et segments restent inchangés. Les résultats uniformes de J48
et ceux de translation J47 restent inchangés; le contrat
`svg_primitive_spec` et ses consommateurs natif/PDF ne changent pas.

`width`, `height` du rectangle et `r` du cercle doivent être strictement
positifs; `rx`/`ry` de rectangle, quand ils sont présents, doivent être ≥0.
Les rayons `rx` et `ry` de l'ellipse doivent être strictement positifs. Ces
règles s'appliquent aux nombres unitless comme aux longueurs converties J36.
Les autres nombres géométriques peuvent être signés. Chaque forme doit porter
au moins un attribut géométrique. Sur une forme, les présentations admises
sont les attributs directs `fill`, `stroke`, `stroke-width` et `opacity`, ainsi
que l'attribut `style` inline borné de J46. `class`, les feuilles de style et
règles CSS, ainsi que l'héritage CSS général, restent refusés. L'héritabilité
admise se limite à `fill`, `stroke` et `stroke-width` fournis par les groupes
J43/J44, y compris dans leur `style` inline J46. `fill`/`stroke` acceptent
seulement `none`, `black`, `white`, `red`,
`green`, `blue`, `transparent` ou une couleur `#RRGGBB`; J38–J40 étendent les
syntaxes source, et J45 ajoute `hsl()`, comme décrit ci-dessous.
`stroke-width` est strictement
positif; après normalisation J41, `opacity` appartient à `[0, 1]`.

## Couleurs compactes J38 : `#RGB`

`fill` et `stroke` acceptent également une couleur source hexadécimale opaque
à trois chiffres `#RGB`. Chaque chiffre est répété pour former la composante
sur deux chiffres avant l'émission du JSON; par exemple `#fb0` devient
`#ffbb00`. Les couleurs source `#RRGGBB` gardent leur graphie et leur casse.
Les deux formes désignent des couleurs sRGB opaques sans canal alpha; les
formes `#RGBA`, `#RRGGBBAA` et les couleurs système restent refusées. La sortie
ne change pas de contrat: elle contient toujours `#RRGGBB`, directement accepté
par `svg.synthesize.primitives`.

## Couleurs `rgb()` opaques bornées J39

`fill` et `stroke` acceptent également `rgb(r,g,b)`, avec le nom de fonction
insensible à la casse ASCII. La fonction doit contenir exactement trois
entiers décimaux non signés ASCII entre 0 et 255, séparés par des virgules;
les espaces CSS SP, TAB, CR ou LF peuvent entourer les valeurs et virgules,
mais aucun espace ne sépare le nom de fonction de `(`. Par exemple,
`RGB(255, 0, 16)` devient `#ff0010`, sRGB opaque en hexadécimal minuscule. La
syntaxe moderne sans virgules et l'alpha après slash ne sont pas admis.

Dans cette forme entière, les pourcentages, signes et décimales restent
refusés; les entiers hors de `[0, 255]` sont refusés sans clipping. J42 ajoute
séparément les composantes en pourcentage. `rgba()`, noms de couleur système,
caractères inattendus et texte après la parenthèse restent refusés. Les formes
numériques `#RGB`, `#RRGGBB` et `rgb()` sont émises en hexadécimal opaque à six
chiffres, comme attendu par `svg.synthesize.primitives`. Les mots simples
admis gardent leurs règles respectives : en particulier, `transparent` reste
le mot `transparent` et conserve son alpha nul; les autres mots ne sont pas
normalisés en hexadécimal.

## Noms de couleurs CSS/SVG fixes J40

`fill` et `stroke` acceptent aussi les mots-clés sRGB fixes de la palette
étendue CSS Color 3, insensibles à la casse ASCII. Chaque nouveau nom est
converti en `#rrggbb` opaque minuscule avant l'émission JSON. Par exemple,
`orange` devient `#ffa500` et `aliceblue` devient `#f0f8ff`. Les mots de base
déjà admis en forme historique (`black`, `white`, `red`, `green`, `blue`)
restent inchangés; `transparent` reste le mot transparent existant et conserve
son alpha nul.

Les noms contextuels `currentColor`, les couleurs système, `inherit`,
`hsla()`, les syntaxes avec alpha et `color()` restent hors profil; J45 ajoute
uniquement la forme legacy opaque `hsl()` décrite plus bas. La palette
normalisée est compatible avec le validateur `svg_primitive_spec`, qui reçoit
des mots historiques ou des couleurs hexadécimales à six chiffres. Références comparées:
[CSS Color Module Level 3](https://www.w3.org/TR/css-color-3/#extended-color-keywords)
et [svgelements](https://github.com/meerk40t/svgelements) (MIT); aucune
dépendance ni aucun code n'est repris.

## Opacité CSS bornée J41

`opacity` continue d'accepter les nombres unitless du parseur historique,
notamment sa syntaxe signée et ses exposants, tant que la valeur est dans
`[0, 1]`; cette voie conserve les nombres JSON déjà émis. J41 ajoute un
pourcentage CSS strict de `0%` à `100%`, normalisé en `[0, 1]` avant émission.
La mantisse est un nombre décimal ASCII non signé; un exposant est facultatif
et son signe `+` ou `-` est admis. Le suffixe `%` doit suivre immédiatement le
nombre, sans espace. Par exemple, `0%`, `75.5%`, `.5e+2%` et `1e2%` sont admis;
`+50%`, `-1%`, `100.1%`, `1e-999%`, `50 %` et les formes non numériques sont
refusés. Aucune valeur hors plage n'est écrêtée; les valeurs non finies et les
sous-débordements vers zéro sont aussi refusés.

Le même parseur normalise `opacity` avant le contrôle du trait sous
`preserveAspectRatio="none"` anisotrope: une opacité normalisée à zéro rend le
trait invisible pour ce garde, tandis qu'une valeur positive le laisse visible
et donc refusée. J37 exige encore, pour plusieurs sous-chemins, une opacité
absente ou exactement égale à `1` après normalisation; `100%` satisfait cette
condition. Seul l'attribut `style` inline borné de J46 est admis; `class`, les
feuilles de style et règles CSS, ainsi que l'héritage CSS général, restent
refusés. L'héritage de présentation, limité à J43/J44, est décrit plus haut.
Cette extension limitée s'aligne sur la
forme number/percentage de
[CSS Color Module Level 4](https://www.w3.org/TR/2026/CRD-css-color-4-20261204/#transparency);
le profil du plugin refuse explicitement les valeurs hors plage.

## Canaux RGB en pourcentage J42

`fill` et `stroke` acceptent aussi la forme legacy homogène
`rgb(r%,g%,b%)`, en complément de la forme entière de J39. Chaque canal est
un nombre décimal ASCII à mantisse non signée, éventuellement suivi d'un
exposant `e` ou `E` dont le signe peut être `+` ou `-`; `%` suit immédiatement
le nombre. Les trois canaux doivent tous être des pourcentages séparés par des
virgules. Les espaces CSS SP, TAB, CR ou LF peuvent entourer nombres et
virgules. Le token numérique est limité à 64 caractères et la valeur absolue
de son exposant à 323; le résultat doit rester fini, dans le budget ±1 000 000
et ne pas sous-déborder vers zéro. Le parseur refuse aussi toute mantisse
munie d'un signe unaire. Le nom de fonction reste insensible à la casse ASCII,
sans espace avant `(`.

Chaque pourcentage entre `0%` et `100%` est converti en octet sRGB par calcul
rationnel exact, sans flottants, de `255 × valeur / 100`, arrondi vers `+∞`,
puis normalisé en `#rrggbb` opaque minuscule. `RGB(0%, 50%, 100%)` donne donc
`#0080ff`; les extrêmes produisent les octets 0 et 255.

Les valeurs hors de `[0%, 100%]` sont refusées sans clamp; les signes unaires,
canaux number/percentage mélangés, `rgb()` moderne sans virgules, slash/alpha,
`rgba()`, unités, tokens mal formés, sous-débordés ou hors du profil numérique
sont refusés. La forme `rgb(r,g,b)` entière, les couleurs existantes et le
contrat de sortie restent inchangés. Références comparées:
[CSS Color Module Level 3](https://www.w3.org/TR/css-color-3/),
[CSS Color Module Level 4](https://www.w3.org/TR/css-color-4/) et
[svgelements](https://github.com/meerk40t/svgelements) (MIT); aucune dépendance
ni aucun code n'est repris.

## Couleurs `hsl()` opaques J45

`fill` et `stroke` acceptent aussi la forme legacy `hsl(h,s%,l%)`, avec
exactement trois composantes séparées par des virgules. Le nom `hsl` est
insensible à la casse ASCII. Les espaces CSS SP, TAB, FF, CR ou LF peuvent
entourer les nombres et les virgules, sans espace entre le nom et `(`. Le hue
est un décimal ASCII signé sans unité, exprimé en degrés; les valeurs
négatives ou supérieures à 360 sont normalisées modulo 360. Saturation et
lumière sont des décimaux ASCII à mantisse non signée, chacun suivi
immédiatement de `%`, dans `[0%, 100%]`. Les exposants `e` ou `E` sont admis
avec un signe facultatif;
chaque token numérique est limité à 64 caractères et la valeur absolue de
l'exposant à 323. Le résultat doit être fini, rester dans la limite absolue
`1 000 000` et ne pas sous-déborder vers zéro.

La conversion HSL vers sRGB est effectuée en arithmétique rationnelle exacte,
puis chaque canal sRGB est quantifié en octet par arrondi vers `+∞`; la sortie
est un hexadécimal opaque minuscule `#rrggbb`. Ainsi
`hsl(0,100%,50%)`, `hsl(120,100%,50%)`, `hsl(240,100%,50%)` et
`hsl(0,0%,50%)` donnent respectivement `#ff0000`, `#00ff00`, `#0000ff` et
`#808080`. Aucun calcul approximatif en flottant n'intervient.

Les valeurs de saturation ou de lumière hors plage sont refusées sans clamp.
La syntaxe moderne sans virgules (par exemple `hsl(0 100% 50%)`), le slash
suivi d'alpha, `hsla()`, les unités, les signes unaires sur saturation ou
lumière, les tokens mal formés, non finis, sous-débordés ou hors profil sont
refusés. Les couleurs déjà acceptées, y compris le mot `transparent`, gardent
leurs règles. Références comparées: [CSS Color Module Level 3 §4.2.4](https://www.w3.org/TR/css-color-3/#hsl-color)
et [CSS Color Module Level 4](https://www.w3.org/TR/css-color-4/); `svgelements`
(MIT) annonce également `hsl()`. Aucune dépendance ni aucun code n'est repris.

Les composantes numériques sont des décimaux finis (notation signée ou exposant
admise), avec valeur absolue ≤1 000 000 avant et après conversion. `NaN`, les
infinis et un sous-débordement non nul vers zéro sont refusés. Les nombres de
`points` sont séparés par une ou plusieurs espaces XML (SP, TAB, LF ou CR),
ou par une virgule éventuellement entourée de ces espaces. Le total est
plafonné à 10 000 paires de points.
La profondeur XML maximale est 16; les quotas de primitives, groupes et nœuds
du document source sont détaillés à la section J43/J44 ci-dessus.

Les blancs de formatage entre les formes sont ignorés. Un contenu textuel non
blanc, les tags ou attributs inconnus, les unités relatives/contextuelles ou
hors des attributs J35/J36, namespaces étrangers, groupes hors du sous-ensemble
J43/J44, profondeur XML des groupes dépassée, texte visible, script,
transformations hors des profils `translate()` J47 et `scale()` J48/J49, filtre,
animation et autre construction SVG non déclarée sont refusés. `path` est admis
uniquement selon le profil J27/J32/J37 ci-dessous.
Les commentaires et les
blancs de mise en forme n'entrent pas dans l'IR. La limite d'octets reste
8 Mio même si un document a peu de formes.

## Extensions J27, J32 et J37 : chemins à tracés

Chaque élément `<path>` doit avoir un attribut `d` non vide et seulement les
attributs directs de forme (`fill`, `stroke`, `stroke-width`, `opacity`), plus
le `transform` borné J47/J48;
`fill`, `stroke` et `stroke-width` peuvent aussi venir d'un groupe J43/J44.
L'ordre des éléments source reste conservé. Le plugin interprète
les commandes de chemin suivantes; J32 étend le profil initial J27 avec les
arcs elliptiques, et J37 accepte des commandes `M/m` supplémentaires pour
démarrer d'autres sous-chemins :

| Commande | Paramètres par segment | Résultat |
| --- | --- | --- |
| `M/m` | Une paire initiale `x y`; après le premier sous-chemin, peut réapparaître | Place le départ d'un sous-chemin; les paires supplémentaires sans nouvelle lettre deviennent des segments `L/l` |
| `L/l` | Une paire `x y` | Segment droit exact |
| `H/h` | Un `x` | Segment horizontal exact |
| `V/v` | Un `y` | Segment vertical exact |
| `C/c` | `x1 y1 x2 y2 x y` | Bézier cubique subdivisée |
| `S/s` | `x2 y2 x y` | Bézier cubique lisse; le premier contrôle reflète le précédent cubique compatible, sinon il coïncide avec le point courant |
| `Q/q` | `x1 y1 x y` | Bézier quadratique subdivisée |
| `T/t` | Une paire `x y` | Bézier quadratique lisse; le contrôle reflète le précédent quadratique compatible, sinon il coïncide avec le point courant |
| `A/a` (J32) | `rx ry rotation large-arc-flag sweep-flag x y` | Arc elliptique aplati en segments droits sous tolérance |
| `Z/z` | Aucun paramètre; ferme le sous-chemin courant | Émet un polygone sans point terminal répété; après `Z/z`, le document doit finir ou enchaîner sur `M/m` |

Les lettres minuscules expriment des valeurs relatives au point courant; les
majuscules utilisent des coordonnées absolues. Les groupes de paramètres
peuvent se répéter implicitement selon la commande en cours. Les nombres
suivent le lexique numérique SVG 2 pertinent: espaces XML (SP, TAB, LF ou CR)
et `comma-wsp` sont admis là où la grammaire l'autorise. Aucun séparateur
n'est aussi permis lorsque le token suivant commence par `+`, `-` ou `.`, par
exemple `M0 0L10-10` et `M0 0L0.6.5 2 3`. Les nombres n'ont pas de point
décimal final (`10.` est refusé). Tokens incomplets, séparateurs invalides et
caractères non consommés sont refusés. Chaque `M/m` ultérieur termine le
sous-chemin précédent et en commence un autre; les paires supplémentaires
après ce moveto restent des segments `L/l` implicites.

Un chemin avec un seul sous-chemin conserve la sortie J27/J32 octet pour
octet. Si plusieurs sous-chemins sont présents, chacun devient une primitive
`polyline` ou `polygon` à sa place dans l'ordre source; les attributs de
présentation admis sont propagés à chacune. Cette décomposition exige un
`fill="none"` effectif, déclaré sur la forme ou hérité d'un ancêtre de groupe
J43/J44, et
`opacity` absente ou de valeur normalisée exactement égale à 1 (y compris
`100%`). Ainsi, aucun remplissage n'est interprété séparément et aucune
opacité de groupe n'est distribuée par forme. Pour
plusieurs sous-chemins, un `fill` autre que `none`, les contours composés ou les
trous restent refusés; `fill-rule` reste hors profil dans tous les cas. Une
`opacity` normalisée différente de 1, `Z/z` suivi d'autre chose qu'un nouveau
`M/m`, les commandes inconnues et les constructions hors profil restent refusés.
Un sous-chemin sans segment ou
sous le minimum de points du synthétiseur est refusé; aucun chemin n'est réduit
silencieusement à son premier contour. Les chemins ouverts deviennent des
`polyline`; les fermés deviennent des `polygon` après retrait du point terminal
identique au point initial. Les sorties doivent rester compatibles avec le synthétiseur natif:
au moins deux paires pour une `polyline`, trois pour un `polygon`. Les segments
linéaires sont exacts. Le `d` source est remplacé par les points calculés, ce
qui perd les commandes et leur graphie.

## Extension J32 : arcs elliptiques `A/a`

Chaque groupe `A/a` contient `rx ry rotation large-arc-flag sweep-flag x y`;
les groupes peuvent se répéter implicitement. Les flags doivent être des
caractères stricts `0` ou `1`, consommés un par un; `+1`, `1.0` et `2` sont
refusés comme flags. Un séparateur est obligatoire après la rotation avant le
premier flag; il est facultatif entre les deux flags et après le second, selon
la grammaire SVG2. Par exemple, `M 0 0 A 20 30 0 01120 60` est valide : les
flags `0` et `1` se suivent puis l'extrémité x commence immédiatement après
le sweep flag. `A` donne une extrémité absolue; `a` calcule l'extrémité depuis
le point courant, tandis que rayons, rotation et flags restent des paramètres
absolus. La rotation définit l'orientation de l'axe principal. Le flag
`large-arc-flag` choisit l'arc petit ou grand parmi ceux qui relient les
extrémités; `sweep-flag` en choisit le sens angulaire.

La conversion SVG2 depuis les extrémités vers le centre prend la valeur
absolue des rayons. Si les rayons ne peuvent pas atteindre les deux points,
ils sont augmentés uniformément juste assez pour construire l'ellipse. Si un
rayon vaut zéro, l'arc devient une ligne. Si l'extrémité finale est identique
au point courant, l'arc est omis. Les rayons corrigés, le centre `(cx, cy)` et
les autres valeurs calculées doivent rester finis et de valeur absolue au plus
égale à 1 000 000; chaque point émis respecte la même borne. L'arc est refusé
si la correction ou les calculs sortent de ces limites.

L'arc est aplati de façon déterministe avec une borne d'écart conservatrice
calculée depuis le plus grand rayon corrigé et la tolérance J27 de 0,25 unité
utilisateur. Chaque arc est limité à 256 segments. Si la borne ne peut pas
être respectée dans cette limite ou dans les budgets globaux, toute l'analyse
échoue sans artefact partiel. Les commandes sans arc gardent le comportement
et les sérialisations J27; le parcours ne conserve pas les paramètres,
flags, lexèmes ou forme analytique de l'ellipse, seulement les points
linéarisés. Il ne restitue donc pas l'arc d'origine.

Chaque Bézier cubique ou quadratique est aplatie par subdivision déterministe
avec écart géométrique maximal déclaré de 0,25 unité utilisateur. La
subdivision est limitée à une profondeur de 16 et 256 segments par courbe; si
la tolérance ne peut être démontrée sous ces limites, toute l'analyse échoue
sans résultat partiel. Les coordonnées, y compris les points et contrôles
calculés après résolution des valeurs relatives, restent finies et dans
±1 000 000. Les quotas de primitives feuilles, de groupes et de nœuds XML
source de J43/J44 s'appliquent; l'entrée et la sortie sont limitées à 8 Mio chacune.
J37 limite aussi à 1 000 primitives JSON
après expansion de tous les sous-chemins. J27 plafonne séparément à 10 000
lettres de commande explicites, 10 000 segments de chemin d'entrée (groupes de
paramètres répétés et closepath inclus; les moveto ne sont pas des segments),
10 000 segments de résultat et 10 000 paires de points JSON agrégées sur tous
les éléments, formes J26 comprises. Ce sont des budgets vérifiés par le
handler, pas un confinement dur du CPU/RSS.

Le profil suit la syntaxe des paths du
[standard SVG 2 du W3C](https://www.w3.org/TR/SVG2/paths.html), notamment ses
règles de sous-chemins `M/m`, ainsi que ses
[notes de conversion des arcs](https://www.w3.org/TR/SVG2/implnote.html).
`svgpathtools` (MIT,
[licence](https://github.com/mathandy/svgpathtools/blob/master/LICENSE.txt))
et `svgpath2mpl` (BSD-3-Clause,
[licence](https://github.com/nvictus/svgpath2mpl/blob/main/LICENSE)) ont été
comparés comme références conceptuelles uniquement; aucun code ni dépendance
n'est repris.

Le mapping du viewport J33 et la séparation des sous-chemins J37 sont
comparés aux règles de [coordonnées SVG2 du W3C](https://www.w3.org/TR/SVG/coords.html)
et au projet [`svgelements`](https://github.com/meerk40t/svgelements), publié
sous [licence MIT](https://raw.githubusercontent.com/meerk40t/svgelements/master/LICENSE).
Ces sources servent de références conceptuelles uniquement; aucun code,
texte, asset ou dépendance n'est repris.

Les facteurs d'unités J35/J36 suivent les unités absolues et le pixel canonique de
la spécification [CSS Values and Units du W3C](https://www.w3.org/TR/css-values-4/#absolute-lengths).
Le support des longueurs SVG de [`svgelements`](https://github.com/meerk40t/svgelements)
(MIT) a également été comparé; aucun code ni dépendance n'est repris.

## Pertes et limites

L'IR conserve les dimensions, les formes dans leur ordre source, leurs
attributs géométriques et les présentations admises après héritage J43/J44/J46.
Les translations et échelles bornées J47/J48 sont absorbées dans les coordonnées,
dimensions, rayons et traits. Pour
`<path>`, elle conserve la géométrie linéarisée et non la liste de commandes; les Béziers et
arcs sont approximés dans la tolérance déclarée. Elle ne conserve pas les
commentaires, lexèmes d'origine, espaces XML, déclaration, préfixes ou ordre
lexical des attributs. Les feuilles de style et règles CSS, ainsi que l'héritage
CSS général hors des propriétés bornées héritées par les groupes J43/J44/J46,
les transformations autres que `translate()` J47 et `scale()` J48/J49,
les références externes et les
formes hors profil sont refusés; ils ne sont pas supprimés silencieusement. La synthèse native écrit un nouveau document SVG et ne restitue pas la représentation
XML source octet par octet. Aucun trajet ne promet de préserver des
constructions qui ne figurent pas dans l'IR.

La revue de code et de documentation est statique. Aucune conversion SVG,
opération native, validation fonctionnelle ou rendu n'a été exécuté pour les
jalons J26, J27 et J32–J49. Les critères comportementaux et visuels restent
**`DEFERRED_USER`** jusqu'à une demande ultérieure de l'utilisateur.
