# Inspecter les adaptateurs OWOW

OWOW distingue les formats déclarés, les opérations réellement fournies par
le noyau et les fonctions qui nécessitent un adaptateur facultatif. Le
formateur de présentation ne charge aucun module, ne vérifie pas quels paquets
sont installés et ne lit pas les fichiers multimédias.

## Inventaire déclaratif

`format_adapter_inventory(manifests, requested_formats=...)` accepte des
manifestes ou des objets de contrat par leur structure publique. Il affiche les
formats, les directions (`analyze`, `synthesize`, `convert`, `package`), les
ports, les capacités, les dépendances déclarées, la disponibilité déclarée de
l'implémentation et les pertes. `format_format_support(format, manifests)`
explique si un adaptateur cite ce format; en son absence, le format reste
opaque. La comparaison porte sur les identifiants de format déclarés, jamais
sur l'extension d'un nom de fichier.

Exemple conceptuel, sans découverte ni exécution :

```python
from owow.presentation.adapters import format_adapter_inventory

summary = format_adapter_inventory(
    manifests,
    requested_formats=("rfc4180-utf8", "video/mp4", "vendor/unknown"),
)
```

Les objets `manifests` doivent déjà avoir été fournis par l'appelant. Ce
formateur ne les découvre pas et ne déclenche pas leur chargement. Une mention
« implémentation déclarée » signifie qu'un handler est référencé dans le
manifeste; elle n'affirme pas qu'une opération a été exécutée. Une dépendance
facultative affichée n'est ni installée ni importée par l'inventaire.

## Opérations textuelles natives

Les adaptateurs déterministes natifs déclarent des contrats distincts. Ils
appliquent des opérations structurelles ou de représentation; ce ne sont pas
des modèles de compréhension sémantique.

| Contrat | Direction et formats | Effet déclaré | Limite/perte déclarée |
| --- | --- | --- | --- |
| `text.analyze.statistics` | `analyze`, UTF-8 → JSON | Produit des statistiques textuelles déterministes. | Le rapport ne restitue pas le texte source. |
| `text.synthesize.concat` | `synthesize`, fragments UTF-8 → UTF-8 | Concatène les fragments dans leur ordre d'entrée. | Les frontières entre fragments ne sont pas conservées. |
| `json.analyze.structure` | `analyze`, JSON → JSON | Décrit la structure JSON. | Rapport structurel seulement; il ne conserve pas la forme lexicale d'origine. |
| `json.synthesize.array` | `synthesize`, plusieurs valeurs JSON → tableau JSON | Assemble les valeurs en tableau. | L'assemblage n'est pas déclaré comme inverse exact. |
| `json.convert.canonicalize` | `convert`, JSON → JSON canonique | Produit une représentation JSON déterministe. | Espaces, ordre/forme lexicale et autres choix de représentation peuvent changer. |
| `csv.analyze.table` | `analyze`, CSV RFC 4180 UTF-8 → JSON | Produit un rapport sur la table. | Le rapport ne restitue pas le document CSV. |
| `csv.convert.to-json-records` | `convert`, CSV → enregistrements JSON | Convertit les cellules en valeurs d'enregistrements. | Le quoting et les fins de ligne d'origine sont perdus. |
| `csv.synthesize.from-json-records` | `synthesize`, enregistrements JSON → CSV | Sérialise des enregistrements selon le contrat. | La représentation JSON source n'est pas conservée. |
| `svg.analyze.structure` | `analyze`, SVG → JSON | Extrait des éléments structurels déclarés. | L'analyse ne réalise pas le rendu; les pertes sont inconnues. |
| `svg.synthesize.primitives` | `synthesize`, description JSON → SVG | Écrit les primitives documentées par le contrat. | Ne réalise aucun rendu et ne prend pas en charge les constructions non déclarées. |

Ces directions ne s'inversent pas automatiquement. Le planner ne peut choisir
qu'un contrat dont les formats et ports correspondent; une opération retour
doit être explicitement déclarée. Les rapports d'analyse sont des dérivés, pas
des copies réversibles de leur source.

## Plugin facultatif SVG simple → primitives (J26–J27)

Le plugin standard-library `examples/plugins/svg_primitive_reference/`
déclare `scene2d.analyze.svg-to-primitives`: un artefact
`svg_document` (`image/svg+xml`, format `svg+xml`) devient un nouvel artefact
`svg_primitive_spec` (`application/json`, format `json`). Le résultat peut
ensuite entrer dans le synthétiseur natif `svg.synthesize.primitives`, dont le
port `scene` attend ce même kind, media type et format. Cette seconde arête
est celle du noyau; le plugin ne duplique pas la synthèse.

| Capacité | Profil déclaré | Refus notables |
| --- | --- | --- |
| Racine | `svg`, dimensions numériques positives sans unité; `viewBox` absent ou égal numériquement à `0 0 width height` | Attribut de racine inconnu, dimensions invalides, unité ou namespace étranger/mixte |
| Formes directes | `rect`, `circle`, `ellipse`, `line`, `polygon`, `polyline` | Groupes, nesting, texte visible, script, tags inconnus |
| Chemins J27 | `<path>` avec M/m, L/l, H/h, V/v, C/c, S/s, Q/q, T/t, Z/z; Bézier aplatis vers `polyline` ou `polygon` | A/a, deuxième moveto, sous-chemins multiples, Z non terminal, tokens invalides/tronqués |
| Présentation | `fill`/`stroke` parmi les couleurs simples supportées, `stroke-width`, `opacity` | CSS, héritage, `style`, URI externe, attribut inconnu ou namespacé |
| Ressources | XML UTF-8 strict, ≤8 Mio, profondeur ≤16, ≤1 000 formes et ≤10 000 paires de points | BOM, UTF-16, DTD/ENTITY, références externes, valeurs non finies ou hors cap |

Les listes `points` deviennent des paires numériques JSON. Les nombres sont
finis, d'une valeur absolue ≤1 000 000; tailles de racine et attributs de
longueur/rayon soumis au profil doivent aussi être positifs. Les formes
conservent leur ordre dans `elements`; les commentaires, espaces et lexèmes
XML, la déclaration, les préfixes et l'ordre lexical des attributs sont
normalisés ou perdus. Les constructions non représentables sont refusées,
jamais supprimées silencieusement. La synthèse native écrit un nouveau SVG,
mais aucune identité XML ou restitution octet par octet n'est promise.

J27 autorise `path` seulement dans un profil de tracé unique décrit dans le
[guide SVG ↔ primitives](svg-primitive-bridge.md). Les courbes cubiques et
quadratiques sont approximées à ≤0,25 unité utilisateur par subdivision
déterministe (profondeur ≤16 et ≤256 segments par courbe); si la tolérance ne
peut être atteinte, l'opération entière échoue. Les lettres de commande,
segments de chemin d'entrée et segments du résultat ont chacun un plafond
distinct de 10 000, en plus des 10 000 paires de points JSON totales. Les
lignes restent exactes; commandes et
lexèmes de chemin sont perdus au profit des points résultants. Les arcs, les
chemins composés, les trous, `fill-rule`, CSS et transforms restent refusés.
Le plugin reste standard-library et ne rend pas le tracé; les estimations de
ressources ne confinent pas durement le CPU/RSS. Les validations de J27 restent
**`DEFERRED_USER`**.

Ce n'est pas un lecteur ni un moteur de rendu SVG général. Il n'interprète pas
de prose, ne traite ni filtre, animation, police ou ressource externe, et ne
calcule pas le rendu visuel. Le plugin reste facultatif, explicitement consenti
et chargé uniquement lors d'une invocation autorisée. Les caps d'entrée ne
confèrent pas de confinement dur du CPU/RSS. Consulter le
[guide SVG ↔ primitives](svg-primitive-bridge.md); toutes les validations de
comportement restent **`DEFERRED_USER`**.

## Sorties de ports multi-artefacts

Le contrat d'un handler associe ses sorties aux ports par un mapping
`port_id → AdapterOutput | AdapterOutputBatch`. Un `AdapterOutput` simple est
un flux de chunks `bytes` qui produit un artefact pour ce port. Si le port
produit plusieurs artefacts, le handler renvoie
`AdapterOutputBatch(streams: tuple[Iterable[bytes], ...])` : chaque élément de
`streams` est le flux indépendant d'un artefact, dans l'ordre des
`PlannedArtifact` du port. Il ne faut pas concaténer plusieurs artefacts dans
un même flux. Le type se trouve dans `owow.adapters.base` :

```python
from owow.adapters.base import AdapterOutputBatch
```

Le nombre de flux doit correspondre exactement au nombre de `PlannedArtifact`
prévu pour le port. Le planner actuel génère ce nombre à partir de
`port.min_artifacts`. Un flux manquant ou supplémentaire fait échouer l'étape
avec `output_stream_count_mismatch`; le runtime ne publie pas de sous-ensemble
des sorties de cette étape.

Les budgets s'appliquent aux flux et aux étapes :

| Limite | Portée |
| --- | --- |
| `max_output_bytes_per_artifact` | Octets émis dans le flux d'un artefact. |
| `max_total_output_bytes_per_step` | Octets cumulés des sorties d'une étape. |
| `max_total_output_bytes_per_plan` | Octets cumulés des sorties du plan. |
| `max_output_chunk_bytes` | Taille maximale d'un chunk de sortie. |
| `max_output_streams_per_step` | Nombre maximal de flux d'artefacts rendus par étape. |
| `max_output_chunks_per_step` | Nombre maximal de chunks comptés pour l'ensemble des sorties d'une étape. |

Le runtime vérifie les cardinalités et budgets pendant le streaming. Une erreur
du handler ou un dépassement/cardinalité incorrecte avant publication rejette la
sortie concernée sans artefact partiel. Les flux sont validés avant leur
publication, mais l'enregistrement en base des artefacts n'est pas atomique en
lot : une panne pendant les écritures séquentielles peut laisser des artefacts
partiels liés au run `running`. Le blocage expose alors
`partial_output_artifact_ids`, `outputs_final=false`, `retryable=true` et le
`run_id`; ces artefacts sont provisoires et ne doivent pas être pris pour des
sorties finales avant la reprise/réconciliation du run. Cette section décrit le
contrat et ne lance ni handler ni transformation.

## Sondage des formats image, audio et 3D

Le manifeste du sondage média marque `probe_only=true`. Il reconnaît les
signatures et ne lit qu'une quantité bornée de données pour relever les
métadonnées structurelles annoncées :

| Format déclaré | Ce que le sondage peut signaler | Ce qu'il ne fait pas |
| --- | --- | --- |
| PNG | Signature et champs structurels de l'en-tête, comme dimensions et profondeur déclarées. | Aucun décodage de pixels, rendu, OCR ou interprétation des calques. |
| JPEG | Marqueurs et dimensions structurelles quand un en-tête compatible est présent. | Aucun décodage d'image, OCR ni analyse sémantique. |
| WAV | En-tête RIFF/WAVE et champs de format audio déclarés. | Aucun décodage des échantillons, lecture, transcription ou séparation de sources. |
| glTF | Structure JSON et références déclarées si le document tient dans le budget de lecture. | Aucun chargement de textures, calcul de scène, rendu ou export. |
| GLB | Signature, version, longueur et chunk JSON dans les limites de lecture. | Aucun rendu 3D, accès réseau aux dépendances ou interprétation visuelle. |
| STL | Reconnaissance ASCII/binaire; l'ASCII est sondé sur un échantillon borné, le binaire via en-tête et longueur. | Aucun rendu, réparation de maillage, CAO ou déduction d'intention de conception. |

Le budget du sondage est limité à 1 Mio par défaut, configurable jusqu'à 8 Mio
par appel. Le sondage STL ASCII ne lit qu'un échantillon de 65 536 octets.
Ces sondages peuvent indiquer qu'un fichier ressemble structurellement à un
format connu; ils ne garantissent pas que le fichier est complet, valide pour
toutes les variantes ni lisible par un décodeur. Un format non reconnu reste
opaque et peut être conservé comme artefact sans prétendre le comprendre.

## Formats sans adaptateur

Le noyau ne décode ni n'encode vidéo. Il ne rend pas les scènes 3D, ne convertit
pas la CAO et ne réalise pas d'analyse sémantique d'image, d'audio ou de vidéo.
Ces opérations exigent un contrat distinct et un plugin qui déclare ses formats,
capacités, pertes, dépendances, besoins réseau/GPU et coût. J5 fournit un
lifecycle d'activation explicite : l'opérateur inspecte le manifeste, accepte
son fingerprint, puis le runtime peut lier les handlers déclarés à cette
invocation. L'activation n'installe aucune dépendance et ne rend pas les codecs
ou moteurs indisponibles présents par magie; les formats et opérations
correspondants restent bloqués s'ils ne sont pas installés et liés. Les plugins
s'exécutent en processus et ne sont pas confinés par une sandbox. L'inventaire
n'installe, n'importe ni ne charge ces plugins.

Un nom de fichier tel que `clip.mp4` ne prouve pas qu'un fichier est une vidéo
valide et n'ajoute pas de chemin de transformation. Sans signature ou contrat
compatible, le fichier reste opaque. De même, voir `video/mp4` dans un manifeste
ne veut pas dire que le noyau sait décoder ou rendre ce format.

## WAV PCM16 : rapport et gain (J136–J140, plugin facultatif)

Le plugin standard-library `examples/plugins/pcm_wav_reference/` expose
`audio.analyze.pcm16-wav-signal-report`: un WAV PCM16 RIFF/WAVE strict du profil
J12 devient un artefact `analysis_report` JSON versionné
`owow-pcm16-signal-report-v1`. L'entrée est limitée à 8 Mio et 30 secondes;
chaque rapport tient dans 16 Kio. Les métriques sont globales par canal et dans
des fenêtres d'une seconde avec indices de frames inclusifs/exclusifs; une
dernière fenêtre peut être plus courte.

