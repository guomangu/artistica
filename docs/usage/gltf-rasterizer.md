# Rasteriseur glTF vers images (J11)

Le plugin facultatif `examples/plugins/gltf_raster_reference/` ajoute un
rasteriseur CPU déterministe au sous-ensemble de maillages décrit dans le
[guide glTF J10](gltf-adapter.md). Il transforme un artefact glTF autonome
accepté en un lot ordonné de 24 nouvelles images PNG. Il ne rend pas une scène
glTF générale.

## Contrat et parcours

| Opération | Entrée | Sortie | Résultat |
| --- | --- | --- | --- |
| `scene3d.render.gltf-to-png-sequence` | Port `gltf` : un artefact `scene.3d`, `model/gltf+json`, `gltf` | Port `frames` : exactement 24 artefacts `image.raster`, `image/png`, `png` | 24 vues orthographiques du mesh, ordonnées par rotation autour de l'axe Y. |

Le handler retourne les 24 flux indépendants dans un `AdapterOutputBatch` pour
le port `frames`. Le runtime associe chaque flux à un artefact planifié; le
contrat du packager vidéo J9 accepte de 1 à 120 PNG dans ce même port. Un
parcours composé peut donc suivre
`JSON géométrique structuré → glTF J10 → 24 PNG J11 → MP4 J9`, sous réserve que
les deux plugins soient disponibles et explicitement consentis, que
l'opération J11 et le plan soient explicitement approuvés et que `ffmpeg` soit
présent pour l'étape vidéo. Le packager J9
utilise 24 images à 24 fps, soit environ une seconde de vidéo. Le rasteriseur
ne transforme pas un brief en texte libre en géométrie.

## Profil d'entrée et cadrage

L'entrée doit être un fichier JSON glTF 2.0 autonome accepté par le profil
strict J10 : une scène, un nœud, un mesh et une primitive `TRIANGLES`, avec un
unique buffer embedded `data:application/octet-stream;base64,...`, positions
float32 VEC3 et indices uint16 SCALAR. L'entrée glTF JSON est limitée à 8 Mio
et le buffer décodé à 4 Mio. Les ressources externes, `.glb`, matériaux,
textures, extensions, animations et toute structure hors du profil sont
refusés. Le profil source J10 borne déjà le maillage à 10 000 sommets; le
rasteriseur resserre en plus la géométrie à 256 triangles maximum et impose
une limite fixe-point de `[-1 000 000, 1 000 000]` pour chaque composante de
coordonnée. Il ajoute aussi un critère d'entrée que le profil structurel J10
n'impose pas : les triangles dégénérés sont refusés avant la génération des
frames. Cela comprend les faces avec indices répétés, les sommets colinéaires
et les triangles qui perdent leur aire après quantification.

Les images font 320 × 320 pixels, en RGB8 sans canal alpha. Les 24 vues utilisent
une projection orthographique et 24 angles successifs espacés de 15° autour de
l'axe Y. Le cadrage centre la boîte englobante à son milieu et ajuste une
sphère englobante à une enveloppe projetée de 280 pixels, avec une marge
de 20 pixels. Le rayon utilisé est converti à l'échelle fixed-point puis
arrondi au supérieur, afin de préserver cette marge. Le rasteriseur utilise
un remplissage fixed-point à règle top-left, un depth buffer, sans
culling; les triangles reçoivent un bleu uni modulé de façon déterministe à
partir de leur normale. Le fond est RGB `(244, 246, 250)`. Il ne calcule pas de
matériaux, textures ou effets photoréalistes.

## Plafonds et ressources

| Limite | Valeur |
| --- | ---: |
| Dimensions de chaque frame | 320 × 320 |
| Nombre de frames | exactement 24 |
| Sommets dans le profil source J10 | 10 000 maximum |
| Triangles d'entrée | 256 maximum |
| Pixels candidats testés | 500 000 maximum par frame |
| PNG encodé | 512 Kio maximum par frame |
| Lot PNG cumulé | 12 Mio maximum |

Un pixel candidat est chaque centre de pixel dans la bounding box clippée d'un
triangle, avant les tests d'arête et de profondeur. Avant de projeter les
faces, le handler quantifie chaque composante float32 par
`round-to-even(float32 × 1 000 000)`; il rejette les faces dont le produit
vectoriel entier est nul à cette précision. Les triangles très petits peuvent
donc s'effondrer et être refusés même si leurs coordonnées passent le profil
structurel J10. Si deux triangles
recouvrent la même zone, leurs pixels candidats sont comptés séparément. Le
plafond limite donc les grosses surfaces projetées et les recouvrements
coûteux; une entrée qui le dépasse est refusée.

Le traitement est CPU et utilise uniquement la bibliothèque standard Python.
Il n'exige ni paquet 3D, outil externe, codec, modèle, réseau, GPU ou coût
externe. Les 24 images sont générées et validées avant que le handler retourne
son batch; une erreur de validation ou de rasterisation ne remet donc pas de
sortie au runtime. Le plugin conserve ces sorties bornées avant leur retour.
Ensuite, le runtime publie les artefacts séquentiellement : une panne du
stockage au milieu de cette publication peut laisser des artefacts partiels
attachés à un run récupérable et non final. Le rapport les marque avec
`outputs_final=false` et leurs identifiants partiels; ils ne doivent pas être
utilisés comme un lot terminé.

L'algorithme effectue au plus 12 millions de tests de centres de pixels sur les
24 vues, en plus de la validation des géométries, de l'encodage PNG et des
écritures. Ce budget et les estimations de coût sont des contrôles déclaratifs
du travail raster; OWOW n'impose pas de limite dure de temps CPU ou de RSS à un
handler Python en processus. La latence dépend du mesh et de la machine. Le
cache est désactivé car la version de `zlib` utilisée pour encoder PNG ne fait
pas partie de l'environnement de cache fingerprinté.

## Pertes et limites

Chaque image est une projection orthographique d'un angle donné. Elle perd la
profondeur complète, la topologie visible et les triangles hors champ ou
masqués; elle ne peut pas recréer le mesh ni les octets glTF. Les angles et le
style sont fixes, les matériaux et textures ne sont ni appliqués ni inventés,
et aucune animation, transparence, lumière complexe, antialiasing déclaré ou
caméra source n'est interprété. Le résultat est une série géométrique simple,
pas une animation importée ou un rendu universel de scène.

La découverte du manifeste n'importe pas le plugin. Pour l'utiliser plus tard,
copie localement le manifeste et son package, inspecte le plugin, puis donne
explicitement son digest de consentement à chaque invocation `run`. Cette
approbation d'activation est distincte de l'approbation humaine requise par le
contrat pour chaque opération et du digest du plan; les détails figurent dans
[le guide opérateur](operator.md). Pour cette opération, ces approbations
doivent être présentes avant que le handler soit invoqué.
L'activation Python se fait en processus sans sandbox. Le cache reste
désactivé. L'analyse de ce code et de ce guide est statique : aucune image n'a
été rendue ou inspectée; les validations fonctionnelles et visuelles restent
**`DEFERRED_USER`** jusqu'à une demande ultérieure.

Le [packager vidéo FFmpeg J9](adapters.md#plugin-vidéo-ffmpeg-de-référence-facultatif)
est un plugin séparé : le rasteriseur ne lance jamais FFmpeg et ne l'installe
pas.
