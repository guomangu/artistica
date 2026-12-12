# Grille d’acceptation — Jalon 44 : groupes SVG imbriqués

## Portée et statut

J44 étend l’aplatissement de J43 aux groupes `<g>` imbriqués. Le parseur
résout récursivement `fill`, `stroke` et `stroke-width`, puis émet uniquement
les primitives dans l’ordre préordre du document. Les attributs explicites
d’un groupe remplacent ceux hérités de ses ancêtres; les attributs de la
primitive remplacent enfin ceux des groupes.

Cette grille consigne une revue statique seulement. Le comportement demeure
**`DEFERRED_USER`**. Aucun test automatisé n’est ajouté ou lancé. Aucun build,
install, import OWOW, CLI, runtime, handler, plugin, conversion ou rendu SVG
n’est exécuté pendant le développement, conformément au cahier des charges.
Seules la lecture statique, la lecture JSON du manifeste et `git diff --check`
sont autorisées.

## Structure et ordre

| Source SVG | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Racine | La racine reste un `svg` sans namespace ou dans le namespace SVG exact; ses dimensions et attributs de viewport conservent les règles précédentes. | `DEFERRED_USER` |
| Enfants de `svg` | Sous la racine, accepter les primitives déjà admises ou des groupes `<g>`. Aucun autre élément enfant n’est admis. | `DEFERRED_USER` |
| Contenu des groupes | Un groupe non vide peut contenir des groupes `<g>` autorisés ou les primitives déjà admises (`rect`, `circle`, `ellipse`, `line`, `polygon`, `polyline`, `path`), sans autres éléments. | `DEFERRED_USER` |
| Groupe vide | Refuser un groupe sans enfant, y compris à l’intérieur d’un autre groupe. | `DEFERRED_USER` |
| Profondeur imbriquée | Le plafond porte sur toute la profondeur XML, racine comprise: profondeur 16 acceptée lorsque le dernier nœud est une primitive; un élément au niveau 17 est refusé. | `DEFERRED_USER` |
| Aplatissement préordre | Le groupe n’est pas émis dans l’IR. Émettre chaque primitive à sa position documentaire, en parcourant les enfants de chaque groupe de gauche à droite et récursivement. Un path peut encore produire les primitives de ses sous-chemins dans l’ordre source. | `DEFERRED_USER` |
| Formes directes et groupées | Les formes directement sous `svg` et celles des groupes partagent les mêmes plafonds globaux, gardes géométriques et budgets de path/points. | `DEFERRED_USER` |

## Héritage à chaque niveau

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Propriétés héritables | Seuls `fill`, `stroke` et `stroke-width` sont résolus depuis les ancêtres. Aucune autre propriété n’est héritée par ce profil. | `DEFERRED_USER` |
| Remplacement par groupe enfant | Une valeur déclarée sur un groupe enfant remplace la valeur correspondante de son groupe parent; les deux autres valeurs héritées continuent de descendre. | `DEFERRED_USER` |
| Remplacement par primitive | Un attribut explicite de la primitive remplace la même propriété reçue des groupes. Après cette résolution, les valeurs effectives passent par les parsers, normalisations et gardes existants. | `DEFERRED_USER` |
| Peintures | `fill`/`stroke` résolus suivent les règles actuelles, y compris `none`, noms, hexadécimal et `rgb()` borné J38–J42. Aucune peinture hors profil n’est introduite par l’héritage. | `DEFERRED_USER` |
| Largeur de trait | `stroke-width` résolu suit les règles unitless/longueurs absolues déjà admises et reste strictement positif. Les restrictions J34 s’appliquent à la valeur effective. | `DEFERRED_USER` |
| Fill nul hérité | Un `fill="none"` hérité d’un ancêtre compte comme fill effectif `none` pour le garde J37 des paths à plusieurs sous-chemins, si aucun groupe enfant ni la primitive ne le remplace. | `DEFERRED_USER` |
| Fill remplacé sur la feuille | Si la primitive d’un path multi-sous-chemins remplace le fill hérité `none` par une autre peinture, le garde J37 refuse l’analyse; le flattening ne doit pas transformer un remplissage composé en contours remplis séparément. | `DEFERRED_USER` |
| Trait anisotrope hérité | Résoudre `stroke` avant le garde J34. Sous `preserveAspectRatio="none"` anisotrope, un trait visible hérité reste refusé; une primitive qui remplace son stroke par `none` n’a pas de trait visible. | `DEFERRED_USER` |
| Opacité de primitive | `opacity` n’est pas héritée par les groupes. Une primitive peut conserver le profil J41 et ses gardes J34/J37 après normalisation. | `DEFERRED_USER` |
| Valeurs de couleur | Les couleurs héritées suivent les normalisations J38–J42, dont `rgb(r%,g%,b%)` borné. Les formats alpha et hors profil restent refusés. | `DEFERRED_USER` |

## Refus et budgets

