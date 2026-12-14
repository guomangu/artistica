# Plan de correction labiale segmenté (Jalon 155)

Le plugin facultatif `examples/plugins/lipsync_correction_reference/`
déclare `video.synthesize.segmented-lipsync-correction` et la capability du
même identifiant. Le contrat versionné est neutre vis-à-vis du fournisseur;
il prépare la provenance et la portée d'une correction segmentée, sans rendre
de média. Toute sortie future est une vidéo silencieuse de revue, non un clip
audio/vidéo final ni un master. Le manifeste
[adapter.json](../../examples/plugins/lipsync_correction_reference/adapter.json) indique
`implementation_available: false` : il n'existe aucun entrypoint, moteur,
fournisseur ou modèle utilisable ou activé. Aucun fournisseur, modèle,
paramètre ou segment n'est choisi par défaut; OWOW ne télécharge ni n'installe
de poids ou de dépendance. Ce contrat ne promet pas qu'une correction puisse
être exécutée.

## Plan explicite et provenance

Les formats source sont `owow-segmented-lipsync-correction-plan-v1` et
`owow-segmented-lipsync-correction-report-v1`. Leurs schémas fermés
plugin-owned sont [plan.schema.json](../../examples/plugins/lipsync_correction_reference/plan.schema.json)
et [report.schema.json](../../examples/plugins/lipsync_correction_reference/report.schema.json).
Le plan lie par SHA-256 les octets exacts de la vidéo MP4 et de la piste audio
choisie (WAV ou AAC), et déclare explicitement leurs index de flux globaux
0–7 ainsi que leurs durées, chacune au plus 300 000 ms. Le champ obligatoire
`declared_use` vaut explicitement `commercial` ou `noncommercial` dans le plan
et le rapport, sans défaut.
`declared_use_description` est obligatoire dans le plan et le rapport (1–512
caractères, avec un plafond de 512 octets UTF-8).
En reprise, le triplet `prior_plan`, `prior_video` et `prior_report` est fourni
ensemble ou absent ensemble. Le plan lie l'ancien plan avec
`prior_plan_sha256`; le rapport courant consigne aussi le hash exact de ce plan
antérieur.

La piste `selected_audio_track` et `audio_offset_ms` servent uniquement à
borner et mapper les fenêtres audio utilisées par la correction visuelle des
lèvres. Ils ne placent ni ne muxent une piste audio dans la vidéo de sortie.
Le rapport exige `output_audio_policy: "video_only_no_audio"`; le MP4 dérivé
est vidéo seule.

