# Grille d’acceptation — Jalon 43 : héritage limité de groupes SVG

## Portée et statut

J43 étend l’analyse SVG primitive pour aplatir un `<g>` directement sous
`<svg>`. Un groupe peut transmettre uniquement `fill`, `stroke` et
`stroke-width` à ses primitives enfants. Un attribut de présentation écrit sur
la primitive remplace la valeur héritée correspondante. Le JSON natif ne
contient pas de groupe; il conserve les primitives dans l’ordre documentaire.

Cette grille consigne une revue statique seulement. Le comportement demeure
**`DEFERRED_USER`**. Aucun test automatisé n’est ajouté ou lancé. Aucun build,
install, import OWOW, CLI, runtime, handler, plugin, conversion ou rendu SVG
n’est exécuté pendant le développement, conformément au cahier des charges.
Seules la lecture statique, la lecture JSON du manifeste et `git diff --check`
sont autorisées.

## Structure admise

| Source SVG | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Racine | La racine demeure un `svg` sans namespace ou dans le namespace SVG exact; ses dimensions et attributs de viewport suivent le contrat antérieur. | `DEFERRED_USER` |
| Primitives directes | Les formes déjà admises directement sous `svg` gardent leur normalisation et leur sortie existantes. | `DEFERRED_USER` |
| Emplacement du groupe | Un `g` est admis uniquement comme enfant direct de la racine `svg`. | `DEFERRED_USER` |
| Enfants du groupe | Un groupe contient au moins une primitive directe parmi `rect`, `circle`, `ellipse`, `line`, `polygon`, `polyline` et `path`. | `DEFERRED_USER` |
| Groupe sans attribut héritable | Un groupe peut omettre `fill`, `stroke` et `stroke-width`; ses primitives gardent les valeurs/règles antérieures. | `DEFERRED_USER` |
| Attributs du groupe | Le groupe n’accepte que `fill`, `stroke` et `stroke-width`. Leurs valeurs utilisent les mêmes parsers, unités et bornes que sur les primitives. | `DEFERRED_USER` |
| Héritage | Une valeur de groupe omise par la primitive est transmise à celle-ci. Une valeur explicitement présente sur la primitive prévaut pour ce même attribut. Les propriétés d’autres catégories ne sont pas héritées par ce profil. | `DEFERRED_USER` |
| Peintures | `fill`/`stroke` hérités suivent les règles actuelles, dont `none`, les peintures simples et les couleurs J38–J42; aucune graphie source héritée n’atteint l’IR si le normaliseur doit la convertir. | `DEFERRED_USER` |
| Largeur de trait | `stroke-width` hérité suit les règles unitless/longueurs absolues déjà admises, demeure strictement positif et passe dans les gardes J34. | `DEFERRED_USER` |
| Priorité feuille | Si groupe et primitive définissent `fill`, `stroke` ou `stroke-width`, la valeur de la primitive remplace celle du groupe, avant validation et normalisation. | `DEFERRED_USER` |
| Aplatissement | Les primitives du groupe apparaissent à la position du groupe et dans l’ordre de ses enfants. Un path peut encore produire les primitives de ses sous-chemins dans l’ordre source. Le groupe lui-même n’est pas émis. | `DEFERRED_USER` |
| Ordre entre formes | Les enfants d’un groupe aplati restent entre les formes qui précèdent et suivent ce groupe dans `svg`. Les formes directes et groupées partagent les mêmes budgets globaux. | `DEFERRED_USER` |

## Garde-fous sémantiques conservés

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| `fill="none"` hérité | Le `fill=none` explicite d’un groupe devient la valeur effective d’une primitive path enfant. Il peut donc satisfaire le garde J37 des paths à plusieurs sous-chemins, sauf si la primitive remplace `fill` par une autre valeur. | `DEFERRED_USER` |
| Path composé avec autre fill | Un path enfant à plusieurs sous-chemins est refusé si son fill effectif n’est pas `none`; le flattening ne doit pas transformer un remplissage composé en contours remplis séparément. | `DEFERRED_USER` |
| Trait hérité visible | `stroke` hérité est résolu avant le précontrôle J34. Sous `preserveAspectRatio="none"` anisotrope, un trait visible reste refusé; une primitive qui remplace l’héritage par `stroke="none"` n’a pas de trait visible. | `DEFERRED_USER` |
| Largeur héritée en anisotropie | Un `stroke-width` fourni par le groupe est explicite pour les enfants et demeure refusé sous anisotropie J34 selon le profil existant, même si sa valeur est remplacée sur la feuille par une largeur explicite. | `DEFERRED_USER` |
| Opacité de la primitive | Une `opacity` portée par une primitive conserve le profil J41 et est évaluée par les gardes J34/J37 après normalisation. Elle n’est pas héritée depuis le groupe. | `DEFERRED_USER` |
| Couleurs de primitive | Les syntaxes J38–J42, y compris les canaux `rgb()` bornés en pourcentage J42, gardent leurs sorties et refus existants, qu’elles soient écrites sur le groupe ou sur la primitive. | `DEFERRED_USER` |
| Atomicité | Une primitive ou un attribut invalide refuse l’analyse SVG entière; aucun artefact partiel et aucun JSON contenant seulement le préfixe déjà parcouru n’est émis. | `DEFERRED_USER` |