Le rapport donne la crête d'échantillon, le RMS, le décalage DC et le nombre
exact de samples `-32768`/`32767`, séparément par canal. Les trois grandeurs
normalisées sont des entiers ppm par rapport à l'amplitude PCM pleine échelle
32 768, avec arrondi au plus proche et égalités éloignées de zéro; le silence
numérique pur donne des zéros finis. Les valeurs pleine échelle sont seulement
des observations d'échantillons, pas une preuve de clipping perceptuel. Le
contrat ne déclare ni LUFS, ni true-peak, ni détection de silence, paroles,
rythme, notation de qualité ou modification du WAV. Voir le
[guide WAV PCM](wav-pcm.md#rapport-technique-de-signal-pcm16-j136).

Chaque entrée de métrique inclut `sample_count`, le nombre de frames/samples
pris pour ce canal : `frame_count` pour l'ensemble du WAV, ou
`frame_end_exclusive - frame_start` pour un bucket. `full_scale_sample_count`
est donc toujours ≤ `sample_count`; même lorsque le signal est nul,
`sample_count` conserve la longueur mesurée tandis que les mesures d'amplitude
et le compte pleine échelle valent zéro.

J139 ajoute le schéma fermé JSON Schema Draft 2020-12 plugin-owned
[`pcm16-signal-report.schema.json`](../../examples/plugins/pcm_wav_reference/pcm16-signal-report.schema.json)
pour `owow.pcm16-wav-signal-report.v1`. Il décrit les clés, constantes, types
et plages structurelles, ferme les objets et borne les tableaux de métriques
et de fenêtres. La limite sérialisée de 16 Kio reste une responsabilité de
l'opération/manifeste. Le schéma ne prouve pas les relations entre tableaux et
champs : alignement des métriques avec le nombre de canaux, couverture et
ordre des fenêtres, égalité de `window_frames` avec `sample_rate`, règles de
`sample_count`, compte pleine échelle ou formules des mesures. Ces invariants
relèvent de la sémantique du rapport et ne sont pas déclarés comme garantis
par JSON Schema seul. Le writer et son format restent inchangés; les
validations comportementales demeurent **`DEFERRED_USER`**.

### Gain linéaire borné (J140)

`audio.process.pcm16-wav-linear-gain` prend un WAV PCM16 J12 sur `wav` et
produit un nouveau WAV canonique sur `processed_wav`; l'artefact source reste
inchangé. Il exige uniquement `gain_ppm`, entier dans l'intervalle inclusif
`[0, 4 000 000]`, sans valeur par défaut ni paramètres supplémentaires; un
booléen n'est pas un entier accepté. 1 000 000 est le gain unité. Chaque sample
est multiplié par
ce facteur puis arrondi exactement au plus proche par arithmétique entière,
avec les égalités éloignées de zéro.

Tous les samples candidats sont prévalidés avant la sérialisation. Si l'un
dépasse `[-32768, 32767]`, l'opération entière échoue sans clipping ni artefact
partiel. Le WAV source n'est jamais remplacé. L'arrondi peut quantifier les
valeurs et rend le traitement non réversible en général. Cette opération
simple n'est ni une normalisation, ni un limiteur, ni une EQ, ni du mastering.
Elle réutilise le profil borné J12 (WAV source et sortie ≤8 Mio chacun, PCM
≤5 760 000 octets, durée ≤30 s), sans nouvelle dépendance ou sous-processus.
Le comportement reste **`DEFERRED_USER`**.

## Plugin Wavefront OBJ ↔ glTF (J15, facultatif)

Le plugin indépendant `examples/plugins/obj_reference/` expose deux opérations
de maillage textuel borné : `scene3d.synthesize.wavefront-obj-to-gltf`
convertit son profil OBJ vers le glTF embedded de J10;
`scene3d.analyze.embedded-gltf-to-wavefront-obj` extrait ce même sous-ensemble
glTF vers un OBJ canonique. Le port OBJ est déclaré `scene.3d`, `text/plain`,
`obj`; le port glTF est `scene.3d`, `model/gltf+json`, `gltf`. Cette analyse
produit un nouveau maillage OBJ, pas un rapport structurel ni une scène rendue.

Le parser accepte seulement les enregistrements `v` et les faces triangulaires
`f` à indices globaux positifs, en plus des lignes vides et commentaires `#`
qui occupent une ligne complète. MTL et ressources externes, `vt`, `vn`,
couleurs, objets/groupes, faces non triangulaires, indices relatifs ou slashés,
continuations et directives inconnues restent hors profil. Il n'interprète
aucune phrase comme une description de forme; le fichier est limité à 8 Mio,
100 000 lignes physiques, et 64 Kio par ligne. U+FEFF (BOM UTF-8) est refusé
partout dans le fichier.
Consulte le
[guide du profil Wavefront OBJ](wavefront-obj.md) pour ses limites, pertes,
permis/refus, composition raster et statut différé.

## Plugin STL binaire ↔ glTF (J17, facultatif)

Le plugin indépendant `examples/plugins/stl_reference/` expose deux
transformations explicites entre un sous-ensemble binaire de STL et le profil
glTF embarqué J10 :

| Contrat | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene3d.synthesize.binary-stl-to-gltf` | `stl` (`scene.mesh`, `model/stl`, `stl`) → `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) | Décode une géométrie STL binaire bornée et crée une scène glTF autonome. |
| `scene3d.analyze.embedded-gltf-to-binary-stl` | `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) → `stl` (`scene.mesh`, `model/stl`, `stl`) | Extrait les triangles du profil J10 et écrit un fichier STL binaire canonique. |

Le plugin accepte seulement le profil binaire exact : 80 octets d'en-tête, un
compteur uint32 little-endian, puis de 1 à 10 000 enregistrements de 50 octets
chacun. La taille doit égaler `84 + 50 × triangle_count` et ne dépasse donc pas
500 084 octets. L'attribut count de chaque facette doit valoir zéro; les
en-têtes contenant `COLOR=` ou `MATERIAL=` (sans distinction de casse, à
n'importe quelle position dans les 80 octets) sont refusés plutôt que d'écarter
des conventions de couleur/matériaux non standard. Les variantes STL ASCII,
fichiers tronqués, surdimensionnés ou ayant une longueur incohérente sont
refusés. Le nom ou l'extension du fichier ne sert pas à décider de son format.

Les douze valeurs float32 de chaque facette (normale fournie et trois sommets)
doivent être finies; les coordonnées ont une valeur absolue maximale de
1 000 000. Le convertisseur déduplique uniquement des triplets aux 96 bits
float32 identiques, en gardant la première occurrence et le winding des faces;
`+0` et `-0` restent distincts. Il refuse plus de 10 000 sommets distincts.
Le glTF résultant respecte le profil J10 `embedded-triangle-mesh-v1` : JSON
jusqu'à 8 Mio, buffer base64 embarqué jusqu'à 4 Mio, une scène, un node, un
mesh et une primitive `TRIANGLES`, positions `float32 VEC3` et indices `uint16`
avec au plus 10 000 sommets et triangles. URI externes, `.glb`, extensions et
champs hors sous-ensemble sont refusés.

Le retour produit un STL binaire canonique d'au plus 500 084 octets, avec un
nouvel en-tête, des attribut counts nuls et une normale de facette calculée
depuis le winding; une face dégénérée reçoit une normale nulle. Les normales
fournies par le STL source et son en-tête ne sont pas conservés. Les unités STL
ne sont pas déclarées : le plugin ne les infère ni ne met les coordonnées à
l'échelle. Il ne répare, ne tranche ni ne vérifie que le maillage est
manifold, étanche ou imprimable. Une forme géométrique valide selon ces limites
ne garantit pas qu'un slicer ou une imprimante l'accepte.

Le plugin utilise uniquement la bibliothèque standard, n'exige ni paquet
numérique ni outil externe, et ne fait appel ni au réseau ni au GPU. Le
consentement au fingerprint du plugin et l'approbation de chaque opération
restent nécessaires. Les limites d'octets et de cardinalité ne confinent pas
strictement le CPU ou le RSS d'un processus Python. Aucune conversion ou
validation comportementale n'a été exécutée; tout reste **`DEFERRED_USER`**.
Voir le [guide STL binaire ↔ glTF](binary-stl.md) pour les limites, pertes et
références d'interopérabilité.

## Plugin ASCII STL ↔ glTF (J18, facultatif)

Le plugin `examples/plugins/stl_reference/` conserve ses deux opérations J17
de STL binaire et ajoute deux contrats indépendants pour le texte ASCII :

| Contrat | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene3d.synthesize.ascii-stl-to-gltf` | `stl` (`scene.mesh`, `model/stl`, `stl`) → `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) | Parse le profil ASCII STL borné, quantifie les sommets en float32, puis crée un glTF embedded J10. |
| `scene3d.analyze.embedded-gltf-to-ascii-stl` | `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) → `stl` (`scene.mesh`, `model/stl`, `stl`) | Valide le profil glTF J10 et écrit un ASCII STL canonique avec normales recalculées. |

Le fichier source doit être de l'ASCII 7-bit sans BOM, au plus 8 Mio, 100 000
lignes physiques et 64 Kio par ligne. LF et CRLF sont acceptés; CR isolé est
refusé. La longueur de ligne exclut ses octets de fin de ligne et un LF final
facultatif ne crée pas de ligne physique supplémentaire. Les lignes vides ou
ne contenant que des espaces/tabs ASCII peuvent apparaître avant `solid`,
entre les productions et après `endsolid`; elles comptent dans le plafond de
100 000 lignes physiques. Les productions non vides peuvent
avoir une indentation et des espaces/tabs avant/après; les tokens d'une
production sont séparés par un ou
plusieurs espaces ou tabs. Les mots-clés sont en minuscules sensibles à la
casse. Les nombres doivent respecter la grammaire décimale
`[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?`; NaN, Inf,
hexadécimal, séparateurs underscore, commentaires et autres directives sont
refusés.

La structure est strictement : une ligne `solid [name]`, suivie d'une à
10 000 séquences `facet normal x y z`, `outer loop`, exactement trois lignes
`vertex x y z`, `endloop`, `endfacet`, puis une ligne `endsolid [name]` et
aucune donnée non blanche après. Les lignes vides peuvent précéder `solid`,
séparer les productions ou suivre `endsolid`. Chaque nom facultatif ne contient
que des caractères ASCII imprimables; `#` n'est un caractère spécial que dans
les noms, et non un marqueur de commentaire. Les espaces ou tabs de bord du
nom sont retirés; la comparaison est exacte et sensible à la casse. Les noms
de départ et de fin sont facultatifs indépendamment; si le nom final est fourni,
il doit être identique au nom de départ après retrait. Le nom final est refusé
si aucun nom de départ n'existe. Un nom ne fait pas partie du maillage glTF et
n'est pas conservé.

Chaque nombre doit être fini; les coordonnées de sommets sont limitées en
valeur absolue à 1 000 000, puis converties en float32 et doivent rester
finies. La normale texte source doit aussi être finie, mais elle est perdue.
Le triplet quantifié est dédupliqué d'après ses 12 octets float32 exacts; la
première occurrence, l'ordre des facettes et leur winding sont conservés.
`+0` et `-0` restent distincts; les valeurs décimales trop petites pour donner
une valeur float32 non nulle peuvent sous-déborder vers `+0` ou `-0`. Des
lexèmes numériques différents peuvent aussi s'arrondir au même float32 puis
être fusionnés. Le résultat doit contenir 3 à 10 000 sommets distincts et 1 à
10 000 triangles; les autres nombres sont refusés pour rester compatible avec
J10.

Le glTF entrant et produit suit uniquement `embedded-triangle-mesh-v1` de J10 :
JSON au plus 8 Mio, buffer base64 embedded au plus 4 Mio, une scène, un node,
un mesh, une primitive `TRIANGLES`, `POSITION` float32 `VEC3`, indices uint16
`SCALAR`, et aucun buffer/URI externe, `.glb`, extension ou champ hors profil.
Le retour vers ASCII écrit en LF un fichier canonique `solid OWOW` et
`endsolid OWOW`, avec le même ordre de facettes et winding, normales de facettes
recalculées depuis les sommets float32, normales nulles pour les triangles
dégénérés et nombres formatés à 9 chiffres significatifs. La sortie est
limitée à 8 Mio. Le texte lexical source, la casse/indentation, les noms et
normales source ne sont pas récupérables. Les champs glTF hors profil sont
refusés; les champs facultatifs admis mais non représentés dans le texte,
comme `asset.generator`, ne sont pas restaurés.

Ce n'est pas un interpréteur de texte libre ni un convertisseur de scènes
générales. Aucune unité n'est déduite ou convertie, et le plugin ne garantit
pas manifoldness, étanchéité, absence de trous ni aptitude à l'impression. Le
plafond de 10 000 triangles dépasse celui du rasteriseur J11 (256 faces au
maximum); un mesh accepté ici n'est donc pas nécessairement composable vers
les images ou la vidéo.

Le plugin ne requiert qu'une bibliothèque standard, aucun réseau, GPU ou outil
externe. Il doit être explicitement consenti par fingerprint et chacune de
ses opérations approuvée. La synthèse ASCII→glTF est déterministe/cacheable;
glTF→ASCII laisse son cache désactivé tant que l'environnement mathématique
local utilisé par les normales n'est pas fingerprinté. Les estimations de
ressources ne sont pas des plafonds durs CPU/RSS. Aucune validation
comportementale n'est exécutée pendant le développement; tout reste
**`DEFERRED_USER`**. Consulter le [guide du profil ASCII STL](ascii-stl.md).

## Plugin 3MF Core mesh ↔ glTF (J19, facultatif)

Le plugin optionnel `examples/plugins/three_mf_reference/` ajoute deux
opérations explicites pour relier le profil mesh glTF J10 à un profil strict
3MF Core. Il s'agit de conversion de maillage structurée, sans interprétation
de texte libre :

| Contrat | Entrée → sortie | Opération |
| --- | --- | --- |
| `scene3d.synthesize.embedded-gltf-to-3mf-core` | `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) → `model` (`scene.3d`, `model/3mf`, `3mf`) | Valide le glTF J10 et crée un package 3MF Core canonique. |
| `scene3d.analyze.3mf-core-to-embedded-gltf` | `model` (`scene.3d`, `model/3mf`, `3mf`) → `gltf` (`scene.3d`, `model/gltf+json`, `gltf`) | Valide le package et sa topologie, puis produit le glTF embedded J10. |

Le package est un ZIP/OPC borné de 8 Mio au plus, contenant exactement
`[Content_Types].xml`, `_rels/.rels` et `3D/3dmodel.model`; l'ordre du
répertoire central d'entrée est libre. Les étendues des fichiers locaux
doivent toutefois être contiguës depuis l'octet zéro jusqu'au répertoire
central, sans préfixe, trou ou octet final non indexé. L'export est écrit
en `ZIP_STORED`, dans l'ordre canonique fixe `[Content_Types].xml`,
`_rels/.rels`, `3D/3dmodel.model`. Seules les méthodes Store et Deflate sont
acceptées en entrée. Le total décompressé, modèle XML inclus, est limité à
8 Mio; chacun des deux petits fichiers manifest/relations est limité à 16 Kio.
Les entrées dupliquées, chiffrées, surnuméraires, mal formées ou dépassant
ces budgets sont refusées. Les bits ZIP « general purpose » doivent être
exactement à zéro (`flag_bits == 0`); tout bit non nul est refusé, notamment
ceux de chiffrement, de descripteur de données ou d'options de compression.
Les noms ASCII n'utilisent pas le bit UTF-8.

Les seuls namespaces XML permis sont OPC Content Types
(`http://schemas.openxmlformats.org/package/2006/content-types`), OPC
Relationships (`http://schemas.openxmlformats.org/package/2006/relationships`)
et 3MF Core (`http://schemas.microsoft.com/3dmanufacturing/core/2015/02`).
Les préfixes XML peuvent varier si l'URI résolue est exactement celle prévue;
tout namespace étranger ou additionnel est refusé. DTD, BOM, entités,
commentaires, instructions de traitement y compris hors racine, texte libre,
éléments/attributs/champs inconnus, cibles externes et profondeur supérieure
à 16 sont refusés.

Le modèle contient un objet `model`, un mesh triangulaire et un unique item de
build sans transformation. Le profil exclut matériaux, composants, métadonnées,
images miniatures, protection, ressources externes et extensions. Les scènes
glTF/3MF et leurs champs lexicaux ne sont pas conservés. Le maillage comporte
4 à 10 000 sommets et triangles; les positions doivent être finies et rester
dans ±1 000 000 mètres après conversion physique. Le profil glTF J10 reste
strict : JSON ≤8 Mio, buffer embedded ≤4 Mio, une scène/node/mesh/primitive,
`TRIANGLES`, `POSITION` float32 `VEC3`, indices uint16 `SCALAR`; aucune
ressource externe, extension, `.glb` ou propriété hors profil.

