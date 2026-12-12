# Wavefront OBJ ↔ glTF embarqué (J15)

Le plugin facultatif `examples/plugins/obj_reference/` convertit un petit
sous-ensemble géométrique de Wavefront OBJ vers le profil glTF 2.0 autonome
J10, puis peut réécrire ce sous-ensemble glTF comme OBJ canonique. Les deux
opérations sont indépendantes :

| Opération | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene3d.synthesize.wavefront-obj-to-gltf` | `obj` (`scene.3d`, `text/plain`, `obj`) → `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) | Construit une scène de maillage glTF embarquée depuis les sommets et triangles du profil OBJ. |
| `scene3d.analyze.embedded-gltf-to-wavefront-obj` | `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) → `obj` (`scene.3d`, `text/plain`, `obj`) | Extrait les positions et triangles du sous-ensemble J10 puis les sérialise au format OBJ canonique. |

Le mot « analyse » désigne ici l'extraction de géométrie structurée, pas la
production d'un simple rapport. Ni le parser OBJ ni le glTF n'interprète un
brief, une phrase ou du texte libre pour en déduire une forme. Le plugin ne
rend aucune scène et n'invente ni matériaux ni textures.

## Profil OBJ pris en charge

L'artefact est du texte UTF-8/ASCII valide et sa taille totale ne dépasse pas
8 Mio. Le caractère U+FEFF (BOM UTF-8) est refusé où qu'il se trouve dans le
fichier. Le handler normalise CRLF en LF puis compte les lignes physiques
produites par la lecture du texte; le maximum est de 100 000 lignes, vides et
commentaires inclus. Une dernière ligne sans terminaison compte aussi; un
saut de ligne terminal ne crée pas une ligne vide artificielle supplémentaire.
Chaque ligne est limitée à 64 Kio.
Les lignes vides et les commentaires qui commencent par `#` après les espaces
de début sont ignorés; ils ne sont pas
recopiés dans la sortie. Un commentaire ajouté après un enregistrement sur la
même ligne n'est pas accepté. L'ordre des enregistrements est significatif :
les sommets doivent précéder toutes les faces qui les référencent.

Les seuls enregistrements géométriques sont :

- `v x y z` avec exactement trois nombres finis dont la valeur absolue ne
  dépasse pas 1 000 000;
- `f i j k` avec exactement trois indices entiers globaux, positifs et
  référant à des sommets déjà définis. Les indices OBJ commencent à 1.

Le fichier doit contenir de 3 à 10 000 sommets et de 1 à 10 000 triangles.
La sortie convertit les indices OBJ 1-based en indices glTF 0-based et
quantifie chaque position en float32 conformément au profil J10.

Tout le reste est rejeté plutôt que supprimé ou interprété implicitement :
`mtllib` et `usemtl`/fichiers MTL, textures ou toute ressource externe, `vt`,
`vn`, extensions de couleurs de sommets, `o`, `g` et groupes, `s`, faces avec
quatre sommets ou plus, indices négatifs ou relatifs, formes `v/vt/vn`,
continuations de ligne par antislash, et directives inconnues telles que
courbes, surfaces, points ou lignes. Les valeurs non finies, hors plage,
malformées ou référant à un sommet non défini sont refusées. Les faces
dégénérées restent représentables dans le profil structurel si elles sont
présentes dans la source; le renderer J11 impose séparément ses propres
contrôles géométriques.

## GlTF d'entrée/sortie et précision

L'opération OBJ → glTF écrit exactement le sous-ensemble J10 : glTF 2.0 JSON,
une scène, un node, un mesh et une primitive `TRIANGLES`; positions
`float32`/`VEC3`, indices `uint16`/`SCALAR`, accessors et `bufferViews`
cohérents, et un unique buffer intégré sous la forme
`data:application/octet-stream;base64,...`. Le buffer décodé est plafonné à
4 Mio et le document JSON complet, base64 inclus, à 8 Mio. Aucun `.bin`, MTL,
texture ou fichier secondaire n'est créé.

