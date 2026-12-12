# STL binaire ↔ glTF embarqué (J17)

Le plugin facultatif `examples/plugins/stl_reference/` relie un profil strict
de maillage STL binaire au profil glTF autonome J10. Il expose deux opérations
distinctes :

| Opération | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene3d.synthesize.binary-stl-to-gltf` | `stl` (`scene.mesh`, `model/stl`, `stl`) → `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) | Lit les triangles du profil STL et construit un glTF embarqué. |
| `scene3d.analyze.embedded-gltf-to-binary-stl` | `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) → `stl` (`scene.mesh`, `model/stl`, `stl`) | Extrait les triangles du profil J10 et écrit un STL binaire canonique. |

Ici, « synthèse » signifie construire le conteneur glTF depuis des triangles
déjà présents. « Analyse » signifie extraire la géométrie déclarée par le
fichier glTF. Aucune opération ne rend la scène, ne comprend une consigne en
texte libre, ne déduit des unités, ni ne produit des matériaux ou une forme
depuis une intention.

## Profil STL binaire accepté

L'entrée doit être un fichier binaire de longueur exacte : un en-tête opaque
de 80 octets, un compte de triangles `uint32` little-endian, puis exactement
50 octets par triangle. Le nombre de triangles est compris entre 1 et 10 000;
la taille totale vaut `84 + 50 × triangle_count` et ne dépasse pas 500 084
octets. Les STL ASCII, longueurs incohérentes, fichiers tronqués ou trop grands
sont refusés. L'extension du nom de fichier ne prouve pas son format.

Chaque record contient 12 valeurs float32 : les trois composantes de normale,
puis les trois triplets de coordonnées. Toutes doivent être finies. La valeur
absolue de chaque coordonnée est limitée à 1 000 000. Le compte d'attributs de
2 octets de chaque record doit être nul. Le plugin refuse aussi un en-tête de
80 octets contenant `COLOR=` ou `MATERIAL=` en ASCII, sans distinction de
casse et quelle que soit la position, afin de ne pas écarter silencieusement
les conventions non standard de couleur ou de matériau.

Les sommets sont dédupliqués par égalité exacte de leurs 12 octets float32;
aucune tolérance numérique ni normalisation n'est appliquée. Ainsi `+0` et
`-0` sont distincts. La première occurrence de chaque sommet détermine son
indice glTF, et l'ordre des triangles ainsi que leur winding sont conservés.
Plus de 10 000 sommets distincts est refusé. Les normales fournies par STL
doivent être finies, mais ne sont pas transférées dans ce profil glTF.

## Profil glTF et retour vers STL

Le glTF synthétisé et le glTF accepté en retour suivent le profil J10
`embedded-triangle-mesh-v1` : document JSON `.gltf` d'au plus 8 Mio, buffer
octet embarqué encodé en base64 et décodé d'au plus 4 Mio, une scène, un node,
un mesh et une primitive `TRIANGLES`, positions `float32 VEC3` et indices
`uint16`. Les nombres de sommets et triangles sont chacun limités à 10 000,
et les coordonnées à ±1 000 000. Le retour refuse les structures hors de ce
sous-ensemble, notamment `.glb`, ressources/URI externes, plusieurs buffers,
extensions ou objets glTF supplémentaires.

Le résultat glTF → STL est un nouveau fichier binaire canonique : en-tête de
80 octets régénéré, compte exact, normales de facettes calculées à partir de
l'ordre des sommets et attribut count nul. Les normales sont normalisées; un
triangle dégénéré reçoit une normale nulle. L'écriture n'altère jamais l'artefact
source. Le convertisseur ne met pas les coordonnées à l'échelle et ne déduit
pas leurs unités.

## Pertes, limites et activation

Un aller-retour ne préserve pas les octets du conteneur. STL → glTF perd
l'en-tête STL, les normales fournies, les métadonnées non représentées et la
représentation originale. Les attribut counts non nuls sont refusés à l'entrée,
ils ne sont donc pas ignorés. glTF → STL régénère en-tête et normales; les
champs glTF absents du profil et sa représentation JSON ne sont pas récupérés.
Les positions et le winding restent représentés selon les limites float32/uint16
du profil, sous réserve que la conversion satisfasse tous les plafonds.

Un maillage syntaxiquement accepté n'est pas nécessairement manifold, étanche,
imprimable ou accepté par un outil de fabrication. Le plugin n'inclut ni
vérificateur de maillage, ni logiciel de CAO, ni slicer. Ses plafonds d'entrée
et de cardinalité ne garantissent pas de confinement dur du CPU ou de la
mémoire RSS.

Le profil STL permet jusqu'à 10 000 triangles; le rasteriseur glTF J11 accepte
au plus 256 triangles et applique aussi ses propres limites de pixels. Un
résultat STL ou glTF valide ici n'est donc pas nécessairement composable en
images ou en vidéo.

Le plugin repose sur la bibliothèque standard, sans dépendance numérique,
outil binaire, réseau ni GPU. Il n'est pas chargé implicitement : inspecter le
manifeste et consentir explicitement au fingerprint du plugin est nécessaire;
chaque opération demande ensuite son approbation. Les entrées humaines restent
protégées et les résultats sont de nouveaux artefacts. Aucune validation
comportementale ou conversion n'a été exécutée; tout reste
**`DEFERRED_USER`**.

## Références et inspirations

La Library of Congress décrit le format STL binaire et la famille STL; ces
fiches servent de références de format, pas de garantie que ce profil étroit
accepte toutes les variantes. Voir la
[fiche STL binaire](https://www.loc.gov/preservation/digital/formats/fdd/fdd000505.shtml)
et la [fiche famille STL](https://www.loc.gov/preservation/digital/formats/fdd/fdd000504.shtml).

Le projet `numpy-stl` (licence BSD-3-Clause, dépend de NumPy) et Trimesh
(licence MIT, avec des dépendances optionnelles) sont des comparaisons
d'écosystème qui visent une prise en charge plus large que ce profil. Voir
le [dépôt numpy-stl](https://github.com/wolph/numpy-stl), sa
[licence](https://github.com/wolph/numpy-stl/blob/main/LICENSE), le
[dépôt Trimesh](https://github.com/mikedh/trimesh) et sa
[licence](https://github.com/mikedh/trimesh/blob/main/LICENSE).
La [spécification Khronos glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)
est la référence du conteneur glTF ciblé. Aucune dépendance n'est ajoutée et
aucun code, texte ou asset n'est repris de ces projets ou spécifications.