Le plan comporte 1–128 cibles de face (`face_track` et
`reference_box_ppm:{x_ppm,y_ppm,width_ppm,height_ppm}`) et quatre réglages
globaux obligatoires, chacun entier dans [0, 1 000 000] ppm :
`correction_strength_ppm`, `identity_preservation_ppm`,
`expression_preservation_ppm` et `temporal_smoothing_ppm`. Il contient
1–4096 segments explicites (`segment_id`, `start_ms`, `end_ms`, `target_id`),
une liste `selected_segment_ids` explicite de 1–4096 IDs et 0–4097 intervalles
`gaps` sans correction. Aucun segment n'est sélectionné par défaut.
Le plan impose un seul axe vidéo et un `audio_offset_ms` signé obligatoire,
sans valeur par défaut. Pour chaque plage vidéo semi-ouverte
`[start_ms, end_ms)`, sa plage audio correspondante est calculée par addition
entière exacte : `[start_ms + audio_offset_ms, end_ms + audio_offset_ms)`.
Cette plage doit rester dans la durée de la piste audio; aucune durée égale
entre les fichiers n'est exigée et aucune synchronisation automatique n'est
inférée. Les segments sont les intervalles candidats, ordonnés et non
chevauchants. Leur union avec `gaps` doit former une partition complète de
l'axe vidéo : chaque intervalle vide entre segments candidats, ainsi que tout
espace en tête ou en fin, est représenté par un gap explicite. Les gaps sont
des plages pass-through sans correction; ils ne sont jamais interpolés. Cette
couverture structurelle n'impose pas de traiter tous les candidats :
`selected_segment_ids` désigne explicitement les segments à recalculer et peut
être un sous-ensemble strict. Le rapport classe les candidats en
`processed_segment_ids` (identiques à la sélection), `reused_segment_ids`
(non sélectionnés réutilisés uniquement depuis le triplet antérieur lié par
hash) et `preserved_segment_ids` (les autres candidats
non sélectionnés, copiés inchangés depuis la vidéo source de travail). Ces
trois ensembles doivent être deux à deux disjoints et leur union doit égaler
l'ensemble de tous les `segment_id` du plan; c'est un invariant requis du
futur handler. Les gaps pass-through sont distincts et ne sont jamais
interpolés. Les segments et gaps déclarés ne peuvent pas se chevaucher.
Un candidat n'est réutilisable que si le plan antérieur a le même `segment_id`,
les mêmes bornes, cible/boîte et réglages; le rapport antérieur doit relier le
plan et la vidéo antérieurs ainsi que les mêmes hashes source, flux, durées et
`audio_offset_ms`. Il doit aussi classer l'ID comme `processed_segment_ids` ou
`reused_segment_ids`. Le contexte `declared_use` et sa description doivent
correspondre, ou la revue courante doit réapprouver explicitement le contexte
antérieur. Toute autre incompatibilité laisse l'ID `preserved_segment_ids`,
inchangé depuis la vidéo de travail. Le gate de licence est réévalué à chaque
run et consigné dans `license_review`, un objet
fermé obligatoire du rapport : `manual_approval: true`, `approved_by`,
`reviewed_at_utc` (UTC avec suffixe `Z`), `rationale`, `approval_reference` et
`prior_context_action` (`not_applicable`, `matched_prior` ou
`reapproved_prior_context`). Sans reprise, l'action est `not_applicable`; un
contexte antérieur identique est marqué `matched_prior`; tout contexte changé
exige une réapprobation explicite et `reapproved_prior_context`. Une licence
inconnue ou incompatible, ou un usage non commercial sans autorisation
explicite, bloque l'approbation. Cette revue est une décision humaine
déclarée, pas une preuve juridique.
Les bornes, unicités, références de cibles et cohérences entre sources sont
des contraintes inter-champs; sans moteur, leur validation comportementale
n'a pas été démontrée.

Les empreintes identifient les octets retenus, mais ne prouvent ni leur
authenticité, ni leur origine, ni l'accord du titulaire des droits. Le rapport
lie les hashes vidéo, audio, plan, rapport antérieur, plan antérieur et
nouvelle sortie, ainsi que l'usage déclaré et la revue de licence de ce run.
Il enregistre `processed_segment_ids`, `reused_segment_ids` et
`preserved_segment_ids` séparément. Une reprise n'est valide qu'avec les
trois artefacts antérieurs ensemble et leur provenance concordante; les
segments sélectionnés sont recalculés depuis la vidéo de travail, ceux
réutilisés proviennent du triplet antérieur hash-bound, et les autres restent
inchangés depuis la vidéo de travail. Le gate licence s'applique à chaque run.

Les sources vidéo/audio restent immuables. Toute correction ultérieure crée
des artefacts dérivés distincts, qui gardent leur propre provenance et ne
remplacent pas silencieusement les originaux. Une modification de l'entrée ou
du plan invalide le résultat dérivé correspondant; il faut générer une
nouvelle sortie pour la portée de segments choisie.

## Ports et plafonds déclarés

