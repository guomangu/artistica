# Grille d’acceptation — Jalon 11

## Portée et statut

Cette grille couvre le raccord local `glTF autonome J10 → séquence PNG J11 →
port frames du packager vidéo J9`. L’opération proposée est
`scene3d.render.gltf-to-png-sequence` : un glTF du sous-ensemble déclaré est
rasterisé en exactement 24 nouveaux artefacts PNG ordonnés. Le renderer est un
plugin facultatif en bibliothèque standard; il ne constitue pas un moteur glTF
général. Le manifeste `adapter.json` (commits DB `45b9882` et `9531c96`), le
handler `plugin.py` (`e534ce4`) et le guide (`2cb4f20`, suivi de `d2ee5a7`) ont
été lus statiquement. L’operation ID est présent dans le mapping `handlers()`;
les IDs, ports, cardinalités, plafonds, approbation, cache et profils concordent
entre manifeste, code et guide. Cette revue ne prouve ni conformité complète au
JSON Schema ni comportement à l’exécution.

**Toutes les validations fonctionnelles et visuelles sont
`DEFERRED_USER`.** La grille décrit les preuves statiques lues dans les commits
intégrés et les vérifications comportementales futures. Elle ne revendique
aucune sortie effectivement rasterisée ou vérification visuelle.

Aucun test n’est ajouté ou lancé. Aucun build, installation, import du package
OWOW, commande CLI, exécution de runtime/handler/plugin, rendu, validateur,
téléchargement, média, modèle d’IA, instance VastAI ou outil externe n’est
utilisé.

## Contrat attendu

| Port | Cardinalité | Contenu |
| --- | ---: | --- |
| `gltf` | 1 | `scene.3d`, `model/gltf+json`, `gltf`, fichier glTF JSON autonome du profil J10 |
| `frames` | exactement 24 | `image.raster`, `image/png`, `png`, frames RGB8 320×320 dans l’ordre des vues |

Le handler doit retourner un `AdapterOutputBatch` unique sur le port `frames`.
Le plan doit contenir 24 artefacts distincts, alignés sur l’ordre de ses 24
flux. Le packager J9 accepte de 1 à 120 PNG sur son port `frames`, ce qui rend
la sortie planifiable comme lot d’entrée vidéo.

Le profil attendu limite l’entrée glTF JSON à 8 Mio et son buffer embedded à 4
Mio; le profil hérité J10 limite les sommets à 10 000. Le renderer resserre la
géométrie à 256 triangles et borne chaque coordonnée à
`[-1 000 000, 1 000 000]`. Il refuse les triangles dont le produit vectoriel
devient nul après quantification fixed-point round-to-even; cela couvre les
indices répétés, les sommets colinéaires et les triangles effondrés par cette
quantification.
Il refuse les ressources externes, GLB, extensions, matériaux, textures,
animations et constructions hors du sous-ensemble J10.

Les 24 vues sont orthographiques et espacées de 15° autour de l’axe Y, avec une
sortie RGB8 de 320×320. Le profil prévoit un remplissage fixed-point top-left,
un depth buffer, un ombrage bleu simple basé sur les normales et un rayon de
cadrage converti en fixed-point par arrondi au supérieur pour préserver la
marge minimale. Les plafonds
attendus sont 500 000 pixels candidats par frame, 512 Kio par PNG et 12 Mio
pour le batch total. Les pixels candidats sont comptés dans la bounding box
clippée de chaque triangle avant tests d’arête/profondeur; les recouvrements
comptent plusieurs fois.

## Grille des preuves et contrôles différés

