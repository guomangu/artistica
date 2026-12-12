# Grille d’acceptation — Jalon 38 : couleurs SVG hexadécimales compactes

## Portée et statut

J38 étend le profil du plugin `scene2d.analyze.svg-to-primitives` pour
accepter la notation hexadécimale compacte `#RGB` dans les valeurs source de
`fill` et `stroke`. Le plugin normalise cette notation vers `#RRGGBB` avant
d’émettre le JSON `svg_primitive_spec`; le contrat natif et son sérialiseur ne
changent pas.

Cette grille consigne une revue statique seulement. Le parsing des couleurs,
la conversion sRGB et la composition avec le synthétiseur restent
**`DEFERRED_USER`**. Aucun test automatisé n’est ajouté ou lancé. Aucun build,
install, import OWOW, CLI, runtime, handler, plugin, conversion ou rendu SVG
n’est exécuté pendant le développement. `git diff --check` et les revues
statiques sont les seules validations de ce jalon.

## Valeurs de couleur admises

| Valeur source dans `fill`/`stroke` | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Mots du profil existant | `none`, `black`, `white`, `red`, `green`, `blue` et `transparent` gardent leur représentation et leur sens déclarés. | `DEFERRED_USER` |
| Hexadécimal compact `#RGB` | Chaque chiffre de composante est répété une fois pour produire six chiffres : `#fb0` devient `#ffbb00`; `#AbC` devient `#AAbbCC`. | `DEFERRED_USER` |
| Hexadécimal complet `#RRGGBB` | Est accepté inchangé, avec la même graphie et la même casse qu’avant J38. | `DEFERRED_USER` |
| Sortie JSON | `fill` et `stroke` hexadécimaux émis ont toujours exactement la forme `#RRGGBB`; aucun code raccourci ne parvient au contrat `svg_primitive_spec`. | `DEFERRED_USER` |
| Espace colorimétrique | Les valeurs hexadécimales représentent des couleurs sRGB opaques; J38 n’introduit aucun canal alpha. | `DEFERRED_USER` |

La notation compacte est permise uniquement pour les peintures simples
directes des formes admises. L’ordre des formes, les valeurs absentes, les
valeurs par défaut et les règles de styles existantes ne changent pas.

## Refus et limites

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Formes avec alpha | `#RGBA`, `#RRGGBBAA` et toute autre longueur hexadécimale que 3 ou 6 chiffres sont refusées. | `DEFERRED_USER` |
| Fonction couleur | `rgb()`, `rgba()`, `hsl()` et les fonctions CSS restent refusées. | `DEFERRED_USER` |
| Couleurs système ou noms hors profil | Les couleurs système, `currentColor` et tout mot non déclaré restent refusés. | `DEFERRED_USER` |
| Lexèmes mal formés | Rejeter les caractères non hexadécimaux, le `#` sans exactement 3 ou 6 chiffres, les espaces internes ou les suffixes additionnels. | `DEFERRED_USER` |
| Attributs/style | Aucun élargissement de `style`, `class`, de l’héritage CSS ou des attributs de présentation admis. | `DEFERRED_USER` |
| Autres limites | Les caps d’entrée/sortie, formes, points, chemins, courbes, arcs, coordonnées et règles de viewport J26–J37 restent inchangés. | `DEFERRED_USER` |

Une couleur invalide refuse l’analyse entière et ne produit pas d’artefact
JSON partiel.

## Compatibilité du contrat aval et régressions

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Contrat `svg_primitive_spec` | Le JSON ne contient pour les peintures hexadécimales que la forme six chiffres déjà acceptée par le validateur et le sérialiseur natifs. | `DEFERRED_USER` |
| Sérialiseur natif | `src/owow/adapters/native_text.py` et son contrat ne nécessitent aucune modification pour J38. | `DEFERRED_USER` |
| Entrées historiques | Les mots de couleur et valeurs `#RRGGBB` précédemment admis conservent leurs sorties exactes; seuls les nouveaux lexèmes `#RGB` sont normalisés. | `DEFERRED_USER` |
| Tous les autres attributs | Géométrie, `stroke-width`, `opacity`, mapping `viewBox`, sous-chemins et ordre documentaire ne changent pas. | `DEFERRED_USER` |

La revue statique doit confirmer l’accord entre le handler, le manifeste,
le README, le guide SVG et cette grille sur la grammaire des couleurs, la
normalisation des trois chiffres, les refus et la sortie aval six chiffres.

| Revue statique attendue | Validation comportementale |
| --- | --- |
| `#RGB` est normalisé avant sérialisation JSON, tandis que `#RRGGBB` existant reste byte-for-byte inchangé. | `DEFERRED_USER` |
| Le résultat normalisé satisfait toujours le validateur natif six chiffres sans modifier le contrat ou le sérialiseur. | `DEFERRED_USER` |
| Les formes alpha, fonctionnelles, système et mal formées restent explicitement hors profil. | `DEFERRED_USER` |
| Aucune dépendance ni interprétation colorimétrique additionnelle n’est introduite. | `DEFERRED_USER` |

La référence normative est [W3C SVG2 — types de couleur](https://www.w3.org/TR/SVG2/types.html), qui définit l’expansion de `#rgb` par répétition de chacun des chiffres. [`svgelements`](https://github.com/meerk40t/svgelements), publié sous licence MIT, sert de comparaison conceptuelle pour les syntaxes `#rgb` et `#rrggbb`; aucun code, texte, asset ou dépendance n’est repris. La revue BrowserOS est sans objet : J38 ne modifie pas une interface utilisateur.

Les conversions SVG et la composition avec le synthétiseur natif restent
**`DEFERRED_USER`** jusqu’à l’achèvement du développement et une demande
ultérieure.
