# Grille d’acceptation — Jalon 25

## Portée et statut

Le plugin facultatif `examples/plugins/ply_reference/` convertit un profil
étroit de maillage PLY ASCII 1.0 vers l’OBJ triangulaire de J15 et ce profil
OBJ vers un PLY ASCII canonique. Il utilise la bibliothèque standard de
Python et conserve l’ordre et le winding des faces.

**Toutes les validations comportementales restent `DEFERRED_USER`.** Cette
grille est documentaire : elle ne contient aucun test exécutable. Aucun test,
build, install, import OWOW, CLI, runtime, handler, plugin, conversion de
fichier PLY/OBJ/glTF, rendu ou outil externe n’est lancé pendant le jalon. Les
seuls contrôles autorisés sont la revue statique des fichiers et
`git diff --check`.

## Contrats, ports et formats

| Opération | Entrée → sortie | Attendu statique | Validation comportementale |
| --- | --- | --- | --- |
| `scene3d.convert.ascii-ply-to-wavefront-obj` | Un artefact `scene.3d`, `text/plain`, format `ply-ascii-1.0`, port `ply` → un nouvel artefact `scene.3d`, `text/plain`, format `obj`, port `obj` | Analyse seulement le profil PLY décrit ci-dessous; convertit les indices de faces 0-based vers OBJ 1-based. | `DEFERRED_USER` — découverte explicite du plugin, parsing PLY, conversion et rejets hors profil. |
| `scene3d.convert.wavefront-obj-to-ascii-ply` | Un artefact `scene.3d`, `text/plain`, format `obj`, port `obj` → un nouvel artefact `scene.3d`, `text/plain`, format `ply-ascii-1.0`, port `ply` | Valide le profil OBJ de J15; écrit des indices PLY 0-based. | `DEFERRED_USER` — parsing OBJ, conversion, limites et refus fail-closed. |

Chaque opération accepte exactement un artefact sur son port d’entrée, émet
exactement un artefact neuf et n’accepte aucun paramètre libre. Les octets de
la source restent intacts. Le plugin et son handler sont facultatifs; ils ne
doivent pas être chargés implicitement. L’identifiant de format est déclaré
par le contrat et ne découle pas de l’extension du fichier.

## Profil PLY ASCII 1.0

Le fichier est ASCII strict avec LF ou CRLF et aucun BOM. Son header utilise
exactement cet ordre et cette syntaxe (espaces simples pour les lignes
structurelles) :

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

Zéro ou plusieurs commentaires ASCII bornés `comment` ou `comment <texte
ASCII imprimable>` peuvent apparaître seulement après `format ascii 1.0` et
avant `element vertex`. Ils ne sont jamais interprétés et sont perdus. Aucun
commentaire n’est admis dans les données. Les headers binaires little-endian
ou big-endian, `obj_info`, éléments ou propriétés supplémentaires, ordre
différent et déclarations inconnues sont refusés.

Les propriétés de sommets sont exactement `x`, `y`, `z`, dans cet ordre. Le
type de chaque axe est l’un des suivants :

| Type déclaré | Sens numérique | Attendu statique | Validation comportementale |
| --- | --- | --- | --- |
| `float` / `float32` | IEEE-754 binary32 | Le token décimal est lu puis quantifié en binary32. Overflow, résultat non fini et valeur non nulle arrondie à zéro sont refusés; les sous-normaux binary32 non nuls et représentables sont admis. | `DEFERRED_USER` — type effectif, limites, arrondis, subnormaux et sous-débordement. |
| `double` / `float64` | IEEE-754 binary64 | Le token est converti en binary64. Une valeur non finie ou non nulle sous-débordant vers zéro est refusée; un sous-normal binary64 non nul représentable reste admissible. | `DEFERRED_USER` — type effectif, limites et nombres non représentables. |

Les valeurs numériques sont des tokens décimaux complets et doivent respecter
`|x|`, `|y|`, `|z| ≤ 1 000 000` avant et après la conversion du type déclaré.
Le header déclare `N` sommets avec `3 ≤ N ≤ 10 000` et `M` faces avec
`1 ≤ M ≤ 10 000`.

Après `end_header`, le fichier contient exactement N lignes de sommets, puis
exactement M lignes de faces. Une ligne de sommet a exactement trois
scalaires séparés par des espaces ou tabulations. Une ligne de face a
exactement `3 i j k`; `3` est le compte uchar et les indices proviennent de la
propriété `int`, mais ce profil n'accepte que des tokens décimaux non signés
dans la plage valide `0..N-1`. Les indices sont 0-based et doivent référencer
des sommets existants. Les zéros en tête des comptes ou indices ne changent
pas leur valeur. Les lignes vides, lignes de données supplémentaires,
commentaires hors header, comptes invalides, triangles incomplets, faces non
triangulaires et indices hors plage sont refusés.

Le PLY source et le résultat sont limités à 8 MiB, 100 000 lignes physiques
et 65 536 octets par ligne. Le nombre de sommets et de triangles est borné
comme ci-dessus; les limites ne garantissent pas un confinement dur du CPU ou
du RSS.

## Profil OBJ de J15

