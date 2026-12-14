# Extraire une fenêtre vidéo en PNG (J16)

Le plugin FFmpeg facultatif
`examples/plugins/ffmpeg_reference/` ajoute
`video.analyze.mp4-to-png-sequence`, une opération d'analyse qui extrait un
lot ordonné de PNG depuis une fenêtre MP4 explicitement positionnée. Elle
complète l'opération J9 `video.analyze.metadata-and-frame`, qui ne fournit
qu'une frame médiane. Pour choisir une fenêtre, J146 ajoute des candidats
`scdet`, puis J147 conserve le PTS signé int64 exact de chaque frame candidate
et le `time_base` du flux; un PTS négatif peut être valide si la source a une
origine temporelle négative. Ces repères doivent être inspectés et corrigés par l'utilisateur
avant leur usage. J16 n'accepte toutefois que `window_start_ms` pour sa fenêtre
de cinq secondes; convertir un PTS en millisecondes est explicite et ne garantit
pas le repérage de la même frame. Le rapport de scènes ne contient aucune image
ni vidéo dérivée; voir le [guide audiovisuel](audiovisual-bridge.md#marqueurs-de-changement-de-plan-dans-un-mp4-jalon-146).

## Fenêtre et sortie fixe

| Élément | Contrat |
| --- | --- |
| Entrée | Un artefact `video.clip`, `video/mp4`, format `mp4` |
| Paramètre requis | `window_start_ms`, entier de 0 à 295 000 inclus, en millisecondes |
| Fenêtre | De `window_start_ms` à `window_start_ms + 5000` ms, fin exclue |
| Cadence | Fixe à 24/1 images par seconde |
| Sortie | Port `frames` contenant exactement 120 `image.raster`, `image/png`, format `png` |
| Flux sélectionné | Explicitement `0:v:0`; aucun autre flux vidéo ou audio n'est utilisé |

Le planner/runtime OWOW planifie actuellement le nombre d'artefacts de sortie
à partir du minimum déclaré par le port. Le contrat J16 fixe donc
`min_artifacts=max_artifacts=120`; il ne permet pas de choisir un nombre
variable d'images. La cadence est également fixe plutôt que paramétrable. La
seule sélection utilisateur est le début de fenêtre. La vidéo et son unique
flux vidéo doivent tous deux avoir une durée mesurée finie, positive et
suffisante pour contenir la fenêtre entière; aucune coupe ou prolongation
silencieuse n'est faite. La plage du paramètre garantit de rester sous le
plafond de durée de 300 secondes; chaque fenêtre est aussi contrôlée contre les
durées réellement mesurées du conteneur et du flux vidéo.

Les 120 sorties sont produites et vérifiées structurellement en staging avant
que le handler retourne le batch. La vérification contrôle pour chaque PNG la
signature, IHDR et dimensions, les limites des chunks et leur CRC, la présence
d'au moins un chunk IDAT et un chunk IEND terminal. OWOW ne décompresse pas
indépendamment les données de pixels PNG. Une sortie absente, supplémentaire,
tronquée ou hors profil fait échouer l'étape sans retourner un batch de frames
incomplet. Le runtime
publie toutefois les artefacts vérifiés séquentiellement : une panne du
stockage pendant cette publication peut laisser des identifiants d'artefacts
partiels liés au run. Le rapport les marque comme non finaux (`outputs_final=false`);
ils ne doivent pas être considérés comme une séquence terminée.

## Profil d'entrée et plafonds

Le handler exige un MP4 reconnu et exactement un flux vidéo. Il refuse les
entrées qui dépassent les limites ci-dessous, ou dont les métadonnées requises
sont absentes ou hors profil.

| Limite | Valeur maximale |
| --- | ---: |
| Taille du MP4 | 128 Mio |
| Durée du conteneur et du flux vidéo | 300 s |
| Flux | 8 |
| Flux vidéo | exactement 1 |
| Largeur / hauteur | 1920 × 1080 |
| Réponse JSON ffprobe | 1 Mio |
| PNG individuel | 32 Mio |
| PNG cumulés par lot | 128 Mio |
| Répertoire temporaire du plugin | 256 Mio |
| Threads FFmpeg | 1 |
| Délai de sous-processus | 60 s |

Le répertoire temporaire du plugin contient une copie bornée de l'entrée et
les fichiers PNG préparés. Le runtime utilise séparément son propre staging
pour publier les artefacts; cet espace temporaire de publication peut
s'ajouter au plafond du répertoire du plugin. Les fichiers sont consommés en
chunks bornés et le répertoire du plugin reste présent pendant la consommation
du batch, puis est nettoyé à la fin ou en cas d'erreur/abandon.

Les exécutables système `ffprobe` et `ffmpeg` doivent déjà être présents. La
découverte, l'inspection, l'aperçu et la planification ne les recherchent pas
et ne lancent aucun processus. Le chemin de chaque exécutable est vérifié au
début du handler, après le consentement au fingerprint du plugin et
l'approbation explicite de l'opération. Aucun outil, codec ou binaire n'est
installé ou téléchargé automatiquement. Les protocoles sont limités à `file`
et `pipe`, les arguments sont transmis séparément sans shell, et aucun réseau
ni GPU n'est nécessaire.

L'estimation de mémoire et le nombre de threads ne confinent pas le CPU ou le
RSS du décodeur natif FFmpeg. La deadline est vérifiée autour des
sous-processus et entre les lectures/écritures; une lecture source ou une
écriture locale bloquée n'est pas interrompue par une limite in-process. Ces
caps réduisent la taille des données et la charge déclarée sans fournir une
sandbox système.

Le cache de cette opération est désactivé : OWOW ne fingerprint pas
l'exécutable FFmpeg, sa configuration ni ses codecs compilés. Un build local
peut manquer du démultiplexeur ou du décodeur nécessaire et le handler échouera
alors fermé, sans artefact final.

## Composition et pertes

Le port de sortie `frames` est du même type que celui pris en entrée par
`video.synthesize.png-sequence-to-mp4` (J9) et
`video.synthesize.png-sequence-wav-to-mp4` (J13). Le lot de 120 images peut
donc servir de source à ces opérations après consentement et planification
explicites. Les assembleurs J9/J13 utilisent eux aussi une cadence fixe de
24 fps; cette composition ne restitue pas les timestamps d'origine.

L'extraction rééchantillonne la fenêtre à 24 fps. Selon la cadence source,
FFmpeg peut écarter ou répéter des images. Le résultat ne conserve que la
fenêtre choisie; il ne représente pas les autres frames, leurs timestamps
exacts, les flux audio ou sous-titres, les métadonnées non sélectionnées ni
les octets/paquets du conteneur MP4. Cette analyse ne restaure pas le MP4 et
n'est pas l'inverse de son assemblage. Aucune reconnaissance visuelle, OCR,
transcription, résumé ou interprétation sémantique n'est effectuée.

## Références et validations différées

Le profil s'appuie sur les options FFmpeg documentées pour les séquences
d'images et la cadence : [formats FFmpeg](https://ffmpeg.org/ffmpeg-formats.html)
et [interface FFmpeg](https://ffmpeg.org/ffmpeg.html). Les codecs disponibles
et les obligations de redistribution varient selon le build; consulter les
[considérations légales FFmpeg](https://ffmpeg.org/legal.html). Aucun code,
binaire ou asset FFmpeg n'est repris ou fourni.

Aucune extraction, lecture média, commande FFmpeg/ffprobe ou validation
comportementale n'est exécutée pendant le développement. Les validations de
fenêtre/cadence, intégrité structurelle des 120 PNG, plafonds, mapping,
erreurs de codec et composition J9/J13 restent **`DEFERRED_USER`** jusqu'à
une demande ultérieure.

## Aperçus de coupes choisies (Jalon 148)

L'opération facultative `video.analyze.mp4-selected-scene-previews` est
distincte de la fenêtre J16 ci-dessus : elle extrait une image par index
explicitement choisi dans un rapport de scènes J147 v1.1. Le paramètre requis
`candidate_indexes` contient de 1 à 32 indexes zéro-based dans la liste
`candidates`, en ordre strictement croissant, sans doublons. Seuls les PTS du
rapport sont utilisés; aucun temps saisi librement et aucun choix automatique
ne sont admis. Le rapport d'entrée doit être la version 1.1.0, et son hash
source, son index global de flux et son `time_base` doivent correspondre au
MP4 courant.

Les rapports J147 portent des PTS signés int64, mais le filtre FFmpeg `select`
évalue `pts` avec un nombre flottant `double`. Le handler refuse donc toute
valeur en dehors de [-2^53, 2^53] avant de construire la sélection. Pour
chaque candidat, le handler calcule le départ en arithmétique rationnelle
exacte : `seek_us = floor(PTS × time_base_num × 1 000 000 / time_base_den)`.
Le résultat doit tenir dans un int64 `AV_TIME_BASE` et passer le parseur
borné. Il est formaté en secondes décimales à précision microseconde puis
passé en `-ss <secondes>` avant `-i`, avec `-seek_timestamp 1`, `-copyts`,
`-accurate_seek` et `-t 3` avant l'entrée. Cette fenêtre de trois secondes
réduit le démultiplexage sans choisir la frame : le filtre `select` reste
l'autorité et compare le PTS exact. Pour chaque lancement, `showinfo` doit
confirmer un seul PTS exact et le `time_base` attendu. Une cardinalité, un
ordre, un PTS ou une image inattendus font échouer le lot entier. Aucun flux
audio ou sous-titre n'est produit.

Chaque image PNG est contrôlée avant que le batch soit retourné. Le rapport
fermé `owow-mp4-scene-preview-report-v1` (`schema_version: "1.0.0"`) lie le
hash du MP4 et `scene_report_sha256` au flux global et au `time_base`, à
`candidate_indexes` zéro-based, puis au PTS, SHA-256 et dimensions de chaque
image dans `frames`; son schéma fermé est
[mp4-scene-preview-report.schema.json](../../examples/plugins/ffmpeg_reference/mp4-scene-preview-report.schema.json).
Le MP4 demeure intact et aucune sortie partielle n'est publiée par le
handler. Ces images exposent les coupes choisies par l'utilisateur; elles ne
représentent pas une sélection pertinente au sens narratif et ne forment pas
un storyboard.

| Limite de preview | Valeur maximale |
| --- | ---: |
| MP4 source / staging disque du plugin (MP4 + PNG) | 128 / 256 Mio |
| Durée du conteneur et du flux choisi | 300 s |
| Flux source | 8 |
| Dimensions source codées | 1920 × 1080 au plus |
| PNG après rotation automatique | 1920 px par côté, aire ≤2 073 600 pixels |
| Index de candidats demandés | 32 |
| PNG individuel / PNG cumulés | 16 / 128 Mio |
| Rapport de preview en mémoire, hors staging disque | 256 Kio |
| Sorties PNG + rapport | 128 Mio + 256 Kio |
| Threads / délai global | 1 par processus / 600 s pour au plus 32 processus |

Un seek individuel évite le décodage séquentiel intégral d'un MP4 seekable,
mais peut redécoder un GOP pour atteindre le PTS demandé et lance au plus 32
processus FFmpeg. La deadline de 600 s couvre l'ensemble des seeks, du staging
et des validations. Le handler retourne les images et le rapport seulement si
toutes les invocations réussissent; tout échec annule le batch.

Le plafond source codé 1920 × 1080 est conservé depuis le profil vidéo
existant. La rotation automatique FFmpeg peut produire des images en
1080 × 1920, permises par la limite des côtés et de l'aire. Chaque image est
convertie en RGB24 8 bits : une source haute profondeur, HDR ou d'un autre
format pixel n'est pas copiée sans perte. L'invariant d'aire entre la largeur
et la hauteur est contrôlé par le handler. Les résultats heuristiques scdet
peuvent viser un flash ou un mouvement plutôt qu'une coupe éditoriale; la
validation du choix reste humaine. Les validations comportementales de cette
opération restent **`DEFERRED_USER`**.

## Catalogue d'intervalles des scènes retenues (Jalon 149)

`video.analyze.mp4-selected-scene-intervals` consomme le MP4, le rapport de
scènes J147 v1.1, le rapport d'aperçus J148 v1.0 et les PNG correspondantes.
Il n'accepte aucun paramètre supplémentaire : les indexes J148 déterminent
les seules scènes cataloguées. Le handler compare les hashes exacts du MP4,
des deux rapports et des PNGs, le flux global, le `time_base`, l'ordre des
indexes et les dimensions déclarées. Il produit uniquement le JSON fermé
`owow-mp4-scene-intervals-report-v1` (`schema_version: "1.0.0"`), sans
modifier, couper ou rendre le MP4.

Le rapport déclare un unique `time_base` au niveau supérieur; il s'applique à
tous les intervalles `[start_pts, end_pts_exclusive)` et à toutes leurs bornes.
Chaque début est le PTS du candidat sélectionné. La fin est le
PTS du candidat J147 suivant dans la liste complète, même si ce candidat n'a
pas été retenu dans J148. Pour le dernier candidat de cette liste, ffprobe
doit fournir les champs `start_pts` et `duration_ts` entiers int64 exacts du
flux vidéo, dans le `time_base` déjà vérifié; la fin vaut précisément le
`start_pts` ffprobe du flux + `duration_ts`. L'addition doit tenir en int64. Chaque
`duration_pts = end_pts_exclusive - start_pts` est positive et représentée
comme entier jusqu'à `uint64`. `N/A`, un champ absent ou mal typé, un
time_base différent, un overflow ou une durée invalide fait échouer le plan;
aucune durée en secondes n'est arrondie pour fabriquer une borne.

Le rapport lie les hashes du MP4, du rapport J147 et du rapport J148; pour
chaque scène il garde l'index, le PTS de début et de fin, `duration_pts`, le
hash de la prévisualisation et ses dimensions. Cela rend le plan inspectable
et corrigeable : changer les indexes puis régénérer J148/J149 met à jour les
intervalles. Il n'y a ni décision narrative automatique ni placement audio.

| Limite J149 | Valeur maximale |
| --- | ---: |
| MP4 source / rapports J147-J148 | 128 Mio / 512 Kio / 256 Kio |
| PNGs consommées | 32; 16 Mio chacune, 128 Mio au total; RGB24 8 bits, côtés ≤1920, aire ≤2 073 600 pixels |
| JSON ffprobe / rapport final | 1 Mio / 256 Kio |
| Entrées cumulées maximales | 256 Mio + 768 Kio |
| Staging disque temporaire | 128 Mio (MP4 seul); PNGs validées en streaming |
| Durée, flux, dimensions source | 300 s, 8, 1920 × 1080 |
| Threads / protocoles / deadline globale | 1 / `file` et `pipe` / 600 s |

Une deadline monotone globale couvre copie/hash du MP4, lecture des deux
rapports en mémoire, un ffprobe borné et la validation/hash streaming des PNGs.
Le plugin ne lance pas FFmpeg dans cette opération. `duration_ts` est publié
par ffprobe en unités du `time_base` du flux; voir la source primaire consultée
le 2026-12-14 : [Doxygen ffprobe](https://ffmpeg.org/doxygen/trunk/ffprobe_8c_source.html).
La validation comportementale reste **`DEFERRED_USER`**.

## Clips autonomes depuis les intervalles (Jalon 150)

`video.synthesize.selected-scene-intervals-to-mp4` matérialise des intervalles
J149 en clips MP4 séparés. Une liste explicite `candidate_indexes` choisit les
intervalles à traiter, dans l'ordre; elle permet de régénérer uniquement les
scènes corrigées. Les bornes de coupe sont les PTS entiers de J149 et sa fin
exclusive; le rapport de sortie lie les clips à la source, au catalogue et à
leurs PTS d'origine. Le MP4 source reste intact et aucun audio ni assemblage
final n'est produit.

Les clips sont des proxies avec perte pour révision, pas des masters; le rendu
final doit repartir de l'original et du catalogue, jamais d'un proxy. Le profil
est local, sans GPU/NVENC, et la compatibilité des MP4 fragmentés dépend du
lecteur/éditeur utilisé. L'opération ne contacte pas Vast.ai; un traitement
distant futur devra regrouper les clips corrigés dans un seul job. Voir le
[guide audiovisuel](audiovisual-bridge.md#clips-autonomes-depuis-les-intervalles-j149-jalon-150)
et le [contrat des adaptateurs](adapters.md#clips-autonomes-depuis-les-intervalles-j149-jalon-150)
pour le profil, les caps et la provenance. Les validations comportementales
restent **`DEFERRED_USER`**.

J149 accepte des PTS int64, mais J150 échoue fermé si un PTS de début ou de fin
sort de `[-2^53, 2^53]` ou si `duration_pts > 2^53`. Le ffprobe de sortie ne
prouve pas que toutes les frames ou la borne de fin sont couvertes; les bornes
sont prévalidées avant tout encodage, sans arrondi. Le rapport lie l'intervalle
source demandé à un proxy avec perte.

## Plan de scènes relié au transcript (Jalon 151)

Le plugin facultatif `examples/plugins/scene_transcript_plan_reference/`
ajoute `video.package.selected-scene-transcript-edit-plan` (`package`,
capability `video.package.scene-transcript-edit-plan`). Il vérifie et
canonicalise un plan JSON éditable avec un MP4, son catalogue d'intervalles
J149 et un transcript J137/J141/J142; il ne découpe ni ne rend de vidéo. Le
contrat des entrées est `video`, `interval_report`, `transcript` et `plan`
(`data.timeline`), et la seule sortie est `report` (`analysis_report`).

Le plan `owow-scene-transcript-edit-plan-v1` v1.0.0 contient 1 à 32 entrées
dans l'ordre du montage. Les `candidate_index` J149 sont uniques, sans
contrainte de tri, afin de permettre le réordonnancement non linéaire. Chaque
entrée nomme explicitement un segment et un bord `start`/`end`;
`word_index: null` désigne un bord de segment et un index mot désigne un bord
de ce mot. `offset_ms` est manuel, signé et limité à ±86 400 000;
`timeline_start_ms` est également
obligatoire, limité à 0–359 999 999 et ne dépasse pas le `duration_ms` du
transcript. Le handler résout le temps d'ancre et exige exactement
`timeline_start_ms = anchor_ms + offset_ms`; ces positions sont strictement
croissantes dans l'ordre des entrées. Chaque scène emploie la durée complète de
l'intervalle J149 à vitesse d'origine, sur un track unique sans transition ni
overlay. Les gaps sont admis, mais tout chevauchement ou fin après la durée du
transcript est refusé. Pour `time_base = num/den`, l'étape calcule en entiers
`end_scaled = timeline_start_ms * den + duration_pts * num * 1000`, vérifie
`end_scaled <= transcript.duration_ms * den`, puis exige pour l'entrée suivante
`next_timeline_start_ms * den >= end_scaled`. Aucun flottant ni arrondi ne
convertit les PTS en millisecondes. Le lien est une association et une position
choisies par l'utilisateur, pas une estimation de synchronisation.

Le plan source et le rapport de sortie ont chacun un schéma fermé
plugin-owned; le rapport hash-bound lie les octets source du MP4, du catalogue,
du transcript et du plan. Le MP4 est haché en streaming sans staging ni
décodage; aucun ffprobe n'est lancé, le flux et le `time_base` du plan doivent
correspondre à J149. Caps : MP4 128 Mio, J149 256 Kio, transcript 1 Mio, plan
256 Kio, rapport de sortie 256 Kio, entrées cumulées 135 790 592 octets. Les
temps du transcript/placement restent en ms entières tandis que les intervalles
vidéo gardent leur PTS et `time_base` exacts; aucune conversion ni arrondi
entre ces unités n'est effectué. Une deadline globale de 600 s est vérifiée
de façon coopérative entre les lectures synchrones; elle ne peut pas préempter
une lecture bloquée et ne constitue pas une borne système dure. Les SHA-256
identifient les octets précis, sans signature ni preuve
d'authenticité.

Les schémas JSON fermés plugin-owned sont
[`edit-plan.schema.json`](../../examples/plugins/scene_transcript_plan_reference/edit-plan.schema.json)
et
[`selected-scene-transcript-edit-plan-report.schema.json`](../../examples/plugins/scene_transcript_plan_reference/selected-scene-transcript-edit-plan-report.schema.json).

Éditer l'artefact plan source puis relancer l'opération permet de changer les
scènes, les ancres ou leurs placements; les sources et plans précédents restent
intacts et un changement d'octets invalide les hashes. Aucune synchro labiale,
phonème, BPM, intention ou sélection narrative n'est déduite. Aucun audio
n'est fourni à cette opération : son rapport relie le transcript choisi sans
attester qu'il correspond à la musique. Un rendu futur devra lier explicitement
l'audio et sa provenance. Cette opération ne traite pas le son, n'émet aucun
clip et ne contacte pas Vast.ai. Les
comportements restent **`DEFERRED_USER`**. Voir le
[guide audiovisuel](audiovisual-bridge.md#plan-editable-de-scènes-et-transcript-jalon-151)
pour le contrat détaillé.

## Plan éditorial multi-source de scènes relié au transcript (Jalon 152)

`examples/plugins/multi_source_scene_transcript_plan_reference/` ajoute
`video.package.multi-source-scene-transcript-edit-plan`, indépendant de
l'opération mono-source J151. Il consomme 2–8 MP4, leurs rapports J149, un
transcript et un plan JSON éditable; il produit uniquement un rapport de
provenance. Le format plan est `owow-multi-source-scene-transcript-edit-plan-v1`
v1.0.0, le rapport `owow-multi-source-scene-transcript-edit-plan-report-v1`.

Le plan définit 2–8 sources explicites dans l'ordre du tableau, chacune avec
`source_index`, hash vidéo, hash du catalogue, index global du flux et son
`time_base`. Chaque ligne contient `source_index`, `candidate_index`,
`segment_index`, `word_index` nul ou entier, `anchor_edge`, `offset_ms` et
`timeline_start_ms`. Le plan contient de 2 à 256 lignes et doit employer au
moins deux sources. Les candidats peuvent être réordonnés et réutilisés.

Les ports `videos` et `interval_reports` sont multivalués mais résolus
indépendamment par le runtime; ils ne sont pas appariés par leur position. Le
handler associe les MP4 aux rapports J149 par leur SHA-256 exact et le
`source_sha256` du rapport, compare les hashes attendus dans le plan, et rejette
hash vidéo dupliqué ou association ambiguë. Ainsi, chaque `source_index` du
plan garde son propre flux, son `time_base` et ses PTS intacts.

Les lignes sont l'ordre du montage sur une piste unique; chaque ligne utilise
la durée complète de son intervalle J149 à vitesse source. Les gaps sont
possibles; le handler refuse chevauchements et fins après la durée du
transcript. Pour chaque ligne `i` de time_base `num_i/den_i`, il compare en
entiers `end_i = timeline_start_ms_i*den_i + duration_pts_i*num_i*1000` à
`transcript.duration_ms*den_i`; pour la ligne suivante, le handler exige
`next_timeline_start_ms*den_i >= end_i`. Cette formule garde chaque durée dans son propre
time_base, sans float ni conversion vers celui d'une autre source. Transitions,
overlays et montage audio ne sont pas pris en charge.

Caps : MP4 128 Mio chacun/512 Mio cumulés; catalogue J149 256 Kio chacun/2
Mio cumulés; transcript 1 Mio; plan 512 Kio; rapport 1 Mio; entrées totales
540 540 928 octets. Un catalogue accepte au plus 32 candidats; les placements
sont bornés à 256. Transcript : 4096 segments/mots cumulés et 359 999 999 ms
maximum; offset ±86 400 000 ms. Le délai coopératif est de 600 s entre les
lectures et ne peut interrompre un lecteur bloqué; les 256 Mio de mémoire sont
une estimation et aucun staging média n'est prévu.

Le MP4 est lu uniquement pour calculer son hash; aucune vidéo n'est décodée et
aucun audio n'est consommé. Les hashes ne sont pas des signatures et ne
prouvent pas la provenance du transcript; l'opération ne reçoit pas l'audio.
J147/J148 ne sont pas relus, leur lignée étant portée par J149. Avant un futur
rendu multi-source, les dimensions, fps et couleurs des clips devront encore
être normalisés. Aucun rendu ni découpage n'est effectué dans J152; le
comportement reste **`DEFERRED_USER`**.

Schémas fermés :
[`multi-source-scene-transcript-edit-plan.schema.json`](../../examples/plugins/multi_source_scene_transcript_plan_reference/multi-source-scene-transcript-edit-plan.schema.json)
et
[`multi-source-scene-transcript-edit-plan-report.schema.json`](../../examples/plugins/multi_source_scene_transcript_plan_reference/multi-source-scene-transcript-edit-plan-report.schema.json).