| Port | Cardinalité | Format / limite |
| --- | ---: | --- |
| `source_video` | 1 | MP4, ≤256 MiB |
| `selected_audio_track` | 1 | WAV ou AAC, ≤128 MiB |
| `plan` | 1 | JSON, ≤1 MiB |
| `prior_plan` | 0–1 | JSON, ≤1 MiB; fourni avec la vidéo et le rapport antérieurs ou absent avec eux |
| `prior_video` | 0–1 | MP4, ≤256 MiB; fourni avec le plan et le rapport antérieurs ou absent avec eux |
| `prior_report` | 0–1 | JSON, ≤4 MiB; fourni avec le plan et la vidéo antérieurs ou absent avec eux |
| `video` | 1 | nouveau MP4 vidéo seule, ≤256 MiB |
| `report` | 1 | provenance JSON, ≤4 MiB |

Le total d'entrées est ≤646 MiB (677 380 096 octets) avec le triplet de reprise
et ≤385 MiB (403 701 760 octets) sans lui. Les sorties sont ≤260 MiB
(272 629 760 octets), le staging média ≤896 MiB et les buffers JSON ≤10 MiB.
La durée est ≤300 s et le plan contient ≤4096 segments. Ce sont des plafonds
contractuels, pas une estimation de mémoire d'un moteur ni une promesse de
temps d'exécution ou de débit. Comme aucun moteur n'est disponible, le
fournisseur ne peut pas encore attester la manière dont ces limites seraient
appliquées aux ressources de calcul. Le muxage final d'une piste audio est une
étape séparée, hors J155; ce jalon ne livre pas un clip audiovisuel final.

## Trois évaluations différentes

Le rapport réserve des champs séparés à la provenance provider/engine/model,
aux composants et licences, paramètres, pertes et scores automatiques en ppm,
ainsi qu'à `visual_review` et `singing_quality_review`. Un score de
synchronisation décrit uniquement la mesure que le moteur déclare et la
portée réellement évaluée. Il ne prouve pas qu'une personne a vérifié la vidéo,
ni que les mouvements de bouche sont naturels ou convaincants. La revue
visuelle humaine doit rester séparée et rattachée à la sortie exacte examinée.
La qualité de chant, de voix, de mixage ou de musique est encore un autre
jugement; aucun score labial n'en tient lieu. Le manifeste indisponible ne
produit actuellement ni score ni revue.

Le contrat ne garantit pas la synchronisation pour le rap français, le chant,
les paroles rapides, les accents, les prises de vue ou les personnes hors du
profil pris en charge par un éventuel moteur. Il ne détecte pas les phonèmes,
le sens des paroles ou l'intention artistique et ne promet pas que les
corrections soient perceptuellement bonnes. Toute implémentation future doit
déclarer explicitement son moteur, sa version, sa licence et les limites
mesurées; une licence du code ne confère pas automatiquement les droits sur
les poids, dépendances, identités ou contenus. Une licence inconnue,
incompatible avec l'usage prévu ou limitée au non commercial bloque le
traitement jusqu'à ce que l'usage soit clarifié et autorisé; aucune licence
n'est acceptée par défaut.

## Références de contrat

Le contrat exige le refus des overlaps, d'une partition incomplète et des
plages audio calculées par offset qui sortent de la piste; il ne corrige pas
ces écarts et n'infère pas un offset automatiquement. Les schémas et le
manifeste définissent les propriétés normatives; cette page explique leur
portée produit sans les remplacer.
L'implémentation demeure indisponible et les validations comportementales
restent **`DEFERRED_USER`**. Aucun moteur n'est exécuté dans le cadre de J155.

## J156 — muxage audiovisuel local

J156 ajoute l'opération locale facultative
`video.synthesize.j155-silent-mp4-wav-to-mp4`. Elle consomme quatre artefacts
liés : le MP4 silencieux du plan J155, son plan source, son rapport J155 et le
WAV PCM16 exact hash-lié par le plan et le rapport. Les hashes du plan, du
rapport, de la vidéo et du WAV doivent concorder; le rapport J155 doit
indiquer `output_audio_policy: "video_only_no_audio"`. Le muxeur exige un MP4
avec un seul flux vidéo et aucun flux audio, et ne modifie aucun fichier
d'entrée. Il produit un nouveau MP4 et un rapport fermé
`owow-j156-silent-video-audio-mux-report-v1` décrit par
[`j156-silent-video-audio-mux-report.schema.json`](../../examples/plugins/ffmpeg_reference/j156-silent-video-audio-mux-report.schema.json).
Comme J155 est aujourd'hui une déclaration de contrat seulement
(`implementation_available: false`), J156 ne rend pas à lui seul un rendu J155
disponible.

