# Grille d’acceptation — Jalon 36 : unités absolues des primitives SVG

## Portée et statut

J36 étend l’opération existante `scene2d.analyze.svg-to-primitives` pour
interpréter les longueurs absolues des formes SVG simples et de
`stroke-width`. Les valeurs sont normalisées en pixels CSS dans l’espace
utilisateur avant l’application du mapping `viewBox` J33/J34. Le format de
sortie reste l’objet JSON `{width,height,elements}` et aucun nouveau type IR
n’est introduit.

Cette grille consigne une revue statique seulement. Les validations de parsing,
conversion numérique, géométrie, strokes et composition restent
**`DEFERRED_USER`**. Aucun test automatisé n’est ajouté ou lancé. Aucun build,
install, import OWOW, CLI, runtime, handler, plugin, conversion ou rendu SVG
n’est exécuté pendant le développement. `git diff --check` et les revues
statiques sont les seules validations de ce jalon.

## Attributs géométriques et unités

| Forme | Attributs de longueur couverts | Validation comportementale |
| --- | --- | --- |
| `rect` | `x`, `y`, `width`, `height`, `rx`, `ry` | `DEFERRED_USER` |
| `circle` | `cx`, `cy`, `r` | `DEFERRED_USER` |
| `ellipse` | `cx`, `cy`, `rx`, `ry` | `DEFERRED_USER` |
| `line` | `x1`, `y1`, `x2`, `y2` | `DEFERRED_USER` |
| Toute primitive admise | `stroke-width` | `DEFERRED_USER` |

Après un token numérique complet et immédiatement adjacent, seules les unités
absolues `px`, `in`, `cm`, `mm`, `Q`, `pt` et `pc` sont admises. Les suffixes
sont ASCII et insensibles à la casse. Les facteurs sont ceux du pixel CSS :

| Unité source | Équivalence en px CSS | Validation comportementale |
| --- | --- | --- |
| `px` | 1 | `DEFERRED_USER` |
| `in` | 96 | `DEFERRED_USER` |
| `cm` | 96 / 2,54 | `DEFERRED_USER` |
| `mm` | (96 / 2,54) / 10 | `DEFERRED_USER` |
| `Q` | (96 / 2,54) / 40 | `DEFERRED_USER` |
| `pt` | 96 / 72 | `DEFERRED_USER` |
| `pc` | 96 / 6 | `DEFERRED_USER` |

La valeur convertie devient un nombre JSON sans suffixe. Les valeurs sont
converties en px user-space avant les calculs de translation et d’échelle du
`viewBox`. Si le `viewBox` est absent, les valeurs converties restent dans
l’espace utilisateur de sortie. Pour `meet`, le facteur `s` de J33 s’applique
ensuite aux longueurs; pour `none`, J34 applique `sx` ou `sy` selon l’axe.

## Validation numérique et exclusions

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Valeur sans unité | Reste traitée par le chemin numérique existant et conserve les sorties antérieures byte-for-byte. | `DEFERRED_USER` |
| Valeur source | Le lexème numérique respecte la grammaire admise; sa valeur binary64 est finie, dans ±1 000 000, et ne sous-déborde pas vers zéro. | `DEFERRED_USER` |
| Valeur convertie | Le résultat de la conversion est fini, ne sous-déborde pas vers zéro, reste dans ±1 000 000 et respecte les contraintes existantes du champ. | `DEFERRED_USER` |
| Champs positifs | `width`/`height` root ou `rect`, `r` de `circle`, `rx`/`ry` de `ellipse` et `stroke-width` restent strictement positifs selon le profil antérieur. | `DEFERRED_USER` |
| Champs non négatifs ou signés | `rx`/`ry` de `rect` restent positifs ou nuls. Les positions `x`/`y`, `cx`/`cy` et `x1`/`y1`/`x2`/`y2` peuvent rester signées. | `DEFERRED_USER` |
| Unité absente | Un champ numérique obligatoire omis reste invalide selon les règles de sa forme; J36 ne crée pas de valeur par défaut. | `DEFERRED_USER` |
| Unités hors profil | Rejeter `%`, unités relatives ou contextuelles (`em`, `rem`, `ex`, `vw`, `vh` et autres), `calc()`, unités inconnues et suffixes hors ASCII. | `DEFERRED_USER` |
| Séparation interdite | Rejeter tout espace entre le nombre et le suffixe, suffixe incomplet ou valeur contenant des tokens additionnels. | `DEFERRED_USER` |
| Champs non concernés | `opacity`, les listes `points` et les nombres de `path d` demeurent strictement numériques et unitless; aucune unité n’est ajoutée à leur grammaire. | `DEFERRED_USER` |