L’entrée OBJ suit le sous-ensemble accepté par le parser J15 : texte UTF-8
valide sans U+FEFF/BOM nulle part, LF ou CRLF, sans CR isolé; au plus 8 MiB,
100 000 lignes physiques et 65 536 octets UTF-8 par ligne. Les lignes vides
composées d’espaces/tabulations et les commentaires complets `#` sont
ignorés; le texte de commentaire peut être UTF-8 et est ignoré avant le
contrôle des caractères/directives. U+FEFF/BOM reste interdit partout. Un
commentaire complet est ignoré même s’il contient des caractères de contrôle
ou se termine par `\`. Les lignes géométriques `v` et `f` doivent être ASCII.

Le profil accepte seulement :

- `v x y z` avec trois tokens numériques finis et des valeurs absolues au
  plus 1 000 000;
- `f i j k` avec trois indices positifs globaux 1-based vers des sommets
  déjà déclarés. Les indices décimaux ASCII peuvent avoir des zéros en tête;
  slash, signe, zéro et références vers des sommets futurs sont refusés.

Les commentaires inline, autres directives, quads/n-gons, continuations par
antislash dans les records `v`/`f`, `vt`, `vn`, couleurs, matériaux, groupes,
noms d’objets, courbes, points, lignes et records inconnus sont refusés. Les
seules lignes blanches ignorées sont celles composées uniquement d’espaces
ASCII ou de tabulations ASCII. Après avoir ignoré ces lignes et les
commentaires complets, chaque ligne géométrique non vide refuse les caractères
C0 `U+0000..U+001F` sauf TAB `U+0009`, ainsi que DEL `U+007F`; une ligne
géométrique qui ne produit aucun token est refusée proprement. Cette règle de
contrôle est volontairement plus stricte que le découpage générique de
whitespace de Python/J15; les espaces et tabulations comme séparateurs restent
admis.

Chaque opération impose `3..10 000` sommets, `1..10 000` triangles et des
coordonnées absolues au plus `1 000 000`. Pour les tokens OBJ, le bridge lit la
valeur en binary64 et préserve cette valeur dans le PLY canonique `double`.
Un token décimal mathématiquement non nul qui sous-débordera déjà à zéro lors
de la conversion binary64 est accepté comme zéro parsé; cette perte est
déclarée. L’opération J15 OBJ→glTF constitue une arête distincte et quantifie
les positions en float32; le bridge J25 ne fait pas cette quantification.

## Sorties, ordre, winding et pertes

PLY→OBJ émet un OBJ ASCII canonique contenant des lignes `v x y z`, puis des
lignes `f i j k`; il convertit les indices PLY 0-based en indices OBJ
1-based. OBJ→PLY émet un header PLY canonique avec des propriétés
`double x`, `double y`, `double z`, puis
`property list uchar int vertex_indices`; les données contiennent les
sommets suivis des faces avec indices 0-based. Les deux directions préservent
l’ordre des sommets, l’ordre des faces et le winding. Les sorties sont
complètement produites et bornées avant exposition comme nouveaux artefacts.

Les conversions ne préservent pas les octets source, commentaires, lignes
vides, espacements, fins de ligne, ordre/forme lexicale du header, ni le type
scalaire PLY original. Les propriétés `float` PLY sont quantifiées binary32
puis écrites en OBJ comme valeur décimale correspondante; le PLY canonique
depuis OBJ déclare `double`. Les valeurs `double` PLY restent binary64 dans
la conversion directe PLY→OBJ→PLY. Un OBJ provenant de l’export glTF J15 a
des nombres à 9 chiffres significatifs suffisants pour un retour float32,
mais convertir ces tokens en PLY `double` ne restaure pas l’encodage binary32
au bit près. Il n’existe aucune promesse de round-trip lexical, binaire ou
exact pour toutes les chaînes du graphe.

Le graphe peut composer PLY↔OBJ avec le convertisseur OBJ↔glTF J10/J15 selon
les capacités disponibles. J15 applique sa propre quantification float32
sur OBJ→glTF. Le rasterizer J11 ajoute son plafond de 256 triangles et rejette
certaines géométries, notamment des triangles dégénérés après sa
quantification. Un mesh valable pour J25 peut donc ne pas être rendable par
J11. J25 ne fait ni rendu, ni CAO B-Rep/STEP/IGES, ni mesure, ni
interprétation d’unités, ni garantie de fabricabilité ou d’imprimabilité.

| Revue statique attendue | Validation comportementale |
| --- | --- |
| Les manifestes, handlers, README et guides concordent sur IDs, directions, ports, kinds, media types, formats, cardinalités, paramètres et sorties neuves. | `DEFERRED_USER` |
| Le parser PLY applique le header exact, les aliases, types numériques et conversions documentées, les comptes, les limites et les rejets des formats/éléments/propriétés non pris en charge. | `DEFERRED_USER` |
| Le parser OBJ suit le profil lexical et les caps J15 pour v/f, indices, commentaires et lignes, avec le garde-fou de J25 qui rejette les contrôles C0 (sauf TAB) et DEL dans les records géométriques après avoir ignoré lignes blanches SP/HT et commentaires complets. | `DEFERRED_USER` |
| Les conversions conservent ordre et winding, convertissent les indices 0-based↔1-based, respectent les pertes float32/binary64 et bornent les sorties avant publication. | `DEFERRED_USER` |
| Les sources ne sont jamais modifiées; aucune dépendance, ressource externe, réseau, GPU, outil CAO ou interprétation sémantique n’est introduit. | `DEFERRED_USER` |
| Le raccord glTF J10/J15 et le rendu J11 ne sont annoncés qu’avec leurs contraintes distinctes, notamment la perte float32 et le cap J11 à 256 triangles. | `DEFERRED_USER` |

Aucune validation comportementale ou automatisée n’est marquée réussie. La
grille et `git diff --check` ne vérifient ni parsing réel, ni conversion, ni
composition du planificateur, ni rendu. Les benchmarks et licences consignés
dans `ROADMAP.md` sont des références conceptuelles seulement; aucun code,
texte, asset, binaire ou dépendance benchmark n’est repris.
