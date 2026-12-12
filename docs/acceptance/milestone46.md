# Grille d’acceptation — Jalon 46 : style inline SVG borné

## Portée et statut

J46 ajoute l’attribut SVG `style` comme bloc limité de déclarations inline
pour les primitives prises en charge et les groupes `<g>`. Il réutilise les
parseurs existants des peintures, de `stroke-width` et de `opacity`; il ne met
pas en œuvre la cascade CSS générale.

Cette grille décrit des critères à confirmer par revue statique. Toute
validation comportementale reste **`DEFERRED_USER`** jusqu’à l’achèvement du
framework et une demande ultérieure. Le cahier des charges interdit avant cette
phase les tests, builds, imports et toute exécution du projet, du plugin ou du
handler. Aucune conversion SVG ou aucun rendu n’est lancé. Les seules
vérifications permises sont la revue statique, la lecture JSON et
`git diff --check`.

## Grammaire et plafonds

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Emplacement | Accepter `style` uniquement sur une primitive SVG prise en charge ou un groupe `<g>` dans le profil documenté. | `DEFERRED_USER` |
| Taille | Refuser un attribut `style` de plus de 4096 caractères. | `DEFERRED_USER` |
| Nombre de déclarations | Accepter au plus 8 déclarations non vides. Un unique point-virgule final est permis; un bloc vide ou fait d’espaces CSS est sans effet. | `DEFERRED_USER` |
| Séparateurs | Séparer les déclarations par `;`, chaque déclaration par exactement un `:`. Rogner les espaces CSS ASCII SP, TAB, CR, LF et FF autour du nom et de la valeur. | `DEFERRED_USER` |
| Noms de propriété | Accepter seulement `fill`, `stroke`, `stroke-width` et `opacity` sur les primitives. Les noms sont ASCII et insensibles à la casse ASCII. | `DEFERRED_USER` |
| Valeurs | Chaque valeur doit être non vide et respecter exactement le parseur existant de la propriété correspondante. | `DEFERRED_USER` |
| Répétitions | Une propriété peut être déclarée plusieurs fois; chaque déclaration doit être valide, et la dernière déclaration valide de cette propriété détermine sa valeur. | `DEFERRED_USER` |
| Dépendances | Aucune dépendance ni interpréteur CSS générique n’est ajouté. | `DEFERRED_USER` |

## Cascade, groupes et sortie

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Primitive | Résoudre dans l’ordre les valeurs héritées du groupe parent, les attributs de présentation de la primitive, puis les déclarations de son style inline. Le style inline remplace donc l’attribut de présentation portant le même nom. | `DEFERRED_USER` |
| Groupe | Sur `<g>`, autoriser dans `style` seulement `fill`, `stroke` et `stroke-width`. Les déclarations du groupe remplacent ses attributs de présentation; le groupe ainsi résolu remplace les valeurs héritées de ses ancêtres. | `DEFERRED_USER` |
| Héritage | Transmettre récursivement aux groupes descendants et aux feuilles uniquement `fill`, `stroke` et `stroke-width`. Ne pas hériter `opacity`. | `DEFERRED_USER` |
| Opacité | `opacity` inline de primitive suit le profil existant (nombre historique ou pourcentage borné), mais est refusée dans le style d’un groupe puisqu’une opacité de groupe compose le rendu du groupe entier. | `DEFERRED_USER` |
| Ordre | Aplatir les groupes en profondeur d’abord et conserver l’ordre documentaire des primitives émises et des sous-chemins. | `DEFERRED_USER` |
| Valeurs propagées | Passer les attributs effectifs aux normaliseurs géométriques existants; ne pas émettre `style` dans le JSON. | `DEFERRED_USER` |
| Style absent | Les SVG admis sans attribut `style` gardent leur normalisation et leur sortie existantes. | `DEFERRED_USER` |