`viewBox` reste une liste de quatre nombres unitless. Les valeurs de `points`
et les coordonnées encodées dans `path d` gardent leur grammaire numérique
SVG; elles ne passent pas par la conversion de longueur J36.

## Compatibilité et interaction avec J33/J34

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Sans `viewBox` | Les longueurs enfant avec suffixe sont normalisées en px user-space; le viewport racine conserve sa normalisation J35. | `DEFERRED_USER` |
| Mapping `meet` J33 | Convertir d’abord les longueurs enfant, puis les transformer avec l’échelle uniforme et les translations J33. Les strokes suivent les règles uniformes existantes. | `DEFERRED_USER` |
| Mapping `none` uniforme J34 | Convertir d’abord les longueurs enfant, puis appliquer le scaling uniforme; les strokes suivent le comportement antérieur. | `DEFERRED_USER` |
| Mapping `none` anisotrope J34 | Même si `stroke-width` comprend une unité absolue, toute déclaration explicite de `stroke-width` reste refusée. Un stroke visible reste refusé; aucune largeur de trait transformée n’est inventée. | `DEFERRED_USER` |
| Sorties existantes | Les valeurs unitless gardent le parseur et le chemin de transformation existants; les scènes J26–J35 sans suffixes restent byte-for-byte identiques. | `DEFERRED_USER` |
| Bornes et atomicité | Les plafonds de formes, points, chemins, courbes, arcs, octets et coordonnées J26–J35 continuent de s’appliquer après conversion. Une valeur invalide refuse l’analyse entière, sans artefact partiel. | `DEFERRED_USER` |

La revue statique doit confirmer l’accord entre le handler, le manifeste, le
README, le guide SVG et cette grille sur les champs couverts, les facteurs,
l’ordre de conversion, les contraintes de nombre, les refus et le maintien du
profil unitless.

| Revue statique attendue | Validation comportementale |
| --- | --- |
| Les quatre formes géométriques et `stroke-width` partagent les mêmes unités et facteurs J35; les champs hors portée restent unitless. | `DEFERRED_USER` |
| La conversion en px précède le mapping `viewBox` J33/J34; J34 continue à refuser les strokes en anisotropie. | `DEFERRED_USER` |
| Les valeurs unitless et les quotas J26–J35 restent inchangés; les sorties sont produites entièrement ou l’analyse échoue sans sortie partielle. | `DEFERRED_USER` |
| Aucune dépendance, résolution CSS contextuelle ou nouvelle opération n’est introduite. | `DEFERRED_USER` |

La référence normative des équivalences d’unités est
[CSS Values and Units — longueurs absolues](https://www.w3.org/TR/css-values-4/#absolute-lengths).
Le profil s’inspire conceptuellement de la prise en charge des longueurs SVG
documentée par [`svgelements`](https://github.com/meerk40t/svgelements),
distribué sous licence MIT. Aucun code, texte, asset ou dépendance n’est
repris. La revue BrowserOS est sans objet : J36 ne modifie pas une interface
utilisateur.

Les conversions SVG et la composition avec le synthétiseur natif restent
**`DEFERRED_USER`** jusqu’à l’achèvement du développement et une demande
ultérieure.