### Axe temporel et conversion des échantillons

La vidéo définit l'axe de sortie. Pour un instant `t` sur cet axe, l'instant
audio source correspondant est `t + audio_offset_ms`, selon l'offset signé
manuel du plan J155. La conversion de l'offset en échantillons se fait sur les
entiers avec l'échelle exacte `sample_rate_hz / 1000` : arrondi au plus proche,
les égalités étant éloignées de zéro. Le rapport enregistre le nombre
d'échantillons signé et le résidu exact comme numérateur/dénominateur; aucun flottant
ni `source_duration_seconds` arrondi ne définit la durée WAV.

Avec un offset positif, les échantillons initiaux correspondant à l'offset
sont coupés. Avec un offset négatif, le muxeur place du silence au début, puis
commence la source WAV à son premier échantillon. Après ce déplacement, le contenu
est ajusté à la durée mesurée de la vidéo : le silence peut compléter la fin
et les échantillons au-delà de cette durée sont coupés. Le rapport doit séparer les
échantillons perdus au début, le silence initial inséré, le bourrage final, la
troncature finale, le résidu d'arrondi et les durées mesurées des deux flux.
Le comportement de priming/padding AAC et l'écart de durée muxé doivent aussi
être rapportés; le ré-encodage AAC ne préserve pas les échantillons à l'octet.
Dans le rapport J156, les champs racine `video_duration_ms` et
`audio_duration_ms` recopient les durées déclarées du plan J155 hash-lié; la
durée de sortie mesurée du rapport J155 est `output_duration_ms`. La durée
exacte du flux vidéo J156 est `video.duration_ts × video.time_base`, et le
bourrage ou la coupe audio cible la vidéo réellement sondée, pas la durée
déclarée par le plan.

### Profil, caps et réversibilité

Le WAV accepté suit exactement le profil canonique émis par le writer J145 :
conteneur RIFF/WAVE PCM16LE, en-tête de 44 octets, chunk `fmt␠` de 16 octets
suivi immédiatement du chunk `data`, sans chunk supplémentaire, mono/stéréo
à 8–48 kHz. Les autres dispositions WAV PCM16, même valides mais avec des
chunks supplémentaires, échouent fermé. La fréquence et le nombre de canaux
sont conservés. Le seul audio encodé est de l'AAC natif
LC ciblé à 320 000 bit/s. Le rapport sépare le débit cible du débit mesuré
(borné à 512 000 bit/s). Le prévol consulte `-filters`, `-encoders` et
`-muxers`; il vérifie les filtres `atrim`, `adelay`, `apad`, `asetpts`, la
présence de l'encodeur AAC et du muxeur MP4. Il ne valide pas avant encodage
l'acceptation du profil `aac_low` ou du débit exact pour chaque taux et nombre
de canaux; ces options et le codec vidéo copié sont confirmés par l'unique
invocation d'encodage et la validation de sortie. Tout échec est fermé, sans
retry, fallback, installation ni publication d'un MP4/rapport partiel. La
vidéo J155 suit le profil borné à 1920×1080 et 9 000 frames au plus
(≤30 fps ×300 s), et est copiée sans réencodage;
les flux sont sélectionnés avec des mappages explicites et aucun sous-titre,
flux de données ou métadonnée implicite n'est transmis. L'encodeur AAC, le
codec vidéo copiable et le muxeur MP4 doivent être compatibles. L'AAC
introduit une perte de génération et l'alignement d'échantillons doit être
évalué à partir du rapport, pas présumé identique à la piste PCM.