L'opération glTF → OBJ accepte uniquement le sous-ensemble J10
`embedded-triangle-mesh-v1` et relit au plus 8 Mio de JSON et un buffer intégré
de 4 Mio. Elle refuse les URI externes, `.glb`, buffers multiples, accessors
sparse, extensions, matériaux, textures, caméras, animations, scènes ou
primitives supplémentaires et toute structure non déclarée. Elle émet
uniquement des lignes `v` et `f` canoniques; les positions sont sérialisées
avec assez de décimales pour reproduire leurs valeurs float32. La sortie OBJ
est limitée à 8 Mio et les coordonnées glTF dont la valeur absolue dépasse
1 000 000 sont refusées par ce profil de conversion.

Le retour `OBJ → glTF → OBJ` conserve les positions après leur quantification
float32 et les indices triangulaires lorsque toutes les contraintes sont
respectées. Il ne récupère pas les commentaires, espaces, ordre lexical,
précision au-delà de float32, identifiants, matériaux, normales, coordonnées
de texture, noms de scène ni les autres propriétés glTF/OBJ absentes du
sous-ensemble. Un commentaire ou champ rejeté n'est jamais présenté comme
préservé.

## Composition raster et ressources

Un résultat OBJ → glTF peut être transmis au rasteriseur J11 seulement s'il
respecte aussi ses limites plus strictes : au plus 256 triangles, ses caps de
pixels candidats et de PNG, et aucun triangle dégénéré après la quantification
fixed-point du renderer. Le convertisseur J15 peut accepter jusqu'à 10 000
triangles; un tel mesh ne sera pas nécessairement renderable par J11. Le
rasteriseur ne fait pas partie du plugin OBJ, et aucun rendu ou encodage vidéo
n'est réalisé par ces deux opérations. Pour former une vidéo, il faut ensuite
activer et approuver séparément le plugin raster J11 et le packager J9, puis
respecter leurs propres limites de frames, pixels, octets et ressources.

Les opérations J15 utilisent la bibliothèque standard, sans moteur 3D,
exécutable externe, GPU, réseau, modèle, téléchargement ou coût externe. La
découverte du manifeste ne charge pas le plugin; son activation requiert un
consentement explicite. Les sorties sont de nouveaux artefacts et les entrées
restent intactes. Les deux contrats déclarent les opérations déterministes et
cacheables; le runtime exige toutefois les hashes d'entrée et un environnement
fingerprinté qui correspondent exactement. Une clé ou un fingerprint incomplet
est un cache miss sûr; ce guide n'affirme pas qu'un résultat a été exécuté ou
réutilisé. Les limites en octets et en cardinalité ne
constituent pas un confinement système dur de CPU ou de RSS.

## Références, inspirations et validations

La Library of Congress décrit OBJ comme un format de géométrie textuel plus
large que ce profil, avec éléments `v`/`f`, indices de faces 1-based,
commentaires, groupes, éléments free-form et associations MTL externes. Le
projet adopte seulement les idées d'interopérabilité et de séparation des
ressources; il ne copie pas de code, texte ou asset. Voir la
[fiche OBJ de la Library of Congress](https://www.loc.gov/preservation/digital/formats/fdd/fdd000507.shtml).

TinyObjLoader illustre un loader de portée plus large, disponible en C++11 et
C11, sous licence MIT (avec un élément tiers sous licence ISC dans le dépôt).
Il sert uniquement de comparaison de périmètre et d'écosystème; aucune
dépendance, implémentation, code ou asset n'est réutilisé. Voir le
[dépôt TinyObjLoader](https://github.com/tinyobjloader/tinyobjloader) et sa
[licence](https://github.com/tinyobjloader/tinyobjloader/blob/release/LICENSE).

La revue de code et ce guide restent statiques. Aucun parser OBJ, plugin,
import OWOW, CLI, runtime, renderer, validator, média ou test n'est lancé.
Toutes les validations fonctionnelles, de conversion et de composition restent
**`DEFERRED_USER`** jusqu'à une demande ultérieure.
