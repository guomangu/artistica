# Grille d’acceptation — Jalon 17

## Portée et statut

Ce jalon ajoute le plugin facultatif `examples/plugins/stl_reference/` pour
convertir un profil strict de STL binaire vers le glTF embarqué J10 et revenir
vers un STL binaire canonique. Il fournit deux contrats distincts :
`scene3d.synthesize.binary-stl-to-gltf` et
`scene3d.analyze.embedded-gltf-to-binary-stl`. Le plugin ne fait ni rendu, ni
tranchage, ni interprétation d’unités, ni contrôle de fabricabilité.

**Toutes les validations fonctionnelles et de ressources restent
`DEFERRED_USER`.** Aucun fichier média n’est converti ou utilisé pendant ce
jalon. Aucun test automatisé n’est ajouté ou lancé; aucun build, installation,
import du package OWOW, CLI, runtime, handler, plugin, outil CAD/slicer,
téléchargement, modèle IA ou instance VastAI n’est utilisé. La revue est
statique; `git diff --check` est la seule vérification exécutable autorisée.

Revue statique intégrée : manifeste `956be92` (merge DB `f7946ed`), guide
`68a2efe` (merge frontend `7a91b82`) et handler `d80d867` (merge backend
`2496d21`). La revue recoupe IDs, directions, ports, limites, formats, règles
de perte et bindings. Elle ne marque aucun comportement comme passé et ne
valide pas les JSON Schemas.

## Contrats et formats attendus

| Contrat | Entrée → sortie | Attente statique |
| --- | --- | --- |
| `scene3d.synthesize.binary-stl-to-gltf` | `scene.mesh` / `model/stl` / `stl` → `scene.3d` / `model/gltf+json` / `gltf` | Analyse le profil STL binaire borné et crée une scène glTF autonome conforme à `embedded-triangle-mesh-v1` (J10). |
| `scene3d.analyze.embedded-gltf-to-binary-stl` | `scene.3d` / `model/gltf+json` / `gltf` → `scene.mesh` / `model/stl` / `stl` | Accepte le seul profil glTF embarqué J10 et écrit un STL binaire canonique. |

Les opérations restent distinctes et déclarent formats, cardinalités, plafonds,
pertes, prérequis, consentement plugin et approbation par opération. Les deux
formats ne sont annoncés comme disponibles que par les contrats de ce plugin;
un format absent d’adaptateur reste opaque. Le plugin repose sur la bibliothèque
standard, sans dépendance multimédia/3D, outil externe, réseau ou GPU. Tout cache
éventuellement déclaré doit rester subordonné aux règles de déterminisme,
fingerprint et versionnement du runtime; aucune équivalence par simple extension
de fichier ne suffit.

## Profil STL binaire strict

| Élément | Attente statique |
| --- | --- |
| Structure | En-tête opaque de 80 octets, compteur uint32 little-endian, puis exactement `N` records de 50 octets. La taille totale doit égaler `84 + 50 × N`. |
| Cardinalité et taille | `1 ≤ N ≤ 10 000`; taille maximale `500 084` octets. ASCII STL, compteurs nuls, fichiers tronqués, surdimensionnés ou de taille incohérente sont refusés. Après déduplication, la géométrie doit aussi avoir de 3 à 10 000 sommets distincts pour satisfaire J10. |
| Record | Les 12 composants float32 little-endian (normale de facette et trois sommets) doivent être finis. Le champ attribute byte count uint16 doit valoir zéro. |
| Coordonnées | Chaque coordonnée de sommet a une valeur absolue ≤ `1 000 000`. Les unités ne sont pas déclarées et aucune mise à l’échelle n’est inférée. |
| Extensions couleur/matériaux | En plus du `attribute byte count` nul, le profil OWOW refuse l’en-tête si, après comparaison ASCII insensible à la casse, il contient `COLOR=` ou `MATERIAL=`. C’est une règle conservatrice OWOW pour ne pas jeter silencieusement ces conventions, pas une citation littérale de la LOC. |
| Déduplication | Les triplets de coordonnées float32 ne sont fusionnés que si leurs 12 octets sont identiques; `+0` et `-0` restent distincts. La première occurrence est conservée et l’ordre ainsi que le winding des triangles sont préservés. Plus de 10 000 sommets distincts est refusé. |

