# ASCII STL ↔ glTF embarqué (J18)

Le plugin facultatif `examples/plugins/stl_reference/` conserve les deux
opérations de STL binaire J17 et ajoute deux opérations distinctes pour le
profil ASCII STL étroit décrit ici :

| Opération | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene3d.synthesize.ascii-stl-to-gltf` | `stl` (`scene.mesh`, `model/stl`, `stl`) → `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) | Analyse des facettes ASCII, quantification des sommets float32, puis création d'un glTF embedded J10. |
| `scene3d.analyze.embedded-gltf-to-ascii-stl` | `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) → `stl` (`scene.mesh`, `model/stl`, `stl`) | Validation du profil glTF J10 et sérialisation en ASCII STL canonique. |

Ici, « synthèse » signifie construire le document glTF à partir de triangles
déjà présents. « Analyse » signifie extraire la géométrie déclarée par un
glTF. Aucune opération ne génère une forme depuis une phrase, ne rend la scène
ou ne comprend la sémantique du maillage.

## Encodage et limites du fichier source

L'entrée est exclusivement ASCII 7-bit, sans BOM. Elle ne dépasse pas 8 Mio,
100 000 lignes physiques ou 64 Kio par ligne. LF et CRLF sont acceptés; CR
isolé est refusé. Ces fins de ligne peuvent être mélangées. Le plafond de
ligne compte le contenu avant LF/CRLF; un dernier LF facultatif ne crée pas
une ligne physique additionnelle. Les lignes vides ou ne contenant que des
espaces/tabs ASCII sont acceptées avant `solid`, entre les productions et
après `endsolid`; elles comptent dans le plafond de lignes. Aucun contenu
non-blanc ne peut suivre `endsolid`.

Les productions peuvent être indentées par des espaces/tabs et en contenir
autour des tokens. Les mots-clés sont sensibles à la casse et écrits en
minuscules. Entre tokens, un ou plusieurs espaces ou tabs ASCII sont requis.
Il n'y a pas de commentaires, commentaire en fin de ligne, ligne de continuation
ou record additionnel. Un BOM, une directive inconnue ou tout caractère non
ASCII fait refuser le fichier.

Les seuls lexèmes numériques acceptés suivent la grammaire ASCII décimale
suivante :

```text
[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?
```

Par exemple `3`, `-0`, `+.25` et `1.2e-3` sont des lexèmes numériques valides.
`NaN`, `Inf`, les nombres hexadécimaux, les underscores et les séparateurs de
milliers sont refusés. La valeur de chaque lexème est ensuite vérifiée comme
finie; les coordonnées de vertex ont en plus une valeur absolue maximale de
1 000 000.

## Grammaire ASCII STL prise en charge

Les mots entre chevrons sont des valeurs; chaque production structurelle
occupe une ligne propre. Les lignes blanches permises ne changent pas la
grammaire, y compris avant le premier mot-clé ou après le dernier.

```text
solid [name]
facet normal <nx> <ny> <nz>
outer loop
vertex <x> <y> <z>
vertex <x> <y> <z>
vertex <x> <y> <z>
endloop
endfacet
... (1 à 10 000 facettes)
endsolid [name]
```

Il doit y avoir exactement trois productions `vertex` dans chaque boucle; les
facettes ne peuvent pas être imbriquées ni contenir d'autres éléments. Le
compte de facettes est compris entre 1 et 10 000. Après la dernière ligne
`endsolid`, seules des lignes blanches peuvent rester; aucun contenu non blanc
n'est accepté. D'autres constructions courantes d'ASCII STL ne sont pas
prises en charge et sont refusées, elles ne sont pas supprimées en silence.

Le nom après `solid` est facultatif; celui après `endsolid` l'est aussi,
indépendamment. S'il existe, un nom contient uniquement des caractères ASCII
imprimables `U+0020`–`U+007E`; `#` est donc permis dans un nom littéral et
n'introduit pas de commentaire. Les espaces et tabs autour du nom sont retirés;
le contenu restant est conservé tel quel. Si un nom est fourni à `endsolid`,
il doit être identique au nom de `solid` après ce retrait, sensible à la casse.
Le nom final peut être absent même lorsque celui de départ est présent; un nom
final est refusé si `solid` n'en fournit pas. Les noms sont des métadonnées de
conteneur et ne sont pas transférés vers glTF.

Les normales de facettes du fichier source doivent être des nombres finis,
mais elles ne sont pas utilisées ou transférées. Pour chaque sommet, le
convertisseur quantifie les trois coordonnées en float32; chaque valeur doit
rester finie après cette conversion. Un triplet est ensuite dédupliqué à partir
des 12 octets float32 exacts, en gardant la première occurrence. L'ordre des
facettes et le winding sont conservés. `+0` et `-0` sont distincts au niveau
des bits. Les valeurs décimales trop petites pour donner une valeur float32
non nulle peuvent sous-déborder vers `+0` ou `-0`; des lexèmes distincts
peuvent aussi être arrondis au même triplet float32 puis dédupliqués. Un
résultat avec moins de 3 ou plus de 10 000 sommets distincts est refusé pour
respecter le profil glTF J10.

## Profil glTF, retour texte et pertes

Le glTF entrant et produit suit uniquement le profil J10
`embedded-triangle-mesh-v1` : document JSON `.gltf` ≤8 Mio, unique buffer
octet embarqué en base64 dont la taille décodée est ≤4 Mio, une scène, un node,
un mesh, une primitive `TRIANGLES`, `POSITION` float32 `VEC3`, indices uint16
`SCALAR`, et au plus 10 000 sommets et triangles. URI/buffers externes, `.glb`,
extensions, structures incohérentes, données non finies et champs hors profil
sont refusés.

Le retour glTF→ASCII écrit un nouvel artefact en LF, avec l'en-tête canonique
`solid OWOW` et `endsolid OWOW`. Il garde l'ordre et le winding des triangles,
recalcule chaque normale depuis les sommets float32, et écrit une normale
nulle pour une face dégénérée. Les valeurs sont rendues avec 9 chiffres
significatifs; les coordonnées float32 du glTF gardent ainsi assez de chiffres
pour retrouver la même valeur lors d'un reparsing décimal puis float32. La
sortie ASCII ne dépasse pas 8 Mio.

Un aller-retour ne conserve pas les octets source. ASCII→glTF perd le nom, les
lexèmes numériques originaux, la mise en page, les fins de ligne et les
normales source; les positions sont quantifiées en float32, de sorte que les
valeurs trop petites peuvent sous-déborder vers `+0` ou `-0` et que les valeurs
distinctes qui s'arrondissent au même triplet peuvent être fusionnées. Le
retour glTF→ASCII émet des décimaux canoniques et des normales recalculées.
Les champs glTF hors profil sont refusés; les champs facultatifs admis mais
non représentés dans le texte, comme `asset.generator`, ne sont pas restaurés.

Les unités ne sont ni déclarées, ni inférées, ni converties. Le plugin ne
garantit pas que le maillage soit manifold, étanche, sans trous ou
auto-intersections, imprimable ou accepté par un slicer. Jusqu'à 10 000
facettes peuvent être converties, alors que le rasteriseur J11 accepte au plus
256 triangles; les maillages plus grands ne sont donc pas composables dans ce
parcours image/vidéo sans réduction de géométrie distincte.

## Activation, ressources et validations différées

Le plugin utilise uniquement la bibliothèque standard, sans réseau, GPU,
dépendance 3D ou outil externe. L'activation exige le consentement explicite
au fingerprint du plugin, et chaque opération son approbation. La synthèse
ASCII→glTF est déterministe/cacheable selon la clé/version/environnement du
runtime. Le cache glTF→ASCII est désactivé tant que l'environnement mathématique
local utilisé pour calculer les normales n'est pas fingerprinté. Les
estimations de ressources sont indicatives : les limites de données ne sont
pas une sandbox et ne garantissent pas de plafond dur de CPU ou de RSS.

Aucune conversion, validation géométrique ou comparaison de fichiers n'a été
exécutée pendant le développement. Tous les contrôles comportementaux restent
**`DEFERRED_USER`** jusqu'à l'achèvement du projet et une demande ultérieure.

## Références et inspirations

La Library of Congress décrit les formats ASCII et binaire STL ainsi que la
famille STL : [ASCII STL](https://www.loc.gov/preservation/digital/formats/fdd/fdd000506.shtml),
[STL binaire](https://www.loc.gov/preservation/digital/formats/fdd/fdd000505.shtml)
et [famille STL](https://www.loc.gov/preservation/digital/formats/fdd/fdd000504.shtml).
Ces références documentent le format général; le profil OWOW ci-dessus est
volontairement plus étroit.

La [spécification Khronos glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)
est la référence du glTF cible. Les projets [numpy-stl](https://github.com/wolph/numpy-stl)
([licence BSD-3-Clause](https://github.com/wolph/numpy-stl/blob/main/LICENSE),
avec NumPy comme dépendance) et
[Trimesh](https://github.com/mikedh/trimesh)
([licence MIT](https://github.com/mikedh/trimesh/blob/main/LICENSE), avec des
dépendances optionnelles) servent uniquement de repères d'écosystème. Aucune
dépendance, code, texte ou asset n'est repris de ces projets ou spécifications.
