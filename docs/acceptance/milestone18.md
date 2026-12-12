# Grille d’acceptation — Jalon 18

## Portée et statut

Ce jalon étend le plugin optionnel `examples/plugins/stl_reference/` avec deux
opérations ASCII STL distinctes :
`scene3d.synthesize.ascii-stl-to-gltf` et
`scene3d.analyze.embedded-gltf-to-ascii-stl`. Les contrats utilisent les ports
STL `scene.mesh` / `model/stl` / `stl` et glTF `scene.3d` /
`model/gltf+json` / `gltf`. Les opérations binaires J17 restent présentes.

**Toutes les validations fonctionnelles et de ressources restent
`DEFERRED_USER`.** Aucun fichier modèle n’a été converti. Aucun test automatisé
n’est ajouté ou lancé; aucun build, installation, import du package OWOW, CLI,
runtime, handler, plugin, outil CAD/slicer, téléchargement, modèle IA ou
instance VastAI n’est utilisé. La revue est statique; `git diff --check` est la
seule vérification exécutable autorisée. Aucun JSON Schema n’est validé.

Revue statique intégrée : manifeste `626ee0c` (merge `42004b9`) et son
complément `489dd44` (merge `e10b3bc`), handler `1ea4ca2` avec mise à jour du
docstring `c9b020f` (merge `2b2fcf5`), puis guide `d7e12ff` (merge frontend
`ce01a41`) et précision sur underflow `fa802ab` (merge `586a0d4`). La revue
recoupe IDs, directions, ports, limites, formats, règles de nom, pertes et
bindings. Elle ne marque aucun comportement comme passé.

## Contrats et statut attendu

| Contrat | Entrée → sortie | Attente statique |
| --- | --- | --- |
| `scene3d.synthesize.ascii-stl-to-gltf` | `scene.mesh` / `model/stl` / `stl` → `scene.3d` / `model/gltf+json` / `gltf` | Parse un profil ASCII STL étroit, quantifie les positions en float32, déduplique puis crée un glTF embedded J10. |
| `scene3d.analyze.embedded-gltf-to-ascii-stl` | `scene.3d` / `model/gltf+json` / `gltf` → `scene.mesh` / `model/stl` / `stl` | Valide le profil glTF J10 et produit un ASCII STL canonique borné. |

Les contrats doivent déclarer séparément direction, formats, cardinalités,
prérequis, plafonds, pertes, déterminisme/cache, et approbation par opération.
Le plugin reste opt-in par fingerprint. Aucun binaire, outil CAD/slicer,
dépendance 3D, réseau ou GPU n’est requis; aucun autre plugin n’est importé.
Un format non exposé par un adaptateur reste opaque.

## Profil ASCII STL d’entrée

| Élément | Attente statique |
| --- | --- |
| Encodage et taille | ASCII 7-bit sans BOM; au plus 8 Mio, 100 000 lignes physiques et 64 Kio par contenu de ligne, hors terminateur. LF et CRLF sont acceptés; CR isolé est refusé; le LF final est facultatif. |
| Lignes vides et blancs | Lignes vides ou ne contenant que SP/HT ignorées partout, y compris avant `solid` et après `endsolid`, mais comptées dans le plafond de 100 000 lignes physiques. Indentation/séparateurs permis : SP et HT seulement. Les mots-clés sont lowercase et sensibles à la casse. Après `endsolid`, aucune donnée non blanche n’est permise. |
| Grammaire | `solid [name]`; puis 1–10 000 fois `facet normal x y z`, `outer loop`, exactement 3 lignes `vertex x y z`, `endloop`, `endfacet`; enfin `endsolid [name]`. Aucun commentaire, autre record, extension, boucle ou token supplémentaire n’est accepté. |
| Noms | Nom d’ouverture et nom de fermeture facultatifs indépendamment. `endsolid` sans nom est accepté même si `solid` en avait un. Si un nom de fermeture est présent, il doit égaler le nom d’ouverture après trim SP/HT; il est refusé en l’absence de nom d’ouverture. Les noms sont ASCII imprimable, comparaison sensible à la casse. `#` n’est pas un marqueur de commentaire. |
| Nombres | Les tokens suivent `[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?`; la valeur de chaque nombre doit rester finie. `NaN`, `Inf`, hexadécimal et séparateurs underscore sont refusés. Les normales source sont validées puis perdues. |
| Coordonnées et déduplication | Coordonnées avec valeur absolue ≤1 000 000, quantifiées en float32 little-endian avant déduplication. Les sommets sont égaux seulement si leurs 12 octets quantifiés sont identiques; `+0` et `-0` restent distincts. La première occurrence, l’ordre des facettes et le winding sont conservés après quantification. Le maillage doit avoir 3–10 000 triplets distincts et 1–10 000 facettes. |