| Cas | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Attributs de groupe | Chaque groupe n’accepte que `fill`, `stroke` et `stroke-width`; refuser notamment `opacity`, même `1` ou `100%`, ainsi que `transform`, `style`, `class`, `id`, `href`, `fill-rule` et toute autre propriété non déclarée. | `DEFERRED_USER` |
| Opacité de groupe | Ne jamais propager ou approximer l’opacité de groupe par l’opacité de ses enfants: elle compose le rendu du groupe comme un tout. | `DEFERRED_USER` |
| Transformations | Refuser toute transformation de groupe; ne pas redistribuer ou convertir une transformation vers chaque primitive. | `DEFERRED_USER` |
| Enfants inconnus | Refuser `defs`, `use`, `a`, `switch`, éléments de texte, groupes étrangers au namespace, et tout élément descendant autre que `g` ou les primitives admises. | `DEFERRED_USER` |
| Namespaces et attributs namespacés | Conserver le namespace cohérent avec la racine; refuser les namespaces étrangers/mélangés et tout attribut XML namespacé sur un groupe ou une primitive. | `DEFERRED_USER` |
| Texte et références | Refuser tout texte non blanc dans la racine, les groupes ou les primitives; seuls les espaces XML de formatage sont permis. Les commentaires XML restent admis puis écartés. Les déclarations/externalités, références et instructions de traitement restent refusées selon le contrat existant. | `DEFERRED_USER` |
| Valeur héritée invalide | Refuser une peinture ou une largeur de groupe hors profil même si une primitive descendante la remplace; le groupe ne peut pas porter une valeur source invalide. | `DEFERRED_USER` |
| Groupes source | Accepter au plus 1000 groupes au total; refuser le 1001e. | `DEFERRED_USER` |
| Primitives feuilles source | Accepter au plus 1000 primitives feuilles au total, directes ou imbriquées; refuser la 1001e. | `DEFERRED_USER` |
| Nœuds XML | Accepter au plus 2001 éléments XML au total, racine comprise: racine + 1000 groupes + 1000 feuilles; refuser un nœud excédentaire. | `DEFERRED_USER` |
| Profondeur XML | Conserver la profondeur physique maximale de 16 éléments, racine comprise; refuser un élément au niveau 17. | `DEFERRED_USER` |
| Primitives émises | Après expansion des sous-chemins, accepter au plus 1000 primitives JSON; refuser un document dépassant ce plafond, même si les primitives source sont dans les limites. | `DEFERRED_USER` |
| Budgets path/points | Conserver les budgets agrégés du document: 10000 paires de points; 10000 lettres de commande path; 10000 instances de commandes/segments source; 10000 segments aplatis; au plus 256 cordes par courbe Bézier/arc et profondeur 16 de subdivision Bézier. | `DEFERRED_USER` |
| Taille et valeurs | Conserver les entrées/sorties bornées à 8 MiB, les valeurs absolues ≤1000000, les bornes dérivées, les contrôles de finitude et les tolérances de courbe/arc des jalons précédents. | `DEFERRED_USER` |
| Erreurs XML | Refuser XML incomplet/mal formé, contenu après la racine et toute structure qui échoue au contrôle structurel; l’analyse entière échoue sans artefact partiel. | `DEFERRED_USER` |

## Compatibilité et revue statique

| Profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| SVG sans groupe | Les SVG admis avant J44 sans groupe gardent le même ordre, les mêmes valeurs normalisées et la même structure/graphie de sortie. Aucun héritage n’est ajouté en l’absence de groupe. | `DEFERRED_USER` |
| Profondeur un | Un `<g>` directement sous `svg` conserve exactement le profil J43. | `DEFERRED_USER` |
| Groupes imbriqués | Les niveaux imbriqués ne transmettent que les trois propriétés autorisées; le groupe courant remplace l’ancêtre et la primitive remplace enfin le groupe courant. | `DEFERRED_USER` |
| Contrats antérieurs | Les contraintes J34, J37, J41, J42 et J43 restent appliquées après résolution récursive. Les quotas restent globaux et n’augmentent pas avec l’imbrication. | `DEFERRED_USER` |
| Alignement documentaire | Handler, manifeste, README, guide SVG et cette grille décrivent les mêmes règles d’imbrication, priorités, sorties, refus et budgets. | `DEFERRED_USER` |
| Dépendances | Aucune dépendance ni interprétation générale de CSS/style n’est ajoutée. | `DEFERRED_USER` |

La revue statique compare le parseur, le manifeste, le README, le guide SVG et
cette grille. Elle vérifie la résolution récursive des trois propriétés, leur
ordre de priorité, l’application des garde-fous sur les valeurs effectives,
l’ordre préordre, les plafonds globaux et le maintien du chemin des SVG sans
groupe. La validation comportementale reste **`DEFERRED_USER`** jusqu’à
l’achèvement du développement et une demande ultérieure.

Références : [W3C SVG 2 — groupes imbriqués](https://www.w3.org/TR/SVG/single-page.html#Groups) et [`svgelements`](https://github.com/meerk40t/svgelements) (MIT), utilisés pour comparer le modèle de groupes et d’héritage; aucun code ni dépendance n’est repris.