| Domaine | Contrôle statique après intégration | Validation comportementale |
| --- | --- | --- |
| Manifeste et registre | Le manifeste `adapter.json` des commits `45b9882`/`9531c96` déclare `scene3d.render.gltf-to-png-sequence`, direction `synthesize`, port `gltf` simple, port `frames` fixe à 24, plafonds, entrée bounded-buffer, `cacheable=false` et `requires_human_approval=true`. Le handler `e534ce4` retourne le même operation ID depuis `handlers()`. Le plugin requiert aussi le consentement explicite lié à son fingerprint. Aucun JSON Schema n’est validé. | `DEFERRED_USER` — vérifier la découverte sans import implicite, le planning des 24 sorties et les gates d’approbation exacts. |
| Profil glTF | Le handler borne la lecture à 8 Mio et le buffer base64 embedded à 4 Mio; il exige le profil J10 : 1 scène/nœud/mesh/primitive TRIANGLES, positions float32 VEC3, indices uint16 SCALAR, views/accessors contigus et cohérents, aucun champ/URI externe hors profil. Il applique ≤10 000 sommets, ≤256 triangles, coordonnées finies ±1 000 000, puis rejette avant raster les triangles dont le produit vectoriel entier devient nul après quantification `round-to-even(float32 × 1 000 000)` (indices répétés, géométrie colinéaire ou effondrement par quantification). | `DEFERRED_USER` — essayer profil valide, entrées hors profil, triangles dégénérés, URI, GLB, extensions, limites et données malformées. |
| Raster et ordre | Le handler projette 24 angles successifs espacés de 15° autour de Y avec des constantes trigonométriques fixed-point; il cadre une sphère englobante au centre et utilise `math.isqrt` puis incrémente le rayon si son carré est inférieur (arrondi ceil). Le rasteriseur utilise centres de pixels entiers, règle top-left, z-buffer et rendu deux faces sans culling. Le compteur additionne les bounding boxes clippées de chaque triangle avant edge/depth, recouvrements inclus, et lève une erreur au-delà de 500 000/frame. | `DEFERRED_USER` — comparer visuellement les 24 frames attendues, la répétabilité, l’ordre, le cadrage, la couverture et le refus au plafond. |
| Encodage et batch | Le handler prépare toute la séquence avant son retour; il encode des PNG RGB8 en 320×320, refuse plus de 512 Kio/frame et plus de 12 Mio cumulés, puis retourne exactement 24 flux en `AdapterOutputBatch` sur `frames`. Le manifeste impose min=max=24 et ces caps concordent avec le code et le guide. | `DEFERRED_USER` — décoder les 24 PNG, vérifier dimensions, ordre, compte, signatures et plafonds à la frontière de 512 Kio / 12 Mio. |
| Échec et publication | Une erreur d’entrée, de rasterisation ou d’encodage doit survenir avant le retour du batch. Le runtime publie les artefacts séquentiellement : une panne de stockage pendant cette phase peut laisser des sorties rattachées à un run récupérable; elles doivent être rapportées non finales avec `outputs_final=false` et identifiants partiels, jamais comme une séquence complète. Vérifier l’absence d’écrasement et la provenance des nouveaux artefacts. | `DEFERRED_USER` — injecter des erreurs d’entrée/encodage et une interruption de publication; vérifier cleanup, reprise, provenance et statut non final. |
| Ressources, cache et sécurité | Vérifier stdlib seulement, réseau/GPU/coût externe nuls, cache désactivé, aucune dépendance ou chargement implicite, et présence du gate d’opération. Les plafonds pixels/octets bornent le travail déclaré; ils ne constituent pas une limite dure de temps CPU, RSS ou un sandbox de handler Python. | `DEFERRED_USER` — profiler sur machine autorisée après achèvement, confirmer le coût observé et vérifier qu’aucune prétention de confinement n’est faite. |
| Composition J9 | Confirmer statiquement que `frames` émis a le même kind/MIME/format que l’entrée J9 et que 24 est dans sa cardinalité 1–120. L’étape MP4 reste facultative et exige le plugin vidéo explicitement consenti. | `DEFERRED_USER` — planifier puis exécuter glTF J10→PNG J11→MP4 J9 sur un projet isolé; aucune exécution n’a lieu pendant ce jalon. |

## Limites

Les images sont des projections orthographiques fixes d’un mesh de triangles,
pas une animation, une vue photoréaliste ou une reconstruction. Elles perdent la
profondeur complète, les faces cachées, la topologie hors champ et les octets
glTF source. Les matériaux, textures, animation importée, caméras source,
lumières complexes, GLB et extensions glTF sont exclus. Un mesh J10 valide peut
être refusé s’il dépasse les limites supplémentaires du renderer.

Les plafonds de triangles, pixels candidats, taille des images et taille du
batch sont des bornes d’opération déclarées. OWOW n’impose pas de limite dure
de CPU/RSS à un plugin Python exécuté en processus. Une panne du stockage pendant
la publication séquentielle peut laisser des artefacts partiels non finaux,
même si le handler a préparé tout le batch avant de le retourner.

## Statut de validation

La revue statique couvre le manifeste `45b9882`/`9531c96`, le handler
`e534ce4`, le guide `2cb4f20`/`d2ee5a7` et le README intégré. Elle confirme la
présence du mapping handler, l’alignement déclaratif des operation IDs, ports,
cardinalités, caps, politique de cache et gate d’approbation, ainsi que les
limites d’analyse et de raster décrites ci-dessus. Aucun JSON Schema n’a été
validé. Aucune propriété comportementale, qualité visuelle, déterminisme
observé, plafond mesuré ou exécution de parcours n’est déclarée vérifiée. Tous
les contrôles fonctionnels et visuels demeurent
**`DEFERRED_USER`** jusqu’à l’achèvement du développement et une demande
ultérieure de validation concrète.
