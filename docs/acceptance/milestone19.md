# Grille d’acceptation — Jalon 19

## Portée et statut

Ce jalon ajoute le plugin facultatif `examples/plugins/three_mf_reference/`
pour échanger un sous-ensemble de maillages glTF J10 et un package mesh 3MF
Core. Les deux contrats sont distincts et orientés :

| Contrat | Entrée → sortie | Sens |
| --- | --- | --- |
| `scene3d.synthesize.embedded-gltf-to-3mf-core` | glTF J10 → package 3MF Core mesh | Crée un nouveau package canonique à partir du mesh admis. |
| `scene3d.analyze.3mf-core-to-embedded-gltf` | package 3MF Core mesh → glTF J10 | Extrait le mesh admis sous une représentation glTF canonique. |

Les deux formats utilisent les ports `scene.3d`; glTF est
`model/gltf+json` / `gltf`, et le package est `model/3mf` / `3mf`. Un chemin
inverse n'est disponible que lorsque le contrat correspondant est déclaré et
le plugin explicitement consenti.

**Toutes les validations comportementales restent `DEFERRED_USER`.** Cette
grille est documentaire et ne lance aucun test. Aucun build, installation,
import du package OWOW, CLI, runtime, handler, plugin, fichier média, outil
CAD/slicer, téléchargement, modèle IA ou instance VastAI n'est utilisé. La
revue de ce jalon est statique; `git diff --check` est la seule vérification
exécutable autorisée.

## Contrats, plugin et capacités

| Domaine | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Opérations | Le manifeste déclare exactement les deux opérations séparées ci-dessus, avec directions, ports, cardinalités, formats, limites, prérequis, pertes, déterminisme/cache et bindings concordants avec le handler. | `DEFERRED_USER` — découverte, planification aller/retour, consentement plugin et gates par opération. |
| Dépendances | Le plugin utilise uniquement la bibliothèque standard; aucune dépendance 3D/native, binaire CAD/slicer, réseau ou GPU n'est requise. L'import/activation de plugin reste explicite. | `DEFERRED_USER` — activation contrôlée et exécution ultérieure sur demande. |
| Sorties | Chaque conversion produit un nouvel artefact et ne modifie ni ne remplace la source humaine. Les sorties hors profil échouent sans être annoncées comme terminées. | `DEFERRED_USER` — provenance, non-écrasement, erreurs et reprise. |
| Ressources | Plafonds de taille, cardinalité et géométrie ainsi que coûts mémoire/temps déclarés sont vérifiables dans les contrats. Les estimations ne sont pas un confinement CPU/RSS. | `DEFERRED_USER` — temps et RSS réels; aucune limite matérielle n'est revendiquée. |

## Package 3MF OPC/ZIP

| Élément | Attendu statique |
| --- | --- |
| Membres exacts et ordre | Le central directory peut lister les membres dans n'importe quel ordre, mais son set exact est `[Content_Types].xml`, `_rels/.rels` et `3D/3dmodel.model`; aucun répertoire ou membre auxiliaire n'est permis. La sortie canonique utilise `ZIP_STORE` et un ordre fixe des trois membres. |
| Limites | Taille ZIP totale ≤8 Mio; total décompressé ≤8 Mio; modèle XML ≤8 Mio; content types et relations ≤16 Kio chacun. Les plafonds sont contrôlés pendant la lecture décompressée bornée, pas seulement après extraction. |
| Méthodes et flags ZIP | Les méthodes Store et Deflate sont les seules admises en entrée. Séparément, les flags ZIP general-purpose de chaque entrée doivent être exactement zéro; tout bit de chiffrement, data descriptor, option de compression ou UTF-8 est refusé. Les noms de membres sont ASCII. |
| ZIP et layout local | Les spans des enregistrements locaux sont contigus de l'offset 0 jusqu'au début du central directory, sans préfixe, espace entre membres ni donnée terminale après le central directory. Les doublons, chemins ou membres inattendus, tailles incohérentes, dépassements et CRC invalides sont refusés. Aucun chemin d'archive n'est extrait sur disque. |
| Relations/content types | La relation StartPart interne unique pointe vers `3D/3dmodel.model`, avec type et media type 3MF attendus. Toute cible externe, relation supplémentaire ou type de contenu inattendu est refusé. |
| XML et namespaces | Seuls les namespaces requis sont acceptés : OPC Content Types `http://schemas.openxmlformats.org/package/2006/content-types`, OPC Relationships `http://schemas.openxmlformats.org/package/2006/relationships` et 3MF Core `http://schemas.microsoft.com/3dmanufacturing/core/2015/02`. Tout préfixe lexical est accepté s'il résout vers l'URI exacte autorisée; les namespaces étrangers sont refusés. La profondeur XML maximale est 16. DTD, déclarations/références d'entités, commentaires et instructions de traitement (y compris hors de l'élément racine), extensions, éléments, attributs et champs non prévus sont refusés. Le parseur n'effectue aucune résolution externe. |
| Sous-ensemble de modèle | Un objet unique de type `model`, un mesh triangulaire et exactement un item de build sans transform. Composants, transforms, matériaux, métadonnées, thumbnails, protection, ressources externes et éléments additionnels sont refusés. |

## Géométrie, unités et topologie