Le MP4 produit est fragmenté avec le profil de rapport
`container_profile: "fragmented_mp4_review"` et les options `frag_keyframe`,
`empty_moov` et `default_base_moof`, pour une sortie de revue. La compatibilité des lecteurs
avec cette forme fragmentée n'est pas évaluée; ce fichier n'est pas présenté
comme un master final. Le rapport lie profil AAC `LC`, débit ciblé à
320 000 bit/s et débit mesuré. En raison du priming/bourrage AAC, la durée de
la piste AAC peut différer de la vidéo de jusqu'à 1 024 échantillons divisés
par la fréquence audio; le delta signé est rapporté exactement dans
`output.audio_minus_video_duration`.

| Ressource | Plafond |
| --- | ---: |
| MP4 vidéo seule J155 | 256 MiB |
| WAV PCM16 | 128 MiB |
| Plan J155 | 1 MiB |
| Rapport J155 | 4 MiB |
| Total des entrées | 389 MiB (407 896 064 octets) |
| MP4 audiovisuel produit | 272 MiB (285 212 672 octets) |
| Rapport J156 | 4 MiB |
| Sorties combinées | 276 MiB (289 406 976 octets) |
| Staging média (MP4 source, WAV et MP4 candidat, rapport exclu) | 656 MiB (687 865 856 octets) |
| Buffers JSON (plan, rapport source et rapport nouveau) | 9 MiB (9 437 184 octets) |
| Processus enfants | ≤6 : 2 ffprobe, 3 listings, 1 encodage |
| Captures cumulées | ≤4 MiB |
| Chaque listing `-filters` / `-encoders` / `-muxers` | ≤512 KiB |
| Chaque ffprobe | ≤256 KiB |
| stderr de l'encodage | ≤1 MiB |
| Durée vidéo | 300 s |
| Threads | 1 |
| Deadline coopérative | 600 s |

Le prévol vérifie explicitement les capacités AAC et MP4 via les listings
encodeurs/muxeurs, et refuse au même prévol l'absence de filtre requis. Le
codec vidéo incompatible ou une option de profil non prise en charge échoue à
l'encodage unique. Aucun retry ni fallback n'est tenté. Les caps sont
des plafonds, pas une promesse de débit ou de coût. La deadline
coopérative ne peut pas interrompre toutes les lectures système déjà bloquées.
Le travail J156 est local après les traitements distants éventuels; il ne
contacte pas Vast.ai, n'installe ni ne télécharge d'outil et n'utilise aucun
GPU. Les fichiers sources restent des entrées immuables et la sortie est un
nouvel artefact dérivé.

### Validation et portée

Le schéma du rapport décrit la structure et les caps locaux; le handler doit
vérifier les hashes, les liens J155, les flux d'entrée et de sortie, les
compteurs d'échantillons, les durées et les bornes. La conformité d'un JSON au
schéma seule n'établit pas ces relations inter-artefacts. Le comportement réel,
la disponibilité des composants FFmpeg, l'encodage AAC et l'écart de durée
restent **`DEFERRED_USER`** tant qu'ils n'ont pas été vérifiés avec des entrées
autorisées.

Les références FFmpeg sont conceptuelles : le guide CLI documente le mappage
explicite de flux et la copie d'un flux sans réencodage; les filtres audio
exposent la sélection et le retard d'échantillons; le muxeur MP4 reçoit les flux
retenus. Aucun code ni dépendance FFmpeg n'est repris. Les codecs disponibles
et les obligations de licence varient selon le build; le projet FFmpeg est
LGPL par défaut et peut inclure des composants optionnels GPL. Voir
[FFmpeg CLI](https://ffmpeg.org/ffmpeg.html), [filtres audio](https://ffmpeg.org/ffmpeg-filters.html)
et [format MP4](https://ffmpeg.org/ffmpeg-formats.html).
