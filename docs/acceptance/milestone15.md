# Grille d’acceptation — Jalon 15

## Portée et statut

Cette grille porte sur le plugin facultatif `examples/plugins/obj_reference/`
et ses deux transformations explicites : OBJ Wavefront triangulaire strict
vers glTF 2.0 autonome, puis le sous-ensemble glTF embarqué J10 vers OBJ
canonique. Elle ne revendique ni la prise en charge complète du format OBJ ou
glTF, ni un rendu ou une interprétation de texte libre.

La revue statique intégrée porte sur le manifeste (`218281f`, suivi `266f977`,
merge `6c83d36`), les bindings `obj_reference.plugin:handlers` (backend
`8493d4b`, suivis `0cc40e2` et `68040f6`, merge `1c42da6`), et le README/guide
(`9c08262`, suivi `6a18b47`, merge `dfa3b1e`). Elle compare les IDs, ports,
formats, caps, pertes et erreurs visibles entre code, contrats et
documentation. Aucun JSON Schema n’est validé et aucune propriété à
l’exécution n’est prouvée par la lecture des fichiers.

**Toutes les validations fonctionnelles restent `DEFERRED_USER`.** Aucun OBJ
ou glTF n’est parsé par le plugin, converti, rendu ou utilisé comme média de
test durant ce jalon. Aucun test automatisé n’est ajouté ou lancé. Aucun build,
installation, import du package OWOW, commande CLI, runtime/handler/plugin,
validateur, rendu, téléchargement, modèle IA ou instance VastAI n’est utilisé.
Le seul contrôle exécutable autorisé sur cette contribution est
`git diff --check`.

## Contrats attendus

| Operation ID | Direction et ports | Résultat et portée |
| --- | --- | --- |
| `scene3d.synthesize.wavefront-obj-to-gltf` | `obj` (`scene.3d`, `text/plain`, `obj`) → `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) | Parse le sous-ensemble OBJ strict et crée un nouvel artefact glTF autonome du profil `embedded-triangle-mesh-v1` J10. |
| `scene3d.analyze.embedded-gltf-to-wavefront-obj` | `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) → `obj` (`scene.3d`, `text/plain`, `obj`) | Valide le profil glTF embarqué J10 puis écrit un OBJ texte canonique avec les sommets et triangles du buffer. |

Les deux directions ont des identifiants, contrats et ports distincts. Le
manifeste rend `obj` et `gltf` connus dans le contexte du plugin; cela ne fait
pas du noyau un parseur OBJ ou un lecteur glTF. Le plugin doit être découvert,
inspecté puis consenti explicitement selon le lifecycle OWOW avant le
chargement du handler. Aucun import implicite, aucun accès réseau/GPU, outil
système, rendu, dépendance additionnelle ou coût externe n’est déclaré.

## Sous-ensemble OBJ strict

Le profil attendu est borné à un fichier UTF-8 valide de 8 Mio maximum, 100 000
lignes physiques maximum et des lignes de 64 Kio maximum. Les fins de ligne
CRLF sont normalisées; chaque ligne physique, y compris les lignes vides et
commentaires, est comptée une fois, ainsi que tout fragment final sans
terminateur. Un LF final ne crée pas une ligne vide artificielle. Toute
occurrence du caractère BOM U+FEFF dans le texte est refusée. Les lignes vides
et commentaires `#` entiers sont ignorés, y compris s’ils contiennent du
texte UTF-8 non ASCII; le contrôle ASCII s’applique aux directives après
filtrage des commentaires. Les commentaires en ligne ou les continuations par
antislash sont refusés.
Seules les directives ASCII `v X Y Z` et `f i j k` sont acceptées :
chaque vertex a exactement trois nombres finis dont la valeur absolue ne
dépasse pas 1 000 000; chaque face a exactement trois indices globaux
décimaux, strictement positifs, et chaque indice doit référencer un sommet déjà
déclaré. Le mesh a 3–10 000 sommets et 1–10 000 triangles. Les tokens
numériques mal formés, débordements, valeurs non finies et indices absents
doivent échouer fermé.

Le parseur refuse `mtllib` et ressources externes, `vt`, `vn`, couleurs de
sommets, noms/objets `o`, groupes `g`/`s`, quads, n-gons, slash, indices
négatifs, nuls, relatifs ou prospectifs, courbes, lignes, points et directives
inconnues. Il n’ignore aucune de ces données en silence. Les triangles
dégénérés peuvent être représentés structurellement comme dans le profil J10;
le rasteriseur J11 impose une restriction supplémentaire documentée ci-dessous.

