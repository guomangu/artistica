# Grille d’acceptation — Jalon 28

## Portée et statut

J28 ajoute le plugin facultatif `examples/plugins/pdf_vector_reference/` pour
projeter le `svg_primitive_spec` natif vers une page PDF 1.7 vectorielle
canonique, puis restituer cet IR uniquement depuis un PDF exact produit par le
même profil. Le trajet reste composable avec l’analyse SVG J26/J27 et le
synthétiseur SVG natif. Il n’introduit aucun changement au noyau.

Cette grille est documentaire et couvre une revue statique seulement. Toutes
les validations de comportement, d’interopérabilité, de rendu et de composition
du graphe restent **`DEFERRED_USER`**. Aucun test exécutable n’est ajouté ou
lancé. Aucun build, import OWOW, CLI, runtime, handler, plugin, écriture/lecture
PDF ou rendu n’est exécuté pendant le développement. `git diff --check` et les
revues statiques sont les seules validations prévues dans ce jalon.

## Contrats

| Opération | Entrée → sortie | Attendu statique | Validation comportementale |
| --- | --- | --- | --- |
| `scene2d.synthesize.primitives-to-pdf` | Un artefact `svg_primitive_spec`, `application/json`, format `json`, port `scene` → un nouvel artefact `document`, `application/pdf`, format `pdf-1.7-owow-vector-v1`, port `pdf` | Le handler valide l’IR avant d’émettre une page PDF canonique. Le résultat est déterministe, borné et sans effet de bord. | `DEFERRED_USER` |
| `scene2d.analyze.pdf-to-primitives` | Un artefact `document`, `application/pdf`, format `pdf-1.7-owow-vector-v1`, port `pdf` → un nouvel artefact `svg_primitive_spec`, `application/json`, format `json`, port `scene` | Le lecteur accepte seulement le profil canonique émis par le plugin, vérifie le marqueur et le payload, reconstruit les octets attendus et refuse toute différence. Ce n’est pas un lecteur PDF général. | `DEFERRED_USER` |

Les deux opérations sont optionnelles et n’acceptent aucun paramètre libre.
Le contrat aller-retour porte sur le sous-ensemble d’IR déclaré, pas sur les
octets d’un SVG ou d’un PDF arbitraire. Les sources humaines restent intactes;
chaque opération produit un nouvel artefact.

## Forme de l’IR et primitives

La racine JSON est exactement `{"width": nombre, "height": nombre,
"elements": [...]}`. Chaque forme contient seulement `type` et `attributes`;
les champs inconnus ou dupliqués, valeurs non finies et constructions hors
profil sont refusés. Les formes sont traitées dans l’ordre du tableau
`elements`.

| Primitive | Géométrie de l’IR | Projection PDF |
| --- | --- | --- |
| `rect` | `x`, `y`, `width`, `height` | Rectangle vectoriel; les coins arrondis sont refusés si `rx` ou `ry` est non nul. |
| `circle` | `cx`, `cy`, `r` | Contour construit avec quatre courbes cubiques de constante κ `0,5522847498307936`. |
| `ellipse` | `cx`, `cy`, `rx`, `ry` | Contour construit avec quatre courbes cubiques de constante κ `0,5522847498307936`. |
| `line` | `x1`, `y1`, `x2`, `y2` | Segment vectoriel. |
| `polyline` | `points` comme liste plate de paires `[x1,y1,...]` | Chemin ouvert qui relie les paires dans leur ordre. |
| `polygon` | `points` comme liste plate d’au moins trois paires | Chemin fermé qui relie les paires dans leur ordre. |

`width` et `height` sont strictement positifs. Les dimensions propres à
`rect`, `circle` et `ellipse` le sont également; `circle.r`, `ellipse.rx` et
`ellipse.ry` sont strictement positifs. Une `polyline` exige au moins deux
paires de points et un `polygon` au moins trois. La liste `points` doit rester
plate, paire et composée de nombres finis. `rx` et `ry`, s’ils sont fournis
pour `rect`, doivent être nuls. Les champs géométriques étrangers au type,
valeurs géométriques absentes et attributs de présentation inconnus sont
refusés.

Les `polyline` et `polygon` issus des paths J27 sont déjà des approximations
linéaires; le PDF ne restitue pas les commandes Bézier SVG. Les couleurs
admises pour `fill` et `stroke` sont `black`, `white`, `red`, `green`, `blue`,
`none` et `#RRGGBB`. `stroke-width` doit être positif, fini et borné. Le
profil est opaque: `opacity` est absent ou égal à `1`; `transparent` est
refusé. La revue statique doit confirmer que les valeurs par défaut et les
attributs conservés par le manifeste, le guide et le handler concordent avec
le contrat du synthétiseur natif.

## Page, coordonnées et fidélité

