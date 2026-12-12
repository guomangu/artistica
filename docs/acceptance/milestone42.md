# Grille d’acceptation — Jalon 42 : couleurs `rgb()` en pourcentage borné

## Portée et statut

J42 étend les valeurs directes de `fill` et `stroke` du plugin
`scene2d.analyze.svg-to-primitives` à la syntaxe legacy homogène
`rgb(r%,g%,b%)`. Les trois canaux produisent une couleur sRGB opaque sous la
forme hexadécimale aval `#rrggbb`. La syntaxe entière `rgb(r,g,b)` de J39 et
toutes les couleurs déjà admises conservent leurs sorties.

Cette grille consigne une revue statique seulement. Le parsing des couleurs et
la conversion SVG restent **`DEFERRED_USER`**. Aucun test automatisé n’est
ajouté ou lancé. Aucun build, install, import OWOW, CLI, runtime, handler,
plugin, conversion ou rendu SVG n’est exécuté pendant le développement,
conformément au cahier des charges. Seules la lecture statique, la lecture JSON
du manifeste et `git diff --check` sont autorisées.

## Syntaxe admise et quantification

| Valeur source dans `fill`/`stroke` | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Forme legacy | Accepter `rgb(r%,g%,b%)` avec exactement trois canaux, tous écrits en pourcentage et séparés par des virgules. Le nom `rgb` est insensible à la casse ASCII; aucun espace n’est admis entre le nom et `(`. | `DEFERRED_USER` |
| Espacement | Les espaces CSS ASCII SP, TAB, CR et LF sont facultatifs autour des nombres et des virgules. Le `%` suit son nombre sans espace. | `DEFERRED_USER` |
| Token numérique | Chaque mantisse est décimale ASCII non signée, avec point décimal facultatif; un exposant `e`/`E` est facultatif et son signe interne `+`/`-` est permis. Le token numérique (sans `%`) compte au plus 64 caractères et l’exposant est borné en valeur absolue à 323. | `DEFERRED_USER` |
| Zéro et extrémité basse | Trois canaux `0%` donnent `#000000`; zéro est conservé exactement. | `DEFERRED_USER` |
| Pourcentage médian | Trois canaux `50%` donnent `#808080`, car `50 × 255 / 100 = 127.5`, arrondi vers +∞ à 128. | `DEFERRED_USER` |
| Extrémité haute | Trois canaux `100%` donnent `#ffffff`; `100%` mappe à l’octet 255. | `DEFERRED_USER` |
| Valeurs générales | Chaque pourcentage de 0 à 100 est converti en `ceil(p × 255 / 100)` sans arrondi intermédiaire en binary64, puis sérialisé en hexadécimal sur deux chiffres minuscules par canal. | `DEFERRED_USER` |
| Seuil inférieur | `39.9999999999999999999999999999%` se trouve juste sous le seuil `40%`; il donne l’octet 102. | `DEFERRED_USER` |
| Seuil exact | `40%` vaut exactement 102; un canal décimal exactement égal au seuil reste 102. | `DEFERRED_USER` |
| Seuil supérieur | `40.0000000000000000000000000001%` est juste au-dessus du seuil; l’arrondi vers +∞ donne 103. La comparaison et la quantification conservent les chiffres décimaux source sans passer par un flottant. | `DEFERRED_USER` |
| Exposants | Les mantisses non signées avec exposant signé facultatif respectent la même plage et les mêmes règles, p. ex. `1e2%` vaut 100%; `1e-2%` reste un canal positif inférieur à 1%. | `DEFERRED_USER` |
| Valeur source de fonction | `RGB ( ... )`, notation hexadécimale issue de la fonction et fonctions de couleur ne sont pas introduits; seule la casse du nom `rgb` varie. | `DEFERRED_USER` |

