# Grille d’acceptation — Jalon 40 : mots-clés de couleur SVG/CSS fixes

## Portée et statut

J40 étend les valeurs directes de `fill` et `stroke` du plugin
`scene2d.analyze.svg-to-primitives` à l’ensemble des noms de couleur fixes
sRGB de CSS Color 3, identique aux noms de couleur SVG 1.0. Les mots-clés
sont reconnus sans distinction de casse ASCII. Les nouveaux noms produisent
une couleur opaque sous la forme hexadécimale aval `#rrggbb` en minuscules.
Les formes historiques exactes restent préservées, et `transparent` garde
son alpha nul au lieu d’être traité comme un nom opaque.

Cette grille consigne une revue statique seulement. Le parsing des noms et
la normalisation de `fill`/`stroke` restent **`DEFERRED_USER`**. Aucun test
automatisé n’est ajouté ou lancé. Aucun build, install, import OWOW, CLI,
runtime, handler, plugin, conversion ou rendu SVG n’est exécuté pendant le
développement, conformément au cahier des charges. `git diff --check`, la
lecture statique des fichiers et le parsing du manifeste JSON sont les seules
validations de ce jalon.

## Noms admis et représentation

| Valeur source dans `fill`/`stroke` | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Palette fixe | Tous et seuls les noms fixes de la table CSS Color 3 / SVG 1.0 sont admis, avec leurs valeurs sRGB de la table. Le dictionnaire est complet, sans noms de CSS ultérieurs ou couleurs dépendant du contexte. | `DEFERRED_USER` |
| Casse ASCII | Les 26 lettres ASCII d’un nom peuvent être en majuscules ou minuscules, ou mélangées; l’équivalence ne dépend pas des règles Unicode. | `DEFERRED_USER` |
| Formes historiques exactes | `black`, `red`, `green`, `blue`, `white` et `transparent` gardent leur représentation historique exacte; `none` conserve son rôle historique de peinture absente. | `DEFERRED_USER` |
| Noms nouvellement pris en charge | Un nom fixe jusque-là inconnu du profil est converti en `#` suivi de six chiffres hexadécimaux sRGB minuscules; exemple: `aliceblue` devient `#f0f8ff`. | `DEFERRED_USER` |
| Alias | Les noms synonymes suivent les valeurs de la table: `aqua` et `cyan` donnent `#00ffff`; `fuchsia` et `magenta` donnent `#ff00ff`. | `DEFERRED_USER` |
| Orthographes équivalentes | Les alias orthographiques CSS 3 ont la même valeur, par exemple `gray`/`grey` (`#808080`) et `darkgray`/`darkgrey` (`#a9a9a9`). | `DEFERRED_USER` |
| Formes mixtes | Un nouveau nom écrit `AliceBlue` ou `ALICEBLUE` est accepté et normalisé vers `#f0f8ff`; les variantes de casse des anciens mots sont également reconnues sans modifier leurs sémantiques. | `DEFERRED_USER` |
| Valeur alpha | Le mot `transparent`, quelle que soit sa casse ASCII, désigne une transparence avec alpha zéro; il ne devient pas une couleur opaque `#rrggbb`. | `DEFERRED_USER` |
| Espace colorimétrique | Les noms CSS fixes représentent leurs valeurs sRGB opaques de CSS Color 3; aucun profil ICC ou conversion supplémentaire n’est appliqué. | `DEFERRED_USER` |

Les noms sont admis uniquement comme valeurs simples des attributs directs
`fill` et `stroke` déjà couverts par le profil. Le parsing, la priorité des
attributs et le comportement des valeurs absentes restent inchangés.

## Refus et limites

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Couleurs contextuelles | Refuser `currentColor` et toute valeur nécessitant l’héritage ou le contexte de rendu. | `DEFERRED_USER` |
| Couleurs système | Refuser les noms de couleurs système et leurs variantes; ils n’appartiennent pas à la palette fixe CSS 3/SVG 1.0. | `DEFERRED_USER` |
| Héritage | Refuser `inherit` et les mots-clés CSS globaux non déclarés comme peintures par le profil. | `DEFERRED_USER` |
| Noms hors version | Refuser les mots apparus après CSS Color 3, notamment `rebeccapurple`, ainsi que les noms inconnus. | `DEFERRED_USER` |
| Fonctions hors profil | Refuser `hsl()`, `hsla()`, `hwb()`, `color()` et toute fonction de couleur non explicitement admise. | `DEFERRED_USER` |
| Alpha hors profil | Refuser `rgba()`, les syntaxes RGB avec slash alpha, les formes hexadécimales avec canal alpha et tout suffixe d’opacité dans la valeur. | `DEFERRED_USER` |
| Lexèmes mal formés | Refuser les noms partiels, espaces internes, caractères non ASCII, suffixes ou préfixes additionnels et tout texte résiduel. | `DEFERRED_USER` |
| Attributs/style | Aucun élargissement de `style`, `class`, de l’héritage CSS ou des attributs de présentation admis. | `DEFERRED_USER` |
| Autres limites | Les caps d’entrée/sortie, formes, points, chemins, courbes, arcs, coordonnées et règles de viewport restent inchangés. | `DEFERRED_USER` |

Une couleur invalide refuse l’analyse entière et ne produit pas d’artefact
JSON partiel.

## Contrat aval et régressions

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Contrat `svg_primitive_spec` | Tout nouveau nom fixe opaque est normalisé avant sérialisation vers `#rrggbb`, soit le format six chiffres accepté par le contrat natif. | `DEFERRED_USER` |
| Sérialiseur natif | Le validateur/sérialiseur natif ne change pas et ne reçoit ni nom CSS ni forme avec alpha. | `DEFERRED_USER` |
| Valeurs historiques | Les sorties existantes de `none`, `black`, `red`, `green`, `blue`, `white`, `transparent`, `#RGB`, `#RRGGBB` et `rgb()` sont préservées. | `DEFERRED_USER` |
| Palette et documentation | Le parseur, le manifeste, le README, le guide du pont SVG et cette grille se réfèrent à la même table CSS Color 3/SVG 1.0, à la même insensibilité ASCII à la casse, à la normalisation et aux exclusions. | `DEFERRED_USER` |
| Dépendances | Aucune dépendance ou modification de validateur/sérialiseur natif n’est introduite. | `DEFERRED_USER` |

La revue statique doit comparer la table du parseur avec la table normative,
vérifier les alias et les valeurs sRGB, puis confirmer l’accord entre le
handler, le manifeste, le README, le guide SVG et cette grille. Les résultats
comportementaux et les conversions SVG restent **`DEFERRED_USER`** jusqu’à
l’achèvement du développement et une demande ultérieure.

La référence normative est [W3C CSS Color 3 — extended color keywords](https://www.w3.org/TR/css-color-3/#extended-color-keywords),
qui définit la liste des noms SVG 1.0 et leur table sRGB. [`svgelements`](https://github.com/meerk40t/svgelements),
publié sous licence MIT, sert de comparaison conceptuelle pour la prise en
charge de peintures SVG; aucun code, texte, asset ou dépendance n’est repris.
La revue BrowserOS est sans objet : J40 ne modifie pas une interface
utilisateur.
