# Profil 3MF Core mesh ↔ glTF embedded

Le plugin facultatif `examples/plugins/three_mf_reference/` relie deux
formats de maillage structurés dans les deux sens :

| Contrat | Entrée → sortie | Sens |
| --- | --- | --- |
| `scene3d.synthesize.embedded-gltf-to-3mf-core` | glTF J10 → package 3MF | Synthèse d'un conteneur 3MF canonique à partir du mesh glTF accepté. |
| `scene3d.analyze.3mf-core-to-embedded-gltf` | package 3MF → glTF J10 | Extraction du mesh strict accepté vers un glTF embedded canonique. |

Les ports utilisent `scene.3d`, `model/gltf+json`/`gltf` pour glTF et
`model/3mf`/`3mf` pour le package 3MF. Le format 3MF doit être explicite dans
le registre du plugin; aucun adaptateur générique ne déduit le contenu d'une
extension de fichier.

## Profil 3MF accepté

Le conteneur est un package OPC ZIP canonique et borné. Il contient exactement
ces trois membres, sans répertoire ou entrée auxiliaire :

1. `[Content_Types].xml`
2. `_rels/.rels`
3. `3D/3dmodel.model`

Le ZIP et le total décompressé sont limités chacun à 8 Mio; le XML modèle est
limité à 8 Mio et `[Content_Types].xml` ainsi que `_rels/.rels` à 16 Kio
chacun. Les méthodes Store et Deflate sont les seules admises. L'ordre des
entrées dans le répertoire central d'entrée peut varier, mais l'ensemble des
noms doit être exactement celui ci-dessus. Les entrées dupliquées, chiffrées,
inattendues, de méthode inconnue, aux tailles incohérentes ou dépassant les
budgets sont refusées. Pour chaque entrée ZIP, les bits d'indicateurs
« general purpose » doivent valoir exactement zéro (`flag_bits == 0`); tout
bit activé est refusé, y compris les indicateurs de chiffrement, de
descripteur de données et d'options de compression. Les noms d'entrée ASCII
ne nécessitent pas le bit UTF-8. Dans l'archive, les étendues des fichiers locaux
doivent être contiguës, commencer à l'octet 0 et s'arrêter au début du
répertoire central : aucun préfixe, trou ou octet final non indexé n'est
accepté. Le ZIP émis est `ZIP_STORED` et écrit les parties dans l'ordre fixe
`[Content_Types].xml`, `_rels/.rels`, `3D/3dmodel.model`. Il utilise des noms
ASCII, des horodatages fixes au 1er janvier 1980, sans commentaire ni champ
extra. Le décompresseur doit appliquer les limites pendant la lecture, pas
seulement après extraction.

Le parseur XML n'accepte que ces trois URI de namespace exactes : OPC Content
Types `http://schemas.openxmlformats.org/package/2006/content-types`, OPC
Relationships `http://schemas.openxmlformats.org/package/2006/relationships`
et 3MF Core `http://schemas.microsoft.com/3dmanufacturing/core/2015/02`.
N'importe quel préfixe lexical est admis uniquement s'il se résout à l'URI
attendue pour le document; un namespace étranger ou additionnel est refusé.
Les DTD, BOM, déclarations/références d'entités, commentaires, instructions
de traitement (y compris à l'extérieur de l'élément racine), texte libre,
éléments, attributs et champs non prévus sont refusés. La profondeur
d'imbrication XML maximale est de 16. Aucune résolution externe n'est
effectuée.

Le profil de modèle accepte un unique objet de type `model`, avec un mesh
triangulaire et un seul élément build sans transformation. Il n'accepte ni
composants, ni matériaux, ni métadonnées, ni thumbnail, ni protection, ni
ressource externe. Le contenu XML doit suivre les relations et types
canoniques attendus du profil; un document valide plus général mais hors de
ce sous-ensemble reste refusé.

Le mesh doit avoir de 4 à 10 000 sommets et de 4 à 10 000 triangles. Les
indices doivent référencer des sommets existants. Les positions sont finies;
après conversion en mètres, leur valeur absolue ne dépasse pas 1 000 000 m.
Les faces dégénérées sont rejetées.

La topologie doit être orientée et fermée selon le profil : chaque arête non
orientée apparaît dans exactement deux triangles et les deux triangles la
parcourent en sens opposés. Les composantes sont déterminées par l'adjacence
des triangles via les arêtes partagées; un simple sommet commun ne relie pas
deux composantes pour ce calcul. Chaque composante doit avoir un volume signé
strictement positif. Les coques de volume négatif, qui pourraient représenter
des cavités internes, sont donc refusées. Ce profil ne sait ni préserver ni
réparer des cavités, des surfaces internes ou des coques inversées. Ces
contrôles ne vérifient pas la manifoldness complète du voisinage autour de
chaque sommet. Ils n'établissent pas non plus l'absence d'auto-intersections
et ne prouvent pas qu'un modèle est fabricable.