## Rejets obligatoires

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Propriété hors liste | Refuser propriété inconnue, custom property, nom mal formé ou non ASCII; refuser aussi `opacity` dans un style de groupe. | `DEFERRED_USER` |
| Priorité CSS | Refuser `!important` et tout point d’exclamation dans une valeur. | `DEFERRED_USER` |
| Syntaxe CSS générale | Refuser échappements avec antislash, commentaires CSS, règles/feuilles de style, sélecteurs, fonctions et références non admis par les parseurs existants. | `DEFERRED_USER` |
| Syntaxe de déclaration | Refuser déclaration vide au milieu du bloc, plusieurs `:` dans une déclaration, absence de `:`, valeur ou nom vide et plus de 8 déclarations. | `DEFERRED_USER` |
| Attributs alternatifs | Refuser `class` et les attributs namespacés; ne pas interpréter les styles de classe ni de feuille CSS. | `DEFERRED_USER` |
| Valeurs | Refuser les formes de peinture, longueurs ou opacités que le parseur de propriété correspondant refuse déjà; aucune valeur invalidée n’est ignorée au profit d’une déclaration répétée plus tard. | `DEFERRED_USER` |
| Emplacement non prévu | Refuser `style` sur la racine ou tout élément hors des primitives et groupes admis. | `DEFERRED_USER` |
| Aucun résultat partiel | Toute déclaration invalide fait échouer l’analyse entière; aucune forme n’est silencieusement omise ou publiée partiellement. | `DEFERRED_USER` |

Les commentaires XML restent distincts des commentaires CSS : selon le profil
existant, les commentaires XML peuvent être écartés; `/* ... */` dans la valeur
de `style` est refusé.

## Compatibilité des profils antérieurs

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Peintures | `fill`/`stroke` inline passent par les parseurs déjà utilisés pour les attributs de présentation, y compris les syntaxes `rgb()` et `hsl()` bornées et les mots-clés/couleurs pris en charge. | `DEFERRED_USER` |
| `stroke-width` | Continuer à appliquer le profil existant de longueur positive et les limites numériques. | `DEFERRED_USER` |
| `opacity` de primitive | Conserver le nombre unitaire historique et la forme en pourcentage bornée, sans clamp; les sous-débordements et tokens hors profil sont refusés. | `DEFERRED_USER` |
| J34 — mapping anisotrope | La résolution du style ne contourne pas le refus d’un trait visible ni d’un `stroke-width` explicite sous `preserveAspectRatio="none"` anisotrope; la visibilité prend en compte l’opacité effective. | `DEFERRED_USER` |
| J37 — sous-chemins multiples | Pour un path multi-sous-chemins, le `fill` effectif doit rester explicitement `none` sur le path ou hérité d’un groupe; `opacity` doit être absente ou se normaliser exactement à 1. | `DEFERRED_USER` |
| J41/J42/J45 — opacité et couleurs | Les propriétés inline gardent les conversions et refus numériques/couleurs antérieurs, notamment les bornes, la casse ASCII, l’arithmétique exacte HSL/RGB en pourcentage et le refus sans clamp. | `DEFERRED_USER` |
| J43/J44 — groupes | Conserver les limites d’éléments et la profondeur XML; les groupes imbriqués ne reçoivent que les propriétés héritables et ne permettent ni opacité ni transform de groupe. | `DEFERRED_USER` |
| Budgets | Préserver les plafonds existants d’entrée/sortie, groupes, primitives, profondeur, points, commandes/segments de chemin et nœuds XML. | `DEFERRED_USER` |

## Revue statique et alignement

La revue compare le parseur du handler, le manifeste JSON, le README, le guide
`svg-primitive-bridge.md` et cette grille. Elle vérifie les emplacements et
budgets `style`, les propriétés permises selon le type d’élément, l’ordre de
cascade, l’héritage des trois propriétés, la validation par les parseurs
existants, les refus de syntaxe CSS générale et la préservation des gardes
antérieures. Le manifeste doit rester du JSON valide et ne déclarer aucune
dépendance nouvelle.

Aucun test automatisé n’est ajouté ou lancé. Aucun build, import, exécution de
projet/plugin/handler, conversion ou rendu n’est effectué. Les résultats
comportementaux demeurent **`DEFERRED_USER`** jusqu’à l’achèvement du
framework et une demande ultérieure.