Les transformations conservent l’ordre des sommets et faces. Les commentaires,
lignes vides, espacements et forme lexicale d’origine ne sont pas conservés.
Les coordonnées OBJ sont quantifiées en IEEE-754 float32 par le format glTF;
une précision décimale supérieure peut donc changer.

## GlTF embarqué et export OBJ

Le glTF créé doit respecter le profil J10 `embedded-triangle-mesh-v1` : une
scène, un node, un mesh, une primitive `TRIANGLES`; positions `float32 VEC3`,
indices `uint16 SCALAR`, accessors et bufferViews contigus et alignés, un seul
buffer `data:application/octet-stream;base64` intégré. Le buffer binaire est
limité à 4 Mio et le document JSON complet, base64 inclus, à 8 Mio. Aucun GLB,
URI externe, extension, accessor sparse, matériau, texture, animation, caméra
ou champ hors profil n’est accepté ou produit.

L’import glTF vers OBJ est limité au document JSON UTF-8 J10 de 8 Mio, à son
buffer embedded base64 de 4 Mio, 3–10 000 sommets et 1–10 000 triangles. Il
doit vérifier les clés dupliquées et constantes JSON non finies, références,
longueurs, alignements, offsets, types de component/accessor, bounds et plages
d’indices avant d’émettre l’OBJ. Les coordonnées qui dépassent la limite OBJ
±1 000 000 sont refusées sans troncature ni re-échelonnement.

L’export OBJ canonique ne contient que les records `v x y z` et `f i j k` en
ordre source, utilise des nombres décimaux suffisants pour retrouver les
valeurs float32 lors d’une nouvelle quantification float32, et est limité à 8
Mio. Il ne restitue pas les octets ou l’organisation JSON glTF, generator,
scène, matériaux, métadonnées ni champs hors profil. Cette transformation est
une extraction géométrique plusieurs-à-un, pas un inverse exact du conteneur.

## Composition vers le rasteriseur J11 et la vidéo J9

Un résultat OBJ→glTF peut entrer dans le rasteriseur J11 puis le packager J9
seulement s’il respecte leurs limites en aval. J11 accepte au plus 256
triangles, alors que le plugin OBJ et le profil structurel glTF J10 peuvent
en accepter 10 000; J11 refuse aussi les triangles dégénérés après sa
quantification fixed-point, ce que le contrat OBJ n’écarte pas
nécessairement. Le chemin dépend donc du contenu réel du mesh et peut échouer
au handler J11; les caps du manifeste ne garantissent pas qu’un mesh donné sera
rasterisable. Les frames J11 ne sont pas créées par ce plugin OBJ.

## Grille des preuves et contrôles différés

