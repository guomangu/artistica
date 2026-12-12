# PLY ASCII ↔ Wavefront OBJ (Jalon 25)

Le plugin facultatif `examples/plugins/ply_reference/` relie un profil de
maillage PLY ASCII 1.0 à l'OBJ triangulaire déjà déclaré par J15. Il utilise
la bibliothèque standard de Python uniquement; il ne charge ni moteur 3D,
outil de CAO, bibliothèque média, modèle, GPU ou service réseau.

## Contrats

| Opération | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene3d.convert.ascii-ply-to-wavefront-obj` | `ply` (`scene.3d`, `text/plain`, `ply-ascii-1.0`) → `obj` (`scene.3d`, `text/plain`, `obj`) | Parse le profil PLY déclaré et écrit un OBJ triangulaire canonique. |
| `scene3d.convert.wavefront-obj-to-ascii-ply` | `obj` (`scene.3d`, `text/plain`, `obj`) → `ply` (`scene.3d`, `text/plain`, `ply-ascii-1.0`) | Valide le profil OBJ J15 et écrit un PLY ASCII canonique. |

Chaque opération prend exactement un artefact, n'a aucun paramètre et produit
un nouvel artefact. Les artefacts et leurs sources restent séparés; les
octets source ne sont jamais modifiés. Le plugin doit être explicitement
consenti et chargé. Le format est déclaré par un adaptateur, pas déduit d'une
extension; sans adaptateur, un autre PLY ou OBJ reste opaque.

## Profil PLY accepté

Le fichier est ASCII, avec fins de ligne LF ou CRLF, taille ≤8 Mio, ≤100 000
lignes physiques et ≤65 536 octets par ligne. Le header a exactement cette
structure et cet ordre :

```text
ply
format ascii 1.0
element vertex N
property float x
property float y
property float z
element face M
property list uchar int vertex_indices
end_header
```

Les lignes `comment` sont zéro ou plusieurs et peuvent être omises. Elles sont
admises uniquement entre `format ascii 1.0` et `element vertex`; la forme est
`comment` seule ou `comment ` suivie de caractères ASCII imprimables. Elles
sont perdues dans la conversion et ne servent jamais à inférer des unités ou
une sémantique. Les lignes vides, tabs/contrôles dans le header, `obj_info`,
les autres éléments, propriétés, variantes d'ordre et déclarations inconnues
sont refusés. Les lignes structurelles utilisent les espaces uniques montrés
ci-dessus. `N` et `M` sont des entiers non signés ASCII `[0-9]+` (zéros en
tête admis), et leurs plafonds sont vérifiés avant de lire les données.

`N` doit être compris entre 3 et 10 000, `M` entre 1 et 10 000. Chaque sommet
est ensuite exactement une ligne de trois valeurs X/Y/Z dans l'ordre des
propriétés, avec espaces ou tabs comme séparateurs. Les nombres sont des
tokens décimaux complets : signe `+`/`-` facultatif, chiffres avec point
décimal facultatif ou point initial, puis exposant `e`/`E` facultatif et son
signe facultatif. Chaque face est exactement une ligne `3 i j k`: le compte de
la liste vaut 3 et les indices PLY sont des entiers non signés ASCII `[0-9]+`
(zéros en tête admis), 0-based et doivent référencer des sommets existants. Il
y a d'abord exactement N lignes de sommets, puis exactement M lignes de faces.
Les lignes vides, commentaires, valeurs supplémentaires, propriétés de données ou
enregistrements finaux supplémentaires sont refusés. Les faces non
triangulaires et les nuages de points sans faces ne font pas partie du profil.

Pour chaque propriété X, Y ou Z, les types acceptés sont `float`/`float32`
comme binary32 IEEE, ou `double`/`float64` comme binary64 IEEE. Chaque
coordonnée doit être finie et sa valeur décodée doit respecter `|coordonnée|
≤1 000 000`. Les types `float`/`float32` sont réellement quantifiés en float32;
un dépassement, une valeur non finie ou un non-zéro arrondi à zéro est refusé,
tandis qu'un sous-normal non nul représentable reste accepté. Les types
`double`/`float64` sont lus en binary64; une valeur non finie, hors limites ou
non nulle qui sous-déborde vers zéro est refusée. Les propriétés binaires,
couleurs, normales, coordonnées UV, couleurs de faces, matériaux, unités et
autres données sémantiques ne sont pas représentées et sont refusées plutôt
que supprimées silencieusement.

## Profil OBJ accepté

L'entrée OBJ suit le parser strict de J15. C'est du texte UTF-8 valide sans
BOM où que ce soit, avec LF ou CRLF; CR isolé refusé; ≤8 Mio, ≤100 000 lignes
physiques et ≤65 536 octets par ligne UTF-8. Les lignes vides et commentaires
complets `#` sont ignorés; leur texte peut être UTF-8 et contenir des
caractères de contrôle, et n'est pas recopié. Une ligne de commentaire complète
est ignorée même si elle se termine par `\`. Après ces lignes ignorées, les
records de données sont ASCII et refusent U+0000–U+001F sauf TAB, ainsi que DEL.
Cette restriction de contrôle est plus étroite que le découpage whitespace
général de J15. Les seuls records sont :

- `v x y z` avec exactement trois nombres finis dont les valeurs absolues ne
  dépassent pas 1 000 000;
- `f i j k` avec trois entiers positifs globaux référençant des sommets déjà
  définis. Les indices OBJ commencent à 1; les zéros en tête que J15 accepte
  sont aussi acceptés.

Le maillage doit contenir 3–10 000 sommets et 1–10 000 triangles. Les
commentaires inline, continuations de ligne par antislash dans les records
`v`/`f`, slash/indices négatifs ou relatifs, sommets définis après une face,
quadrilatères, `vt`,
`vn`, couleurs, matériaux, groupes, noms d'objets, courbes, points, lignes et
directives inconnues sont refusés. Le pont lit chaque coordonnée OBJ en
binary64 et conserve cette valeur lue dans son PLY `double`. Si un token non
nul sous-déborde déjà en zéro à la lecture binary64, cette perte de valeur est
connue; J15 accepte le comportement de conversion numérique correspondant.

## Sorties canoniques, précision et composition

PLY→OBJ écrit les lignes de sommets dans l'ordre avec des indices OBJ
1-based; les faces restent dans le même ordre et le même winding. Les valeurs
PLY `float`/`float32` ont déjà été arrondies en binary32 avant l'écriture; les
valeurs `double`/`float64` sont écrites en représentation décimale courte qui
retrouve leur valeur binary64. OBJ→PLY convertit les indices vers 0-based et
écrit les trois propriétés comme `double` dans l'ordre X/Y/Z, suivies de
`property list uchar int vertex_indices`. Le writer émet un header PLY
canonique sans commentaires, puis les valeurs et triangles en ordre source,
avec des fins LF et une ligne finale LF.

L'ordre des sommets/faces et le winding sont conservés, mais aucune direction
ne garantit un aller-retour à l'octet : les commentaires PLY/OBJ, espaces,
fins de ligne, type scalaire source et orthographe numérique ne sont pas
préservés. Une propriété PLY float devient un nombre binary32 promu pour l'OBJ;
la sortie PLY canonique `double` décrit cette valeur quantifiée sans prétendre
que le type source a été conservé. Une propriété PLY double reste binary64
dans le pont direct PLY→OBJ→PLY. Les conversions ne constituent pas une
promesse de réversibilité de toutes les chaînes du graphe.

Le graphe peut composer `PLY → OBJ → glTF J10`; lors de l'opération J15
OBJ→glTF, les coordonnées sont quantifiées en float32 et les indices glTF
deviennent 0-based. Un maillage accepté en PLY/OBJ peut donc perdre une
précision binary64 à cette étape. La sortie glTF puis OBJ de J15 n'est pas
garantie de revenir à l'octet ni aux tokens du PLY initial. J11 impose en plus
au plus 256 triangles et rejette ses cas dégénérés; un maillage de plus de
256 triangles peut être convertible mais non rendable par cette opération.

Les plafonds sont des bornes d'entrée/sortie, pas un confinement système dur
du temps CPU ou du RSS. Le plugin n'est ni un moteur de CAO B-Rep, ni un
slicer; il ne garantit pas la fabricabilité ou l'imprimabilité.

## Références et validation différée

La [Library of Congress](https://www.loc.gov/preservation/digital/formats/fdd/fdd000501.shtml)
décrit PLY comme un format de maillages et de nuages de points à éléments et
propriétés, avec variantes ASCII et binaires. Le projet ne prend ici qu'un
profil ASCII très étroit. [`plyfile`](https://github.com/dranjan/python-plyfile)
fournit un exemple conceptuel de lecteur/écrivain, mais dépend de NumPy; sa
licence GPL-3.0-or-later est vérifiée et consignée dans `ROADMAP.md`. Il n'est
ni ajouté ni repris. Le profil de topologie glTF est aligné sur la
[spécification Khronos glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html).
Aucun code, texte, asset ou dépendance benchmark n'est copié.

Toutes les validations comportementales restent **`DEFERRED_USER`**. Ce guide
documente le contrat attendu; aucune conversion PLY/OBJ/glTF, aucun rendu,
test, build, import OWOW, commande CLI, handler ou plugin n'a été exécuté
pendant le développement.