## Refus et limites

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Signe unaire | Refuser `+50%` et `-0%`; le signe éventuel d’un exposant ne permet pas de signer la mantisse. | `DEFERRED_USER` |
| Hors plage | Refuser chaque composante inférieure à 0 ou supérieure à 100, p. ex. `100.01%`, sans clipping ni clamp. | `DEFERRED_USER` |
| Canaux mélangés | Refuser `rgb(100%,0,0)` et toute combinaison de nombres unitless et de pourcentages dans le même appel. | `DEFERRED_USER` |
| Syntaxe moderne | Refuser les canaux séparés uniquement par des espaces, y compris `rgb(50% 50% 50%)`; les virgules sont obligatoires pour ce profil. | `DEFERRED_USER` |
| Transparence | Refuser `rgba()`, le slash et toute forme d’alpha telle que `rgb(100%,0%,0% / 0.5)`. | `DEFERRED_USER` |
| Lexème incomplet | Refuser un canal manquant, un `%` séparé ou répété, une virgule manquante ou répétée, un point ou exposant incomplet, et tout suffixe ou texte résiduel. | `DEFERRED_USER` |
| Taille et exposant | Refuser un token numérique de plus de 64 caractères ou un exposant dont la valeur absolue dépasse 323. | `DEFERRED_USER` |
| Valeur non finie, hors limite commune ou sous-débordée | Refuser les tokens qui échouent aux gardes numériques partagées du plugin, notamment non-fini, dépassement de ±1000000 ou conversion d’un token non nul vers zéro en binary64. | `DEFERRED_USER` |
| Unité ou caractère étranger | Refuser les unités autres que le `%` terminal, les chiffres non ASCII, les signes hors exposant et toute donnée hors profil. | `DEFERRED_USER` |
| Atomicité | Une composante invalide refuse la peinture et l’analyse entière; aucun artefact partiel n’est émis. | `DEFERRED_USER` |

## Contrat et régressions

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Sortie native | Seul le handler convertit la nouvelle forme en `#rrggbb` opaque; aucun token `%` n’atteint `svg_primitive_spec`. Le sérialiseur natif ne change pas. | `DEFERRED_USER` |
| Compatibilité entière | Les trois entiers de J39, bornés à 0–255, gardent la même syntaxe, les mêmes messages/erreurs applicables et le même hexadécimal produit. | `DEFERRED_USER` |
| Compatibilité des peintures | `none`, noms historiques, `transparent`, noms CSS/SVG fixes, `#RGB`, `#RRGGBB` et leurs représentations admises par J38–J41 restent inchangés. | `DEFERRED_USER` |
| Alignement documentaire | Handler, manifeste, README, guide SVG et présente grille décrivent les mêmes grammaires, limites de tokens/exposant, quantification exacte, exemples et refus. | `DEFERRED_USER` |
| Dépendances et portée | Aucune dépendance ou syntaxe supplémentaire (`hsl()`, `rgba()`, color spaces, style CSS, etc.) n’est ajoutée; les autres géométries, limites et transformations restent inchangées. | `DEFERRED_USER` |

La revue statique compare le parseur, le manifeste, le README, le guide SVG et
cette grille; elle vérifie que la quantification utilise les chiffres
décimaux source et que la voie entière de J39 reste inchangée. Les conversions
SVG et validations comportementales restent **`DEFERRED_USER`** jusqu’à
l’achèvement du développement et une demande ultérieure.

Références : [W3C CSS Color 3 — valeurs de couleur RGB](https://www.w3.org/TR/css-color-3/#rgb-color), qui définit la forme legacy avec trois canaux tous numériques ou tous en pourcentage; [W3C CSS Color 4](https://www.w3.org/TR/css-color-4/), qui associe 0–100 % à 0–255 et prescrit l’arrondi vers +∞ quand la couleur doit être représentée en octets. [`svgelements`](https://github.com/meerk40t/svgelements), publié sous licence MIT, sert de comparaison conceptuelle pour `rgb(r%,g%,b%)`; aucun code, texte, asset ou dépendance n’est repris. La revue BrowserOS est sans objet : J42 ne modifie pas une interface utilisateur.