Les faces dégénérées sont refusées. Chaque arête non orientée doit avoir
exactement deux faces incidentes, avec orientations opposées sur leur arête
partagée. Les composantes sont calculées par adjacence via les arêtes, pas par
simple sommet commun; chacune doit avoir un volume signé positif. Cette règle
rejette les coques négatives représentant des cavités internes : les cavités
et surfaces internes ne sont ni prises en charge, ni préservées, ni réparées.
Les contrôles d'incidence des arêtes et de volume ne vérifient pas la
manifoldness complète autour de chaque sommet, ne détectent pas les
auto-intersections et ne constituent pas une validation d'imprimabilité.

glTF exprime ses coordonnées en mètres et son repère est converti vers le
repère 3MF Z-up. Les unités 3MF prises en charge sont micron, millimètre,
centimètre, pouce, pied et mètre; une unité absente signifie millimètre.
L'export déclare `unit="millimeter"` et écrit des coordonnées
au plus égales à ±1 000 000 000 mm (équivalent à ±1 000 000 m). La conversion
glTF→3MF est `(x3, y3, z3) = 1000 × (-xg, -zg, yg)`. Comme cette réflexion a un
déterminant négatif, l'ordre des indices des sommets 2 et 3 est échangé pour
préserver l'orientation. Dans l'autre sens, une unité 3MF déclarée est
convertie en mètres (l'unité absente signifie millimètres) et
`(xg, yg, zg) = (-x3, z3, -y3) × facteur_vers_mètres`; les indices 2 et 3 sont
également échangés. Les valeurs sont conservées dans la précision float32 du
profil J10. Les conversions d'unité, le repère, le winding, les champs
lexicaux et les données de scène d'origine ne sont pas réversibles à l'octet.

Le plugin ne promet ni absence d'auto-intersections, ni réparation de mesh, ni
validation par CAO/slicer, ni aptitude à l'impression. La topologie requise
rejette certaines formes à surfaces internes, notamment les coques négatives
de cavités. Les opérations sont locales et en bibliothèque standard; elles
ne chargent aucun outil CAD. Le plugin doit être explicitement consenti par
fingerprint et les opérations restent soumises au consentement du runtime.
Les estimations de ressources ne sont pas un confinement dur du CPU/RSS.
Toutes les validations fonctionnelles et géométriques restent
**`DEFERRED_USER`**. Les spécifications et licences de référence sont
[3MF Core 1.4.0](https://github.com/3MFConsortium/spec_core/blob/master/3MF%20Core%20Specification.md),
le [catalogue officiel 3MF](https://3mf.io/spec/),
[la licence BSD-2-Clause de lib3mf](https://github.com/3MFConsortium/lib3mf/blob/master/LICENSE)
et la [spécification glTF 2.0 de Khronos](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html).
Ces références inspirent les contrats; aucun code, binaire ou asset n'est
repris. Voir le [guide détaillé 3MF](three-mf.md).

## Plugin DXF R12 ↔ IR géométrique 2D (J24, facultatif)

Le plugin indépendant `examples/plugins/dxf_reference/` expose une analyse et
une synthèse explicites pour un sous-ensemble de dessin DXF ASCII R12 (AC1009).
Le format est associé à un adaptateur déclaré, pas déduit d'une extension :
sans le plugin ou un contrat correspondant, un fichier DXF reste opaque.

| Contrat | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene2d.analyze.dxf-r12-to-geometry-ir` | `dxf` (`scene.2d`, `text/plain`, `dxf-r12`) → `geometry` (`scene.2d`, `application/json`, `owow-dxf-2d-v1`) | Analyse le profil R12 borné et produit un nouvel artefact de primitives 2D. |
| `scene2d.synthesize.geometry-ir-to-dxf-r12` | `geometry` (`scene.2d`, `application/json`, `owow-dxf-2d-v1`) → `dxf` (`scene.2d`, `text/plain`, `dxf-r12`) | Valide l'IR et sérialise un dessin R12 canonique. |

L'identifiant de schéma logique de l'IR est
`owow.dxf-2d-geometry/1.0.0`; le payload porte `schema_version: "1.0.0"`.

Les détails exacts de la grammaire ASCII, des champs DXF admis et des plafonds
font partie du [guide du profil DXF](dxf-bridge.md), aligné sur le manifeste.
Le profil est borné en octets, lignes, entités, sommets et coordonnées; seuls
les enregistrements pris en charge y sont interprétés. Les versions, entités,
sections, propriétés ou constructions non déclarées sont refusées au lieu
d'être écartées silencieusement. Les unités physiques ne sont pas inférées;
les coordonnées sont des nombres de dessin sans échelle physique garantie.
Les tokens numériques décimaux sont interprétés en binary64; les non-zéros qui
sous-débordent vers zéro sont rejetés et la sortie normalise les lexèmes.
Le DXF généré ne contient ni étendues de dessin (`$EXTMIN`/`$EXTMAX`) ni
configuration de vue; l'affichage initial dépend du logiciel CAO et peut
demander un zoom des étendues.

L'IR conserve l'ordre des entités et des sommets ainsi que l'état ouvert/fermé
des polylignes. Le chemin DXF→IR→DXF reconstitue la géométrie représentée dans
ce contrat, pas le fichier source à l'octet : les espaces, fins de ligne,
lexèmes numériques et autres données DXF absentes de l'IR sont perdus. La
synthèse crée un nouvel artefact et ne modifie pas l'entrée humaine.

Ce plugin ne fournit ni CAO B-Rep, ni cotation ou tolérances, ni STEP/IGES, ni
rendu, ni vérification de fabrication ou d'imprimabilité. Il n'ajoute aucune
dépendance ou exécutable et ne contacte ni réseau ni GPU. Consentement au
fingerprint du plugin requis; les plafonds déclarés ne constituent pas une
sandbox CPU/RSS. Les références conceptuelles sont la
[référence Autodesk DXF R12](https://damassets.autodesk.net/content/dam/autodesk/www/developer-network/platform-technologies/autocad-dxf-archive/acad_r12_dxf.pdf)
et le [guide ezdxf R12 Writer](https://ezdxf.readthedocs.io/en/stable/addons/r12writer.html);
la comparaison de portée avec ezdxf (licence MIT) n'implique aucune reprise de
code, texte, asset ou dépendance. Toutes les validations comportementales
restent **`DEFERRED_USER`**. Voir le [guide détaillé DXF](dxf-bridge.md).

## Plugin PLY ASCII ↔ Wavefront OBJ (J25, facultatif)

Le plugin stdlib `examples/plugins/ply_reference/` expose deux conversions
séparées entre un profil maillage PLY ASCII 1.0 et le profil OBJ triangulaire
J15. Les mêmes formats sont réutilisés pour composer ensuite vers le glTF J10.

| Contrat | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene3d.convert.ascii-ply-to-wavefront-obj` | `ply` (`scene.3d`, `text/plain`, `ply-ascii-1.0`) → `obj` (`scene.3d`, `text/plain`, `obj`) | Lit les seules positions XYZ et triangles, puis écrit des sommets `v` et faces `f` OBJ canoniques. |
| `scene3d.convert.wavefront-obj-to-ascii-ply` | `obj` (`scene.3d`, `text/plain`, `obj`) → `ply` (`scene.3d`, `text/plain`, `ply-ascii-1.0`) | Valide le profil OBJ J15, puis écrit un PLY ASCII canonique à propriétés `double`. |

Chaque port prend exactement un artefact; chaque opération crée un nouvel
artefact sans paramètres ni écriture de la source. Le profil PLY est ASCII
seulement : 3–10 000 sommets XYZ, 1–10 000 faces triangulaires indexées,
coordonnées absolues ≤1 000 000, entrée/sortie ≤8 Mio, 100 000 lignes physiques
maximum et 65 536 octets par ligne. Le header n'admet que le schéma `vertex`
XYZ puis `face` avec `list uchar int vertex_indices`; des `comment` ASCII
bornés peuvent être présents dans le header et sont perdus. Les variantes
binaires, nuages de points sans faces, propriétés/éléments inconnus, couleurs,
normales, UV, matériaux, unités et métadonnées sémantiques sont refusés.

Les propriétés PLY `float`/`float32` ont la sémantique IEEE binary32 et sont
quantifiées ainsi; `double`/`float64` est interprété en binary64. La sortie
PLY utilise toujours `double` avec une écriture décimale courte qui retrouve la
valeur binary64. Les conversions préservent l'ordre des sommets/faces et le
winding; les indices PLY 0-based deviennent OBJ 1-based puis sont reconvertis.
Le profil ne promet pas une copie à l'octet : les commentaires, types source,
espacements, fins de ligne et présentation numérique sont normalisés. Lors
d'une étape ultérieure J15 OBJ→glTF, les coordonnées sont quantifiées en
float32; une valeur OBJ plus précise peut donc être perdue à cette étape.

L'OBJ d'entrée correspond au sous-ensemble J15 : fichier UTF-8 sans BOM,
lignes v/f géométriques ASCII, trois coordonnées ou indices triangulaires
positifs globaux référençant des sommets déjà définis. Les lignes vides et
commentaires complets `#` sont ignorés (leur texte peut contenir de l'UTF-8 et
des contrôles); une ligne de commentaire complète est ignorée même si elle
termine par `\`. Après ces lignes ignorées, les records géométriques ASCII
refusent U+0000–U+001F sauf TAB et DEL, un profil local plus étroit que le
découpage whitespace général de J15. Les commentaires en ligne, continuations
dans les records `v`/`f` et autres directives sont refusés. Les indices OBJ
commencent à 1; les zéros de tête décimaux acceptés par J15 restent permis.
J15 quantifie float32 pour son opération vers glTF;
le pont OBJ→PLY conserve le nombre binary64 lu dans le token OBJ. Les nombres
non finis, les dépassements de plage et les indices invalides sont refusés.

J11 ne rasterise qu'au plus 256 triangles et impose ses propres contrôles de
pixels et de triangles dégénérés; un maillage accepté par le pont PLY/OBJ
n'est pas nécessairement rendable. Ce plugin ne fait ni CAO B-Rep, ni surface,
ni rendu et ne garantit pas la fabricabilité. Il n'ajoute aucune dépendance,
ne lance aucun sous-processus et n'utilise ni réseau ni GPU. Les validations
comportementales restent **`DEFERRED_USER`**; voir le
[guide du profil PLY](ply-bridge.md).

## Plugin vidéo FFmpeg de référence (facultatif)

Le plugin de référence est fourni sous
`examples/plugins/ffmpeg_reference/`, avec les contrats déclarés dans
`examples/plugins/ffmpeg_reference/adapter.json` :

| Contrat | Entrée → sorties | Opération |
| --- | --- | --- |
| `video.synthesize.png-sequence-to-mp4` | Port `frames` (1–120 PNG) → port `video` (MP4) | Assemblage à 24 fps en MPEG-4 Part 2; ne crée pas d'images. |
| `video.analyze.metadata-and-frame` | Port `video` (MP4) → `metadata` (JSON), puis `sampled_frame` (PNG) | Extrait des métadonnées et une frame au milieu; sans transcription, OCR ni analyse sémantique. |
| `video.analyze.mp4-to-png-sequence` | `video` (MP4), paramètre explicite `window_start_ms` → `frames` (exactement 120 PNG ordonnés) | Échantillonne une fenêtre complète de cinq secondes à 24 fps; la séquence est compatible avec les entrées J9/J13. |
| `video.analyze.mp4-scene-cuts` | `video` (MP4), paramètres explicites `video_stream_index` et `threshold_milli` → `report` JSON | Produit un rapport v1.1 avec PTS exacts par candidat; le schéma garde la lecture v1.0.0. Aucun thumbnail ni média dérivé. |
| `video.analyze.mp4-selected-scene-previews` | `video` (MP4) + `scene_report` (J147 v1.1), `candidate_indexes` explicites → `frames` (PNG ordonnés) + `report` de provenance | Extrait les seuls candidats explicitement choisis, vérifie les PTS exacts, la source et chaque image; aucun choix automatique. |
| `video.synthesize.selected-scene-intervals-to-mp4` | `video` (MP4) + `interval_report` (J149 v1.0), `candidate_indexes` obligatoires → `clips` (MP4 autonomes ordonnés) + `report` hash-bound | Encode seulement les intervalles demandés selon leurs PTS source exacts; clips de revue avec perte, aucun audio ni montage final. |
| `video.synthesize.png-sequence-wav-to-mp4` | `frames` (1–120 PNG) + `audio` (WAV PCM16 J12) → `video` (MP4) | Muxage explicite d'une séquence à 24 fps et d'une piste AAC; exige une durée exacte compatible. |
| `audio.analyze.mp4-stream-to-pcm16-wav` | `video` (MP4), paramètres explicites `audio_stream_index`, `sample_rate`, `channels` → `wav` (WAV PCM16 J12) | Extrait uniquement le flux audio indexé; refuse le flux absent et la piste complète de plus de 30 s. |
| `audio.analyze.aac-adts-window-to-pcm16-wav` | `audio` (AAC ADTS standalone), paramètres `start_ms`, `duration_ms`, `sample_rate`, `channels` → `wav` (PCM16 J12) | Décode une seule fenêtre bornée, sans sélectionner automatiquement le format ni tronquer silencieusement la sortie. |
| `audio.analyze.aac-adts-loudness-r128` | `audio` (un AAC ADTS mono ou stéréo) → `report` (`analysis_report`, `application/json`, `owow-aac-adts-loudness-r128-report-v1`) | Mesure les champs `input_*` de `loudnorm`, sans produire d'audio normalisé. |
| `audio.process.aac-adts-r128-normalize-linear` | `audio` (AAC ADTS) + `analysis_report` (rapport R128 v1.1) + cibles explicites → `wav` (PCM16) + `normalization_report` (JSON) | Applique un gain linéaire selon des mesures liées à la source; refuse tout fallback dynamique ou vrai pic de sortie au-dessus de la cible. |
| `video.synthesize.j156-fragmented-mp4-to-faststart-mp4` | `video` (MP4 de revue J156) + `report` (rapport J156) + approbation hash-bound → `video` (MP4 non fragmenté `faststart`) + `report` de provenance | Exige l'approbation explicite liée aux deux hashes exacts; remuxe les flux vidéo/AAC en copie, contrôle le conteneur et publie une nouvelle sortie. Aucun fallback. |
| `video.synthesize.webvtt-to-mp4` | `video` (MP4) + `captions` (WebVTT) → `video` (MP4) | Copie l'unique vidéo source et tous ses flux audio mappés; ajoute les cues en piste `mov_text`; ne crée ni ne comprend du texte. |
| `video.analyze.mp4-subtitles-to-webvtt` | `video` (MP4), paramètre explicite `subtitle_stream_index` → `captions` (`text.subtitle_track`, `text/vtt`, `webvtt`) | Extrait un flux textuel `mov_text` choisi; refuse les flux bitmap, codecs non déclarés et indices absents. |
| `video.synthesize.webvtt-to-burned-mp4` | `captions` (WebVTT strict) → `video` (MP4) | Crée une vidéo noire silencieuse de 640 × 360 à 24 fps, grave les cues avec `subtitles`/libass et ajoute une piste réextractible `mov_text`; aucune création sémantique. |

Le plugin requiert les exécutables système `ffmpeg` et `ffprobe`; ils ne sont
pas des dépendances Python du noyau et OWOW ne les installe ni ne les
télécharge. Leurs chemins sont résolus à l'entrée du handler lors de `run`,
après le consentement plugin : la synthèse exige `ffmpeg`, l'analyse exige
`ffprobe` et `ffmpeg`. Si un exécutable manque, le handler échoue fermé avant
tout sous-processus; `RuntimeEngine` marque l'étape et le run en échec
(`handler_failed`). Un codec absent peut faire échouer FFmpeg; aucun résultat
incomplet ne doit être présenté comme réussi. La découverte,
l'aperçu, l'inspection et l'activation n'exécutent aucun binaire.

L'assemblage accepte au plus 120 images, 32 Mio par PNG et 128 Mio d'images
cumulées; chaque dimension est limitée à 1920 × 1080, la vidéo à 256 Mio et
5 secondes. L'analyse accepte un MP4 jusqu'à 128 Mio, 300 secondes,
1920 × 1080 et 8 flux; elle limite les métadonnées JSON à 1 Mio et la frame
PNG à 16 Mio. Une deadline de 60 secondes est contrôlée entre les opérations
et les chunks, ainsi qu'autour des sous-processus; un `ArtifactReader.read()`
ou une écriture disque qui bloque n'est pas interrompu par ce contrôle. Ce
n'est pas une borne dure sur la durée totale du handler. Le plugin utilise un
thread. Le profil déclare un minimum de 512 Mio de mémoire et une pointe estimée à
1024 Mio; ces estimations ne sont pas des plafonds RSS imposés. Aucun GPU,
réseau ou coût externe n'est requis. Le cache est désactivé car les exécutables
système ne sont pas fingerprintés. Le timeout et le nombre de threads ne
limitent pas le CPU/RSS du décodeur; aucune sandbox de processus système
n'est promise.

J146 ajoute `video.analyze.mp4-scene-cuts`. Un index global explicite
`video_stream_index` choisit un flux vidéo ffprobe; le seuil `threshold_milli`
est un entier requis entre 0 et 100 000 (1 000 = 1,000 sur l’échelle scdet
0–100), sans valeur implicite. Le rapport fermé
`owow-mp4-scene-cuts-report-v1` lie le hash SHA-256 aux octets exacts du MP4
et conserve la durée canonique, l’index, le `time_base` rationnel, le seuil et
jusqu’à 4 096 candidats ordonnés avec timestamp décimal et score en
milli-unités. Les sorties scdet ambiguës/tronquées, les timestamps invalides,
répétés ou non monotones et les limites dépassées échouent sans rapport final.

J147 émet `schema_version: "1.1.0"`. Chaque candidat contient aussi `pts`, un
entier signé int64 exprimé dans les unités du `time_base` du flux, tandis que
`timestamp_seconds` conserve la valeur décimale d’affichage. Un PTS négatif
est valable si le flux source a cette origine temporelle. Le schéma fermé
accepte encore la forme historique `schema_version: "1.0.0"`, dont les
candidats n’ont pas de champ PTS. Pour vérifier les nouveaux repères, le
handler chaîne `scdet=sc_pass=1` à `showinfo` et utilise `-copyts` sans
`-start_at_zero`; il apparie les lignes d’événement et de frame selon leur
ordre et leur cardinalité, puis compare le `time_base` du pad au
`time_base` source. L’étape échoue si ce time base diffère, si un PTS manque,
est invalide, hors int64, répété ou désordonné, ou si les comptes divergent.
Le PTS avec son time base fournit le repère exact; les secondes ne sont pas la
source d’autorité pour choisir une frame. Aucune frame ou vidéo n’est
retournée.

Les caps déclarés sont : MP4 et staging ≤128 Mio, durée ≤300 s, jusqu’à huit
flux source, ffprobe JSON ≤1 Mio, capture FFmpeg ≤3 Mio, rapport ≤512 Kio,
4 096 candidats au plus, un thread et une échéance globale de 600 s. Les
protocoles sont limités à `file`/`pipe`. `ffprobe`, `ffmpeg` et le filtre
`scdet` doivent être présents dans le build local; aucune installation ni
téléchargement ne sont faits. La licence dépend des composants activés dans
ce build. Le score reste un repère visuel heuristique : flashs et mouvements
peuvent donner des faux positifs, et l’utilisateur doit choisir ou corriger
chaque timestamp. Un repère peut être converti en `window_start_ms` pour J16
après sélection humaine et vérification de sa fenêtre de cinq secondes.
Consulte le [guide audiovisuel](audiovisual-bridge.md) pour le rapport et les
limites; les validations comportementales restent **`DEFERRED_USER`**.

Le cap de 512 Kio couvre 4 096 candidats au pire profil déclaré : timestamp
d’affichage jusqu’à 32 caractères, score jusqu’à six chiffres et PTS int64
signé jusqu’à 20 caractères; l’enveloppe JSON garde une marge. Les lignes
événement scdet/showinfo sont bornées à 256 octets chacune, soit au plus 2 Mio
pour 4 096 paires; le cap total de capture inclut aussi configuration et
diagnostics FFmpeg.

### Aperçus de candidats sélectionnés (Jalon 148)

`video.analyze.mp4-selected-scene-previews` consomme exactement un MP4 et un
rapport scène J147 dont `schema_version` vaut `1.1.0`. Le paramètre obligatoire
`candidate_indexes` est une liste de 1 à 32 entiers exacts, sans booléens,
strictement croissants et distincts. Les indexes sont zéro-based dans le
tableau `candidates`; l'ordre fourni devient l'ordre des images. L'opération
refuse les timestamps saisis librement et ne choisit aucun candidat à la place
de l'utilisateur.

Le handler vérifie le SHA-256 exact du MP4, l'index global du flux vidéo et le
`time_base` actuels contre le rapport. `timestamp_seconds` reste la valeur
décimale d'affichage; le PTS entier interprété avec son `time_base` est
l'autorité de positionnement exact. Puisque l'évaluateur d'expressions de
FFmpeg (`select`) utilise `double`, tout PTS hors [-2^53, 2^53] est refusé
avant le décodage. `-copyts` garde l'origine
temporelle source; le `time_base` de `showinfo`, le PTS de chaque frame et la
cardinalité/l'ordre des PNG sont vérifiés. Les sources MP4 et rapport restent
intactes, audio et sous-titres ne sont pas émis, et aucune sortie n'est
retournée si l'ensemble des images échoue à la validation.

Pour réduire le décodage, le handler exécute un seek par candidat. Le départ
est calculé sans flottant :
`seek_us = floor(PTS × time_base_num × 1 000 000 / time_base_den)`. Le résultat
doit tenir dans un int64 `AV_TIME_BASE` et passer le parseur borné, sinon
l'opération échoue fermé. Le nombre de microsecondes est formaté en secondes
décimales à précision microseconde. `-ss <secondes>` est placé avant `-i`,
avec `-seek_timestamp 1`, `-copyts`, `-accurate_seek` et `-t 3` avant
l'entrée. Cette fenêtre d'entrée de trois secondes borne le démultiplexage;
seul `select` choisit la frame en comparant exactement le PTS demandé. Pour
chaque lancement, `showinfo` doit attester un unique PTS exact et le
`time_base` attendu.

Un délai global de 600 s couvre tous les candidats et au plus 32 processus
FFmpeg, chacun utilisant un thread. Les seeks réduisent le travail sur les
MP4 indexés par rapport à un scan séquentiel intégral, mais peuvent redécoder
un GOP pour atteindre la frame et entraînent jusqu'à 32 lancements. Une erreur
sur une invocation annule le résultat entier; les PNG et le rapport ne sont
retournés qu'après validation complète de la sélection.

La sortie `frames` contient exactement un PNG par index demandé. Le rapport
fermé `owow-mp4-scene-preview-report-v1` (`schema_version: "1.0.0"`) lie
`source_sha256`, `scene_report_sha256`, `video_stream_index`, `time_base` et
`candidate_indexes`, puis chaque `candidate_index`, PTS, `image_sha256`,
`width_px` et `height_px` dans `frames`. La forme JSON est décrite par
[`mp4-scene-preview-report.schema.json`](../../examples/plugins/ffmpeg_reference/mp4-scene-preview-report.schema.json);
les égalités de hash, PTS, flux et ordre relèvent du handler.

| Cap de preview | Maximum |
| --- | ---: |
| MP4 source / staging disque du plugin (MP4 + PNG) | 128 / 256 Mio |
| Durée du conteneur et du flux choisi | 300 s |
| Nombre de flux | 8 |
| Dimensions source codées | 1920 × 1080 au plus |
| PNG après rotation automatique | 1920 px par côté, aire ≤2 073 600 pixels |
| Candidats et PNG | 32 candidats; 16 Mio par PNG, 128 Mio au total |
| Rapport final en mémoire, hors staging disque | 256 Kio |
| Sorties PNG + rapport | 128 Mio + 256 Kio |
| Processus | 1 thread par invocation, délai global 600 s pour ≤32 invocations, logs bornés, protocoles `file`/`pipe` |

1920 × 1080 reprend le profil d'entrée des autres opérations vidéo. FFmpeg
garde sa rotation automatique; une source tournée peut donc produire un PNG
1080 × 1920, accepté par les limites de côté et d'aire. Chaque image est
convertie en RGB24 8 bits : une source haute profondeur, HDR ou à autre format
pixel n'est pas copiée sans perte. La résolution codée plus élevée est refusée
pour cette preview. L'invariant d'aire entre largeur et hauteur est vérifié
par le handler, au-delà des limites individuelles du schéma JSON. Un candidat
scdet signale une différence visuelle, pas une
coupe narrative : flashs et mouvements rapides peuvent être de faux positifs.
Le rapport n'encode ni qualité subjective ni décision de montage. La
validation comportementale reste **`DEFERRED_USER`**.

### Catalogue exact d'intervalles retenus (Jalon 149)

`video.analyze.mp4-selected-scene-intervals` consomme les ports `video`
(MP4), `scene_report` (J147 v1.1), `preview_report` (J148 v1.0) et `previews`
(1–32 PNG ordonnées). Il n'ajoute aucun paramètre : la sélection existante du
rapport J148 est la seule sélection utilisée. Les hashes exacts du MP4, des
rapports J147/J148 et des PNGs sont vérifiés avec le flux global, le
`time_base`, les indexes et les dimensions déclarées. L'unique port de sortie
`report` contient du JSON et aucun média.

Le format `owow-mp4-scene-intervals-report-v1` (`schema_version: "1.0.0"`)
décrit des intervalles semi-ouverts `[start_pts, end_pts_exclusive)` dans un
unique `time_base` déclaré au niveau supérieur et partagé par toutes les
entrées. `start_pts` est le PTS du candidat J147 retenu. La
fin exclusive prend le PTS du candidat suivant dans **la liste complète**
J147, même si son index n'est pas dans la sélection J148. Pour le dernier
candidat de cette liste, le handler exige les champs ffprobe `start_pts` et
`duration_ts` comme entiers int64, ainsi que le même `time_base` que dans
J147/J148, puis calcule exactement `start_pts` du flux + `duration_ts`. Les chaînes `N/A`, champs
manquants, valeurs non entières, time_base différents, dépassements int64 et
intervalles nuls/négatifs font échouer toute l'opération. `duration_pts` est
`end_pts_exclusive - start_pts`, stocké comme entier positif jusqu'à `uint64`.

Le rapport fermé lie les SHA-256 source MP4, rapport de scène et rapport
d'aperçus; il répète le flux global et déclare un `time_base` partagé par
tous les intervalles, puis enregistre le
`stream_start_pts` et `stream_duration_ts` mesurés. Chaque intervalle conserve
l'index J147, les trois bornes/durée entières, le hash de la PNG et ses
dimensions. Le [schéma JSON J149](../../examples/plugins/ffmpeg_reference/mp4-selected-scene-intervals-report.schema.json)
décrit les types et plafonds; les égalités, l'ordre, les hashes et la formule
des intervalles restent validés par le handler.

| Limite J149 | Maximum |
| --- | ---: |
| MP4, durée, flux et dimensions codées | 128 Mio, 300 s, 8 flux, 1920 × 1080 |
| Rapport J147 / rapport J148 | 512 / 256 Kio |
| PNGs consommées | 32, 16 Mio chacune, 128 Mio cumulées; RGB24 8 bits, côtés ≤1920, aire ≤2 073 600 pixels |
| Entrées cumulées maximales | 256 Mio + 768 Kio |
| JSON ffprobe / rapport de sortie | 1 Mio / 256 Kio |
| Staging, threads, protocoles et échéance | 128 Mio (MP4 seul), 1, `file`/`pipe`, 600 s |

La sortie est un plan corrigeable : choisir d'autres indexes puis recréer les
prévisualisations J148 et le catalogue J149. Le plugin ne découpe ni ne rend
la vidéo, ne place aucun audio et ne sélectionne aucun candidat
automatiquement. `ffprobe` doit fournir `start_pts` et `duration_ts` exacts;
sinon il n'existe pas de valeur de remplacement. Le comportement réel reste
**`DEFERRED_USER`**. Le rapport final reste en mémoire; les PNGs sont
validées en streaming via les checks IHDR/CRC sans copie temporaire. Une seule
deadline de 600 s couvre la copie du MP4, les hashes, l'unique ffprobe, la
validation des images et le rapport final.

### Clips autonomes depuis les intervalles J149 (Jalon 150)

`video.synthesize.selected-scene-intervals-to-mp4` consomme exactement un
MP4 et un `interval_report` J149 v1.0. Son paramètre obligatoire
`candidate_indexes` contient de 1 à 32 indexes zéro-based du tableau
`intervals`, strictement croissants, distincts et sans booléens; aucun index
n'est choisi implicitement. L'opération vérifie le SHA-256 exact du MP4 et du
rapport, le hash source du rapport J149, l'index de flux et le `time_base`
actuels, ainsi que l'égalité de chaque intervalle indexé. Son `direction` est
`synthesize` et sa capability `video.synthesize.selected-scene-interval-clips`.
Le rapport de sortie
reprend les hashes du MP4, du catalogue et les hashes J147/J148 déjà liés au
catalogue; aucun rapport d'origine ni aucune image ne sont modifiés.

Chaque sortie `clips` correspond à un index dans l'ordre demandé. Le filtre
`trim` utilise les `start_pts` et `end_pts_exclusive` entiers du catalogue
dans le `time_base` source; la borne de fin est exclusive. Le seek d'entrée,
calculé par plancher à la microseconde depuis le PTS de début et son `time_base`,
ne définit pas la coupe; `trim` choisit exactement les frames selon les PTS du
catalogue. Après la sélection, `setpts=PTS-STARTPTS` place le premier
timestamp de chaque fichier à zéro. Cette origine modifie uniquement l'horloge
de la copie dérivée : le rapport conserve les bornes PTS et le `time_base` de
la source. Une opération échoue en entier si une vérification ou un encodage
échoue; le lot n'expose aucun clip partiel.

J149 stocke des PTS int64, mais J150 n'accepte les `start_pts` et
`end_pts_exclusive` que dans `[-2^53, 2^53]`, et `duration_pts` doit être au
plus `2^53`. Tout intervalle hors de ce profil échoue fermé, sans arrondi.
Toutes les bornes sont vérifiées avant le premier encodage.
Chaque encodage contient une branche `showinfo` bornée qui vérifie le
`time_base` du filtre et son premier PTS; cette capture est comprise dans le
budget de logs de l'encodage.

Le profil vérifié à l'invocation est l'encodeur logiciel natif FFmpeg `mpeg4`,
`-q:v 5`, format pixel `yuv420p`, muxeur MP4 fragmenté (fMP4) et un thread. Les
octets fMP4 passent par une sortie stdout bornée afin de respecter le cap de
taille avant staging. L'opération
refuse de démarrer si le build local n'annonce pas l'encodeur ou le muxeur;
elle ne retombe pas silencieusement sur un autre codec. `-q:v 5` est un
quantizer, pas un débit cible ni une limite de taille ou une mesure subjective.
Les clips sont des proxies avec perte pour révision/correction, pas des
masters. Tout rendu final devra repartir du MP4 source et des bornes du
catalogue J149, jamais d'un proxy. Ce profil n'exige ni GPU/NVENC, ni
`libx264`; la licence exacte dépend toujours du build local, FFmpeg étant sous
LGPL 2.1+ par défaut avec des composants optionnels GPL.

Le rapport `owow-mp4-selected-scene-interval-clips-report-v1` v1.0.0 lie le
hash exact de la source, du catalogue J149 et les hashes J147/J148 qu'il porte,
puis le flux, le `time_base`, `candidate_indexes`,
`timestamp_origin: "zero_based_after_source_pts_trim"` et le profil
`ffmpeg-mpeg4-qv5-yuv420p-fragmented-mp4`.
Pour chaque clip, il consigne l'index, l'intervalle et la durée PTS sources,
le SHA-256 et la taille de sortie, les dimensions, le codec, le pixel format,
le `output_time_base` et le `output_start_pts` validé égal à zéro.
ffprobe confirme un conteneur lisible, une sortie avec le seul flux vidéo
(sans audio ni sous-titres), le codec, le pixel format, les dimensions, le
`output_time_base` et le début à zéro. Il ne valide
pas le nombre total de frames ni la couverture complète de la borne de fin;
le rapport atteste l'intervalle source demandé et son lien au proxy avec
perte, pas la couverture de chaque frame. Le rendu final doit donc repartir de
la source originale et des PTS J149.
Sa structure fermée est décrite dans le
[`mp4-selected-scene-interval-clips-report.schema.json`](../../examples/plugins/ffmpeg_reference/mp4-selected-scene-interval-clips-report.schema.json);
les égalités de hash, les correspondances d'intervalles, l'ordre et les sommes
de caps restent des vérifications du handler.

| Limite J150 | Maximum |
| --- | ---: |
| MP4 source / durée / flux / dimensions codées | 128 Mio / 300 s / 8 / 1920 × 1080 |
| Rapport J149 / clips sélectionnés | 256 Kio en mémoire / 32 |
| Clip de sortie / sorties MP4 cumulées | 256 / 512 Mio |
| Staging disque temporaire (MP4 source + clips) | 640 Mio (128 + 512 Mio) |
| Rapport de sortie en mémoire | 256 Kio |
| JSON ffprobe source / sortie | 1 Mio / 64 Kio par clip |
| Logs FFmpeg (hors octets MP4) | listings stdout/stderr ≤1 Mio chacun, 2 Mio cumulés; encodages stderr (showinfo inclus) ≤64 Kio chacun, 2 Mio cumulés; diagnostics ≤4 Mio au total |
| Processus / deadline globale | 34 FFmpeg max (2 listings + 32 encodes avec showinfo); 33 ffprobe max (source + sorties); 1 thread, 3 600 s |

Le délai global couvre le staging source, les deux préflights encodeur/muxeur,
un ffprobe source, un ffprobe de validation par clip (33 au plus), jusqu'à 32
encodages séquentiels incluant leur branche `showinfo`, le hachage et la publication
atomique. Le JSON ffprobe et les captures FFmpeg sont bornés par les maxima
ci-dessus. Le seek d'entrée est calculé par plancher à la microseconde; le coût
de décodage dépend des index et keyframes du fichier. Le batch échoue sans
sortie si la deadline globale expire. Les caps sont des plafonds de rejet,
pas un benchmark de durée, qualité, mémoire RSS ou coût. Une liste d'indexes différente relance seulement
les clips sélectionnés; la sortie ne compose ni une séquence finale ni une
piste audio. L'opération reste locale et ne contacte jamais Vast.ai. Le plan
futur devra regrouper tous les clips à traiter dans un seul job distant, et
non lancer une instance par clip. La validation comportementale reste
**`DEFERRED_USER`**. La compatibilité des fMP4 avec les lecteurs et monteurs
doit être vérifiée sur les logiciels de l'utilisateur.

L'extraction J16 exige un MP4 du profil accepté par le handler, limité à
128 Mio, 300 secondes, huit flux et 1920 × 1080; il faut exactement un flux
vidéo. Les durées mesurées du conteneur et du flux vidéo doivent toutes deux
être finies, positives et dans la limite. Le paramètre entier obligatoire
`window_start_ms` est un entier compris entre 0 et 295 000 inclus; il choisit
le début d'une fenêtre de cinq secondes, dont la fin est calculée en ajoutant
5 000 ms. La fenêtre doit rester dans les durées mesurées du conteneur et du
flux vidéo. Le contrat impose
une cadence fixe de 24/1 fps et exactement 120 artefacts PNG. Il ne permet ni
une fenêtre plus courte ni une cadence différente. Le handler sélectionne
explicitement `0:v:0`; il n'extrait aucun flux audio, autre vidéo ou sous-titre.
Une vidéo ne contenant pas toute la fenêtre est refusée.

Chaque image est plafonnée à 32 Mio et le lot à 128 Mio. Le répertoire
temporaire du plugin est plafonné à 256 Mio pour le MP4 copié et les images
stagiées; le runtime utilise ensuite son propre staging lors de la publication,
qui ajoute de l'espace disque temporaire. Une seule frame manquante,
supplémentaire, tronquée ou hors profil fait échouer le handler avant le retour
du batch, sans sortie finale partielle. Chaque PNG est vérifié structurellement
(signature, IHDR et dimensions, limites et CRC des chunks, présence de données
IDAT et d'un IEND terminal); le handler ne décompresse pas indépendamment les
pixels PNG. Les frames sont ensuite lues en chunks bornés depuis le staging;
les opérations de disque bloquées ne peuvent
pas être interrompues par la deadline in-process. Un thread et une échéance de
60 secondes sont déclarés, mais ne confinent pas le CPU ou le RSS du décodeur
FFmpeg.

L'assemblage est une création avec pertes de représentation : la vidéo ne
conserve pas nécessairement les octets PNG, métadonnées, palette ou détails
hors du profil choisi. L'extraction est une analyse dérivée et ne permet pas
de reconstituer les images originales, une séquence complète ou une scène 3D.
Un parcours de retour possible est
`MP4 → metadata + frame du milieu → nouvelle vidéo` : la frame extraite peut
être fournie comme image unique à la synthèse. La nouvelle vidéo repose sur
cette frame unique; elle ne restitue ni la durée/mouvement original, ni
l'audio, ni les images omises. Ce n'est pas un
inverse exact ou une récupération du fichier source. Ces opérations
n'existent que lorsque le plugin est explicitement activé et que le plan est
approuvé; aucun consentement, exécutable ou comportement n'est présumé par
l'inventaire.

L'analyse J16 ne produit que les 120 frames de la fenêtre choisie et les
rééchantillonne à 24 fps. FFmpeg peut écarter ou répéter des frames selon la
cadence d'entrée. Les autres frames, leurs timestamps exacts, l'audio, les
sous-titres, les métadonnées non exportées et les octets du conteneur ne sont
pas conservés dans le lot. Ce n'est ni une extraction complète du film ni une
opération inverse de la synthèse. Le consentement fingerprinté au plugin et
l'approbation par opération sont nécessaires avant le handler; le cache reste
désactivé car l'exécutable, sa version, ses codecs et sa configuration ne sont
pas fingerprintés.

Le pont J13 réutilise ces mêmes exécutables sans modifier les contrats J9.
Il exige également l'approbation de chaque opération. Le muxeur refuse avant
FFmpeg toute séquence dont les images et le WAV PCM16 n'ont pas la même durée
exacte; il ne coupe ni ne complète silencieusement l'audio. Le MP4 compresse la
piste en AAC avec perte. L'extraction utilise l'index global du flux fourni
explicitement par l'appelant, sans choisir le premier flux audio par défaut;
elle rééchantillonne et convertit le nombre de canaux vers les valeurs
explicitement demandées dans le profil PCM16. Une piste complète de plus de
30 secondes n'est pas tronquée : l'opération échoue. Consulte le
[guide du pont PNG/WAV/MP4](audiovisual-bridge.md) pour les ports, paramètres,
plafonds, pertes et statuts différés.

J135 ajoute `audio.analyze.aac-adts-window-to-pcm16-wav` pour un fichier AAC
ADTS standalone. Le handler vérifie le format `aac`, l'unique flux AAC et la
durée; M4A/MP4 est exclu et une extension `.aac` ne suffit pas à prouver le
format. Chaque appel rend une fenêtre de 1 à 30 s avec offsets en
millisecondes explicites; les fenêtres successives peuvent être des étapes et
artefacts séparés. Source ≤128 Mio et ≤300 s, WAV ≤8 Mio/PCM ≤5 760 000
octets. Les offsets/durées sont alignés exactement sur les trames PCM, sans
arrondi. Consentement plugin, approbation par opération, ffmpeg/ffprobe locaux
et cache désactivé restent requis. Le
[guide du pont audiovisuel](audiovisual-bridge.md) détaille les règles et les
pertes.

J143 ajoute `audio.analyze.aac-adts-loudness-r128`; J144 étend son profil à un
unique artefact `audio.recording`, `audio/aac`, format `aac`, mono ou stéréo.
ffprobe doit confirmer le conteneur ADTS brut, exactement un flux AAC d'index
0, `channels` égal à 1 ou 2, et une durée finie positive de 300 s au plus.
Toute autre valeur de canaux est refusée. L'entrée et son staging restent
limités à 128 Mio. Aucun suffixe ni media type ne remplace cette vérification.
Il n'y a pas de paramètre de normalisation : FFmpeg exécute
`loudnorm=dual_mono=false:print_format=json`, mais envoie le signal vers le
muxer `null`. Le réglage est explicite; une source mono ne bénéficie donc pas
de compensation dual-mono. L'opération n'expose aucun nouvel audio et ne
modifie pas la source.

Le producteur émet un rapport `owow-aac-adts-loudness-r128-report-v1` avec
`schema_version: "1.1.0"`, `source_duration_seconds` comme chaîne décimale
canonique, `source_sha256` et `channels`, puis `metric_scale: "centi"` et les
seules mesures d'entrée `input_i`, `input_lra`, `input_tp`, `input_thresh`.
`channels` vaut 1 ou 2; `source_sha256` est le SHA-256 hexadécimal minuscule
des octets source exacts, calculé pendant l'unique staging; aucun second
passage de lecture n'est fait. Les entiers
portent chacun 1/100 de leur unité native : LUFS pour `input_i`/`input_thresh`,
LU pour `input_lra` et dBTP pour `input_tp`. Les nombres FFmpeg sont convertis
avec Decimal sans arrondi; 100 unités représentent 1,00 dans l'unité native
du champ. `-inf` et `N/A` deviennent `null`; toute autre valeur non finie ou
décimale qui ne se convertit pas exactement échoue. `null` signifie « non
mesurable », jamais zéro. Le schéma fermé Draft 2020-12 accepte les anciens
rapports `1.0.0` sans `source_sha256` ni `channels`, et les rapports `1.1.0`
où ces champs sont requis. Il décrit la forme, tandis que durée canonique,
correspondance du hash et des canaux, conversion exacte et autres relations
restent des validations du handler. Les plages métriques et les caps J143
restent inchangés.

Les caps sont : entrée/staging 128 Mio, durée source strictement positive et
≤300 s, JSON ffprobe ≤1 Mio, capture fusionnée stdout/stderr FFmpeg ≤64 Kio,
rapport JSON ≤4096 octets, un thread et une deadline globale de 600 s couvrant
la copie, ffprobe, FFmpeg et la publication. Une erreur de binaire ou de codec,
un rapport absent, multiple, tronqué ou invalide, tout dépassement ou timeout
fait échouer l'étape sans rapport partiel. Ces caps n'imposent pas de limite
dure CPU/RSS au processus natif.

Cette opération rapporte des mesures R128, sans jugement perceptuel ni
correction de mastering. Le filtre `loudnorm` peut suréchantillonner à 192 kHz
pour mesurer le true peak en mode dynamique, bien que l'audio de sortie soit
jeté. Les comportements réels restent **`DEFERRED_USER`**; voir aussi le
[schéma du rapport](../../examples/plugins/ffmpeg_reference/aac-adts-loudness-r128-report.schema.json)
et le [guide audiovisuel](audiovisual-bridge.md).

J145 ajoute `audio.process.aac-adts-r128-normalize-linear`. Cette conversion
exige exactement un AAC ADTS mono/stéréo et le rapport d'analyse J144
`owow-aac-adts-loudness-r128-report-v1` en `schema_version: "1.1.0"`. Elle
revalide le SHA-256 minuscule des octets AAC exacts, la durée et les canaux;
un rapport v1.0 historique, périmé, non mesurable, nul ou non fini est refusé.
Le rapport R128 est une entrée séparée et est lui-même empreint par
`source_report_sha256` dans la provenance de sortie.

Les trois paramètres requis sont des entiers exacts en centi-unités :

| Paramètre | Plage entière | Unité native |
| --- | ---: | --- |
| `target_i_centi_lufs` | -7000 à -500 | LUFS (−70,00 à −5,00) |
| `target_lra_centi_lu` | 100 à 5000 | LU (1,00 à 50,00) |
| `target_tp_centi_dbtp` | -900 à 0 | dBTP (−9,00 à 0,00) |

Aucune cible par défaut ni propriété supplémentaire n'est acceptée; un booléen
ne compte pas comme entier. Le handler fournit à `loudnorm` les mesures
`input_i`, `input_lra`, `input_tp` et `input_thresh` du rapport sous forme de
`measured_I`, `measured_LRA`, `measured_TP` et `measured_thresh`. Le filtre
reçoit explicitement `linear=true` et `dual_mono=false`. Toute valeur
manquante ou non finie, une réponse de filtre manquante/incohérente, un mode
`dynamic` ou un `output_tp` supérieur à la cible provoque un échec fermé.

La sortie est un nouvel artefact WAV PCM16 au taux d'échantillonnage et au
nombre de canaux validés sur la source. Il n'y a pas de réencodage AAC ni
d'écriture de la source. Le WAV temporaire est contrôlé avec les statistiques
FFmpeg avant toute publication; une sortie invalide, tronquée, trop grande ou
un échec de normalisation n'émet aucun artefact. Le WAV est plafonné à 128 Mio,
avec un plafond calculé plus strict si la durée, la cadence et les canaux
impliquent un volume PCM inférieur. Le délai global est de 600 s et un thread
au plus est demandé. Ces limites n'imposent pas de plafond dur CPU/RSS au
processus natif.

Un second artefact JSON `owow-aac-adts-r128-normalization-report-v1` porte
`schema_version: "1.0.0"`, reste limité à 4096 octets et suit le
[schéma fermé du rapport de normalisation](../../examples/plugins/ffmpeg_reference/aac-adts-r128-normalization-report.schema.json).
Il conserve `source_sha256`, le SHA-256 du rapport R128 d'entrée et celui du
WAV, ainsi que la durée, le taux/canaux, les cibles, `normalization_type` et
les statistiques de sortie FFmpeg. Le schéma borne la forme, les clés, les
types et les valeurs locales; le handler contrôle les correspondances aux
entrées et les relations entre mesures et sortie.

Le décodage AAC et la quantification PCM16 sont avec perte, mais la sortie
reste PCM et n'est pas réencodée en AAC. Le gain linéaire ne doit créer ni
nouveau contenu ni nouvelle dynamique; ce n'est pas un mastering perceptuel,
une correction de mix ou un jugement de qualité musicale. Les exécutables
`ffprobe`/`ffmpeg` doivent déjà être installés localement; approbations du
plugin et de l'opération restent requises. Les comportements réels restent
**`DEFERRED_USER`**.

Le pont J14 étend le même plugin avec `video.synthesize.webvtt-to-mp4` et
`video.analyze.mp4-subtitles-to-webvtt`; il ne change pas les contrats J9, J13
ou WAV J12. Ses contrats déclarent `webvtt`, `text/vtt` et le type d'artefact
`text.subtitle_track` comme formats connus, non opaques. Cela ne signifie
pas que le noyau sache analyser ou convertir les sous-titres : sans plugin
explicitement activé et prérequis FFmpeg compatibles, ces opérations restent
indisponibles. Le profil de cues refuse les identifiants, réglages, balisages et
chevauchements. Les durées du conteneur et de l'unique flux vidéo doivent être
finies, positives et ≤300 s; les cues sont bornés par la plus courte. Le plugin
vérifie les identifiants de format et marques MP4 et refuse le profil QuickTime
MOV. Voir le
[guide du pont WebVTT/MP4](audiovisual-bridge.md) pour les limites, pertes et
validations différées.

Le pont texte-seul→vidéo J20 est distinct de ces conversions :
`video.synthesize.webvtt-to-burned-mp4` prend un WebVTT J14 strict et produit
une vidéo silencieuse noire 640 × 360 à 24 fps, avec les mêmes cues gravés via
le filtre FFmpeg `subtitles`/libass et conservés dans une piste `mov_text`.
Zéro cue est refusé. Chaque cue doit couvrir au moins un instant d'image à
24 fps : le handler refuse le cue si `ceil(start_ms * 24 / 1000)` n'est pas
strictement inférieur à `ceil(end_ms * 24 / 1000)`. Les cues dont le texte
gravé contient `{`, `}` ou `\` sont aussi refusés pour bloquer la syntaxe de
directives ASS. Ces contrôles sont propres au rendu J20; les opérations J14
restent inchangées. La durée suit la fin du dernier cue, arrondie au nombre
entier de frames nécessaire, pour une durée maximale de 30 secondes (720
frames). Le handler n'insère aucun texte dans l'expression du filtre : le
fichier temporaire utilise un nom relatif fixe dans le répertoire de travail
isolé. Au moment de l'invocation, le précontrôle FFmpeg exige `ffmpeg`,
`ffprobe`, le périphérique d'entrée `lavfi`, les filtres `color` et `subtitles`
avec libass, les encodeurs `mpeg4` (MPEG-4 Part 2) et `mov_text`, et le muxeur
MP4. La piste `mov_text` doit également être produite et vérifiée; son
indisponibilité fait échouer le traitement
avant publication. Aucun binaire ou codec n'est installé automatiquement.
L'initialisation du filtre peut échouer si les polices ou leur provider
manquent localement; aucun résultat n'est publié et le fallback des glyphes
varie selon le système. L'encodage vidéo est avec perte. L'opération
nécessite l'approbation humaine, n'est pas éligible au cache et reste sujette
aux limites de polices locales, CPU/RSS et E/S décrites dans le guide dédié;
aucun réseau ni GPU n'est requis.

L'entrée reste du texte horodaté déjà fourni. Ce n'est pas de la génération
vidéo sémantique à partir de prose. La piste `mov_text` conserve les cues dans
les limites du profil, mais le rendu brûlé, le choix/fallback des glyphes, le
positionnement et l'arrondi du minutage aux frames ne sont pas exactement
inversibles. Voir le
[guide du pont audiovisuel](audiovisual-bridge.md); toutes les validations
fonctionnelles restent **`DEFERRED_USER`**.

Le parcours J16 MP4→PNG et ses limites sont détaillés dans le
[guide d'extraction des frames vidéo](video-frame-extraction.md). Pour les
prérequis externes, profils de codec et licence des binaires FFmpeg, voir les
références ci-dessus; aucune installation automatique n'a lieu.

Les détails de prérequis, de consentement et d'installation manuelle sont
dans [Développer un adaptateur](plugin-development.md) et
[Installation et premier projet](installation.md). Cette référence n'a pas
été exécutée; toute validation fonctionnelle reste **`DEFERRED_USER`**.

### Licence des exécutables FFmpeg

FFmpeg est distribué sous LGPL 2.1 ou ultérieure par défaut. Des composants
ou configurations optionnels sous GPL 2 ou ultérieure peuvent faire relever
l'ensemble du binaire de la GPL. OWOW ne fournit ni ne redistribue ces
exécutables : l'opérateur vérifie la licence et la configuration du binaire
local qu'il choisit. Voir les
[considérations légales officielles de FFmpeg](https://www.ffmpeg.org/legal.html).

## Plan éditable de scènes et transcript (Jalon 151, plugin facultatif)

Le plugin standard-library
`examples/plugins/scene_transcript_plan_reference/` expose
`video.package.selected-scene-transcript-edit-plan` (`direction: package`,
capability `video.package.scene-transcript-edit-plan`). Il vérifie un plan
éditable avec un MP4, un rapport d'intervalles J149 et un transcript
J137/J141/J142; il produit un rapport JSON seulement, sans média, découpe, rendu, audio, FFmpeg ou
ffprobe.

| Port | Type d'artefact | Contenu |
| --- | --- | --- |
| `video` | MP4 vidéo | Source dont les octets exacts sont hachés en streaming. |
| `interval_report` | Rapport d'analyse | `owow-mp4-scene-intervals-report-v1` J149; sa source, son flux, son `time_base` et ses intervalles sont vérifiés. |
| `transcript` | `data.transcript` | `owow-audio-transcript-v1`, y compris un transcript révisé par J141/J142. |
| `plan` | `data.timeline` | Source JSON éditable `owow-scene-transcript-edit-plan-v1`. |
| `report` | `analysis_report` | `owow-scene-transcript-edit-plan-report-v1`, provenance et ancrages résolus. |

Le [schéma fermé du plan](../../examples/plugins/scene_transcript_plan_reference/edit-plan.schema.json)
exige `format: "owow-scene-transcript-edit-plan-v1"`,
`schema_version: "1.0.0"`, les hashes `source_sha256`,
`interval_report_sha256`, `transcript_sha256`, `video_stream_index`,
`time_base` et `entries`; aucun champ supplémentaire n'est accepté. Le
[schéma fermé du rapport](../../examples/plugins/scene_transcript_plan_reference/selected-scene-transcript-edit-plan-report.schema.json)
décrit le dérivé `owow-scene-transcript-edit-plan-report-v1`.

Le plan demande explicitement de 1 à 32 entrées dans l'ordre du montage. Les
`candidate_index` J149 doivent être uniques, mais peuvent suivre n'importe
quel ordre afin de permettre un montage non linéaire. Les
`timeline_start_ms` suivent cet ordre et sont strictement croissants. Chaque
ligne référence un `segment_index`, un `word_index` obligatoire entier ou
`null`, et `anchor_edge` égal à `start` ou `end`; `null` ancre un bord du segment, sinon
le bord du mot visé. Les entrées demandent également `offset_ms` signé dans
[-86 400 000, 86 400 000] et `timeline_start_ms` explicite dans [0,
359 999 999], qui ne peut dépasser le `duration_ms` du transcript. Le handler
résout le temps de bord depuis le transcript et exige l'égalité entière exacte
`timeline_start_ms = anchor_ms + offset_ms`. Les scènes utilisent chacune
l'intervalle J149 complet à vitesse d'origine, sur un track unique, sans
transition ni overlay. Des gaps sont autorisés; les chevauchements et les fins
après `transcript.duration_ms` sont refusés. Pour `time_base = num/den`, la
borne de fin de la ligne est calculée sans flottant :
`end_scaled = timeline_start_ms * den + duration_pts * num * 1000`. Elle doit
respecter `end_scaled <= transcript.duration_ms * den`; la ligne suivante
respecte `next_timeline_start_ms * den >= end_scaled`. Il n'y a pas d'arrondi
entre les PTS vidéo et les millisecondes du transcript. Le handler revalide
les invariants de temps/ordre du transcript nécessaires aux références,
refuse les booléens en nombres, les indexes/ancres invalides, les hashes
périmés, les clés inconnues ou les valeurs hors cap. Le schéma décrit les
formes et bornes locales; les correspondances entre hashes, index et ancrages
relèvent de l'opération.

Les plafonds sont MP4 ≤128 Mio, J149 ≤256 Kio, transcript ≤1 Mio, plan ≤256
Kio, rapport de sortie ≤256 Kio et entrées ≤135 790 592 octets cumulés. Le
transcript respecte aussi ≤4096 segments, ≤4096 mots cumulés et une durée
≤359 999 999 ms. Le MP4 est lu uniquement pour un SHA-256 streaming, sans
staging, décodage ou ffprobe; J149 est l'autorité des bornes PTS et du
`time_base`. Le rapport conserve PTS et time_base entiers exacts et les
placements en millisecondes entières; ils ne sont pas convertis les uns dans
les autres. Une deadline globale de 600 s est vérifiée de façon coopérative
entre les lectures synchrones; elle ne peut pas préempter une lecture bloquée
et ne constitue pas une borne système dure. Les SHA-256
identifient les octets hachés, mais ne sont pas une signature ni une preuve
d'authenticité. Le JSON source du plan, le transcript et les rapports d'entrée
restent immuables; une modification manuelle du plan produit une nouvelle
validation/provenance.

Cette association ne prétend pas effectuer de synchronisation labiale, de
phonèmes, de BPM, de détection de rythme ou d'intention artistique. Aucun
choix de scène ou d'ancre n'est implicite. Aucune piste audio n'est liée à ce
plan; son rapport ne prouve pas que le transcript correspond à la musique. Un
rendu futur devra associer explicitement un audio et sa provenance.
L'opération ne compose pas de rendu. Les validations de comportement restent
**`DEFERRED_USER`**.

## Plan éditorial multi-source de scènes et transcript (Jalon 152)

Le plugin standard-library facultatif
`examples/plugins/multi_source_scene_transcript_plan_reference/` expose
`video.package.multi-source-scene-transcript-edit-plan` (`direction: package`,
capability `video.package.multi-source-scene-transcript-edit-plan`). Il lie
plusieurs MP4 à leurs catalogues J149 et à un transcript J137/J141/J142 avant
tout rendu. L'opération distincte laisse intact le contrat mono-source J151.

| Port | Cardinalité | Contenu |
| --- | ---: | --- |
| `videos` | 2–8 | MP4 source `video.clip`; hashé en flux uniquement. |
| `interval_reports` | 2–8 | Rapports J149 `analysis_report`, `owow-mp4-scene-intervals-report-v1`. |
| `transcript` | 1 | Transcript `data.transcript`, `owow-audio-transcript-v1`. |
| `plan` | 1 | JSON éditable `data.timeline`, `owow-multi-source-scene-transcript-edit-plan-v1`. |
| `report` | 1 | `analysis_report`, `owow-multi-source-scene-transcript-edit-plan-report-v1`. |

Le plan versionné (`schema_version: "1.0.0"`) contient `transcript_sha256`,
une liste explicite `sources` avec 2–8 couples indexés `source_index`, et 2–256
`entries`. Chaque source fournit `source_sha256`,
`interval_report_sha256`, `video_stream_index` et son propre `time_base`.
Chaque entrée référence `source_index`, `candidate_index`,
`segment_index`, `word_index` (entier ou `null`), `anchor_edge`, `offset_ms` et
`timeline_start_ms`. Les sources sont indexées dans l'ordre de la liste du
plan. Au moins deux index de source distincts doivent être utilisés. Les
scènes peuvent être réordonnées et réutilisées, à condition que chaque
placement soit explicitement présent.

Le runtime résout les ports multi-valués indépendamment, en triant les
artefacts par identifiant; leurs positions ne lient donc pas une vidéo à son
catalogue. L'opération associe chaque MP4 au J149 correspondant par SHA-256
exact et exige une bijection non ambiguë avec les hashes du plan. Les hashes de
vidéos dupliqués ou une association multiple/absente sont refusés. Les
ancrages transcript gardent les temps en millisecondes entières; chaque
source conserve son index de flux et ses PTS/time_base propres. Pour chaque
entrée, le handler compare la durée J149 à son placement sans flottant : avec
`time_base = num/den`, `end_scaled = timeline_start_ms*den +
duration_pts*num*1000`; `end_scaled` doit être inférieur ou égal à
`transcript.duration_ms*den`, puis le départ suivant doit satisfaire
`next_timeline_start_ms*den >= end_scaled`. L'arithmétique emploie le
`time_base` de la scène précédente, même lorsque la source suivante a un autre
`time_base`. Une seule piste, intervalles entiers à vitesse source, gaps
permis; overlaps, transitions, overlays et rendu sont hors scope.

Caps : chaque MP4 ≤128 Mio et vidéos cumulées ≤512 Mio; J149 ≤256 Kio par
rapport et ≤2 Mio cumulés; transcript ≤1 Mio; plan ≤512 Kio; rapport ≤1 Mio;
total des entrées ≤540 540 928 octets. Chaque rapport J149 peut contenir au
plus 32 intervalles; 2–256 lignes, au moins deux sources utilisées; transcript
≤4096 segments, ≤4096 mots cumulés et durée ≤359 999 999 ms; offset
±86 400 000 ms. Le budget mémoire 256 Mio est une estimation, non une limite
système; aucun média n'est stagé. Le délai global de 600 s est coopératif et ne
peut pas interrompre un `read()` bloqué. Le SHA-256 lie les octets mais ne
prouve pas l'authenticité; aucun audio n'est fourni pour prouver l'origine du
transcript, et J147/J148 restent des références transitives via J149. Un futur
rendu multi-source doit encore normaliser dimensions, fps et couleurs.

Le [schéma fermé du plan](../../examples/plugins/multi_source_scene_transcript_plan_reference/multi-source-scene-transcript-edit-plan.schema.json)
et le [schéma fermé du rapport](../../examples/plugins/multi_source_scene_transcript_plan_reference/multi-source-scene-transcript-edit-plan-report.schema.json)
décrivent les structures et caps; les hash bindings et les relations PTS/timeline
sont validés par le handler. Aucune opération ne rend, ne coupe ou n'ajoute de
audio dans J152. Le comportement réel reste **`DEFERRED_USER`**.

## Proxy audiovisuel depuis un plan J152 (Jalon 153)

Le plugin FFmpeg local facultatif ajoute
`video.synthesize.multi-source-scene-transcript-plan-to-mp4`. Il prend les
vidéos J152, leurs catalogues J149, le transcript, le plan source éditable et
le rapport de validation J152, plus le WAV PCM16 normalisé J145 et son rapport
de provenance. Il produit un MP4 proxy audio+vidéo et un rapport de provenance
JSON fermé/versionné, sans modifier les sources ni le plan.

| Port | Cardinalité | Contenu |
| --- | ---: | --- |
| `videos` | 2–8 | MP4 originaux, chacun associé à son catalogue par SHA-256 exact. |
| `interval_reports` | 2–8 | Rapports J149 des mêmes vidéos, avec les intervalles PTS. |
| `transcript` | 1 | Transcript J137/J141/J142; son hash doit correspondre au rapport J152. |
| `edit_plan` | 1 | Source JSON J152 exacte et éditable; les octets sont hashés à nouveau. |
| `edit_report` | 1 | Rapport J152 vérifié contre le hash du plan source exact, le transcript et les sources. |
| `audio` | 1 | WAV PCM16 normalisé J145 dont les octets sont hachés. |
| `normalization_report` | 1 | Rapport J145; son `output_wav_sha256` doit égaler le hash du WAV. |
| `video` | 1 | Nouveau MP4 proxy audiovisuel avec perte. |
| `report` | 1 | Rapport fermé de provenance et de mesures de sortie. |

Les paramètres sont strictement fermés, tous obligatoires et sans défaut :

| Paramètre | Valeur requise |
| --- | --- |
| `profile_id` | Exactement `owow-av-mpeg4-q5-yuv420p-bt709-sdr-aac128-v1`; pas de fallback. |
| `width_px`, `height_px` | Entiers pairs, largeur 160–1920 et hauteur 90–1080. |
| `fps_num`, `fps_den` | Fraction réduite dans [1,30] images/s; numérateur 1–30000, dénominateur 1–1001. |
| `pixel_format` | Uniquement `yuv420p`, sortie SDR BT.709. |
| `fit_mode` | Exactement `contain`: padding sans crop. |
| `gap_color` | RGB canonique majuscule `#RRGGBB`, utilisé pour tous les gaps. |

Le profil encode MPEG-4 Part 2 natif qscale fixe 5 et AAC natif à 128 kb/s;
l'audio est explicitement rééchantillonné à 48 kHz.

Le handler associe chaque MP4 J149 par son hash exact, vérifie les sources,
catalogues et indexes contre les sources J152, et compare le hash des bytes de
`edit_plan` à `edit_plan_sha256` du rapport J152. Hash du rapport ou hash du
plan seul ne prouve pas l'authenticité. Les rapports J145 sont contrôlés de la
même façon; `output_wav_sha256` lie les bytes du WAV utilisé. La durée audio
exacte est `pcm_frame_count / sample_rate_hz` depuis le WAV et les métadonnées
PCM validées; le champ arrondi `source_duration_seconds` du rapport J145 décrit
l'AAC d'origine, pas la durée autoritaire du WAV.

La timeline J152 conserve les PTS/time_base par scène. Les sources admises
sont progressives, BT.709 explicitement étiquetées (primaires, transfert et
matrice), SDR et YUV 8 bits :
`yuv420p,yuv422p,yuv444p,nv12,nv21,yuyv422,uyvy422`; `yuvj420p,yuvj422p,yuvj444p`
ne sont admis qu'en range `pc`. La plage d'entrée doit être `tv` ou `pc`.
BT.601, HDR, RGB, entrelacé, métadonnées absentes/inconnues ou format non
listé sont refusés. `scale` reçoit explicitement la matrice BT.709 et la plage
mesurée, avec sortie `tv`/`yuv420p`; le handler ne retague pas les pixels.
Le `sample_aspect_ratio` de la source doit être exactement `1:1`; les sources
anamorphiques ou de SAR inconnu sont refusées. `-noautorotate` désactive toute
rotation implicite : display matrix/tag de rotation absents ou explicitement
nuls sont admis; rotation non nulle ou side data inconnues/ambiguës sont
refusées. Le rapport atteste `sample_aspect_ratio: "1:1"` et
`display_rotation_degrees: 0`.

Le WAV PCM16 mono/stéréo doit avoir un taux d'échantillonnage de
8 000–192 000 Hz. Il est rééchantillonné à 48 kHz puis encodé AAC natif à
128 kb/s; la vidéo utilise MPEG-4 Part 2 natif qscale fixe 5. Le compte de
frames de sortie est l'arrondi au plus proche de
`pcm_frame_count × fps_num / fps_den`, avec égalités demi-frame éloignées de
zéro. Chaque début absolu de plan et chaque fin PTS J149 sont arrondis
indépendamment à la grille CFR; durées et gaps dérivent des indexes absolus,
sans cumul d'arrondis. Une scène vide ou un overlap après quantification, une
borne hors grille PCM/audio ou une fin hors durée est refusé. Les gaps de
tête, internes et de fin sont rendus avec `gap_color`; si les scènes s'arrêtent
avant la durée audio, un gap trailing complète la vidéo jusqu'au nombre total
de frames. Le gap leading porte `position: "leading"` et
`before_entry_index: 0`; un gap entre scènes référence l'entrée suivante; le
gap trailing a `before_entry_index: null`.

Le rapport J153 `owow-multi-source-audiovisual-preview-report-v1` v1.0 utilise
un [schéma fermé plugin-owned](../../examples/plugins/ffmpeg_reference/multi-source-audiovisual-preview-report.schema.json).
Le bloc `output` conserve `profile_id`, `fit_mode` et `gap_color` même sans
gap, `filter_graph_input_mode` et l'orientation validée. Ce dernier champ vaut
`filter_complex_script` si `-h full` annonce l'alias legacy, sinon
`slash_filter_complex` pour `-/filter_complex`; les deux valeurs sont exactement
fermées dans le rapport. Le handler ne sonde pas séparément la prise en charge
du préfixe moderne. `audio_bitrate_kbps: 128` est configuré, pas mesuré.
Il conserve hashes du plan/rapport J152, transcript, WAV/rapport J145, chaque
source/catalogue J149 et MP4, PTS/time_base, erreurs start/end/durée, frames
PCM/rate/canaux, gaps/couleur, sortie vidéo/AAC et deltas rationnels exacts
réduits. La différence de durée transcript/audio doit être ≤ une frame vidéo;
vidéo versus piste AAC muxée doit rester ≤ une frame vidéo +1024 échantillons.
`muxed_audio_minus_input_delta` est le delta rationnel signé AAC muxé
moins PCM source; le delta vidéo moins AAC muxé est séparément rapporté.
`source_aac_sha256` est une provenance héritée du rapport J145; aucun AAC
d'origine n'est lu en entrée. `audio.declared_source_duration_seconds` garde
la durée J145 comme information d'origine seulement; aucun timing n'est
calculé depuis cette chaîne. Les ratios exacts sont des chaînes entières
signées/rationnelles sans conversion float. Le plan JSON reste inchangé.

L'étape requiert les exécutables FFmpeg/ffprobe et les filtres/encodeurs
annoncés par le build local. Un codec, filtre ou format pixel manquant échoue
clairement, sans installation, téléchargement ou encodeur de repli. Le contrat
définit explicitement le sous-ensemble couleur admis; les sources HDR ou
profils couleur hors de ce sous-ensemble sont refusés au lieu d'être convertis
implicitement.
Le rapport valide structurellement le conteneur, exactement un flux vidéo et
un flux AAC, l'absence de sous-titres, codecs, dimensions, cadence et durées;
ces vérifications ne certifient pas la qualité perceptuelle ni la
synchronisation labiale. Le proxy est avec perte et ne remplace jamais
les originaux ou un master.

Caps : 2–8 MP4, ≤128 Mio par source/≤512 Mio cumulés, durée ≤300 s, ≤8 flux et
1920×1080; rapports J149 ≤256 Kio chacun/≤2 Mio cumulés et ≤32 candidats par
catalogue; transcript ≤1 Mio; plan J152 ≤512 Kio; rapport J152 ≤1 Mio; WAV
PCM16 ≤128 Mio; rapport J145 ≤4096 octets. Total exact d'entrée ≤675 811 328
octets. Le plan contient 2–128 placements; timeline/audio ≤300 s et sortie
≤9000 frames. MP4 sortie ≤256 Mio, rapport ≤512 Kio, octets sortants
≤268 959 744 et staging exact ≤940 048 384 octets (896 Mio +512 Kio).
Le filtergraph UTF-8 est écrit en fichier privé et plafonné à 512 Kio. Un encode
FFmpeg au plus, cinq listings de capacité (y compris `-h full`) ≤1 Mio chacun,
neuf probes ffprobe ≤1 Mio chacun, stderr d'encodage ≤2 Mio et sorties
capturées ≤16 Mio au total. Au plus 15 processus enfants, un thread et une
deadline coopérative de 3600 s. La mémoire estimée
est 1024 Mio, non garantie par une limite RSS de l'OS; la deadline ne préempte
pas un read synchrone bloqué. Aucun Vast.ai n'est contacté.

Le prévol explicite se limite aux cinq sorties `-filters`, `-encoders`,
`-muxers`, `-h muxer=mp4` et `-h full`, bornées à 1 Mio chacune; il ne
constitue pas un inventaire exhaustif du build. Les démuxeurs MP4/WAV et le
périphérique d'entrée `lavfi` sont validés par l'unique invocation
d'encodage. Leur absence fait échouer cette invocation sans retry, fallback
ni artefact partiel. Après `-h full`, le handler utilise l'option
`-filter_complex_script` si elle est annoncée, sinon la forme moderne
`-/filter_complex`; le mode est consigné par `filter_graph_input_mode`. Si
l'option sélectionnée est rejetée par le build, l'unique invocation échoue
sans fallback, retry ou artefact. Le handler ne vérifie pas séparément la
prise en charge du préfixe moderne. Cette sélection de syntaxe n'est pas un
fallback d'encodeur. Une capacité manquante ou source non admise fait échouer
le handler sans installation, téléchargement ou encodeur alternatif. Le proxy
réencode les scènes MPEG-4 Part 2 qscale 5 et l'audio AAC à 128 kb/s; il est
avec perte et ne remplace ni les sources ni un master. FFmpeg est sous LGPL
par défaut, mais les composants optionnels du build peuvent relever de GPL.
Voir la [grille d'acceptation statique J153](../acceptance/milestone153.md);
les validations comportementales restent **`DEFERRED_USER`**.

Aucun test, build, import/runtime OWOW, média, appel FFmpeg/ffprobe réel,
réseau, GPU, Vast.ai, SSH, modèle ou téléchargement n'est utilisé pendant le
développement. Les validations de rendu, codecs, durations, limites et
absence de sortie partielle restent **`DEFERRED_USER`**.

### Muxage audio du plan J155 (J156)

`video.synthesize.j155-silent-mp4-wav-to-mp4` consomme le MP4 silencieux du
plan J155, son plan et rapport, et le WAV PCM16 exact hash-lié par ces artefacts.
Le rapport dérivé est `owow-j156-silent-video-audio-mux-report-v1`, décrit par
le [schéma fermé du plugin](../../examples/plugins/ffmpeg_reference/j156-silent-video-audio-mux-report.schema.json).
Le MP4 d'entrée doit avoir un flux vidéo et aucun audio; le rapport J155 exige
`output_audio_policy: "video_only_no_audio"`. La sortie est un MP4 nouveau
avec vidéo stream-copy et uniquement une piste AAC native explicitement
encodée; une entrée, source audio ou rapport incohérent échoue fermé.

Le `audio_offset_ms` signé du plan est converti en échantillons par arithmétique
entière exacte, arrondi nearest/ties-away-from-zero, avec erreur résiduelle
rationnelle dans le rapport. Offset positif : trim du début WAV; offset
négatif : silence inséré au début. Le résultat est ensuite pad/trim à la durée
vidéo mesurée, avec pertes et compteurs consignés. Le WAV suit exactement le
profil du writer J145 : RIFF/WAVE PCM16LE, en-tête de 44 octets, chunk `fmt␠` de
16 octets directement suivi par `data`, aucun chunk supplémentaire, mono/stéréo
à 8–48 kHz; toute autre disposition PCM16 échoue fermé. Fréquence et canaux
conservés; AAC LC cible 320 000
bit/s avec débit mesuré séparément, limité à 512 000 bit/s. Le delta signé de durée AAC/vidéo peut
atteindre 1 024 échantillons/fréquence audio et figure comme ratio exact dans
`output.audio_minus_video_duration`. Le MP4 de revue utilise le profil
`container_profile: fragmented_mp4_review` et est fragmenté avec
`frag_keyframe+empty_moov+default_base_moof`; compatibilité des lecteurs non
évaluée, aucun master final promis. Profil vidéo ≤1920×1080 et ≤9 000 frames
(≤30 fps ×300 s). Pas de fallback, installation,
sous-titres ou streams implicites. Caps: MP4 ≤256 MiB, WAV ≤128 MiB, plan ≤1 MiB, rapport J155 ≤4 MiB,
entrées ≤389 MiB, MP4 sortie ≤272 MiB, rapport ≤4 MiB (sorties ≤276 MiB),
staging média ≤656 MiB, JSON ≤9 MiB, durée ≤300 s, 1 thread et deadline
coopérative ≤600 s. Processus ≤6 (2 ffprobe + 3 listings + 1 encodage), captures
cumulées ≤4 MiB, listings ≤512 KiB chacun, ffprobe ≤256 KiB chacun, stderr
d'encodage ≤1 MiB. Le prévol liste `-filters`, `-encoders` et `-muxers`; il
vérifie AAC, MP4 et les filtres `atrim`/`adelay`/`apad`/`asetpts`. Le profil
`aac_low` et le débit exact selon la fréquence/canaux sont validés à l'unique
invocation. Un codec vidéo incompatible échoue à cet encodage avant
publication, sans retry/fallback. Les détails
de provenance et les limites sont dans le [guide J155/J156](lipsync-correction.md#j156--muxage-audiovisuel-local); tous les résultats réels restent
**`DEFERRED_USER`**.

### Empaquetage faststart de l'aperçu J156 (J157)

`video.synthesize.j156-fragmented-mp4-to-faststart-mp4` consomme le MP4 J156
et son rapport avec un objet `approval` requis contenant `approved: true` et
les SHA-256 exacts des deux entrées. Le hash du MP4 doit correspondre à
`output.sha256` du rapport J156; son `video_sha256` top-level est la provenance
d'une vidéo antérieure. L'opération hash les octets et compare
l'approbation avant tout sous-processus; aucune valeur par défaut ni signature
implicite n'est acceptée. Elle émet un MP4 neuf non fragmenté
(`container_profile: "mp4_faststart"`) et un rapport
`owow-j157-faststart-package-report-v1` conforme au
[schéma J157](../../examples/plugins/ffmpeg_reference/j157-faststart-package-report.schema.json).

Après validation du MP4 J156 `fragmented_mp4_review`, de ses flux uniques
vidéo/AAC et de leurs temps/compteurs, le handler remuxe avec des `-map`
explicites et copie les deux codecs sans filtre ni réencodage. Les probes
`ffprobe -count_frames` peuvent lire les flux pour vérifier les nombres de
frames; l'absence de décodage concerne le remux, pas ces probes. Le fichier
candidat est un nouveau temporaire seekable, jamais un pipe, pour permettre la
seconde passe `faststart`; la publication attend la validation ffprobe et
structurelle (`moov` avant `mdat`, aucun `moof`). Sources immuables, erreur
fermée sans fallback ou artefact partiel. Le rapport lie les hashes et
consigne les limites de préservation de métadonnées. Le profil de sortie ne
garantit pas la compatibilité universelle des lecteurs; voir le
[guide J157](lipsync-correction.md#j157--mp4-faststart-approuve) pour les caps
et limites, qui restent **`DEFERRED_USER`** côté comportement réel.

## Plugin de conversion SRT ↔ WebVTT (J21, facultatif)

Le plugin stdlib optionnel `examples/plugins/subtitle_reference/` expose deux
contrats distincts. Il ne lance aucun processus externe et ne dépend pas de
FFmpeg.

| Contrat | Entrée → sortie | Opération |
| --- | --- | --- |
| `text.convert.srt-to-webvtt` | Un artefact `text.subtitle_track` (`text/plain`, format `srt`) → un `text.subtitle_track` (`text/vtt`, format `webvtt`) | Valide le profil SRT strict puis émet un WebVTT canonique. |
| `text.convert.webvtt-to-srt` | Un artefact `text.subtitle_track` (`text/vtt`, format `webvtt`) → un `text.subtitle_track` (`text/plain`, format `srt`) | Valide le profil texte WebVTT puis émet un SRT canonique. |

`text/plain` décrit le texte SRT; le contrat n'invente pas de type MIME SRT
spécifique. Chaque port prend exactement un artefact, aucune direction ne
prend de paramètre, et une direction n'est disponible que lorsque son
contrat est explicitement déclaré. Les entrées et sorties sont bornées et
validées avant toute exposition d'artefact. Le plugin ne fait aucune
interprétation sémantique des textes et ne produit ni audio ni vidéo.
Une entrée SRT sans cue est zéro octet (ou BOM initial seul); les fichiers
formés de lignes vides seules sont refusés. Une entrée WebVTT sans cue doit
être exactement `WEBVTT\n\n` après retrait d'un éventuel BOM initial et
normalisation des CRLF; les lignes vides supplémentaires sont refusées. Ces
cas vides donnent respectivement une sortie SRT zéro octet et `WEBVTT\n\n`.
En WebVTT, seul `&amp;` exact est accepté pour coder `&` et décodé en `&` dans
la sortie SRT; un `&` brut/non échappé ou toute autre référence est refusé.

Voir le [guide du pont SRT ↔ WebVTT](subtitle-bridge.md) pour la grammaire,
les limites, les formes canoniques et les pertes. Aucun test fonctionnel ou
fichier média n'a été exécuté; les validations restent **`DEFERRED_USER`**.

## Transcript audio JSON → WebVTT (J137–J138, facultatif)

Le plugin subtitle accepte un document correctible `owow-audio-transcript-v1`
(`application/json`, version `schema_version` 1.0.0) puis le projette vers un
artefact `text.subtitle_track` WebVTT. Sa forme de base est publiée dans le
[schéma JSON Schema Draft 2020-12 du plugin](../../examples/plugins/subtitle_reference/audio-transcript.schema.json).
Le document déclare `duration_ms` et contient zéro à 4096 segments; chaque
segment porte `start_ms`, `end_ms` et `text`, et peut garder `words`,
`speaker_id` et `confidence_ppm`. Chaque mot possède ses temps et son texte,
ainsi qu'une confiance facultative en parties par million.

| Contrat | Entrée → sortie | Paramètre obligatoire |
| --- | --- | --- |
| `text.convert.audio-transcript-to-webvtt` | Un artefact `data.transcript` (`application/json`, format `owow-audio-transcript-v1`) → un artefact `text.subtitle_track` (`text/vtt`, format `webvtt`) | `granularity`: exactement `segment` ou `word` |

Le contrat ne définit aucune valeur par défaut pour `granularity`. Le mode
`segment` écrit un cue par segment et n'exporte ni `speaker_id`, ni
`confidence_ppm`, ni les données de mots; le mode `word` écrit un cue par mot
et refuse un segment sans mot. Le JSON source éditable est conservé comme
artefact distinct; le WebVTT est une sortie dérivée et ne remplace jamais sa
source. La conversion ne génère ni ne corrige les paroles ou les temps.

Les sémantiques entre champs sont vérifiées par l'opération : clés ou
structures inconnues, contrôles et markup non pris en charge sont refusés; les
temps sont des entiers millisecondes non booléens, `start_ms < end_ms`, bornés
par la durée finie, et les segments comme les cues exportés doivent être
ordonnés et non chevauchants. **Toute annotation `words` fournie est validée
dans les deux modes** : bornes en entiers millisecondes non négatifs avec
`start_ms < end_ms`, dans la durée déclarée et le segment parent, triées et
non chevauchantes. En mode
`segment`, les mots ne sont pas projetés dans le VTT, mais ne sont pas ignorés
ni écartés silencieusement lors de la validation. En mode `word`, ils sont
exportés tels que fournis; aucune opération ne les trie ou ne les corrige.

Le nombre cumulé de mots annotés dans tous les segments est plafonné à 4096,
quel que soit `granularity`. Le schéma plugin-owned utilise `maxItems: 4096`
sur chaque tableau `segments` ou `words`, ce qui borne chaque tableau
individuellement; il ne compte pas les éléments répartis entre plusieurs
tableaux de mots. Le handler applique donc séparément le plafond cumulatif.
Voir la référence officielle JSON Schema pour les
[tableaux et le mot-clé `maxItems`](https://json-schema.org/understanding-json-schema/reference/array).

Le JSON d'entrée est limité à 1 Mio; les cues exportés restent limités à 4096,
chaque texte de cue à 16 Kio UTF-8 et le WebVTT à 8 Mio. Un `&` littéral
devient `&amp;` comme dans le pont SRT → WebVTT. Ces contrôles opérationnels
complètent le schéma; le schéma de base n'exprime pas les contraintes
temporelles entre éléments ni le total des mots imbriqués.

Voir le [guide du transcript et de l'export](subtitle-bridge.md).
Les validations comportementales de J137–J138 restent **`DEFERRED_USER`**.

## Patch de correction JSON du transcript (J141–J142, facultatif)

`text.correct.audio-transcript-patch` accepte un transcript source et un
document de patch distincts, puis produit une nouvelle version du transcript.
Le [schéma Draft 2020-12 du patch](../../examples/plugins/subtitle_reference/audio-transcript-correction.schema.json)
ferme les clés et borne la liste à 4096 corrections.

| Port / format | Fonction |
| --- | --- |
| `transcript` : `data.transcript`, `application/json`, `owow-audio-transcript-v1` | Source exacte dont les octets sont hachés en SHA-256. |
| `patch` : `data.transcript_patch`, `application/json`, `owow-audio-transcript-correction-v1` | Corrections versionnées avec `path`, `expected` et `value`. |
| `corrected_transcript` : `data.transcript`, `application/json`, `owow-audio-transcript-v1` | Nouvelle sortie JSON, créée seulement après application et revalidation complètes. |

Un chemin JSON Pointer ne peut cibler que le texte, le début ou la fin d'un
segment, ou ces mêmes champs d'un mot existant. Les indices canoniques sont
basés sur zéro; IDs, chemins supplémentaires et cibles répétées sont refusés.
Le hash de la source doit correspondre à ses octets exacts, et `expected` doit
égaler exactement la valeur trouvée. Les types doivent être exacts; les
booléens ne sont pas acceptés comme nombres. Le handler valide source et patch,
applique les changements à une copie en mémoire, puis revalide tout le
transcript corrigé avant d'exposer une seule nouvelle sortie. Aucun fichier
source ou patch n'est écrasé et aucune sortie partielle n'est publiée.

Chaque entrée est limitée à 1 Mio (2 Mio cumulés), la sortie à 1 Mio, avec au
plus 4096 corrections. Le source et le patch restent deux entrées de
provenance séparées. Cette opération ne fait pas d'ASR et n'appelle aucun
modèle. Elle reprend conceptuellement les préconditions `test` et la
substitution `replace` de JSON Patch, mais son document versionné OWOW est un
format strict spécifique, sans revendication de conformité RFC 6902.

La lecture `schema_version: "1.0.0"` reste stricte et conserve uniquement les
cibles scalaires historiques. La version `1.1.0` ajoute la cible
`/segments/i/words` pour remplacer une liste complète : `expected` est `null`
si la propriété n'existe pas, sinon l'array exact actuel; `value` est un
array de mots complets (au plus 4096) ou `null` pour retirer la propriété.
Les objets mot doivent respecter le format transcript. Le plafond cumulatif
de 4096 mots dans le transcript reste vérifié après application et revalidation
complète, quel que soit le nombre de listes remplacées.

Les patchs v1.0 restent utilisables par les lecteurs v1.1; les lecteurs v1.0
refusent la version v1.1. Les listes ne sont jamais fusionnées ou triées. Les
patchs v1.0 ou v1.1 sans correction effective, avec des cibles répétées, ou
avec un chemin qui en recouvre un autre parent/enfant sont refusés. Une
correction de liste chevauchant un chemin enfant tel que
`/segments/i/words/j/text` ne peut donc pas figurer dans le même patch.

Le schéma ferme la structure JSON, choisit les formes autorisées selon la
version et borne chaque liste de mots à 4096 éléments. L'opération contrôle
les règles qui dépendent de la source ou de plusieurs corrections : hash,
existence de la cible, correspondance exacte de `expected`, doublons,
chevauchements et absence de no-op. Après application sur copie, le handler
revalide aussi les intervalles, l'ordre, le contenu dans le segment et le
plafond cumulatif de 4096 mots. `maxItems` ne garantit pas à lui seul ces
invariants inter-champs.

Les validations comportementales restent **`DEFERRED_USER`**.

## Plugin karaoké ASS (J22, facultatif)

`examples/plugins/karaoke_reference/` ajoute trois conversions locales en
bibliothèque standard Python :

| Contrat | Entrée → sortie | Opération |
| --- | --- | --- |
| `text.karaoke.timeline-sync-to-cues` | `data.timeline` (`application/json`, `json`) → `text.karaoke_cues` (`application/json`, `owow-karaoke-cues-v1`) | Projette les mots de `timeline_sync.json` v2 vers un format IR de cues karaoké centiseconde. |
| `text.karaoke.cues-to-ass` | `text.karaoke_cues` (`application/json`, `owow-karaoke-cues-v1`) → `text.subtitle_track` (`text/plain`, `ass`) | Écrit un fichier ASS canonique, un événement par mot, avec un tag `\kf` de durée entière en centisecondes. |
| `text.karaoke.ass-to-cues` | `text.subtitle_track` (`text/plain`, `ass`) → `text.karaoke_cues` (`application/json`, `owow-karaoke-cues-v1`) | Extrait uniquement le profil ASS canonique émis par le plugin. |

Le plugin ne lit pas d'audio et ne rend ni ASS, ni vidéo. Le profil de départ
ignore explicitement `audio_source`, `bpm`, `beats`, `downbeats`, `sections`,
`shot_cut_grid` et les phonèmes; les mots, temps et voix disponibles sont
projetés vers les cues. Les secondes sont arrondies en centisecondes avec
`Decimal`/demi supérieur; l'erreur est plafonnée à 5 ms par bord et à 10 ms
sur une durée. Les départs décroissants sont refusés; les départs égaux
conservent l'ordre source. `\kf` couvre un mot entier : aucune précision
phonémique n'est inventée. `speaker` est préservé dans `Name`; les entrées
sans voix donnent un `null` dans l'IR. La disposition est déterministe et
réutilise la première lane libre; huit lanes simultanément actives au total
sont admises, sans plafond séparé sur le nombre de speakers. Au-delà, le
traitement échoue sans éliminer de mots.

Les entrées sont bornées à 1 Mio, les sorties à 8 Mio, la durée doit rester
inférieure à 100 heures (IR : 1 à 35 999 999 centisecondes), le compte à 4096
mots/cues et chaque texte à 1 Kio.
Le parseur refuse les clés JSON dupliquées/inconnues, NaN/Inf, les
temporisations invalides et le texte non vide contenant un BOM, `{}`, `<>`,
un antislash, un caractère de contrôle ou U+2028/U+2029; les espaces
ordinaires restent admis. Il refuse aussi les
styles/overrides/directives hors profil canonique; seuls les huit styles
`OWOW_Lane01..08` et le tag `\kf`
exact sont admis. Les huit styles sont toujours présents, y compris si aucun
cue n'est émis. Le temps ASS utilise `H:MM:SS.cc`, avec l'heure non rembourrée
de 0 à 99. L'IR→ASS→IR préserve le
sous-ensemble structuré; le formatage général ASS n'est pas réversible. Les
phonèmes, `audio_source`, bpm, beats/downbeats, sections et `shot_cut_grid` ne
sont pas récupérés. Aucune dépendance, cache, E/S temporaire, processus,
réseau ou GPU n'est utilisé. Les opérations J14, J20 et J21 restent inchangées.

Voir le [guide du pont karaoké](karaoke-bridge.md) pour le schéma IR, les
formats, la grammaire ASS, les pertes et les références. Toutes les validations
comportementales restent **`DEFERRED_USER`**.

## Plugin SMF MIDI ↔ IR d'événements (J23, facultatif)

`examples/plugins/midi_reference/` ajoute deux contrats distincts, tous deux
en bibliothèque standard :

| Contrat | Entrée → sortie | Opération |
| --- | --- | --- |
| `audio.analyze.smf-to-event-ir` | `audio.midi_sequence` (`audio/midi`, format `smf`) → `audio.midi_events` (`application/json`, format `owow-smf-events-v1`) | Lit les événements du sous-ensemble SMF déclaré et les exprime en ticks absolus. |
| `audio.synthesize.event-ir-to-smf` | `audio.midi_events` (`application/json`, format `owow-smf-events-v1`) → `audio.midi_sequence` (`audio/midi`, format `smf`) | Sérialise le même sous-ensemble en fichier SMF Type 0/1 canonique. |

L'IR logique est `owow.smf-events/1.0.0`; sa racine contient exactement
`schema_version`, `file_type`, `ticks_per_quarter` et `tracks`, avec
`schema_version: "1.0.0"`. Chaque piste porte `end_tick` et `events`.
Chaque événement garde son `tick` absolu et l'ordre du tableau, y compris
quand plusieurs messages ont le même tick. Le [guide MIDI](midi-bridge.md)
détaille les champs de chaque statut/meta, le profil SMF, les limites et la
normalisation du conteneur. L'analyse SMF→IR est à perte sur l'encodage binaire
(`known_loss`); la synthèse IR→SMF restaure l'IR structurée (`none`) mais
écrit une nouvelle représentation canonique. Aucun aller-retour à l'octet
n'est promis. Tout comportement reste **`DEFERRED_USER`**.
