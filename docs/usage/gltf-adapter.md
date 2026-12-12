# Adaptateur glTF autonome (référence)

Cet adaptateur optionnel fournit deux opérations locales déterministes :

- `scene3d.synthesize.mesh-spec-to-gltf` crée un mesh glTF 2.0 à partir d'une
  spécification JSON structurée;
- `scene3d.analyze.embedded-triangle-mesh` vérifie le sous-ensemble déclaré et
  produit un rapport JSON structurel.

**L'entrée de synthèse est une description JSON, pas du texte libre.** Le
plugin ne comprend pas une consigne comme « crée une chaise » et ne déduit ni
formes, ni dimensions, ni intention depuis du langage naturel. Une personne ou
un autre adaptateur doit d'abord fournir explicitement les sommets et les
triangles.

| Contrat | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene3d.synthesize.mesh-spec-to-gltf` | `spec` (`scene3d.mesh_spec`, `application/json`, `json`) → `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) | Crée une scène glTF autonome depuis les positions et triangles déclarés. |
| `scene3d.analyze.embedded-triangle-mesh` | `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) → `report` (`analysis_report`, `application/json`, `json`) | Décrit la structure du mesh accepté; ne restitue pas la spécification source. |

Le parcours se compose donc en `JSON géométrique structuré` → `.gltf autonome`
→ `rapport JSON`; l'analyse ne reconstitue pas le JSON source et n'est pas un
inverse de la synthèse.

## Spécification d'entrée

Le document JSON de synthèse a exactement ces champs : `schema_version`,
`vertices` et `triangles`. Un triangle d'exemple est :

```json
{
  "schema_version": "1.0.0",
  "vertices": [
    [-1.0, 0.0, 0.0],
    [1.0, 0.0, 0.0],
    [0.0, 1.0, 0.0]
  ],
  "triangles": [[0, 1, 2]]
}
```

Chaque sommet est exactement un triplet `x, y, z` de nombres finis
représentables en float32; les booléens ne sont pas des nombres acceptés. Chaque
triangle est exactement un triplet d'indices entiers dans `vertices`. La
spécification ne porte ni nom, matériau, texture, couleur, transformation,
normale ni animation. Le winding et les coordonnées indiqués sont conservés à
la précision float32; le plugin ne corrige ni n'interprète leur sens.

La spécification est limitée à 1 Mio, avec 3 à 10 000 sommets et 1 à 10 000
triangles. Les documents malformés, les clés supplémentaires, indices invalides,
clés dupliquées, valeurs non finies ou hors de la plage float32 sont refusés.
La sortie glTF JSON est limitée à 8 Mio et son buffer embarqué à 4 Mio. Les
indices sont encodés en entiers non signés 16 bits. Le rapport d'analyse est
limité à 1 Mio.

## Sous-ensemble glTF analysé

La sortie synthétisée est un fichier JSON `.gltf` autonome de version 2.0. Elle
contient une seule scène, un nœud, un mesh et une primitive `TRIANGLES`; les
positions et indices sont décrits par des accessors et stockés dans un unique
buffer `data:application/octet-stream;base64,...`. Aucun fichier binaire
secondaire n'est écrit.

L'analyse accepte au plus 8 Mio de JSON, 4 Mio de données décodées et produit
un rapport limité à 1 Mio. Elle vérifie la structure de scène unique, la
primitive de triangles, les types et
cardinalités des accessors, les limites des `bufferView`, les offsets,
l'alignement, la taille et la cohérence des buffers, les nombres finis et les
indices. Le rapport contient `schema_version`, `profile`, `asset_version`, les
nombres de scènes, nœuds, meshes, sommets et triangles, le mode de primitive,
la taille du buffer embarqué, une liste d'extensions vide, les limites fixes
et les bornes `min`/`max` des positions. Ce sont des faits géométriques
calculés, sans interprétation du contenu. L'analyse ne calcule pas de normales,
ne répare pas la géométrie et n'analyse pas son sens.

Le profil refuse `.glb`, les URI ou ressources externes, plusieurs buffers,
scènes, nœuds, meshes ou primitives, les extensions, accessors sparse,
matériaux, textures, caméras, animations et toute construction hors du profil.
Un fichier glTF valide selon la spécification générale peut donc être refusé
par cet analyseur volontairement étroit. La compatibilité de l'extension `.gltf`
seule ne garantit pas que son contenu soit accepté.

## Pré-requis, consentement et limites

Le plugin utilise la bibliothèque standard Python et n'exige ni paquet 3D,
modèle, GPU, accès réseau, codec ou coût externe. Sa découverte ne charge pas
son code. Le plugin de référence est fourni dans le checkout, sous
`examples/plugins/gltf_reference/`; il n'est pas inclus dans le paquet central
installé. Aucune dépendance ou installation automatique n'est prévue. Pour
l'utiliser plus tard, garde le manifeste et le dossier Python
`gltf_reference/` ensemble dans un emplacement local. Depuis le checkout, le
fichier à inspecter est
`examples/plugins/gltf_reference/adapter.json`; avec une distribution
installée, indique l'emplacement où tu as placé manuellement ces deux éléments.
Inspecte ce manifeste, puis passe le même chemin et son digest de consentement
à l'invocation `run`, selon le [parcours opérateur](operator.md). Le plugin
n'installe et ne télécharge rien.
Le manifeste déclare les opérations `cacheable`; le runtime ne peut réutiliser
un résultat que si les hashes d'entrée et les versions/fingerprints concordent.
Ce guide ne prétend pas qu'un cache hit a été observé.
Le plugin est un handler Python dans le processus OWOW, sans sandbox. Les
budgets de bytes et de cardinalité limitent son travail déclaré, mais ne sont
pas une borne stricte de RSS/CPU du système.

La synthèse est déterministe mais avec pertes de représentation : elle produit
une géométrie triangulée depuis les tableaux fournis, et ne conserve ni mise en
forme du JSON, ni informations absentes de ces tableaux. L'analyse est un
rapport dérivé et ne reconstitue pas la spécification d'origine octet pour
octet. Aucun inverse exact n'est déclaré. Aucun rendu 3D, conversion GLB,
interprétation de texte, calcul de matériaux ou traitement de scène générale
n'est fourni.

La revue du code et de ce guide est statique. Aucun plugin, parseur JSON,
validateur glTF, CLI ou rendu n'a été exécuté. Toutes les validations
fonctionnelles restent **`DEFERRED_USER`** jusqu'à une demande ultérieure.

La [spécification Khronos glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)
sert de référence d'interopérabilité. OWOW ne copie pas son code, son texte ou
ses assets; voir les [licences du dépôt glTF Khronos](https://github.com/KhronosGroup/glTF/blob/main/LICENSE.adoc).