Le nom ou l’extension ne suffit pas à reconnaître un STL. L’en-tête source
n’est pas réutilisé comme preuve de format ni exposé dans les résultats.

## Profil glTF et conversions

STL→glTF doit produire exactement le sous-ensemble J10 : JSON ≤8 Mio, buffer
base64 embarqué ≤4 Mio, une scène, un node, un mesh et une primitive
`TRIANGLES`, `POSITION` en float32 `VEC3`, indices uint16 `SCALAR`, au plus
10 000 sommets et 10 000 triangles. Le binding doit refuser URI externes,
`.glb`, extensions, buffers/accessors incohérents, valeurs non finies et
constructions hors profil. L’encodage des positions float32 et les indices
doivent correspondre à la géométrie décodée, sans inversion de winding.

glTF→STL doit appliquer les mêmes contrôles de profil et de coordonnées, et
produire au plus 500 084 octets. Le résultat est canonique : en-tête neuf,
attribute byte count nul, normales de facettes recalculées depuis les sommets
et le winding; une facette dégénérée reçoit une normale nulle. Il ne restitue
pas l’en-tête ou les normales du STL source.

## Pertes, limites et sécurité

Le passage par glTF/STL ne conserve pas les octets de conteneur. Sont perdus ou
non représentés : l’en-tête et ses champs non géométriques, les normales
fournies par le STL, les attributs ou métadonnées non pris en charge et toute
information d’unité. L’opération ne garantit ni maillage manifold/étanche, ni
absence de trous ou d’auto-intersections, ni aptitude à l’impression 3D. Une
géométrie admise ne garantit pas l’acceptation par un slicer ou une imprimante.

Le consentement explicite au fingerprint du plugin et l’approbation par
opération restent requis. Les transformations sont locales, sans effets de
bord, réseau, GPU ou coût externe déclaré. Le manifeste marque la synthèse STL
→ glTF déterministe et cacheable; il désactive le cache pour glTF → STL car la
normalisation mathématique peut dépendre de `libm` locale qui n’est pas incluse
dans l’empreinte déclarée. Les caps d’octets, de cardinalité et de valeurs ne
constituent pas une sandbox ni une garantie dure de CPU/RSS pour un processus
Python; les estimations de 128 MiB ne confinent pas sa mémoire réelle.

## Revue statique et validations différées

