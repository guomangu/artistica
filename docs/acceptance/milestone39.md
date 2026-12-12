# Grille d’acceptation — Jalon 39 : couleurs SVG `rgb()` bornées

## Portée et statut

J39 étend les valeurs source directes de `fill` et `stroke` du plugin
`scene2d.analyze.svg-to-primitives` avec un sous-ensemble opaque de la forme
fonctionnelle `rgb()`. Les trois composantes sont des entiers ASCII de 0 à
255 séparés par des virgules; leur sortie est normalisée en hexadécimal sRGB
opaque `#rrggbb`. Le `svg_primitive_spec` et le sérialiseur natifs continuent
de ne recevoir que des peintures hexadécimales à six chiffres.

Cette grille consigne une revue statique seulement. Le parsing des valeurs,
la conversion des canaux, le traitement de `fill`/`stroke` et leur composition
avec le synthétiseur natif restent **`DEFERRED_USER`**. Aucun test automatisé
n’est ajouté ou lancé. Aucun build, install, import OWOW, CLI, runtime,
handler, plugin, conversion ou rendu SVG n’est exécuté pendant le
développement, conformément au cahier des charges. `git diff --check` et les
revues statiques sont les seules validations de ce jalon.

## Forme admise et conversion

| Valeur source dans `fill`/`stroke` | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Nom de fonction | `rgb` est insensible à la casse ASCII (`rgb`, `RGB`, `rGb`); aucun espace n’est admis entre le nom et `(`. | `DEFERRED_USER` |
| Nombre et séparateurs | Exactement trois entiers décimaux non signés ASCII, séparés par deux virgules. Les espaces CSS SP, TAB, CR et LF sont facultatifs autour des nombres et des virgules. | `DEFERRED_USER` |
| Bornes des composantes | Chaque entier est compris entre 0 et 255 inclus. Toute composante hors plage est refusée; le parseur ne la rabat pas sur 0 ou 255. | `DEFERRED_USER` |
| Normalisation | Les composantes deviennent deux chiffres hexadécimaux chacune, en minuscules et dans l’ordre rouge/vert/bleu; par exemple `rgb(255, 0, 7)` devient `#ff0007`. | `DEFERRED_USER` |
| Couleur résultante | La valeur est opaque et en sRGB; `rgb()` n’ajoute aucun canal alpha ni ne modifie `opacity`. | `DEFERRED_USER` |
| Couleurs précédemment admises | Les mots bornés existants gardent leur sens. `#RGB` reste normalisé selon J38 et `#RRGGBB` conserve sa graphie et sa casse existantes. | `DEFERRED_USER` |

Les formes fonctionnelles sont admises uniquement sur les attributs directs
`fill` et `stroke` des primitives du profil. L’ordre des formes, les valeurs
absentes, les valeurs par défaut, le mapping du viewport et les autres
attributs restent inchangés.

## Refus et limites

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Pourcentages | `rgb(100%, 0%, 0%)` et tout canal portant `%` sont refusés. | `DEFERRED_USER` |
| Signes et non-entiers | Refuser `+1`, `-1`, nombres décimaux, notation exponentielle et tout composant qui n’est pas une suite de chiffres ASCII non signée. | `DEFERRED_USER` |
| Valeurs hors plage | Refuser les entiers `<0` ou `>255` sans clipping implicite. | `DEFERRED_USER` |
| Nombre de composantes | Refuser les composantes manquantes ou surnuméraires, les virgules en trop et les listes sans exactement trois entiers. | `DEFERRED_USER` |
| Syntaxe moderne ou alpha | Refuser la séparation par espaces sans virgule (`rgb(255 0 0)`), le slash alpha, `rgba()` et tout suffixe d’opacité. | `DEFERRED_USER` |
| Formats et noms hors profil | Les couleurs système, `currentColor`, fonctions CSS et mots non déclarés restent refusés. | `DEFERRED_USER` |
| Junk lexical | Refuser les espaces autres que SP/TAB/CR/LF, parenthèses non équilibrées, caractères inattendus et texte final après `)`. | `DEFERRED_USER` |
| Autres attributs/style | Aucun élargissement de `style`, `class`, de l’héritage CSS ou des attributs de présentation admis. | `DEFERRED_USER` |
| Autres limites | Les caps d’entrée/sortie, formes, points, commandes et segments de chemin, courbes, arcs, coordonnées et règles de viewport restent inchangés. | `DEFERRED_USER` |

Une couleur invalide refuse l’analyse entière et ne produit pas d’artefact
JSON partiel.

## Compatibilité du contrat aval et régressions

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Contrat `svg_primitive_spec` | Toute couleur fonctionnelle est normalisée avant sérialisation en `#rrggbb`, soit le format six chiffres déjà accepté par le contrat natif. | `DEFERRED_USER` |
| Sérialiseur natif | Le validateur/sérialiseur natif ne change pas; aucune forme `rgb()` ne lui est transmise. | `DEFERRED_USER` |
| Hexadécimal J38 | `#RGB` et `#RRGGBB` continuent leur parcours existant sans régression; seul le nouveau format fonctionnel est converti en minuscules. | `DEFERRED_USER` |
| Autres attributs | Géométrie, unités J35/J36, `stroke-width`, `opacity`, mapping `viewBox`, sous-chemins et ordre documentaire ne changent pas. | `DEFERRED_USER` |
| Données hors profil | Les formats avec alpha, pourcentages, composantes signées/non entières/hors plage et syntaxe CSS non déclarée sont refusés explicitement. | `DEFERRED_USER` |

La revue statique doit confirmer l’accord entre le handler, le manifeste,
le README, le guide SVG et cette grille sur la grammaire ASCII des trois
composantes, les bornes, la conversion en hexadécimal, les refus et la
compatibilité aval six chiffres.

| Revue statique attendue | Validation comportementale |
| --- | --- |
| Les trois canaux sont validés individuellement dans `[0,255]`, sans clipping, puis formatés sur deux chiffres hexadécimaux minuscules. | `DEFERRED_USER` |
| Les espaces admis sont limités à SP/TAB/CR/LF; les séparateurs sont exactement deux virgules et le parseur consomme le lexème entier. | `DEFERRED_USER` |
| Le handler, le manifeste, le README, le guide et cette grille décrivent les mêmes formes acceptées et refusées. | `DEFERRED_USER` |
| Le résultat reste compatible avec le validateur natif six chiffres, sans modification de son contrat ou de son sérialiseur. | `DEFERRED_USER` |
| Aucune dépendance ou conversion d’opacité n’est introduite. | `DEFERRED_USER` |

La référence normative est [W3C CSS Color 3 — valeurs de couleur RGB](https://www.w3.org/TR/css-color-3/#rgb-color), qui décrit les formes RGB séparées par virgules en entiers ou pourcentages et leur représentation sRGB. J39 en accepte le sous-ensemble entier opaque borné décrit ci-dessus. [`svgelements`](https://github.com/meerk40t/svgelements), publié sous licence MIT, sert de comparaison conceptuelle pour les couleurs `rgb()`; aucun code, texte, asset ou dépendance n’est repris. La revue BrowserOS est sans objet : J39 ne modifie pas une interface utilisateur.

Les conversions SVG et la composition avec le synthétiseur natif restent
**`DEFERRED_USER`** jusqu’à l’achèvement du développement et une demande
ultérieure.