| Domaine | Attendu statique | Validation comportementale |
| --- | --- | --- |
| glTF J10 | JSON ≤8 Mio, buffer base64 embedded ≤4 Mio; une scène, un node, un mesh et une primitive `TRIANGLES`; `POSITION` float32 `VEC3`, indices uint16 `SCALAR`; views/accessors cohérents; 4–10 000 sommets et 4–10 000 triangles. Refus de `.glb`, URI/buffers externes, extensions, structures et champs hors profil. | `DEFERRED_USER` — cas conformes, hors profil, cardinalités et limites. |
| Maillage 3MF | 4–10 000 sommets et 4–10 000 triangles; indices valides; coordonnées finies; triangles dégénérés refusés. | `DEFERRED_USER` — géométrie limite, dégénérescences, indices et nombres non finis. |
| Unités 3MF | Les unités permises sont `micron`, `millimeter`, `centimeter`, `inch`, `foot`, `meter`; absence d'attribut `unit` signifie millimètre. Les coordonnées sont converties physiquement avant contrôle. | `DEFERRED_USER` — conversions pour chaque unité, valeur par défaut et limites. |
| Bornes physiques | Coordonnées après conversion en repère physique bornées à ±1 000 000 mètres. La sortie canonique est en millimètres et ne dépasse donc pas ±1 000 000 000 mm. Les valeurs sont finies et compatibles float32 après conversion glTF. | `DEFERRED_USER` — bords inclus/exclus, overflow, arrondi float32 et aller-retour. |
| Repères | glTF: mètres, `-X` droite, `+Y` haut, `+Z` avant. 3MF: `+X` droite, `+Y` arrière, `+Z` haut. glTF→3MF mm: `(x3,y3,z3)=1000*(-xg,-zg,yg)`. Inverse: `(xg,yg,zg)=(-x3,z3,-y3)*facteur_vers_mètres`. Les deux transformations ont un déterminant négatif; échanger les indices 2 et 3 conserve le winding. | `DEFERRED_USER` — orientation, échelle, coordonnées et winding après conversion. |
| Fermeture par arêtes | Chaque arête non orientée apparaît dans exactement deux triangles et les faces incidentes parcourent l'arête en sens opposés. Les faces dégénérées sont rejetées. | `DEFERRED_USER` — arêtes ouvertes, sur-incidentes, orientation incohérente et dégénérescences. |
| Composantes et volume | Les composantes de faces sont définies par adjacence via arêtes partagées. Un sommet commun seul ne relie pas deux composantes. Le volume signé est vérifié séparément pour chaque composante et doit être fini et strictement positif. Les coquilles négatives, y compris celles pouvant représenter une cavité interne, sont refusées. Aucune règle supplémentaire de manifoldness au voisinage d'un sommet n'est annoncée. | `DEFERRED_USER` — composantes séparées, contacts uniquement par sommet, volumes positif/négatif et géométries frontières. |

## Pertes et limites

- Les conversions créent des représentations canoniques; elles ne préservent
  ni les octets ZIP/XML/JSON, ordre, espaces, préfixes XML ou lexèmes
  numériques.
- Les champs de scène glTF, les données hors mesh, métadonnées, matériaux,
  composants, transforms, relations ou éléments 3MF hors profil sont refusés
  ou ne sont pas représentables; aucune restauration bit à bit n'est promise.
- Les unités et axes sont convertis; la quantification glTF float32 peut
  perdre la précision décimale du XML 3MF.
- Les coques de volume négatif (notamment cavités internes) sont refusées;
  trous, surfaces internes et réparation de maillage ne sont pas pris en
  charge.
- Le contrôle de manifoldness par arêtes et de volume ne prouve pas l'absence
  d'auto-intersections, et ne garantit ni fabricabilité ni imprimabilité.
- Les plafonds et estimations ne sont pas une sandbox ni une garantie dure de
  temps CPU ou de RSS.

## Revue statique et validations différées

| Élément à recouper sur les commits intégrés | Statut comportemental |
| --- | --- |
| IDs, directions, ports, media types, formats, cardinalités, prérequis, cache et bindings manifest/handler concordants. | `DEFERRED_USER` |
| Set ZIP exact de trois entrées malgré tout ordre du central directory, spans locaux contigus [0, offset du central directory] sans préfixe/gap/trailing data; sortie ZIP_STORE en ordre fixe; lecture décompressée bornée. XML de profondeur ≤16, namespaces autorisés par URI avec préfixes arbitraires, sans DTD/entities/commentaires/instructions de traitement (y compris hors racine), relations externes ou contenu hors profil. | `DEFERRED_USER` |
| Conversion des unités/axes et échange de winding exacts, bornes ±1e6 m / ±1e9 mm, topologie et volume positif par composante edge-connected. | `DEFERRED_USER` |
| Création d'artefacts immuables avec provenance; aucune publication partielle en cas d'erreur; consentement explicite et absence de chargement implicite. | `DEFERRED_USER` |
| Documentation des cavités refusées, absence de garantie contre les auto-intersections, absence de garantie d'imprimabilité, coûts et limites de confinement. | `DEFERRED_USER` |

La revue documentaire ne constitue pas une validation du JSON Schema ni du
comportement du plugin. Aucun résultat de conversion, de validation de mesh,
de consommation de ressources ou d'interopérabilité tierce n'est revendiqué.

## Références et inspirations

Le profil s'appuie sur les spécifications publiées de
[3MF Core v1.4.0](https://github.com/3MFConsortium/spec_core/blob/master/3MF%20Core%20Specification.md),
le [catalogue officiel 3MF](https://3mf.io/spec/) et la
[spécification glTF 2.0 de Khronos](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html).
[lib3mf](https://github.com/3MFConsortium/lib3mf), sous
[licence BSD-2-Clause](https://github.com/3MFConsortium/lib3mf/blob/master/LICENSE),
est seulement une référence d'écosystème; aucun code, binaire, asset ou
dépendance n'en est repris.

## Statut de validation

À mettre à jour uniquement par revue documentaire des fichiers intégrés. Les
validations comportementales, géométriques, ZIP/XML, de cache et de ressources
restent toutes **`DEFERRED_USER`**. Aucun test automatisé n'est ajouté ou
lancé, et aucune exécution du projet n'est effectuée pendant le jalon.