## Profil glTF J10

Le glTF entrant comme le glTF produit suit le sous-ensemble `embedded-triangle-mesh-v1` de J10 :

- JSON ≤8 Mio et buffer base64 embedded ≤4 Mio;
- une scène, un node, un mesh et une primitive `TRIANGLES`;
- positions `POSITION` en float32 `VEC3`, indices uint16 `SCALAR`;
- de 4 à 10 000 sommets et triangles;
- aucun `.glb`, buffer ou URI externe, extension, champ hors profil ou autre
  ressource de scène.

Les coordonnées glTF sont en mètres et leur valeur absolue est bornée à
1 000 000 m. Après conversion vers glTF, les valeurs restent contrôlées dans
ce même domaine et doivent rester représentables en float32. Ce plugin ne
charge pas de scène générale et n'effectue aucun rendu.

## Unités, axes et winding

glTF utilise des mètres, avec `+Y` vers le haut, `+Z` vers l'avant et `-X`
vers la droite. 3MF utilise `+Z` vers le haut, `+X` vers la droite et `+Y`
vers l'arrière. Le plugin convertit ces repères au lieu de recopier les
coordonnées. Les unités 3MF prises en charge sont `micron`, `millimeter`,
`centimeter`, `inch`, `foot` et `meter`; si l'attribut d'unité est absent,
la valeur par défaut est le millimètre.

Pour créer le 3MF canonique en millimètres depuis glTF en mètres :

```text
(x3, y3, z3) = 1000 × (-xg, -zg, yg)
```

La transformation a un déterminant négatif, donc l'ordre des indices `v2` et
`v3` est échangé afin de conserver l'orientation des faces. Le fichier 3MF
émis déclare `unit="millimeter"` et borne les coordonnées à ±1 000 000 000 mm,
ce qui correspond à ±1 000 000 m.

Pour convertir des coordonnées 3MF en mètres puis en repère glTF :

```text
(xg, yg, zg) = (-x3, z3, -y3) × facteur_vers_mètres
```

Le même échange des indices `v2`/`v3` compense la réflexion. Après conversion,
les coordonnées sont bornées à ±1 000 000 m et quantifiées selon le profil
float32 de J10. Une conversion d'unité puis une quantification float32 ne
préservent pas nécessairement les décimales XML d'origine.

## Ce qui est perdu ou refusé

Le plugin ne conserve pas les octets ZIP, l'ordre XML, les espaces, préfixes
ou lexèmes numériques. Il ne restitue pas les champs de scène, la convention
d'axes initiale, l'unité d'entrée, des métadonnées, matériaux, composants,
extensions ou objets additionnels. Les fichiers d'export sont réécrits dans
une forme canonique; ils ne constituent pas une restauration bit à bit.

Tout élément hors profil est refusé au lieu d'être supprimé silencieusement.
Le plugin n'annonce pas d'absence d'auto-intersections, de réparation, de
prise en charge des cavités, de compatibilité avec tous les logiciels 3MF,
d'aptitude à l'impression, de slicing ou de validation CAD. Il n'interprète
pas une description textuelle en maillage.

## Consentement et validations différées

Le plugin ne demande que la bibliothèque standard et ne nécessite ni réseau,
ni GPU, ni bibliothèque native, ni outil CAD/slicer. Il doit être consenti
explicitement par son fingerprint, puis son opération doit être invoquée
explicitement selon le workflow du projet. Les plafonds déclarés bornent les
données traitées, mais ne confinent pas strictement le temps CPU ou le RSS.

Les contrôles comportementaux sur ZIP/XML, topologie, conversions d'unités et
axes, ainsi que l'interopérabilité avec des logiciels tiers, n'ont pas été
exécutés pendant le développement. Leur statut est **`DEFERRED_USER`**; aucune
validation fonctionnelle ou géométrique n'est revendiquée.

## Références et inspirations

Les contrats s'inspirent des formats et contraintes documentés par
[3MF Core v1.4.0](https://github.com/3MFConsortium/spec_core/blob/master/3MF%20Core%20Specification.md),
le [catalogue officiel 3MF](https://3mf.io/spec/) et la
[spécification glTF 2.0 de Khronos](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html).
[lib3mf](https://github.com/3MFConsortium/lib3mf) est une implémentation plus
large sous [licence BSD-2-Clause](https://github.com/3MFConsortium/lib3mf/blob/master/LICENSE);
elle sert de repère de l'écosystème uniquement. Aucun de son code, binaire ou
asset n'est repris, et aucune dépendance lib3mf n'est ajoutée.