Des nombres décimaux textuellement distincts peuvent s’arrondir au même
float32, fusionner après quantification ou sous-déborder; le retour ne restaure
pas leurs lexèmes ni la précision ASCII d’origine. Ce profil refuse les
constructions hors grammaire au lieu de les ignorer.

## Profil glTF et sérialisation canonique

Le document accepté et le glTF produit suivent seulement
`embedded-triangle-mesh-v1` J10 : JSON ≤8 Mio, un buffer base64 embedded ≤4
Mio, une scène, un node, un mesh et une primitive `TRIANGLES`, `POSITION`
float32 `VEC3`, indices uint16 `SCALAR`, accessors/views cohérents, 3–10 000
sommets et 1–10 000 triangles. `.glb`, URI/buffers externes, extensions,
accessors sparse, structures supplémentaires et valeurs hors profil sont
refusés.

Le retour glTF → ASCII émet un nouveau texte ASCII sans BOM, en LF, avec
`solid OWOW` et `endsolid OWOW`, l’ordre et le winding des triangles, des
normales recalculées depuis les sommets float32 et 9 chiffres significatifs.
Une face dégénérée reçoit une normale nulle. La sortie ne dépasse pas 8 Mio.
Elle remplace noms, indentation, lignes, fins de ligne et normales source; les
coordonnées affichées à 9 chiffres significatifs ne reproduisent pas les
lexèmes originaux. Les unités ne sont ni inférées ni converties.

## Pertes, limites et ressources

Le plugin ne lit pas de texte libre et n’interprète aucune consigne. Il ne rend
pas les maillages, ne les répare ni ne les tranche. Une géométrie conforme ne
garantit ni manifoldness, ni étanchéité, ni fabricabilité ou compatibilité avec
un slicer. Jusqu’à 10 000 facettes sont permises ici alors que le rasteriseur
J11 accepte au plus 256 triangles; la composition vers image/vidéo peut donc
être bloquée.

Le manifeste peut annoncer STL ASCII → glTF déterministe et cacheable, tandis
que glTF → ASCII garde son cache désactivé si son calcul de normales dépend de
`libm` non fingerprintée. Les plafonds d’octets, lignes et cardinalités ainsi
que les estimations de temps/mémoire ne confinent pas strictement le CPU ou le
RSS du processus Python.

## Revue statique et validations différées