Une unité de l’IR correspond à un point PDF. La largeur et la hauteur de la
page reprennent `width` et `height`; aucune unité physique, résolution DPI ou
échelle d’impression n’est inférée. Chaque dimension est positive et ≤14 400
points. Les coordonnées SVG dont l’origine est en haut à gauche sont projetées
dans le repère PDF dont l’origine est en bas à gauche. L’ordre de superposition
des primitives reste inchangé.

Les cercles et ellipses sont approchés dans les opérateurs de dessin par quatre
cubiques. Le payload canonique permet au lecteur restreint de restituer les
paramètres d’origine, mais cette propriété ne garantit pas une égalité de
rendu entre moteurs PDF. Aucune police, annotation, image ou sémantique
documentaire n’est créée. Le plugin ne fait pas de rendu et ne promet ni
conformité PDF/A ou PDF/UA, ni conformité à un procédé d’impression industriel.

## Limites et refus

| Ressource/plafond | Maximum statique |
| --- | ---: |
| JSON d’entrée | 8 MiB |
| Fichier PDF complet en entrée ou en sortie | 8 MiB |
| Page | Une seule; largeur et hauteur positives ≤14 400 points |
| Objets PDF indirects | Exactement 5: catalogue, arborescence des pages, page, flux de contenu et informations du profil |
| Formes de l’IR | 1 000 |
| Paires `polygon`/`polyline` agrégées | 10 000 |
| Dimensions, coordonnées et valeurs géométriques | Finies et de valeur absolue ≤1 000 000, sauf maximum de taille de page ci-dessus |
| `stroke-width` | Positif, fini et ≤1 000 000 |

Le profil refuse explicitement les PDF arbitraires ou modifiés, pages multiples,
texte, images, gradients, motifs, transformations, masques, transparence,
opacité différente de 1, `transparent`, rectangles arrondis, couleurs hors
liste, formes/attributs/clefs inconnus et toute donnée excédant les plafonds.
Les contenus hors profil provoquent le refus complet; ils ne sont pas omis
silencieusement.

La validation inverse doit rester limitée au PDF canonique du plugin: contrôle
des marqueurs et du payload source `OWOWSourceHex` borné, reconstruction
déterministe, puis égalité exacte des octets. L’acceptation du seul marqueur sans validation de
structure ou d’égalité serait insuffisante. Le lecteur ne doit jamais
présenter cette voie comme une analyse générale des PDF.

Les caps sont vérifiés par le handler et ne constituent pas un confinement dur
de CPU/RSS ou une garantie de durée. Une erreur doit survenir avant la
publication d’une sortie partielle.

## Revue statique et validations différées

| Revue statique attendue | Validation comportementale |
| --- | --- |
| Manifestes et handlers utilisent les mêmes deux IDs, versions, formats, ports, cardinalités et entrypoint; le plugin est activé explicitement. | `DEFERRED_USER` |
| Le JSON est validé strictement avec les caps; seules les six primitives déclarées et leurs attributs supportés peuvent être émises. | `DEFERRED_USER` |
| Conversion Y, dimensions, ordre de superposition, couleurs, traits, chemins ouverts/fermés, sérialisation PDF et cinq objets sont cohérents avec le guide. | `DEFERRED_USER` |
| Le lecteur inverse vérifie le profil canonique complet et rejette PDF arbitraire, altéré ou mal formé avant la restitution JSON. | `DEFERRED_USER` |
| Les cercles/ellipses et pertes sont décrits comme une approximation; aucune affirmation PDF/A, PDF/UA, rendu identique ou fabrication/impression garantie n’apparaît. | `DEFERRED_USER` |
| Le plugin n’ajoute ni dépendance, ni subprocess, ni réseau, ni accès GPU; il est déterministe, sans effet de bord et écrit un nouvel artefact. | `DEFERRED_USER` |
| README, guide, manifeste et cette grille ont les mêmes opérations, caps, couleurs, refus et limites. | `DEFERRED_USER` |
| Les références servent à comparer les concepts/licences; aucun code, texte ou asset n’est repris. | `DEFERRED_USER` |

Les références de benchmark consultées sont
[PDF Association — ISO 32000-1 (PDF 1.7)](https://pdfa.org/resource/iso-32000-1)
et [pypdf](https://github.com/py-pdf/pypdf), bibliothèque PDF pur Python
sous licence BSD-3-Clause. Elles n’ajoutent aucune dépendance au projet; aucun
code ou texte n’est copié.

`git diff --check` et les revues statiques ne prouvent ni la validité PDF dans
des lecteurs indépendants, ni la géométrie effectivement affichée, ni la
composition exécutable du graphe. Ces validations restent
**`DEFERRED_USER`** jusqu’à la fin du développement et à une demande
ultérieure de l’utilisateur.