| Domaine | Preuve statique à recouper après intégration | Validation comportementale |
| --- | --- | --- |
| Manifeste et bindings | Le manifeste et `handlers()` exposent `scene3d.synthesize.binary-stl-to-gltf` en synthèse et `scene3d.analyze.embedded-gltf-to-binary-stl` en analyse. Les ports `stl`/`gltf`, media types, formats, cardinalités 1→1 et capacités concordent. Les deux contrats exigent l’approbation par opération; le plugin est opt-in par fingerprint. Aucun import d’un autre plugin n’apparaît dans les imports du handler. | `DEFERRED_USER` — découverte, planification, consentement, gates et composition. |
| Lecture et validation STL | `_read_limited` lit par blocs de 64 KiB avec dépassement détecté à `max+1`. `_parse_binary_stl` vérifie la structure et taille exacte `84+50*N`, `N` de 1 à 10 000, les douze floats finis, bornes de coordonnées, attribut nul et marqueurs header OWOW `COLOR=`/`MATERIAL=` insensibles à la casse. | `DEFERRED_USER` — fichiers valides/malformés, NaN/Inf, coordonnées hors limite, extensions/couleurs et frontières de taille. |
| STL→glTF et géométrie | `_parse_binary_stl` déduplique avec les 12 octets de chaque triplet et conserve ainsi la distinction `+0`/`-0`; indices suivent la première occurrence et les faces gardent ordre/winding. `_make_gltf` émet un seul buffer base64, les vues/accessors, une scène/node/mesh/primitive `TRIANGLES`, `float32 VEC3` et `uint16`; il refuse moins de 3 ou plus de 10 000 sommets, caps dépassés et sérialisation JSON >8 Mio. Le manifeste borne le buffer à 4 Mio. | `DEFERRED_USER` — comparaison géométrique, limites exactes, invariance des indices et winding, import dans consommateur glTF. |
| glTF→STL et normales | `_decode_embedded_mesh` refuse les clés/objets hors profil, buffers externes, clés JSON dupliquées, base64 non canonique, structures/scènes/accessors incohérents, valeurs non finies, indices invalides et coordonnées hors limites. `_write_binary_stl` construit un nouvel en-tête, écrit attribute count nul, normales issues du produit vectoriel et normale nulle pour les triangles dégénérés; taille exacte et plafond STL sont revérifiés. | `DEFERRED_USER` — lecture par un consommateur STL externe, cas dégénérés, fidélité des données et erreurs de buffer/accessor. |
| Staging, cache et ressources | Les deux handlers consomment un `AdapterInput` en lecture bornée et renvoient les sorties par chunks de 64 KiB. La sortie STL est ≤500 084 octets; le glTF est limité à 8 Mio et son buffer à 4 Mio. Contrats déclarent déterminisme et nouveaux artefacts; cache activé pour la synthèse, désactivé pour l’analyse à cause de `libm`. L’estimation mémoire 128 MiB est explicitement non mesurée/non confinante. | `DEFERRED_USER` — vérifier absence d’écrasement, empreintes/cache, provenance et ressources réelles; aucun handler n’a été invoqué. |
| Pertes et références | Manifeste et guide décrivent unités non déclarées, en-tête/normales source non conservés, champs hors profil refusés, pas de garantie manifold/étanche/imprimable, distinction entre couleur-extension LOC en général et règle littérale conservative OWOW. Les liens LOC/Khronos et licences numpy-stl/Trimesh sont cités; aucune dépendance/code/asset n’est repris. | `DEFERRED_USER` — audit de présentation des pertes, provenance et interopérabilité réelle; aucun CAD/slicer n’a été lancé. |

Cette revue ne valide ni le JSON Schema ni le handler et ne mesure aucune
ressource. Aucune conversion, validation géométrique, ouverture par CAD/slicer
ou exécution de plugin n’a eu lieu.

## Références et inspirations

La Library of Congress décrit la structure du STL binaire, ses facettes et les
conventions d’attribut/couleur, ainsi que les limites d’interopérabilité des
extensions couleur : [STL binaire](https://www.loc.gov/preservation/digital/formats/fdd/fdd000505.shtml)
et [famille STL](https://www.loc.gov/preservation/digital/formats/fdd/fdd000504.shtml).
Le contrôle OWOW des marqueurs littéraux `COLOR=` et `MATERIAL=` reste une
restriction supplémentaire et conservatrice de ce profil.

Le profil de sortie glTF s’aligne sur la [spécification Khronos glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html).
Les projets [numpy-stl](https://github.com/wolph/numpy-stl) (BSD-3-Clause,
dépendant de NumPy) et [Trimesh](https://github.com/mikedh/trimesh) (MIT,
fonctionnalités optionnelles et dépendances supplémentaires) servent seulement
de repères d’écosystème. Aucune dépendance, licence, ligne de code ou asset de
ces projets n’est repris.

## Statut de validation

La revue statique intégrée est terminée selon les fichiers et merges référencés
ci-dessus; elle confirme seulement la cohérence déclarée des contrats et du
handler. Aucun test, build, installation, import OWOW, CLI, runtime, handler,
plugin, média, modèle IA, VastAI, validateur, outil CAD/slicer ou téléchargement
n’a été exécuté. Toutes les validations fonctionnelles et de ressources restent
**`DEFERRED_USER`** jusqu’à l’achèvement du projet et une demande ultérieure de
l’utilisateur.