| Domaine | Preuve statique observée après intégration | Validation comportementale |
| --- | --- | --- |
| Manifeste et bindings | `handlers()` expose les deux nouveaux IDs avec les directions du manifeste; capacités, ports `stl`/`gltf`, media types, formats, cardinalités et plafonds concordent statiquement. Les deux contrats sont séparés, demandent l’approbation par opération et déclarent le consentement au plugin; les opérations binaires J17 sont conservées. Aucun import d’un autre plugin n’apparaît dans le handler. | `DEFERRED_USER` — découverte, planification, consentement, gate, composition et absence d’import implicite. |
| Parseur ASCII | `_read_limited` borne la lecture par blocs; `_ascii_physical_lines` rejette le BOM/non-ASCII et CR isolé, applique taille/ligne; `_ascii_nonblank_lines` ignore les lignes vides/SP/HT; `_parse_ascii_stl` applique le nombre exact de productions et termine au premier `endsolid` avec aucune ligne non blanche suivante. `_parse_ascii_solid_name` applique le nom final optionnel asymétrique; `_parse_ascii_number` applique la regex décimale et finitude. Les blancs restent comptés dans les 100 000 lignes physiques. | `DEFERRED_USER` — échantillons valides, LF/CRLF, BOM, octets non ASCII, noms, lignes vides, tokens mal formés, données terminales et toutes frontières de taille/ligne. |
| Quantification et géométrie | `_quantize_ascii_vertex` borne et convertit chaque point en float32; `_parse_ascii_stl` déduplique avec ses 12 octets, conserve signed zero distinct, première occurrence, ordre des faces et winding. Les normales ASCII source sont analysées finies, puis écartées. | `DEFERRED_USER` — arrondis, underflow, collisions de sommets, signed zero, fidélité des faces et limites exactes des sommets/coordonnées. |
| glTF entrant et sortant | `_decode_embedded_mesh` et `_make_gltf` du même plugin appliquent le profil J10, bornent JSON/buffer, alignent vues/accessors et refusent URI/champs hors profil. | `DEFERRED_USER` — consommateurs glTF, cohérence des buffers/accessors, erreurs de parse et limites de sérialisation. |
| Retour ASCII | `_write_ascii_stl` produit le nouveau texte LF avec nom `OWOW`, 9 chiffres significatifs, normales recalculées et normale nulle pour un triangle dégénéré; la sortie est plafonnée à 8 Mio avant retour. | `DEFERRED_USER` — relecture externe, fidélité float32, normales, dégénérés et taille de sortie. |
| Cache, provenance et ressources | Les contrats déclarent nouveaux artefacts, déterminisme et politique de cache; le cache ASCII→glTF est actif et le cache glTF→ASCII désactivé à cause de la normalisation `libm`. Les estimations ne sont pas des plafonds CPU/RSS imposés. | `DEFERRED_USER` — provenance, absence d’écrasement, hits/misses cache, temps/RSS réels et composition du graphe. |
| Pertes et références | Guides/manifeste décrivent noms, lexèmes, normales, quantification, unités non déclarées et limites de fabricabilité; LOC/Khronos et les licences numpy-stl/Trimesh sont cités comme inspirations sans code, asset ni dépendance repris. | `DEFERRED_USER` — compréhension des pertes et interopérabilité réelle; aucun CAD/slicer n’est lancé. |

Cette grille ne crée aucun test automatisé et ne valide pas le JSON Schema. Elle
ne marque aucun comportement comme réussi avant l’exécution ultérieure demandée
par l’utilisateur.

## Références et inspirations

La Library of Congress décrit l’ASCII STL comme un texte à records de lignes,
avec `solid`/`endsolid` et des facettes triangulaires; sa fiche n’impose pas le
sous-ensemble strict de ce jalon : [ASCII STL](https://www.loc.gov/preservation/digital/formats/fdd/fdd000506.shtml),
[STL binaire](https://www.loc.gov/preservation/digital/formats/fdd/fdd000505.shtml)
et [famille STL](https://www.loc.gov/preservation/digital/formats/fdd/fdd000504.shtml).
Le profil glTF s’aligne sur la [spécification Khronos glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html).
[numpy-stl](https://github.com/wolph/numpy-stl) ([BSD-3-Clause](https://github.com/wolph/numpy-stl/blob/main/LICENSE), avec NumPy)
et [Trimesh](https://github.com/mikedh/trimesh) ([MIT](https://github.com/mikedh/trimesh/blob/main/LICENSE), fonctionnalités/dépendances
optionnelles) servent uniquement de repères d’écosystème. Aucune dépendance,
ligne de code ou asset n’est repris.

## Statut de validation

Revue statique seule après intégration; elle recoupe les contrats, guides et
handlers sans valider le schéma ni invoquer le projet. Aucun test, build,
installation, import OWOW, CLI, runtime, handler, plugin, média, modèle IA,
VastAI, outil CAD/slicer ou téléchargement n’a été lancé. Toutes les
validations fonctionnelles et de ressources restent **`DEFERRED_USER`**.
