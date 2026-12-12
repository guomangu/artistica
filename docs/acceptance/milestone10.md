# Revue d’acceptation — Jalon 10

## Portée et statut

Cette grille porte sur l’adaptateur de référence glTF qui doit créer un mesh
glTF 2.0 autonome à partir d’une spécification JSON géométrique structurée,
et analyser un sous-ensemble déclaré de glTF autonome en rapport structurel.
Le contrat manifeste `examples/plugins/gltf_reference/adapter.json`
(base DB `f2c818e`, follow-ups `593f1c2` et `132e5b4`), le handler `plugin.py`
(backend `35144ce`) et le guide (frontend `efb5205`) ont été lus statiquement.
Les deux operation IDs sont retournés par le mapping de handlers; le code,
les champs du manifeste et le guide déclarent tous des indices uint16
uniquement. Les limites en octets concordent. La lecture ne prouve ni
conformité complète aux JSON Schemas ni comportement à l’exécution.

**Toutes les validations fonctionnelles sont `DEFERRED_USER`.** Aucun test
n’est ajouté ou lancé. Aucun build, installation, import du package OWOW,
commande CLI, exécution de runtime/handler/plugin, rendu, validateur de schéma,
téléchargement, média, modèle d’IA, instance VastAI ou outil externe n’est
utilisé. La lecture statique ne prouve ni conformité complète aux JSON
Schemas ni comportement à l’exécution.

## Contrats déclarés

Le manifeste déclare deux opérations distinctes, toutes deux déterministes,
locales, sans réseau/GPU, sans effet de bord et avec sortie dans un nouvel
artefact. Elles exposent un coût externe nul. Les estimations de temps et de
mémoire ne sont pas des plafonds RSS ou CPU appliqués.

| Opération | Entrée → sortie | Plafonds déclarés | Pertes et portée |
| --- | --- | --- | --- |
| `scene3d.synthesize.mesh-spec-to-gltf` | Un objet JSON `scene3d.mesh_spec` → un `model/gltf+json` autonome | Entrée 1 Mio; 3–10 000 sommets; 1–10 000 triangles; buffer embedded 4 Mio; document glTF JSON 8 Mio. Chaque sommet est un triplet XYZ fini convertible en float32; chaque triangle est un triplet d’indices entiers à base zéro. Le handler encode les indices en uint16. | Crée une géométrie TRIANGLES minimale avec un buffer base64 embedded. La conversion en float32 peut perdre de la précision. Aucun matériau, texture, caméra, animation, métadonnée libre ou autre sémantique n’est inféré. La sortie ne restitue pas la forme lexicale de la source JSON. |
| `scene3d.analyze.embedded-triangle-mesh` | Un glTF JSON autonome → un rapport JSON structurel | Entrée glTF 8 Mio; buffer embedded 4 Mio; rapport 1 Mio; 3–10 000 sommets et 1–10 000 triangles. Positions float32 VEC3, indices uint16 SCALAR et primitive TRIANGLES. | Extraction plusieurs-à-un de comptes et bornes structurelles. Le rapport ne reproduit ni les sommets/indices en tant que géométrie ni le document d’origine. Ce n’est pas un inverse de la synthèse ou une interprétation visuelle/sémantique. |

La spécification JSON est une structure machine documentée (`schema_version`,
`vertices`, `triangles`), et non du texte libre. Une phrase comme « crée une
chaise » n’est pas interprétée ni convertie en forme 3D. Aucune opération de
rendu, conversion GLB ou prise en charge universelle de glTF n’est déclarée.

Le profil d’analyse accepte uniquement un document glTF JSON autonome avec une
scène, un nœud, un mesh et une primitive TRIANGLES, positions float32 VEC3,
indices uint16 SCALAR et un unique buffer base64
`data:application/octet-stream`. Le manifeste déclare le rejet des URI
externes, GLB, extensions, sparse accessors, buffers multiples, constructions
hors profil et nombres non finis. Le code vérifie statiquement les longueurs,
alignements, plages contiguës, `byteLength`, références `bufferView`, compteurs,
types d’accessor et bornes dérivées des données.

Les estimations déclarées sont 5 secondes et 256 Mio de mémoire de pointe par
opération, non mesurées. Elles ne garantissent pas de limites dures de durée,
CPU ou RSS. La bibliothèque standard Python uniquement est déclarée; aucun
moteur 3D, codec, modèle, binaire externe ou téléchargement n’est requis.

## Grille des preuves et validations différées

