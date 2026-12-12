# Grille d’acceptation — Jalon 41 : opacité SVG en pourcentage borné

## Portée et statut

J41 étend le profil du plugin `scene2d.analyze.svg-to-primitives` pour
`opacity`. Les nombres unitless gardent exactement leur chemin de parsing
historique. Les pourcentages constituent une extension du profil alignée sur
`opacity-value` de CSS Color 4; J41 ne prétend pas décrire à lui seul toute la
sémantique historique de SVG 1.1 ou SVG 2. Les pourcentages admis sont
strictement bornés à 0–100 %, sans clamp automatique, et sont normalisés vers
un nombre de sortie compris entre 0 et 1.

Cette grille consigne une revue statique seulement. Le parsing et la conversion
SVG restent **`DEFERRED_USER`**. Aucun test automatisé n’est ajouté ou lancé.
Aucun build, install, import OWOW, CLI, runtime, handler, plugin, conversion ou
rendu SVG n’est exécuté pendant le développement, conformément au cahier des
charges. Seules la lecture statique, la lecture JSON du manifeste et
`git diff --check` sont autorisées pour cette grille.

## Valeurs et normalisation

| Valeur source `opacity` | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Valeur absente | Aucune clé `opacity` supplémentaire n’est produite; le comportement historique reste inchangé. | `DEFERRED_USER` |
| Nombre unitless historique | Réutiliser exactement le parseur numérique et le contrôle de plage `[0,1]` antérieurs, y compris les formes décimales/exponentielles et signes déjà admis. La valeur de sortie reste identique. | `DEFERRED_USER` |
| `0%` | Accepter et normaliser vers le nombre `0.0`. | `DEFERRED_USER` |
| `100%` | Accepter et normaliser vers le nombre `1.0`. | `DEFERRED_USER` |
| Pourcentage intermédiaire | Diviser la valeur source par 100: `25%` devient `0.25`, `.5%` devient `0.005` et `1e2%` devient `1.0`. | `DEFERRED_USER` |
| Lexème en pourcentage | Le nombre doit être complet, ASCII, à mantisse décimale non signée, avec exposant facultatif dont le signe interne est permis, puis `%` immédiatement accolé. Aucun espace initial, final ou interne n’est admis. | `DEFERRED_USER` |
| Sous-chemin unique | Une opacité pourcentage admise est normalisée comme celle des autres formes; l’ordre et la géométrie des sorties restent inchangés. | `DEFERRED_USER` |

## Refus et garde-fous réutilisant la valeur normalisée

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Pourcentage négatif ou signé | Refuser les signes unaires `-` et `+` devant la mantisse; aucun signe unaire n’est admis dans la forme pourcentage. Les signes d’exposant restent possibles. | `DEFERRED_USER` |
| Pourcentage supérieur à 100 | Refuser, par exemple `100.01%` et `101%`; ne pas écrêter la valeur à 100 %. | `DEFERRED_USER` |
| Valeur invalide ou hors plage | Refuser une opacité unitless hors de `[0,1]` et toute syntaxe `%` incomplète, répétée, résiduelle ou étrangère au profil. | `DEFERRED_USER` |
| Valeur non finie ou dépassement | Refuser les nombres dont la conversion produit une valeur non finie ou supérieure aux limites numériques déjà déclarées. | `DEFERRED_USER` |
| Sous-débordement | Refuser un token mathématiquement non nul qui devient `0.0` en binary64, soit lors de la lecture du nombre, soit après division du pourcentage par 100. La valeur exacte zéro reste admise. | `DEFERRED_USER` |
| Stroke sous `preserveAspectRatio="none"` anisotrope | Le précontrôle de visibilité et la normalisation doivent partager le même parsing. `stroke` visible avec `opacity="0%"` n’est pas visible; avec une valeur non nulle admise, le refus J34 des traits visibles reste en vigueur. `stroke-width` explicite reste refusé. | `DEFERRED_USER` |
| Path à plusieurs sous-chemins | Le garde J37 consomme la valeur normalisée: `opacity="100%"` est équivalente à 1 et admise avec `fill="none"` explicite; toute valeur normalisée différente de 1 est refusée. L’absence d’opacité garde son comportement historique. | `DEFERRED_USER` |
| Atomicité | Toute valeur invalide refuse l’analyse entière; aucun artefact JSON partiel n’est émis. | `DEFERRED_USER` |

## Contrat et régressions

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Sortie native | Les pourcentages sont émis comme des nombres JSON normalisés en `[0,1]`; aucun suffixe `%` n’atteint `svg_primitive_spec`. | `DEFERRED_USER` |
| Compatibilité | Les valeurs unitless valides conservent leurs sorties historiques; le parseur partagé ne modifie ni les couleurs, longueurs, formes, paths, budgets ni transformations J33–J40. | `DEFERRED_USER` |
| Contrôles J34/J37 | Le précontrôle du trait anisotrope et le contrôle multi-sous-chemins s’appuient sur le résultat du même parseur, notamment pour `0%` et `100%`. | `DEFERRED_USER` |
| Alignement documentaire | Handler, manifeste, README, guide SVG et présente grille décrivent les mêmes formes lexicales, bornes, normalisation et refus, sans annoncer une compatibilité SVG complète. | `DEFERRED_USER` |
| Dépendances et interface | Aucune dépendance, interface utilisateur, règle de styles CSS, héritage ou prise en charge d’opacité de groupe n’est ajoutée. | `DEFERRED_USER` |

La revue statique doit comparer le parseur, le manifeste, le README, le guide
SVG et cette grille; vérifier que le chemin unitless reste inchangé; puis
confirmer que les valeurs normalisées sont partagées par les contrôles J34 et
J37. Les validations comportementales et conversions SVG restent
**`DEFERRED_USER`** jusqu’à l’achèvement du développement et une demande
ultérieure.

Référence de l’extension : [W3C CSS Color 4](https://www.w3.org/TR/2026/CRD-css-color-4-20261204/),
qui définit `opacity-value` comme un nombre ou un pourcentage et associe 0–100 %
à 0–1. SVG 2 renvoie encore aux règles de couleur CSS 3; cette grille présente
donc les pourcentages comme une extension du profil local alignée sur CSS
Color 4, et non comme une affirmation sur l’ensemble de la sémantique SVG.
La revue BrowserOS est sans objet : J41 ne modifie pas une interface
utilisateur.