| Domaine | Preuve statique constatée après intégration | Validation comportementale |
| --- | --- | --- |
| Manifeste, registre et handlers | Le manifeste et `handlers()` déclarent les mêmes deux operation IDs, directions, ports simples, formats, cardinalités et capacités. Les formats sont déclarés par le plugin facultatif; aucun contrat noyau n’a été ajouté. Le consentement d’activation reste requis avant import. Aucun JSON Schema n’est validé. | `DEFERRED_USER` — vérifier la découverte/capacités, le fingerprint, le chargement uniquement après consentement explicite et les gates du runtime. |
| OBJ nominal et malformé | Le handler borne l’entrée à 8 Mio, 100 000 lignes physiques et 64 Kio par ligne; normalise CRLF, compte lignes vides/commentaires/fragments finaux et n’invente pas de ligne après LF terminal. Toute occurrence U+FEFF/BOM est refusée. Seuls `v X Y Z` et `f i j k` sont acceptés; valeurs finies ±1 000 000, compteurs, indices positifs vers sommets antérieurs, commentaires complets UTF-8 et refus des directives hors profil concordent avec manifeste et guide. Les erreurs d’inconnue ne reflètent pas le texte soumis. | `DEFERRED_USER` — essayer exemples valides, tokens mal formés, UTF-8 invalide/BOM, limites de lignes/bytes, LF/CRLF/fragments, bornes inclusives/dépassées, non-finite, indices manquants/forward/zero/négatifs/slash, MTL, vt/vn/couleurs, groupes, polygones, continuations et directives inconnues. |
| OBJ → glTF J10 | Le handler sérialise une scène/node/mesh/primitive `TRIANGLES`, `POSITION` float32 VEC3, indices uint16 SCALAR, buffer base64 embedded unique et bufferViews/accessors conformes J10. Le buffer est limité à 4 Mio, JSON à 8 Mio. Les sommets/faces sont ordonnés et quantifiés float32, ce que manifest/docs identifient comme perte de précision lexicale. | `DEFERRED_USER` — convertir un mesh d’essai, relire la géométrie, vérifier l’égalité après float32 et comparer les bytes/provenance/no-clobber sans modifier la source. |
| GlTF J10 → OBJ | L’analyse accepte le profil J10 strict: JSON ≤8 Mio, buffer embedded ≤4 Mio, une scène/node/mesh/primitive, accessors et views contigus/cohérents, valeurs finies et indices en plage. Les coordonnées hors ±1e6 sont refusées sans re-échelonnement; l’OBJ `v`/`f` canonique, indexé base-1 et ≤8 Mio est généré avec 9 chiffres significatifs pour le retour float32. | `DEFERRED_USER` — tenter glTF valide/hors profil, externals/GLB/extensions/sparse/dupes/NaN, plages incohérentes, coordonnées hors limite et round-trip float32; confirmer échec sans sortie finale partielle. |
| Ressources, permissions et provenance | Le module importe uniquement la bibliothèque standard et `owow.adapters.base`, pas un autre plugin; il n’utilise aucun outil, réseau/GPU, dépendance ajoutée ou effet de bord. Le manifeste déclare coûts externes nuls, sorties `new_artifact`, déterminisme/cache. Les limites mémoire/temps restent estimatives, sans plafonds RSS/CPU. L’autrice/le worker backend confirme qu’aucun code/asset n’a été repris; cela ne peut être prouvé par diff seul. | `DEFERRED_USER` — vérifier consentement plugin, cache/réutilisation hashée, provenance/hash/lock, absence d’écrasement et erreurs sans contenu source dans un projet de test autorisé. |
| Compatibilité J11/J9 | Les ports `model/gltf+json`/`gltf` sont compatibles avec J10/J11. Le mesh peut dépasser les 256 triangles du rasteriseur J11 (jusqu’à 10 000 ici), et les faces dégénérées acceptées structurellement par J10 peuvent être refusées après quantification fixed-point par J11. J9 ne reçoit les images qu’au port `frames` fourni par J11. | `DEFERRED_USER` — planifier puis exécuter des meshes compatibles et incompatibles vers J11/J9, observer les refus et parcours réels. |
| Limites et sources | README et guide explicitent l’absence d’interprétation du texte libre, le profil réduit, pertes de canonicalisation/float32 et les références Library of Congress/TinyObjLoader. Le statut MIT est cité; le plugin ne dépend pas de TinyObjLoader et aucun import croisé n’existe. | `DEFERRED_USER` — aucune validation visuelle/performance/interoperabilité ni test de licence de binaire n’est conduite dans ce jalon. |

## Benchmark, licences et inspirations

La description de format de la Library of Congress rappelle qu’OBJ est un
format géométrique textuel plus vaste que ce profil, avec notamment des
ressources MTL, groupes, courbes et continuations de ligne.
[Wavefront OBJ — Library of Congress](https://www.loc.gov/preservation/digital/formats/fdd/fdd000507.shtml)
sert de référence de format. TinyObjLoader illustre un parseur d’interopérabilité
beaucoup plus large, écrit en C++/C; sa licence publiée est MIT.
[TinyObjLoader](https://github.com/tinyobjloader/tinyobjloader) et sa
[licence](https://github.com/tinyobjloader/tinyobjloader/blob/release/LICENSE)
sont lus comme inspirations conceptuelles uniquement. Le backend confirme
qu’aucun bloc de code ou asset n’a été repris; le plugin n’importe aucun autre
plugin. La revue statique ne constitue pas une preuve d’origine du code.

## Statut de validation

La revue statique intégrée a confirmé l’alignement du handler, du manifeste,
du README et du guide OBJ sur les IDs, ports, sous-ensembles, limites, pertes et
parcours J11/J9 décrits ci-dessus. Elle n’a validé aucun JSON Schema. Aucun
comportement, déterminisme observé, compatibilité d’échange, conformité glTF
complète, qualité de rendu, plafond CPU/RSS ou exécution du pipeline n’est
déclaré vérifié. Toutes les validations comportementales restent
**`DEFERRED_USER`** jusqu’à l’achèvement du projet et une demande ultérieure de
l’utilisateur.