| Domaine | Preuve statique disponible / contrôle requis | Validation fonctionnelle |
| --- | --- | --- |
| Manifeste et registre | Lecture statique du manifeste après follow-up `132e5b4` et de `plugin.py` `35144ce`: deux operation IDs distincts sont retournés par `handlers()`, directions `synthesize`/`analyze`, ports simples, plafonds d’octets et indice uint16/5123 concordants. Aucun JSON Schema n’est validé. | `DEFERRED_USER` — vérifier la découverte et les capacités, puis l’échec fermé en cas de manifeste ou d’adaptateur indisponible. |
| JSON géométrique structuré | Le code lit l’entrée par chunks jusqu’à 1 Mio, rejette les clés JSON dupliquées et constantes non finies, exige seulement `schema_version`, `vertices`, `triangles`, borne les cardinalités, exclut les booléens des nombres/indices et valide la conversion float32 et les références d’indices. | `DEFERRED_USER` — couvrir cas valides, JSON mal formé, booléens, NaN/Inf, float32 hors plage, indices invalides, bornes inclusives et dépassements. |
| GlTF produit | Le code sérialise un seul buffer embedded base64, deux bufferViews/accessors, un mesh TRIANGLES et des bounds dérivés; les offsets et tailles sont calculés depuis les comptes bornés. Les chunks de sortie font au plus 64 Kio et le document est limité à 8 Mio. La persistance comme nouvel artefact/no-clobber relève du runtime et reste à vérifier statiquement à l’intégration. | `DEFERRED_USER` — inspecter un artefact produit, vérifier ses plages et sa structure, comparer déterminisme et protection de la source. |
| Analyse structurelle | Le code borne le JSON à 8 Mio, le buffer décodé à 4 Mio et le rapport à 1 Mio; il exige une unique scène/nœud/mesh/primitive, base64 embedded strict, deux bufferViews/accessors contigus et cohérents, alignement, longueurs, bounds finies exactes, et indices dans la plage. Les URI externes, clés/constructions hors sous-ensemble, GLB (non JSON), extensions et sparse accessors sont refusés par le profil strict. | `DEFERRED_USER` — confirmer l’analyse d’un exemple compatible et le refus de chaque construction hors profil. |
| Entrées hostiles et ressources | Contrôler que les limites sont vérifiées avant grosses allocations/décodages et que les champs/tailles sont strictement bornés; refuser URI externe, GLB, extensions, buffers multiples, accessor sparse, décalages/plages incohérents et contenu tronqué. Les estimations du manifeste ne prouvent pas une borne RSS/CPU. | `DEFERRED_USER` — essais de tailles limites, données malformées, accès concurrents et conditions de mémoire sur environnement autorisé. |
| Plugin, consentement et cache | Le manifeste nomme un entrypoint facultatif, déterministe/cacheable, sans effet de bord. Vérifier statiquement le cycle de consentement explicite et fingerprint à l’activation/exécution, l’absence d’import implicite, et les critères de cache (empreinte plugin/code/runtime, dépendances/environnement, paramètres, entrées et sorties vérifiés). Un hit cache ne doit jamais contourner un gate de consentement. | `DEFERRED_USER` — tester le chargement après consentement seulement, les invalidations fingerprint/cache et la vérification des sorties cachées. |
| Confidentialité et provenance | Vérifier le code final: nouvelles sorties séparées, provenance/hash enregistrés, erreur sans dump de payload ou secret, aucune mutation des sources. | `DEFERRED_USER` — vérifier les artefacts/run, rapports et erreurs sur un projet isolé. |

## Limites à conserver

Le format est « glTF 2.0 » uniquement pour le sous-ensemble précis déclaré;
les autres glTF restent refusés ou opaques et ne sont ni réparés ni convertis.
La création transforme une description géométrique JSON explicite, pas une
intention en langage naturel. L’analyse produit un résumé structurel limité,
pas une scène visuelle, une sémantique d’objet ou un inverse exact. Aucune
garantie de sandbox, plafond strict de mémoire/CPU ou support des extensions
glTF ne doit être revendiquée.

## Statut de validation

La revue statique couvre le manifeste après follow-up `132e5b4`, le handler
`35144ce` et le guide `efb5205`. Le runtime d’intégration n’est pas exécuté ni
validé.
Aucune propriété comportementale, validité de schéma, absence d’allocation
excessive, qualité glTF, reproductibilité ou exécution de parcours n’est
déclarée vérifiée. Le seul contrôle exécutable autorisé sur cette contribution
est `git diff --check`; tous les critères fonctionnels restent
`DEFERRED_USER` jusqu’à l’achèvement du projet et une demande ultérieure de
validation concrète.
