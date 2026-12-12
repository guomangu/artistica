# Grille d’acceptation — Jalon 45 : couleurs HSL SVG bornées

## Portée et statut

J45 ajoute au parseur de peinture uniquement la syntaxe historique opaque
`hsl(h,s%,l%)`. Les trois composantes sont converties exactement en sRGB et
normalisées en `#rrggbb` minuscule. Les autres syntaxes de couleur conservent
leurs règles actuelles.

Cette grille consigne les critères à vérifier par revue statique. Le
comportement reste **`DEFERRED_USER`** jusqu’à l’achèvement du framework et une
demande ultérieure de validation. Aucun test automatisé n’est ajouté ou lancé.
Le cahier des charges interdit pendant cette phase tout test, build, import,
exécution OWOW/plugin ou conversion/rendu SVG. La validation autorisée se
limite à la revue statique, à la lecture JSON et à `git diff --check`.

## Syntaxe admise et conversion

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Nom de fonction | Accepter `hsl` insensible à la casse ASCII (`hsl`, `HSL`, ou mélange de casse). | `DEFERRED_USER` |
| Séparateurs | Exiger exactement trois composantes séparées par deux virgules; permettre facultativement, autour des virgules et des composantes, les espaces CSS ASCII SP (U+0020), TAB (U+0009), CR (U+000D), LF (U+000A) et FF (U+000C). | `DEFERRED_USER` |
| Hue | Accepter un nombre décimal ASCII sans unité, avec signe `+` ou `-` facultatif; interpréter la valeur en degrés puis la normaliser modulo 360. | `DEFERRED_USER` |
| Saturation et lumière | Exiger chacune un nombre décimal ASCII à mantisse non signée, suivi immédiatement de `%`; accepter une notation décimale ou exponentielle `e`/`E`, avec signe d’exposant facultatif. | `DEFERRED_USER` |
| Bornes HSL | Exiger saturation et lumière dans `[0,100]` inclusivement. Refuser toute valeur hors plage sans clamp ni normalisation. | `DEFERRED_USER` |
| Bornes numériques | Limiter chaque token numérique à 64 caractères et la valeur absolue de l’exposant à 323. Utiliser le parseur numérique partagé pour vérifier finitude, limite absolue et absence de sous-débordement. | `DEFERRED_USER` |
| Arithmétique | Convertir HSL vers sRGB avec arithmétique rationnelle exacte (`Fraction` ou équivalent); ne pas utiliser de flottant approximatif pour la conversion ou la quantification. | `DEFERRED_USER` |
| Quantification | Quantifier chaque canal sRGB en octet par arrondi vers `+∞` (plafond), puis émettre exactement `#rrggbb` en hexadécimal minuscule, sans alpha. | `DEFERRED_USER` |

## Résultats canoniques

| Entrée | Sortie attendue | Validation comportementale |
| --- | --- | --- |
| `hsl(0,100%,50%)` | `#ff0000` | `DEFERRED_USER` |
| `hsl(120,100%,50%)` | `#00ff00` | `DEFERRED_USER` |
| `hsl(240,100%,50%)` | `#0000ff` | `DEFERRED_USER` |
| `hsl(0,0%,50%)` | `#808080` | `DEFERRED_USER` |
| Hue négatif | Normaliser la valeur négative modulo 360 avant conversion; par exemple `hsl(-120,100%,50%)` donne `#0000ff`. | `DEFERRED_USER` |
| Hue enroulé | Toute valeur de hue équivalente modulo 360 donne la même couleur; par exemple `hsl(480,100%,50%)` donne `#00ff00`. | `DEFERRED_USER` |
| Casse ASCII | Une graphie telle que `HsL(0,100%,50%)` donne la sortie canonique rouge. | `DEFERRED_USER` |

## Refus requis

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Plage S/L | Refuser saturation ou lumière inférieure à 0 ou supérieure à 100; ne pas borner la valeur à la plage admise. | `DEFERRED_USER` |
| Syntaxe moderne | Refuser `hsl()` séparé par des espaces au lieu des virgules, ainsi que la notation avec barre oblique d’alpha. | `DEFERRED_USER` |
| Alpha | Refuser `hsla()`, les syntaxes alpha et toute quatrième composante. | `DEFERRED_USER` |
| Unités | Refuser une unité sur le hue (`deg`, `turn`, etc.) et toute unité autre que `%` sur saturation/lumière. | `DEFERRED_USER` |
| Pourcentage | Refuser un espace entre le nombre de saturation/lumière et `%`; le signe `%` doit être adjacent au nombre. | `DEFERRED_USER` |
| Mantisses et séparateurs mal formés | Refuser mantisse vide, signe sur saturation/lumière, séparateur manquant/en trop, composante vide, virgule décimale, chiffres non ASCII, parenthèses incorrectes et suffixe inattendu. | `DEFERRED_USER` |
| Données finales | Refuser tout texte ou token après la parenthèse fermante, ainsi que tout préfixe/suffixe qui ne fait pas partie de la forme admise. | `DEFERRED_USER` |
| Tokens hors profil | Refuser les tokens numériques de plus de 64 caractères, les exposants de valeur absolue supérieure à 323, les valeurs non finies et tout sous-débordement détecté par le parseur partagé. | `DEFERRED_USER` |

## Compatibilité et revue statique

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Couleurs précédemment admises | Les chemins existants pour `none`, noms, hexadécimal et toutes les variantes `rgb()` déjà prises en charge gardent leurs résultats et refus antérieurs. | `DEFERRED_USER` |
| Couleurs alpha/hors profil | Les refus historiques des couleurs alpha ou d’autres syntaxes non prises en charge restent en vigueur. | `DEFERRED_USER` |
| SVG sans HSL | Les SVG admis avant J45 qui n’emploient pas `hsl()` conservent leur normalisation, leur ordre et leur sortie. | `DEFERRED_USER` |
| Aucun chemin de contournement | La nouvelle grammaire n’est utilisée que pour les peintures effectivement admises; toute entrée invalide refuse l’analyse entière selon le comportement antérieur, sans résultat partiel. | `DEFERRED_USER` |
| Alignement documentaire | Le parseur, le manifeste, le README, le guide SVG et cette grille décrivent les mêmes grammaire, bornes, conversion, sorties et refus. | `DEFERRED_USER` |
| Dépendances | Aucune dépendance ni grammaire CSS générale n’est ajoutée pour cette syntaxe limitée. | `DEFERRED_USER` |

La revue statique compare le parseur de couleurs, le manifeste JSON, le README,
le guide SVG et cette grille. Elle vérifie les bornes lexicales et numériques,
l’emploi de rationnels exacts, la normalisation du hue, l’arrondi de chaque
canal, les cas de refus et la préservation des couleurs déjà admises. La
validation du comportement reste **`DEFERRED_USER`** jusqu’à l’achèvement du
framework et une demande ultérieure.

Références de comparaison : [CSS Color 3 §4.2.4](https://www.w3.org/TR/css-color-3/#hsl-color)
décrit la forme HSL historique à virgules et le hue modulo 360; [CSS Color 4](https://www.w3.org/TR/css-color/)
décrit cette famille de couleurs sRGB; [`svgelements`](https://github.com/meerk40t/svgelements)
(MIT) annonce la prise en charge de HSL. Aucune copie de code ni dépendance
n’est ajoutée.