## Refus et budgets

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Groupe imbriqué | Refuser un `g` dans un autre `g`, un groupe dans une primitive ou toute profondeur de contenu non explicitement admise. | `DEFERRED_USER` |
| Enfant/structure inconnus | Refuser les enfants autres que les primitives listées, les primitives imbriquées, les groupes vides et les autres éléments/conteneurs. | `DEFERRED_USER` |
| Opacité de groupe | Refuser `opacity` sur `<g>`, même `1` ou `100%`; l’opacité de groupe s’applique au résultat composite et n’équivaut pas à l’opacité indépendante de chaque enfant. | `DEFERRED_USER` |
| Transformation et CSS | Refuser `transform`, `style`, `class`, les feuilles/style CSS et les références. Ne pas redistribuer une transformation ou une opacité du groupe aux enfants. | `DEFERRED_USER` |
| Attributs inconnus | Refuser `id`, `href`, `fill-rule`, attributs de trait non listés et toute autre propriété non déclarée par le profil. | `DEFERRED_USER` |
| Namespaces | Refuser un namespace d’élément différent du namespace résolu de la racine, un namespace étranger, ou tout attribut XML namespacé. | `DEFERRED_USER` |
| Texte et tails | Accepter seulement les nœuds texte/tails constitués d’espaces XML. Refuser tout texte significatif dans la racine, un groupe ou une primitive. Les commentaires XML restent admis puis écartés comme avant. | `DEFERRED_USER` |
| Valeurs invalides héritées | Refuser une peinture ou largeur de groupe hors du profil, même si elle devrait être héritée par une feuille; appliquer les validateurs existants avant émission. | `DEFERRED_USER` |
| Formes source | Au plus 1000 primitives feuilles source au total, qu’elles soient directes ou dans des groupes. | `DEFERRED_USER` |
| Groupes source | Au plus 1000 groupes source; le budget des groupes est distinct de celui des primitives feuilles. | `DEFERRED_USER` |
| Nœuds XML | Au plus 2001 éléments XML au total, racine comprise: racine + au plus 1000 groupes + au plus 1000 primitives feuilles. | `DEFERRED_USER` |
| Sorties | Au plus 1000 primitives JSON après expansion des sous-chemins; les groupes ne produisent pas d’élément dans l’IR. | `DEFERRED_USER` |
| Points et paths | Conserver les budgets agrégés actuels: 10000 paires de points; 10000 lettres de commande path, 10000 instances de commandes/segments source et 10000 segments aplatis; au plus 256 segments par courbe Bézier/arc et profondeur de subdivision Bézier 16. Les limites s’appliquent globalement à tout le document. | `DEFERRED_USER` |
| Taille et géométrie | Conserver l’entrée et la sortie bornées à 8 MiB, la profondeur XML maximale 16, les valeurs absolues ≤1000000 et les tolérances de courbe/arc à 0,25 unité selon les contrats antérieurs. | `DEFERRED_USER` |

## Compatibilité et revue statique

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| SVG sans groupe | L’ajout du dispatch par `<g>` ne change ni l’ordre, ni les valeurs normalisées, ni la structure/graphie de sortie des SVG auparavant admis sans groupe. La limite existante de 1000 feuilles, de 1000 sorties et les autres quotas restent en vigueur. | `DEFERRED_USER` |
| Groupes sans contenu transmis | Les primitives d’un groupe sans `fill`, `stroke` ou `stroke-width` suivent exactement les mêmes valeurs par défaut et la même normalisation que si elles étaient directement sous `svg`. | `DEFERRED_USER` |
| Contrats antérieurs | Les contraintes de viewBox J33–J34, unités J35–J36, paths J37, couleurs J38–J40, opacité J41 et RGB J42 restent appliquées après résolution des valeurs héritées. | `DEFERRED_USER` |
| Alignement documentaire | Le handler, le manifeste, le README, le guide SVG et cette grille décrivent les mêmes positions de groupe, attributs hérités, ordre, refus et budgets XML/source/sortie. | `DEFERRED_USER` |
| Dépendances | Aucune dépendance ni grammaire de style/CSS n’est ajoutée. Aucune autre propriété héritée n’est introduite. | `DEFERRED_USER` |

La revue statique compare le parseur, le manifeste, le README, le guide SVG et
cette grille. Elle vérifie que seules les valeurs `fill`, `stroke` et
`stroke-width` sont résolues, que les valeurs de feuille les remplacent, que
les gardes existants reçoivent les attributs effectifs, et que les groupes
n’introduisent aucun effet composite ou transformation. La validation
comportementale reste **`DEFERRED_USER`** jusqu’à l’achèvement du développement
et une demande ultérieure.

Références : [W3C SVG 2 — propriétés de remplissage et de trait](https://www.w3.org/TR/SVG/single-page.html#painting-filling-stroking) définit notamment `fill`, `stroke` et `stroke-width` comme hérités; la propriété `opacity` est appliquée au résultat d’un groupe. [`svgelements`](https://github.com/meerk40t/svgelements) (MIT) sert de comparaison conceptuelle pour les groupes et valeurs héritées. Aucune dépendance, aucun code ni asset n’est repris. La revue BrowserOS est sans objet : J43 ne modifie pas une interface utilisateur.
