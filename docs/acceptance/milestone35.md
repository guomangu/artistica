# Grille d’acceptation — Jalon 35 : unités absolues SVG root

## Portée et statut

J35 étend l’opération existante `scene2d.analyze.svg-to-primitives` pour
interpréter les longueurs absolues de `width` et `height` sur la racine
`<svg>`. Le payload de sortie reste l’objet JSON `{width,height,elements}`;
`width` et `height` y sont toujours des nombres sans suffixe, exprimés en
pixels CSS. Les géométries enfants restent en nombres unitless.

Cette grille consigne une revue statique seulement. Les validations de parsing,
conversion numérique, coordonnées, géométrie et composition restent
**`DEFERRED_USER`**. Aucun test automatisé n’est ajouté ou lancé. Aucun build,
install, import OWOW, CLI, runtime, handler, plugin, conversion ou rendu SVG
n’est exécuté pendant le développement. `git diff --check` et les revues
statiques sont les seules validations de ce jalon.

## Dimensions root et conversion

| Élément | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Dimensions unitless | `width` et `height` unitless positifs, finis et dans la limite existante restent traités par le chemin antérieur; leur valeur et les sorties établies J26–J34 restent byte-for-byte identiques. | `DEFERRED_USER` |
| Unités absolues | Après un nombre complet, sans espace intermédiaire, accepter uniquement les suffixes ASCII `px`, `in`, `cm`, `mm`, `Q`, `pt` et `pc`, sans distinction de casse ASCII. | `DEFERRED_USER` |
| Pixel CSS canonique | Convertir chaque dimension en nombre de pixels CSS avant de calculer le mapping `viewBox`. Les dimensions converties deviennent `width` et `height` unitless dans le JSON. | `DEFERRED_USER` |
| Facteurs | `1px = 1px`; `1in = 96px`; `1cm = 96/2.54px`; `1mm = (96/2.54)/10px`; `1Q = (96/2.54)/40px`; `1pt = 96/72px`; `1pc = 96/6px`. | `DEFERRED_USER` |
| Syntaxe numérique | Le token numérique conserve la grammaire numérique root existante, y compris signe/exposant admis; la conversion de chaque dimension doit produire une valeur finie et strictement positive. | `DEFERRED_USER` |
| Bornes source et résultat | La valeur numérique avant suffixe et le résultat converti restent chacun finis, strictement positifs et de valeur absolue ≤ 1 000 000. Tout dépassement refuse le document entier. | `DEFERRED_USER` |
| Sous-débordement | Un token décimal non nul qui devient `0.0` en binary64 est refusé avant conversion; toute valeur dérivée non finie, nulle ou hors limites est également refusée. Les sous-normaux binary64 non nuls restent permis si toutes les contraintes s’appliquent. | `DEFERRED_USER` |
| Valeurs hors profil | Rejeter `%`, unités relatives/contextuelles (`em`, `rem`, `ex`, `vw`, `vh` et autres), `calc()`, unités inconnues, suffixes non ASCII et espace entre le nombre et l’unité. Aucun fallback silencieux vers unitless. | `DEFERRED_USER` |
| Attributs requis | Les deux attributs `width` et `height` demeurent obligatoires; l’omission, zéro, une valeur négative, une syntaxe mal formée ou une valeur non finie refuse l’analyse entière. | `DEFERRED_USER` |

La revue statique doit confirmer l’accord entre le handler, le manifeste, le
README, le guide SVG et cette grille sur les suffixes admis, les facteurs,
l’ordre de conversion, les bornes, le format de sortie et les exclusions.

## Interaction avec le profil SVG existant

| Famille | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Géométrie enfant | `x`, `y`, dimensions, rayons, points, chemins et `stroke-width` restent dans le profil numérique unitless existant; aucune unité enfant n’est activée par J35. | `DEFERRED_USER` |
| Sans `viewBox` | Le JSON conserve les dimensions viewport converties en pixels CSS; la géométrie enfant conserve les valeurs source déjà admises. | `DEFERRED_USER` |
| `viewBox` avec défaut/`meet` J33 | Convertir d’abord `width/height` en pixels CSS, puis appliquer le mapping uniforme et les neuf alignements du profil. | `DEFERRED_USER` |
| `preserveAspectRatio="none"` J34 | Convertir d’abord `width/height` en pixels CSS, puis calculer `sx = W/vw` et `sy = H/vh`; les limites anisotropes sur les strokes restent inchangées. | `DEFERRED_USER` |
| Erreurs atomiques | Une dimension invalide ou un résultat dérivé hors limites échoue avant l’émission complète de l’artefact; aucune scène partielle n’est publiée. | `DEFERRED_USER` |
| Compatibilité | Une entrée dont les deux dimensions racine sont unitless ne prend pas la branche de conversion d’unité et garde ses sorties antérieures. L’ajout J35 ne modifie ni les caps J26–J34 ni le comportement des `viewBox`. | `DEFERRED_USER` |

La géométrie reste un sous-ensemble SVG strict : les attributs de géométrie des
enfants n’acceptent pas de suffixes d’unité; les styles CSS, viewports imbriqués,
pourcentages, unités relatives et autres constructions hors profil restent
refusés. Les commentaires, la graphie lexicale et les suffixes source ne sont
pas conservés dans le JSON; les dimensions absolues sont normalisées en pixels
CSS.

| Revue statique attendue | Validation comportementale |
| --- | --- |
| Le handler, le manifeste, le README, le guide et cette grille concordent sur les unités root, les facteurs exacts, la validation numérique et les formes rejetées. | `DEFERRED_USER` |
| Les valeurs unitless préservent les sorties J26–J34; seules les valeurs racine comportant une unité absolue passent par la conversion px avant le mapping `viewBox`. | `DEFERRED_USER` |
| Les limites source/dérivées, les quotas SVG antérieurs et la production atomique de l’artefact restent applicables. | `DEFERRED_USER` |
| Aucune dépendance, géométrie avec unité, résolution CSS contextuelle ou nouvelle opération n’est introduite. | `DEFERRED_USER` |

La comparaison conceptuelle s’appuie sur [CSS Values and Units — longueurs
absolues](https://www.w3.org/TR/css-values-4/#absolute-lengths), qui définit
les équivalences des unités vers le pixel CSS, et
[`svgelements`](https://github.com/meerk40t/svgelements), publié sous licence
MIT, qui documente la prise en charge des longueurs SVG/CSS. Aucun code,
texte, asset ou dépendance n’est repris. La revue BrowserOS est sans objet :
J35 ne modifie pas une interface utilisateur.

Les conversions SVG et la composition avec le synthétiseur natif restent
**`DEFERRED_USER`** jusqu’à l’achèvement du développement et une demande
ultérieure.
