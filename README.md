# OWOW — framework universel de contenu

OWOW est un framework local et extensible pour cataloguer, analyser,
synthétiser et transformer des artefacts par un graphe de contrats. Son cadre
est universel; les formats et opérations réellement pris en charge dépendent
des adaptateurs déclarés et activés.

## État des capacités

Le noyau déclare des opérations déterministes de texte, JSON, CSV et SVG, ainsi
que des sondages structurels bornés pour PNG, JPEG, WAV, glTF, GLB et STL. Un
sondage de signature ou de métadonnées n'est pas un décodeur : il ne lit pas
les pixels, ne décode pas l'audio, ne rend pas la vidéo ou la 3D et ne déduit
pas le sens d'un texte.

Les codecs, rendus vidéo, conversions 3D/CAO, OCR, transcription et analyse
sémantique nécessitent des plugins optionnels qui déclarent leurs formats,
pertes, dépendances, ressources, réseau/GPU et coût. Un format sans contrat
compatible reste opaque. Le noyau n'installe ni ne télécharge ces dépendances
et ne requiert aucun modèle d'IA, GPU ou service VastAI.

Le plugin vidéo J9, facultatif et livré sous
`examples/plugins/ffmpeg_reference/`, assemble une séquence de PNG en MP4 et
extrait des métadonnées et une image d'une vidéo. J16 ajoute l'extraction d'un
lot fixe de 120 PNG à 24 fps depuis une fenêtre vidéo de cinq secondes choisie
explicitement. Il exige les exécutables système `ffmpeg`/`ffprobe` installés
séparément et le consentement explicite du plugin. Il ne promet aucun
aller-retour exact et n'installe aucun outil automatiquement. Ses plafonds,
pertes et limites d'isolation sont décrits dans le
[guide des adaptateurs](docs/usage/adapters.md) et le
[guide d'extraction des frames vidéo](docs/usage/video-frame-extraction.md).

Le plugin glTF J10, facultatif et livré sous
`examples/plugins/gltf_reference/`, crée un mesh glTF autonome depuis une
spécification JSON structurée bornée et analyse un sous-ensemble strict de
glTF 2.0. Il ne transforme pas du texte libre en géométrie. Les limites,
refus et pertes sont décrits dans le [guide glTF](docs/usage/gltf-adapter.md).

Le rasteriseur J11, facultatif et livré sous
`examples/plugins/gltf_raster_reference/`, produit 24 PNG ordonnés de
320 × 320 à partir du profil glTF J10 accepté. Il refuse les meshes de plus de
256 triangles et borne à 500 000 pixels candidats par frame. L'activation du
plugin et l'approbation de chaque opération sont explicites. Cette séquence
peut alimenter `frames` du packager vidéo J9 si son plugin FFmpeg est disponible
et explicitement activé. Ce rendu limité n'est ni un moteur 3D général, ni une
interprétation de texte libre; les plafonds PNG, pertes et limites de
performance sont dans le [guide du rasteriseur glTF](docs/usage/gltf-rasterizer.md).
Le rasteriseur n'a pas été exécuté; ses validations fonctionnelles et visuelles
restent **`DEFERRED_USER`**.

Le plugin audio PCM J12/J136/J139/J140, facultatif et livré sous
`examples/plugins/pcm_wav_reference/`, propose cinq opérations locales : il
écrit un WAV PCM 16 bits depuis un score JSON structuré, extrait les
échantillons `pcm-s16le` d'un profil WAV RIFF/WAVE strict avec ses métadonnées,
calcule un rapport technique versionné par canal et par seconde, applique un
gain linéaire entier borné, ou réassemble les échantillons dans un conteneur
WAV canonique. L'extraction et le réassemblage conservent les octets PCM; le
gain peut perdre de l'information par quantification. Aucun chemin ne promet
de restituer les octets ou la forme lexicale du conteneur source. Le rapport
mesure les samples, pas la qualité
perceptuelle : le nombre de samples aux valeurs pleine échelle ne prouve pas
un clipping audible, et ce rapport PCM ne calcule aucun LUFS ni true-peak. Le plugin
n'écoute pas le son et ne comprend pas de
prose, transcription ou intention musicale. Il rejette les WAV compressés,
flottants, extensibles et les chunks hors profil. Voir le
[guide du plugin WAV PCM](docs/usage/wav-pcm.md); toutes les validations
fonctionnelles restent **`DEFERRED_USER`**. J139 ajoute un
[schéma JSON Schema Draft 2020-12 fermé](examples/plugins/pcm_wav_reference/pcm16-signal-report.schema.json)
pour le rapport; les invariants inter-champs restent à valider selon la
sémantique du writer.

J140 ajoute un traitement local au facteur explicite `gain_ppm`; tout résultat
qui sort de la plage PCM16 est refusé sans clipping. Cette opération n'est ni
une normalisation ni une promesse de mastering. Les validations restent
**`DEFERRED_USER`**.

Les ponts J13/J135 ajoutent au plugin FFmpeg facultatif des opérations
composables : des PNG et un WAV PCM16 deviennent un MP4 avec audio AAC; un
MP4 fournit une piste audio choisie dans un nouveau WAV PCM16; un AAC brut
ADTS peut fournir une fenêtre PCM16 définie explicitement. Les fenêtres AAC
distinctes permettent de reprendre une piste longue par étapes, chacune avec
son propre WAV; M4A/MP4 n'est pas accepté par cette opération AAC. Le muxage,
le rééchantillonnage, les conversions de canaux et le décodage AAC sont avec
pertes. Ces opérations exigent le consentement au plugin et une approbation
par opération; FFmpeg/ffprobe doivent déjà être présents et ne sont jamais
installés automatiquement. Voir le
[guide du pont audiovisuel](docs/usage/audiovisual-bridge.md); toutes ses
validations comportementales restent **`DEFERRED_USER`**.

Le pont de sous-titres J14 ajoute deux opérations au même plugin facultatif :
`video.synthesize.webvtt-to-mp4` ajoute des cues WebVTT validés à un MP4, en
copiant l'unique flux vidéo et les flux audio mappés explicitement, et
`video.analyze.mp4-subtitles-to-webvtt` extrait vers un artefact texte
`text.subtitle_track` (`text/vtt`, format `webvtt`) le flux `mov_text` choisi
explicitement. Les contrats déclarent `webvtt` et le type d'artefact
`text.subtitle_track` comme formats connus, non opaques; leur traitement exige
cependant le plugin activé et des codecs FFmpeg compatibles. Le profil est
limité aux sous-titres textuels : il ne fait ni OCR ni transcription et ne
produit aucune interprétation sémantique. Il exige des cues triés et sans
chevauchement, et rejette leurs identifiants, styles, réglages ou balisages
hors profil. Seuls les conteneurs MP4 reconnus par leur format et leur marque
sont acceptés; le
profil QuickTime MOV est refusé. Les durées du conteneur et de l'unique flux
vidéo doivent être finies, positives et ≤300 s; chaque cue reste dans la plus
courte des deux.
Les changements entre WebVTT et `mov_text` peuvent perdre des
informations, donc le chemin retour n'est pas exact. Le plugin et chaque
opération exigent leurs consentements explicites; les codecs disponibles
dépendent du build FFmpeg local et le cache reste désactivé. Voir le
[guide des sous-titres WebVTT/MP4](docs/usage/audiovisual-bridge.md); toutes
les validations comportementales de J14 restent **`DEFERRED_USER`**.

J20 ajoute `video.synthesize.webvtt-to-burned-mp4` : il place les cues WebVTT
stricts sur un fond noir uni silencieux de 640 × 360 à 24 fps, et conserve
aussi une piste textuelle `mov_text`. La durée est dérivée de la fin du dernier
cue et arrondie à la frame suivante; elle ne dépasse pas 30 s. Cette opération
ne transforme pas de prose en histoire, images ou vidéo sémantique. Le rendu
visible dépend des polices locales; les glyphes peuvent être remplacés. Le
texte des cues reste récupérable selon le profil J14, mais l'image brûlée, le
positionnement et le minutage à la frame ne sont pas restitués exactement. Le
filtre reçoit uniquement le nom relatif fixe du fichier WebVTT temporaire, pas
un chemin fourni par l'utilisateur. J20 refuse chaque cue dont les bornes
n'occupent aucun frame PTS à 24 fps :
`ceil(start_ms * 24 / 1000) < ceil(end_ms * 24 / 1000)` doit être vrai. Le texte
gravé contenant `{`, `}` ou `\` est également refusé; le profil des opérations
J14 reste inchangé. Au moment de l'invocation, le précontrôle exige le
périphérique d'entrée `lavfi`, les filtres `color` et `subtitles` construit avec
libass, les encodeurs `mpeg4` (MPEG-4 Part 2) et `mov_text`, et le muxeur MP4.
L'initialisation du filtre peut échouer si les
polices ou leur provider manquent localement; alors aucun résultat n'est
publié. Le fallback des glyphes dépend du système. L'encodage vidéo est avec
perte. Aucune dépendance ou
installation n'est ajoutée. Consentement plugin et approbation par opération
sont nécessaires, le cache reste désactivé, et toutes les validations
fonctionnelles restent **`DEFERRED_USER`**. Voir le
[guide du pont audiovisuel](docs/usage/audiovisual-bridge.md).

Le plugin facultatif `examples/plugins/subtitle_reference/` ajoute le pont
texte `text.convert.srt-to-webvtt` et `text.convert.webvtt-to-srt`. Il traite un
sous-ensemble strict de SRT et du profil WebVTT J14 : UTF-8 seulement, cues
ordonnés et non chevauchants, bornes de taille/cues explicites, sans HTML,
styles ou réglages. Chaque `&` SRT est représenté comme `&amp;` en WebVTT;
en entrée WebVTT, seul `&amp;` exact est accepté puis décodé; un `&` brut/non
échappé est refusé. Les formes hors profil échouent sans réécriture silencieuse.
Les timestamps en millisecondes sont préservés, mais BOM, fins de ligne,
compteur SRT, séparateur virgule/point et forme lexicale sont normalisés;
aucun aller-retour octet par octet n'est promis. Une entrée SRT sans cue doit
être vide (zéro octet après retrait d'un BOM initial éventuel); les seules
lignes vides sont invalides.
Pour WebVTT, l'entrée sans cue est exactement `WEBVTT\n\n` après retrait d'un
BOM initial et normalisation de CRLF; toute ligne vide supplémentaire est
refusée. Les sorties correspondantes sont SRT zéro octet et `WEBVTT\n\n`.
Les deux opérations convertissent uniquement des cues horodatés : elles
n'interprètent ni prose, ni audio, ni vidéo. Elles utilisent la bibliothèque
standard, sans FFmpeg, sous-processus, réseau ou GPU. Voir le
[guide SRT ↔ WebVTT](docs/usage/subtitle-bridge.md); toutes les validations
fonctionnelles restent **`DEFERRED_USER`**.

Le même plugin expose `text.convert.audio-transcript-to-webvtt` pour projeter
le format JSON corrigeable `owow-audio-transcript-v1` vers un WebVTT dérivé.
Le paramètre `granularity` doit choisir explicitement `segment` ou `word`;
aucun texte ni minutage n'est généré. Conserve le transcript JSON source
séparément de l'export pour pouvoir corriger les paroles et retrouver les
champs de voix, de confiance ou de mots. La structure versionnée est décrite
par le [schéma JSON Schema Draft 2020-12 du plugin](examples/plugins/subtitle_reference/audio-transcript.schema.json)
et les plafonds, refus et pertes sont détaillés dans le
[guide des sous-titres](docs/usage/subtitle-bridge.md). Les contrôles
incluent toutes les annotations de mots dans les deux modes : leurs timings
doivent tenir dans le segment et la durée, rester ordonnés et non chevauchants,
et leur nombre cumulé ne dépasse pas 4096. Le `maxItems` du schéma borne chaque
tableau séparément; le handler vérifie le plafond global. Les contrôles
comportementaux restent **`DEFERRED_USER`**.

J141/J142 ajoute `text.correct.audio-transcript-patch` : un patch v1.0 vérifie
les valeurs attendues pour le texte ou les temps, tandis que v1.1 peut aussi
remplacer une liste complète `words` d'un segment. Les patchs restent liés au
SHA-256 exact du transcript; chemins dupliqués/chevauchants et corrections
sans effet sont refusés. Source et patch restent intacts comme provenance; la
sortie JSON n'est produite qu'après revalidation complète. Aucun modèle n'est
impliqué. Les caps, exemples et limites figurent dans le
[guide du patch de transcript](docs/usage/subtitle-bridge.md); les validations
comportementales restent **`DEFERRED_USER`**.

J143 ajoute au plugin FFmpeg une analyse locale facultative
`audio.analyze.aac-adts-loudness-r128`; J144 accepte une source AAC ADTS mono
ou stéréo validée par ffprobe (`channels` 1 ou 2), de durée finie positive
jusqu'à 300 secondes et de taille maximale 128 Mio. FFmpeg exécute
`loudnorm=dual_mono=false:print_format=json` et jette l'audio vers la sortie
`null`; mono ne reçoit pas de compensation dual-mono, aucun audio normalisé
n'est produit et la source reste inchangée. Le rapport JSON produit en
`schema_version` 1.1.0 ajoute le SHA-256 des octets source exacts (calculé
pendant l'unique staging, sans relire le média) et le nombre de canaux. Le
schéma continue d'accepter la forme historique 1.0.0 sans ces champs. Les
métriques d'entrée `input_i`, `input_lra`, `input_tp` et `input_thresh` restent
des entiers à l'échelle 1/100 de leur unité native ou `null` si FFmpeg annonce
`-inf` ou `N/A` (`input_i`/`input_thresh` en LUFS, `input_lra` en LU,
`input_tp` en dBTP). Cette mesure ne juge pas la qualité subjective ni la
qualité du mastering et ne corrige pas le signal. Les plafonds, le schéma et les limites figurent dans le
[guide audiovisuel](docs/usage/audiovisual-bridge.md);
les validations comportementales restent **`DEFERRED_USER`**.

J145 ajoute `audio.process.aac-adts-r128-normalize-linear`: à partir d'un
AAC ADTS mono/stéréo et de son rapport R128 exact v1.1, des cibles entières
centi-LUFS/LU/dBTP explicites pilotent `loudnorm` avec `linear=true` et
`dual_mono=false`. Le handler refuse les rapports périmés/non mesurables, tout
fallback dynamique et un vrai pic de sortie supérieur à la cible. Il produit
un nouveau WAV PCM16 au taux et aux canaux source, plus un rapport JSON de
provenance avec les hash source/analyse/WAV, les cibles et les statistiques
FFmpeg; la source reste intacte et n'est pas réencodée en AAC. Les caps sont
128 Mio au plus pour le WAV, une limite de taille PCM calculée selon durée,
taux et canaux, un thread et 600 s de deadline. Décoder AAC et quantifier en
PCM16 est avec perte; le gain linéaire n'est ni un mastering perceptuel ni une
création de contenu ou de dynamique. Détails et validation différée :
[guide audiovisuel](docs/usage/audiovisual-bridge.md).

J146 ajoute `video.analyze.mp4-scene-cuts`, qui repère les candidats de
changement visuel par le filtre FFmpeg `scdet` sur un flux MP4 explicitement
choisi. Le seuil et l'index global du flux sont obligatoires. Un rapport JSON
fermé et borné lie les timestamps exacts au hash source; aucun thumbnail ou
clip dérivé n'est généré. Ces repères heuristiques peuvent signaler un flash
ou un mouvement, sans comprendre le contenu sémantique. L'utilisateur doit
examiner et corriger les choix avant de réutiliser un timestamp pour
l'extraction de frames. Le filtre dépend du build FFmpeg local et aucun outil
n'est installé automatiquement. Les caps et limites sont dans le
[guide vidéo](docs/usage/video-frame-extraction.md) et le
[guide audiovisuel](docs/usage/audiovisual-bridge.md); les validations réelles
restent **`DEFERRED_USER`**.

J147 fait évoluer ce rapport en `schema_version: "1.1.0"` sans invalider les
rapports historiques `1.0.0`, toujours lisibles par son schéma fermé. Chaque
candidat nouveau porte `pts`, un entier signé sur 64 bits en unités du
`time_base` source, en plus de `timestamp_seconds` pour l'affichage. Un PTS
négatif peut être valide pour un flux dont l’origine temporelle est négative.
Le handler chaîne `scdet=sc_pass=1` à `showinfo` avec `-copyts` et sans
`-start_at_zero`, apparie les événements et les frames par ordre et
cardinalité, puis exige que le `time_base` de la chaîne soit identique à celui
du flux source. Un PTS absent, invalide, hors int64, répété ou désordonné, un
désaccord de compte ou un `time_base` différent échoue fermé. Le couple
PTS/`time_base` identifie le repère exact; `timestamp_seconds` reste une
valeur d'affichage. L'opération ne produit toujours ni thumbnail ni média
dérivé; les mesures réelles restent **`DEFERRED_USER`**.

J148 ajoute `video.analyze.mp4-selected-scene-previews` : l'utilisateur fournit
explicitement une liste ordonnée de 1 à 32 indexes de candidats d'un rapport
J147 `1.1.0`, puis reçoit un PNG par candidat et un rapport de provenance
fermé qui lie leur index, PTS, `time_base`, dimensions et hash d'image au hash
de la source. Le handler compare le hash source, l'index global du flux et son
`time_base`; aucun timestamp libre ni choix automatique n'est accepté. Les PTS
hors de ±2^53 sont refusés, car l'expression `select` de FFmpeg évalue les
nombres en `double` et ne peut pas comparer ces entiers exactement. `-copyts`,
`showinfo` et la validation de chaque PNG permettent de vérifier les frames
retournées. Le handler effectue au plus un seek par candidat, calculé en
microsecondes exactes :
`floor(PTS × time_base_num × 1 000 000 / time_base_den)`. Le résultat doit
tenir dans l'int64 `AV_TIME_BASE`, sinon l'opération échoue fermé. `-ss` reçoit
ces microsecondes formatées en secondes à précision 1 µs, avant `-i`, avec
`-seek_timestamp 1`, `-copyts`, `-accurate_seek` et `-t 3` avant l'entrée. Le
seek borne la fenêtre lue; seul `select` choisit exactement la frame. Une
deadline de 600 s couvre l'ensemble des 1 à 32 processus. Le batch échoue en
entier si un candidat échoue; les seeks peuvent relire un GOP et entraînent
jusqu'à 32 lancements FFmpeg. La
source codée est limitée à 1920 × 1080; la rotation automatique reste active,
et les PNG RGB24 8 bits ont au plus 1920 pixels par côté et 2 073 600 pixels
en aire. Le report fermé version 1.0.0 lie le hash source et le hash du rapport
scène aux indexes, PTS, `time_base` et hashes/dimensions des images. La preview
reste limitée à 128 Mio de MP4, 300 s, 8 flux et 256 Mio de staging disque
(MP4 et PNG). Les PNG font au plus 16 Mio chacune et 128 Mio au total; le
rapport de 256 Kio est gardé en mémoire, pour une sortie agrégée ≤128 Mio +
256 Kio. Le batch est publié seulement après validation complète,
sans modifier la source. Il montre des images choisies par l'utilisateur; il
ne fait ni sélection sémantique ni storyboard. Les validations réelles restent
**`DEFERRED_USER`**; voir le [guide vidéo](docs/usage/video-frame-extraction.md)
et le [guide audiovisuel](docs/usage/audiovisual-bridge.md).

J149 ajoute `video.analyze.mp4-selected-scene-intervals`. L'opération reçoit
le MP4, les rapports J147 v1.1 et J148 v1.0, puis les PNG ordonnées. Elle
publie seulement un rapport JSON fermé et hash-bound; aucun média n'est coupé
ou rendu. Chaque intervalle commence au PTS du candidat retenu et finit au PTS
du candidat J147 immédiatement suivant dans la liste complète, même s'il n'a
pas été retenu. Pour le dernier candidat, la fin exacte vient de
`start_pts` (champ ffprobe du flux) + `duration_ts`, dans son `time_base`. Le rapport lie
les hashes du MP4, des deux rapports et de chaque PNG, avec le flux et un
unique `time_base` au niveau du catalogue, partagé par tous les intervalles,
ainsi que les index et `duration_pts`. Si `start_pts` ou `duration_ts`
manque (`N/A`), si les unités diffèrent ou si une somme déborde, l'opération
échoue fermé. Pour corriger le plan, choisir d'autres indexes puis régénérer
les aperçus J148 et le catalogue J149. Aucun placement audio ou choix
automatique n'est appliqué; le comportement réel reste **`DEFERRED_USER`**.

J150 ajoute `video.synthesize.selected-scene-intervals-to-mp4`. L'opération
consomme le MP4 et le catalogue d'intervalles J149, avec `candidate_indexes`
obligatoire pour ne traiter que les scènes choisies. Elle retourne un MP4
autonome par index, dans l'ordre demandé, et un rapport de provenance fermé
qui lie les hashes, le flux, le `time_base`, les bornes PTS et les sorties.
Le filtre `trim` reçoit directement les PTS entiers et la fin exclusive du
catalogue; `setpts=PTS-STARTPTS` ne vient qu'ensuite pour donner à chaque
fichier une origine à zéro. Aucune piste audio source n'est copiée. Le profil
CPU local utilise l'encodeur FFmpeg natif `mpeg4`, `-q:v 5`, `yuv420p`, MP4
fragmenté (fMP4) et un thread; le handler prévalide l'encodeur et le muxeur
MP4 disponibles, puis échoue sans fallback s'ils manquent. Il vérifie chaque
clip avec ffprobe et exige notamment une origine mesurée égale à zéro. Il ne
suppose ni 3090, ni NVENC, ni `libx264`. Le profil avec perte produit des proxies de revue/correction, pas
des masters; un rendu final ultérieur doit repartir du MP4 original et du
catalogue J149, jamais d'un proxy. Une nouvelle liste d'indexes permet de
recalculer seulement les scènes corrigées.

Même si J149 peut contenir des PTS int64, J150 échoue fermé si `start_pts` ou
`end_pts_exclusive` sort de `[-2^53, 2^53]` ou si `duration_pts > 2^53`.
Chaque intervalle est prévalidé avant le premier encodage, sans arrondi.
Chaque encodage inclut une branche `showinfo` qui vérifie le `time_base` du filtre et
son premier PTS. ffprobe confirme qu'un clip est lisible, vidéo uniquement,
et mesure codec, format
pixel, dimensions, `output_time_base` et PTS de départ zéro; il ne prouve ni le
nombre complet de frames ni la couverture de la borne de fin. Le rapport lie
donc l'intervalle PTS source demandé au proxy lossy, sans attester une
couverture complète.

Le lot est publié d'un seul coup après réussite de toutes les scènes; une
erreur ne laisse aucun clip partiel. Les limites sont 32 clips, 256 Mio par
clip, 512 Mio de MP4 au total, 128 Mio de MP4 source stagé, 640 Mio de staging
temporaire, un rapport en mémoire de 256 Kio, un thread et une deadline
globale de 3 600 s. Elle inclut deux listings de capacités, un ffprobe source,
jusqu'à 32 ffprobe de sortie et 32 encodages (34 processus FFmpeg maximum);
chaque encodage vérifie aussi son `showinfo`. Les diagnostics capturés sont
bornés à 4 Mio, dont au plus 2 Mio pour les encodages, showinfo compris. Le
rapport lie chaque sortie aux bornes PTS source et consigne hash/taille,
dimensions, codec, pixel format, `output_time_base`,
`output_start_pts=0` et `timestamp_origin=zero_based_after_source_pts_trim`.
Ces plafonds ne sont pas des mesures de temps ni de
qualité. Cette opération reste locale et ne contacte jamais Vast.ai. Un
futur traitement distant devra regrouper les clips corrigés dans un seul job
planifié, pas démarrer une instance par clip. La compatibilité de MP4
fragmenté dépend du lecteur ou logiciel de montage. Les codecs et la licence
applicable dépendent du build FFmpeg local; FFmpeg est sous LGPL 2.1+ par
défaut et certains composants optionnels sont GPL. La validation réelle reste
**`DEFERRED_USER`**; voir le [guide vidéo](docs/usage/video-frame-extraction.md)
et le [guide audiovisuel](docs/usage/audiovisual-bridge.md).

J151 ajoute le plugin standard-library facultatif
`examples/plugins/scene_transcript_plan_reference/` et
`video.package.selected-scene-transcript-edit-plan`. Le plan JSON éditable
`owow-scene-transcript-edit-plan-v1` choisit explicitement 1 à 32 indexes J149
uniques, qui peuvent être réordonnés librement, et les lie à des ancres
segment/mot du transcript J137/J141/J142. Les lignes suivent l'ordre de
montage sur un track unique sans transition ni overlay; leur
`timeline_start_ms` est strictement croissant. Chaque ligne conserve toute la
durée de son intervalle vidéo à vitesse d'origine. Les gaps sont permis, les
overlaps et toute fin après la durée du transcript sont refusés.
Le MP4, le catalogue, le transcript et le plan sont hash-bound; les PTS et le
`time_base` restent exacts en unités vidéo, tandis que les temps/placements du
transcript sont des millisecondes entières. Chaque entrée donne un bord
`start`/`end`, un `offset_ms` manuel et un `timeline_start_ms` explicite que le
handler vérifie comme `anchor_ms + offset_ms` et dans la durée du transcript.
Avec `time_base = num/den`, la fin se compare par l'arithmétique entière
`end_scaled = timeline_start_ms * den + duration_pts * num * 1000`, avec
`end_scaled <= transcript.duration_ms * den` et, pour la ligne suivante,
`next_timeline_start_ms * den >= end_scaled`; aucun flottant ni arrondi
n'intervient. L'échéance globale de 600 s est contrôlée de façon coopérative
entre les lectures synchrones; elle ne préempte pas une lecture bloquée et
n'est pas une borne système dure.
Le MP4 est uniquement haché en streaming, sans décodage, ffprobe, rendu, coupe
ou entrée audio. L'étape ne prouve pas que le transcript correspond à la
musique, n'infère ni synchro labiale, phonème, BPM ni intention et ne choisit
aucune scène automatiquement. Pour corriger le plan, modifier son JSON source
puis relancer la validation; un changement de source rend ses hashes caducs.
Les caps sont 128 Mio MP4, 256 Kio J149, 1 Mio transcript, 256 Kio plan,
256 Kio rapport et 135 790 592 octets cumulés pour les entrées. Aucun audio
n'est lié; les SHA-256 seuls n'authentifient pas les fichiers. Tout rendu futur
devra inclure explicitement l'audio et sa provenance. Détails et validation différée : [guide vidéo](docs/usage/video-frame-extraction.md#plan-de-scènes-relié-au-transcript-jalon-151),
[guide audiovisuel](docs/usage/audiovisual-bridge.md#plan-editable-de-scènes-et-transcript-jalon-151)
et [contrat des adaptateurs](docs/usage/adapters.md#plan-éditable-de-scènes-et-transcript-jalon-151).

## J152 — plan éditorial multi-source

Le plugin local facultatif `examples/plugins/multi_source_scene_transcript_plan_reference/`
ajoute `video.package.multi-source-scene-transcript-edit-plan`. Il prépare un
plan éditorial unique à partir de 2 à 8 vidéos et de leurs catalogues J149,
d'un transcript J137/J141/J142 et d'un plan JSON éditable. Le format source
`owow-multi-source-scene-transcript-edit-plan-v1` version 1.0.0 décrit les
sources par `source_index`; chaque entrée du montage reprend un
`source_index` et un `candidate_index`. Les scènes peuvent être réordonnées et
une scène peut être réutilisée explicitement.

Les ports multi-valués `videos` et `interval_reports` sont résolus
indépendamment par le runtime et ne forment pas des paires par leur ordre.
L'opération associe chaque rapport à la vidéo dont le SHA-256 exact correspond
au `source_sha256` J149; le plan lie le hash vidéo et le hash du catalogue dans
chaque source. Les hashes vidéo dupliqués, associations absentes ou ambiguës
sont refusés. Chaque source garde son propre flux, `time_base` et PTS exacts.
Les entrées du plan sont en ordre de montage sur une piste unique : chaque
intervalle J149 complet est utilisé à vitesse source, les gaps sont permis et
les chevauchements ou fins hors de la durée du transcript sont refusés par
arithmétique rationnelle entière, même entre des `time_base` différents.
Aucun flottant ni arrondi ne convertit les PTS; transitions et overlays sont
hors scope.

Caps : MP4 ≤128 Mio par source et ≤512 Mio au total; catalogue J149 ≤256 Kio
chacun et ≤2 Mio au total; transcript ≤1 Mio; plan ≤512 Kio; rapport ≤1 Mio;
entrées ≤540 540 928 octets au total. Il y a 2–8 sources, jusqu'à 32
intervalles par catalogue et 2–256 placements; le plan doit utiliser au moins
deux sources. Le transcript garde ses plafonds de 4096 segments et 4096 mots
cumulés, sa durée maximale de 359 999 999 ms et les offsets de ±86 400 000 ms.
Le délai global coopératif est de 600 s et ne peut pas interrompre une lecture
bloquée; l'estimation mémoire de 256 Mio n'est pas une limite système. Aucun
fichier média n'est copié en staging.

Cette étape ne rend, ne coupe ni ne génère d'audio. Les SHA-256 lient des
octets sans certifier leur authenticité; aucun audio n'est fourni pour prouver
que le transcript correspond à la musique. J147/J148 sont référencés par la
lignée du rapport J149, mais leurs octets ne sont pas relus. La normalisation
future des dimensions, de la cadence et des couleurs reste nécessaire avant un
rendu multi-source. Les schémas fermés plugin-owned sont
[`multi-source-scene-transcript-edit-plan.schema.json`](examples/plugins/multi_source_scene_transcript_plan_reference/multi-source-scene-transcript-edit-plan.schema.json)
et
[`multi-source-scene-transcript-edit-plan-report.schema.json`](examples/plugins/multi_source_scene_transcript_plan_reference/multi-source-scene-transcript-edit-plan-report.schema.json).
Voir le [guide audiovisuel](docs/usage/audiovisual-bridge.md#plan-multi-source-de-scènes-relié-au-transcript-jalon-152)
et la [grille statique](docs/acceptance/milestone152.md). Les validations de
comportement restent **`DEFERRED_USER`**.

## J153 — proxy audiovisuel de revue multi-source

L'opération locale facultative
`video.synthesize.multi-source-scene-transcript-plan-to-mp4` consomme les
vidéos et catalogues J149, le transcript et plan source J152, son rapport de
validation J152, ainsi que le WAV PCM16 normalisé J145 et son rapport. Elle
lie chaque entrée par ses empreintes exactes; le rapport J152 doit attester le
hash des octets du plan source. La durée audio est le nombre exact de frames
PCM divisé par le sample rate du WAV, pas `source_duration_seconds` arrondi du
rapport J145.

Le profil fermé exige `profile_id=owow-av-mpeg4-q5-yuv420p-bt709-sdr-aac128-v1`,
`fit_mode=contain`, dimensions paires de 160×90 à 1920×1080, `pixel_format=yuv420p`, une
cadence rationnelle réduite de 1 à 30 fps et `gap_color` canonique `#RRGGBB`
en majuscules. Les huit paramètres exacts sont `profile_id`, `width_px`,
`height_px`, `fps_num`, `fps_den`, `pixel_format`, `fit_mode`, `gap_color`.
Le proxy utilise MPEG-4 Part 2 qscale 5 et AAC natif à 128 kb/s
(PCM16 mono/stéréo en entrée, 8–192 kHz, rééchantillonné explicitement à
48 kHz). Les paramètres sont tous
requis, sans valeur par défaut ni propriété supplémentaire. Les MP4 doivent
être progressifs, SDR BT.709 avec métadonnées explicites et formats pixels
YUV 8 bits `yuv420p,yuv422p,yuv444p,nv12,nv21,yuyv422,uyvy422`; `yuvj420p`,
`yuvj422p` et `yuvj444p` sont acceptés uniquement en range `pc`. La plage
source `tv|pc` est convertie explicitement vers BT.709 `tv`; HDR, BT.601,
RGB, entrelacé et métadonnées inconnues sont refusés. Le sample aspect ratio
doit être exactement `1:1`; rotations non nulles/ambiguës ou SAR anamorphique
sont refusés et l'autorotation est désactivée.

Chaque frontière absolue de scène est arrondie indépendamment à la frame de
sortie la plus proche (égalité demi-frame éloignée de zéro); les gaps et
durées proviennent des indexes absolus, sans cumul d'arrondis. Le MP4 inclut
le WAV PCM complet; un gap trailing couleur le prolonge jusqu'au nombre de
frames vidéo dérivé de la durée audio exacte. Le rapport fermé
`owow-multi-source-audiovisual-preview-report-v1` v1.0 consigne les entrées,
le profil (`profile_id`, `fit_mode`, `gap_color`) même sans gap, les arrondis,
le gap leading (`before_entry_index=0`) et les deltas rationnels exacts.
L'écart transcript/audio doit être ≤ une frame vidéo; l'écart de durée
vidéo/AAC muxé doit rester ≤ une frame
vidéo +1024 échantillons. Gaps, overlaps quantifiés et limites de grille
PCM/audio sont contrôlés avant publication. Voir le [schéma fermé du rapport](examples/plugins/ffmpeg_reference/multi-source-audiovisual-preview-report.schema.json).

Caps : 128 Mio/MP4 (512 Mio agrégés), catalogue J149 256 Kio/source et 2 Mio
agrégés, transcript 1 Mio, plan J152 512 Kio, rapport J152 1 Mio, WAV 128 Mio,
rapport J145 4096 octets, entrées 675 811 328 octets, durée 300 s, 128
placements et 9000 frames. Le MP4 de sortie est limité à 256 Mio, rapport à
512 Kio, sortie agrégée à 268 959 744 octets et staging exactement à
940 048 384 octets (896 Mio +512 Kio); le
filtergraph UTF-8 stagé est ≤512 Kio. L'estimation mémoire est 1024 Mio, non
imposée par l'OS. Un thread, un encodage, cinq listings de capacités (1 Mio
chacun : `-filters`, `-encoders`, `-muxers`, `-h muxer=mp4`, `-h full`), neuf
probes au plus (1 Mio chacun), captures cumulées 16 Mio, au plus 15 processus
enfants et deadline coopérative de 3600 s. Ces listings sont les checks de
capacité explicitement prévolés, pas un inventaire exhaustif du build. Les
démuxeurs MP4/WAV et le périphérique d'entrée `lavfi` sont éprouvés par
l'unique invocation d'encodage; leur absence fait échouer cette invocation
sans retry, fallback ni artefact. Le graph utilise
`-filter_complex_script` s'il est annoncé par `-h full`, sinon
`-/filter_complex`; le handler ne sonde pas séparément la prise en charge du
préfixe moderne. Le rapport enregistre `filter_graph_input_mode` (`filter_complex_script`
ou `slash_filter_complex`), le SAR source et la rotation nulle;
`audio_bitrate_kbps: 128` est une valeur configurée, pas une mesure. Détails
et protocoles de refus : si l'option sélectionnée est rejetée par le build,
l'unique invocation échoue sans fallback ni artefact. Voir le
[guide audiovisuel](docs/usage/audiovisual-bridge.md#proxy-audiovisuel-multi-source-de-revue-jalon-153),
le [contrat des adaptateurs](docs/usage/adapters.md#proxy-audiovisuel-depuis-un-plan-j152-jalon-153)
et la [grille d'acceptation statique](docs/acceptance/milestone153.md).

Le MP4 est un proxy avec perte destiné à la revue, pas un master; il ne
certifie ni qualité perceptuelle ni synchronisation labiale. Les codecs,
filtres et licences applicables dépendent de la configuration FFmpeg locale.
Un codec ou profil couleur non pris en charge doit échouer sans fallback
opaque. La source et les plans restent inchangés, et aucune sortie partielle
n'est publiée. Aucune validation comportementale de rendu n'a été exécutée;
elle reste **`DEFERRED_USER`**.

## J155 — plan de correction labiale segmenté

L'opération et sa capability `video.synthesize.segmented-lipsync-correction`
exposent les formats
versionnés `owow-segmented-lipsync-correction-plan-v1` et
`owow-segmented-lipsync-correction-report-v1`. `implementation_available: false`
et l'absence d'entrypoint signifient qu'aucun moteur n'est utilisable ou
activé, aucun modèle n'est téléchargé et aucun défaut ne choisit fournisseur
ou segments. `declared_use` (`commercial` ou `noncommercial`) et
`declared_use_description` (1–512 caractères, ≤512 octets UTF-8) sont requis.
Ces champs figurent au plan et au rapport. `license_review` est obligatoire au
rapport, avec validation manuelle, approbateur, horodatage UTC, justification,
référence et action de contexte antérieur. Les
entrées et sorties sont hash-liées; les sources vidéo/audio restent immuables
et les sorties sont nouvelles. `prior_plan`, `prior_video` et `prior_report`
sont absents ensemble
ou présents ensemble et hash-liés, dont le hash du plan précédent est repris
dans le plan et le rapport courants. Le rapport sépare
`processed_segment_ids` (`selected_segment_ids`), `reused_segment_ids`
(repris du triplet antérieur seulement si sa provenance et la compatibilité du
plan sont vérifiées; un contexte d'usage changé exige l'action
`reapproved_prior_context` dans la revue manuelle courante) et
`preserved_segment_ids` (copiés inchangés depuis la
vidéo de travail); ces ensembles disjoints couvrent tous les candidats. Les
gaps pass-through ne sont jamais interpolés. Les entrées sont ≤646 MiB avec
le triplet de reprise ou ≤385 MiB sans; buffers JSON ≤10 MiB, staging média
≤896 MiB, sorties ≤260 MiB. Un seul axe
vidéo et `audio_offset_ms` signé explicite projettent chaque plage vidéo vers
la piste audio par addition entière; aucune synchronisation automatique ni
égalité de durées n'est exigée. Une licence inconnue ou incompatible, ou un
usage non commercial sans autorisation explicite, bloque l'approbation.
Segments
candidats et gaps/pass-through explicites partitionnent l'axe vidéo complet,
mais seuls les IDs choisis doivent être recalculés; overlaps et plages audio
hors durée sont refusés. Voir les
[formats et plafonds dans le guide](docs/usage/lipsync-correction.md).
Les scores automatiques, la revue visuelle humaine et la qualité de chant ou
musique sont séparés. Aucune garantie de lip-sync du rap français ou du chant.
Une licence inconnue, incompatible ou limitée au non commercial bloque tout
futur moteur tant que l'usage n'est pas clarifié et autorisé.
Toute sortie future J155 est un MP4 vidéo seule de revue avec
`output_audio_policy: video_only_no_audio`; `selected_audio_track` et
`audio_offset_ms` définissent seulement les fenêtres de correction, sans
placer ni muxer l'audio final. Le muxage final est hors J155; ce n'est pas un
clip audiovisuel final. Le contrat n'active aucun rendu; son comportement réel reste
**`DEFERRED_USER`**.

## J156 — muxer localement l'audio du plan J155

`video.synthesize.j155-silent-mp4-wav-to-mp4` est une opération locale
facultative qui prend le MP4 silencieux, le plan et le rapport J155, ainsi que
le WAV PCM16 exact hash-lié par ce plan et ce rapport. Elle vérifie les octets
des entrées et les liens entre rapport, plan, MP4 et WAV; le rapport J155 doit
déclarer `output_audio_policy: video_only_no_audio`. Les fichiers sources ne
sont jamais remplacés : une nouvelle sortie MP4 et un rapport de provenance
fermé `owow-j156-silent-video-audio-mux-report-v1` sont produits. J155 reste
actuellement contractuel et sans moteur; le muxage J156 ne rend donc pas la
chaîne J155 exécutable de bout en bout.

La ligne temporelle vidéo est l'axe de référence. Pour chaque position vidéo `t`, le
plan associe la position audio `t + audio_offset_ms`. L'offset signé est
converti en nombre entier d'échantillons par arithmétique exacte, au plus
proche avec égalités éloignées de zéro; le rapport garde l'erreur résiduelle
sous forme rationnelle. Un offset positif retire les échantillons audio
initiaux; un offset négatif insère du silence au début. Le résultat est ensuite
complété ou tronqué pour suivre la durée vidéo, et le rapport consigne les
échantillons coupés, insérés et ajoutés ou retirés au bord. L'offset ne vient
pas d'une inférence ou d'une synchronisation automatique.

L'opération garde les paquets vidéo sans réencoder les images et encode
uniquement l'audio en AAC natif LC ciblé à 320 000 bit/s. Le prévol borne et
consulte `-filters`, `-encoders` et `-muxers`; il vérifie les filtres
`atrim`/`adelay`/`apad`/`asetpts`, l'encodeur AAC et le muxeur MP4. Il ne
prévalide pas l'acceptation du profil `aac_low` et du débit exact par fréquence
et canaux; ces options échouent à l'unique invocation si le build les refuse.
Le rapport distingue débit cible et débit mesuré, plafonné à 512 000 bit/s.
Les deux flux
sont mappés explicitement; aucun sous-titre, flux de données ou métadonnée
implicite n'est ajouté. Le WAV doit suivre le profil canonique du writer J145 :
RIFF/WAVE PCM16LE, en-tête de 44 octets, chunk `fmt␠` (espace final) de 16 octets suivi
immédiatement du chunk `data`, aucun chunk supplémentaire, mono ou stéréo,
8–48 kHz. Les autres dispositions WAV PCM16, même valides avec des chunks
supplémentaires, échouent fermé; fréquence et canaux sont conservés.
Une capacité manquante, un codec vidéo incompatible ou une sortie dont les
flux, compteurs, durée ou bornes ne concordent pas doit faire échouer
l'opération sans repli silencieux ni artefact partiel. Le MP4 fragmenté utilise
`frag_keyframe+empty_moov+default_base_moof` et le rapport marque
`container_profile: fragmented_mp4_review`; il vise la revue. La compatibilité
des lecteurs n'est pas évaluée et ce fichier n'est pas un master final. L'AAC
est avec perte; le rapport expose le profil et les mesures de sortie, mais ne
garantit ni qualité perceptuelle ni synchronisation labiale. Le rapport
consigne aussi le profil AAC `LC`, le débit demandé et le débit mesuré; l'écart
de durée AAC/vidéo peut atteindre 1 024 échantillons / fréquence audio à cause
du priming ou du bourrage AAC, et reste enregistré comme ratio exact dans
`output.audio_minus_video_duration`.

Les plafonds contractuels sont : MP4 silencieux ≤256 MiB, WAV ≤128 MiB, plan
≤1 MiB, rapport J155 ≤4 MiB et entrées ≤389 MiB au total; MP4 produit ≤272
MiB et rapport J156 ≤4 MiB (sorties ≤276 MiB); staging média ≤656 MiB et
buffers JSON ≤9 MiB. La vidéo est limitée à 9 000 frames (≤30 fps ×300 s) et
au profil dimensionnel J153, 1920×1080 au plus.
Le rapport JSON est compté dans le budget JSON, séparé du staging média. Au
plus 6 processus enfants sont lancés : deux ffprobe, trois listings de
capacités (`-filters`, `-encoders`, `-muxers`) et un encodage. Chaque listing
est ≤512 KiB, chaque ffprobe ≤256 KiB, le stderr de l'encodage ≤1 MiB et toutes
les captures cumulées ≤4 MiB. Le prévol refuse aussi l'absence des filtres
`atrim`, `adelay`, `apad` et `asetpts`; le profil `aac_low`/débit selon la
fréquence et les canaux n'est pas validé préalablement. Un codec vidéo
incompatible ou une option de profil rejetée échoue à l'unique invocation
d'encodage, sans retry ni fallback, avant publication.
La durée est ≤300 s, un thread est utilisé et la deadline coopérative est de
600 s. Cette deadline ne préempte pas nécessairement une lecture système déjà
bloquée; les limites ne constituent pas une estimation de coût ni de temps
réel. Tout le traitement s'exécute localement, sans contact avec Vast.ai,
installation, téléchargement de codec ou GPU.
Le contrat et les validations comportementales restent à vérifier; la
validation réelle de l'encodage et du muxage demeure **`DEFERRED_USER`**. Voir
le [guide J155/J156](docs/usage/lipsync-correction.md#j156--muxage-audiovisuel-local).

J157 ajoute `video.synthesize.j156-fragmented-mp4-to-faststart-mp4`, une
opération locale facultative pour empaqueter cet aperçu fragmenté après une
approbation explicite liée au SHA-256 exact du MP4 J156 et de son rapport. Le
hash du MP4 doit aussi correspondre à `output.sha256` du rapport J156; son
`video_sha256` décrit une source vidéo antérieure et ne le remplace pas.
Après validation de l'approbation et des flux, elle copie les paquets vidéo et
AAC vers un nouveau MP4 non fragmenté avec `faststart`, sans filtres ni
réencodage. `ffprobe -count_frames` peut toutefois lire les flux pour vérifier
les nombres de frames. La sortie temporaire est un fichier seekable neuf, jamais
`pipe:1`, car `faststart` nécessite une seconde passe et ne s'applique pas au
fMP4. Le rapport fermé lie l'approbation, les hashes et les contrôles
structurels (`moov` avant `mdat`, aucun `moof`, plus ffprobe). Les sources
restent intactes, l'incompatibilité échoue sans fallback et la compatibilité
avec tous les lecteurs n'est pas garantie. Les limites et la validation
comportementale **`DEFERRED_USER`** sont décrites dans le
[guide J156/J157](docs/usage/lipsync-correction.md#j157--mp4-faststart-approuve).

Le plugin facultatif `examples/plugins/karaoke_reference/` ajoute le pont J22
`timeline_sync.json` v2 → cues karaoké canoniques → ASS, ainsi que l'extraction
ASS → cues sur le seul profil ASS qu'il génère. `\kf` porte une durée entière
de mot en centisecondes; aucun découpage phonémique ni rendu audio/vidéo n'est
produit. L'analyse de timeline ignore les phonèmes, l'audio source, le BPM, les
beats/downbeats, sections et grille de plans. Les bords sont quantifiés au
centiseconde, avec perte maximale de 5 ms par bord et 10 ms pour la durée. Le
profil refuse les départs de mots décroissants et conserve l'ordre source en
cas d'égalité. Le placement déterministe permet au plus huit lanes actives
simultanément au total. La durée IR est de 1 à 35 999 999 cs; l'heure ASS est
`H:MM:SS.cc` avec `H` non rembourrée de 0 à 99. Le profil ASS contient toujours
ses huit styles fixes, même si aucun cue n'est présent. Les textes rejettent
U+2028/U+2029; les espaces ordinaires sont admis. Les formats, caps,
refus et limites de réversibilité
sont détaillés dans le [guide du pont karaoké](docs/usage/karaoke-bridge.md).
Toutes les validations comportementales restent **`DEFERRED_USER`**; J14, J20
et J21 ne sont pas modifiés.

Le plugin MIDI facultatif `examples/plugins/midi_reference/` ajoute deux
arêtes distinctes : SMF Type 0/1 → IR d'événements JSON, puis IR → SMF. Le
profil conserve les messages MIDI 1.0 déclarés, les ticks absolus, l'ordre des
événements et la fin de piste; il ne lit ni ne synthétise de son et ne parle à
aucun port MIDI. Les messages SysEx, les fichiers Type 2, la division SMPTE,
les chunks et événements meta hors profil sont refusés. Entrée et sortie sont
plafonnées à 8 Mio; les détails et pertes sont décrits dans le
[guide MIDI](docs/usage/midi-bridge.md). Toutes les validations restent
**`DEFERRED_USER`**. Les contrats J9 à J22 restent inchangés.

Le plugin OBJ J15, facultatif et livré sous `examples/plugins/obj_reference/`,
relie un sous-ensemble strict de maillage Wavefront OBJ au glTF autonome du
profil J10, dans les deux sens avec `scene3d.synthesize.wavefront-obj-to-gltf`
et `scene3d.analyze.embedded-gltf-to-wavefront-obj`. Il ne rend pas la scène
et ne comprend pas de texte libre. Les seuls éléments OBJ acceptés sont les
sommets `v`, les faces triangulaires `f`, les lignes vides et les commentaires
`#` autonomes. Les matériaux MTL, coordonnées UV/normales, groupes, quads,
indices négatifs et directives non déclarées sont refusés. Le fichier est
limité à 8 Mio, 100 000 lignes physiques et 64 Kio par ligne; U+FEFF (BOM
UTF-8) est refusé partout dans le fichier. Sommets et triangles sont limités
à 10 000, et les coordonnées à
±1 000 000. Le retour ne restaure pas la mise en forme, les commentaires ni
les champs glTF absents du profil. Le rasteriseur J11 accepte une géométrie
plus étroite : 256 triangles au plus et aucune face dégénérée après sa
quantification. OBJ→glTF ne peut être rendu que si le mesh passe aussi ces
contraintes. Voir le [guide Wavefront OBJ](docs/usage/wavefront-obj.md); toutes
les validations fonctionnelles restent **`DEFERRED_USER`**.

Le plugin STL J17, facultatif et livré sous `examples/plugins/stl_reference/`,
relie un sous-ensemble binaire strict de triangles STL au glTF autonome J10 :
`scene3d.synthesize.binary-stl-to-gltf` crée le glTF et
`scene3d.analyze.embedded-gltf-to-binary-stl` écrit un STL binaire canonique.
Il refuse les fichiers ASCII, les records hors profil, les attribut counts non
nuls et les en-têtes contenant `COLOR=` ou `MATERIAL=` (sans distinction de
casse). Il déduplique seulement les triplets float32 aux bits identiques
(`+0` et `-0` restent distincts) et préserve l'ordre des premières occurrences
et des triangles. Il ne déduit ni unités ni aptitude à l'impression.
Le retour recalcule les normales et remplace l'en-tête; il ne restitue donc pas
les octets source. Le plugin n'ajoute aucune dépendance et n'inclut aucun slicer
ou logiciel de CAO. Voir le [guide STL binaire](docs/usage/binary-stl.md);
toutes les validations fonctionnelles restent **`DEFERRED_USER`**.

Le plugin STL J18 ajoute des conversions ASCII STL ↔ glTF au même plugin,
avec les contrats distincts `scene3d.synthesize.ascii-stl-to-gltf` et
`scene3d.analyze.embedded-gltf-to-ascii-stl`. Il accepte uniquement le profil
ASCII 7-bit strict documenté : grammaire triangulaire `solid`/`facet`/`vertex`,
LF ou CRLF, sans BOM, commentaires ni directives supplémentaires. Le caractère
`#` reste littéral dans un nom. `solid` est optionnel et `endsolid` l'est aussi
indépendamment; si le nom final est fourni, il doit correspondre au nom initial
après retrait des espaces/tabs. Un nom final sans nom initial est refusé.

Les lignes blanches sont ignorées avant `solid`, entre les productions et
après `endsolid`; elles comptent dans le plafond de lignes, et aucun contenu
non blanc ne peut suivre `endsolid`. Les positions sont quantifiées en float32
avant déduplication; les valeurs trop petites pour rester non nulles peuvent
sous-déborder en `+0` ou `-0`, qui restent distincts. Des lexèmes différents
peuvent aussi s'arrondir au même triplet et être fusionnés.

Le retour écrit un ASCII canonique aux normales recalculées et ne restitue pas
les noms, normales source, lexèmes décimaux ou représentation du conteneur.
Les unités ne sont ni inférées ni converties, et la géométrie n'est pas
déclarée imprimable. Voir le [guide ASCII STL](docs/usage/ascii-stl.md); les
validations fonctionnelles restent **`DEFERRED_USER`**.

Le plugin 3MF J19, facultatif et livré sous
`examples/plugins/three_mf_reference/`, relie le glTF strict J10 au profil
3MF Core mesh dans les deux sens via
`scene3d.synthesize.embedded-gltf-to-3mf-core` et
`scene3d.analyze.3mf-core-to-embedded-gltf`. Il accepte un package ZIP borné
avec uniquement ses trois parties canoniques et un seul objet triangulaire
`model`; il refuse extensions, composants, métadonnées et transformations.
Le profil exige 4–10 000 sommets et triangles, des arêtes à deux faces avec
orientation cohérente et un volume signé positif pour chaque composante. Les
positions physiques sont bornées à ±1 000 000 m; l'export canonique déclare
des millimètres et borne les coordonnées à ±1 000 000 000 mm. Le passage entre
les repères glTF et 3MF reflète l'orientation et inverse donc le winding des
faces. L'entrée ZIP tolère tout ordre des trois membres requis, mais refuse
les autres membres; les flags ZIP general-purpose doivent valoir zéro. Les
plages locales doivent être contiguës de l'octet zéro au répertoire central,
sans préfixe, trou ni octet final non indexé. L'export est `ZIP_STORED` dans
un ordre fixe. Le XML n'accepte que les namespaces OPC
Content Types (`http://schemas.openxmlformats.org/package/2006/content-types`),
OPC Relationships (`http://schemas.openxmlformats.org/package/2006/relationships`)
et 3MF Core (`http://schemas.microsoft.com/3dmanufacturing/core/2015/02`); le
préfixe lexical peut varier si l'URI est exacte. BOM, DTD, entités,
commentaires, instructions de traitement, texte libre, éléments/attributs
inconnus et profondeur supérieure à 16 sont refusés.
Les coques négatives représentant des cavités internes sont hors profil; les
contrôles ne garantissent pas la manifoldness complète, l'absence
d'auto-intersections ou la fabricabilité. Voir le
[guide 3MF](docs/usage/three-mf.md); toutes les validations comportementales
restent **`DEFERRED_USER`**.

Le plugin facultatif `examples/plugins/dxf_reference/` ajoute un pont
standard-library entre un sous-ensemble ASCII DXF R12 (AC1009) et un IR JSON
géométrique 2D : l'analyse produit les primitives déclarées, et la synthèse
écrit un DXF R12 canonique. Il prend en charge les lignes, points, cercles,
arcs et polylignes 2D simples; les artefacts sont limités à 8 Mio, le DXF à
100 000 lignes/65 536 octets par ligne, et les entités/sommets à 10 000. Ce
n'est pas un moteur de CAO et il ne prend pas en charge les plans cotés, B-Rep,
STEP/IGES ni l'impression. Les unités ne sont pas inférées. Les conversions
normalisent la sérialisation et perdent des éléments DXF non portés par l'IR.
Le fichier généré ne définit ni étendues de dessin ni vue initiale; un zoom
des étendues peut être nécessaire selon le logiciel. Voir le
[guide DXF R12](docs/usage/dxf-bridge.md) et la
[grille d'acceptation J24](docs/acceptance/milestone24.md); toutes les
validations comportementales restent **`DEFERRED_USER`**.

Le plugin facultatif `examples/plugins/ply_reference/` ajoute le pont J25
PLY ASCII 1.0 ↔ OBJ triangulaire, avec les formats `ply-ascii-1.0` et `obj`
déjà utilisés par les adaptateurs de maillages. Il ne traite que les sommets
XYZ et les faces triangulaires indexées; couleurs, normales, UV, matériaux,
unités et données non déclarées sont refusés. Les fichiers sont limités à
8 Mio, 100 000 lignes physiques/65 536 octets par ligne, 10 000 sommets et
10 000 triangles. PLY `float` est interprété en float32, `double` en binary64;
la sortie PLY canonique utilise `double`. Le passage OBJ→glTF J15 quantifie
ensuite les positions en float32; le renderer J11 impose en plus 256 triangles
maximum et ses contrôles de rendu. Voir le
[guide PLY ↔ OBJ](docs/usage/ply-bridge.md) et la
[grille d'acceptation J25](docs/acceptance/milestone25.md); toutes les
validations comportementales restent **`DEFERRED_USER`**.

Le plugin facultatif `examples/plugins/svg_primitive_reference/` analyse un
sous-ensemble SVG simple et émet `svg_primitive_spec`, réutilisable par le
synthétiseur natif `svg.synthesize.primitives`. J27 ajoute les éléments
`<path>` avec M/m, L/l, H/h, V/v, C/c, S/s, Q/q,
T/t et Z/z; J32 prend aussi en charge les arcs elliptiques A/a. Les courbes
sont aplaties en polylignes/polygones sous une erreur maximale déclarée de
0,25 unité utilisateur et 256 segments au plus par courbe/arc (profondeur 16
pour les Béziers). Les arcs
suivent les flags `large-arc`/`sweep` strictement `0`/`1` et les règles SVG2
de correction des rayons; le centre, les rayons corrigés et les points
calculés restent finis et bornés à ±1 000 000. Un rayon nul donne une ligne;
des extrémités identiques omettent l'arc.
Les chemins sans arc gardent le comportement et les sérialisations J27.
J37 accepte aussi plusieurs sous-chemins dans un même `<path>`, dans leur ordre
source, et émet un `polygon` ou une `polyline` par sous-chemin. Le cas à
sous-chemin unique conserve sa sérialisation antérieure. La décomposition
multiple exige `fill="none"` explicite, hérité d'un groupe J43/J44 ou défini
par style inline J46, et une opacité normalisée absente ou égale à 1; les
remplissages composés et contours avec trous restent refusés. L'opacité de groupe reste refusée, car elle agit
sur le groupe composé. Ce n'est pas un lecteur général ni un
moteur de rendu: seuls les profils bornés `translate()` de J47, `scale(s)`
uniforme de J48 et `scale(sx,sy)` anisotrope de J49 sont admis comme
transformations. Les autres fonctions
`transform`, `fill-rule`, feuilles de style et règles CSS, texte, les groupes
hors du sous-ensemble J43/J44, références externes, unités relatives/contextuelles
et constructions inconnues restent refusés. J35 accepte pour `width` et
`height` de la racine les dimensions
unitless existantes et les unités absolues CSS `px`, `in`, `cm`, `mm`, `Q`,
`pt` et `pc`, converties en pixels CSS (96 px par pouce) avant le mapping du
`viewBox`. J36 étend ces mêmes suffixes aux longueurs de `rect`, `circle`,
`ellipse`, `line` et à `stroke-width`; elles sont converties en pixels CSS de
l'espace utilisateur avant le mapping `viewBox`. Les suffixes sont
insensibles à la casse ASCII et doivent suivre immédiatement le nombre. Les
valeurs unitless conservent leurs sorties antérieures. `opacity` conserve sa
syntaxe numérique historique et accepte en plus le pourcentage borné décrit
par J41; les listes `points`, les nombres du `path d` et du `viewBox` restent
unitless. Les pourcentages des longueurs géométriques, unités
relatives/contextuelles, `calc()`, espaces entre nombre et unité et unités
inconnues sont refusés. La limite ±1 000 000 est appliquée aux valeurs source
et converties. J36 ne lève pas la restriction
J34: lorsque les échelles `sx` et `sy` diffèrent, tout trait visible et tout
`stroke-width` explicite restent refusés, même avec une unité absolue.
Le document source UTF-8 strict sans BOM et le JSON de sortie restent bornés
à 8 Mio chacun. Le document accepte au plus 1 000 primitives feuilles source,
1 000 groupes `<g>` et 2 001 nœuds XML au total, racine comprise; la profondeur
XML est plafonnée à 16. Après expansion des chemins, le
JSON contient au plus 1 000 primitives; le plafond agrégé reste aussi de
10 000 paires de points. Les budgets limitent
à 10 000 lettres de commande, 10 000 segments d'entrée et 10 000 segments de
sortie. Une limite dépassée fait échouer toute l'analyse, sans artefact partiel.
J33 mappe un `viewBox` borné vers le viewport `width`/`height` avec une échelle
uniforme `meet` et un alignement `preserveAspectRatio` explicite ou par défaut
`xMidYMid meet`. J34 ajoute `preserveAspectRatio="none"`, qui applique les
échelles directes `sx=width/viewBoxWidth` et `sy=height/viewBoxHeight` et
transforme séparément coordonnées et rayons sur chaque axe. Un `circle` devient
alors une `ellipse`; les `rx`/`ry` de rectangle manquants sont d'abord
normalisés selon les règles SVG. Lorsque l'échelle cumulée de l'élément ou
`viewBox` est anisotrope, les formes avec trait visible et tout
`stroke-width` explicite sont refusés, car l'IR ne représente pas une largeur
de trait anisotrope; avec une échelle uniforme, les traits restent pris en
charge. La tolérance d'aplatissement des paths est ajustée pour garder l'erreur
finale ≤ 0,25 unité du viewport. Les valeurs calculées restent
bornées à ±1 000 000; `none` avec un token supplémentaire, `slice` et les unités
relatives/contextuelles sur les formes enfants restent hors profil. J47 permet
un unique `translate()` borné sur une primitive ou un groupe; J48 y ajoute un
unique `scale(s)` uniforme positif; J49 ajoute `scale(sx,sy)` anisotrope. Les
autres transformations et tout
`transform` sur la racine restent refusés. Sans attribut `transform`, les sorties
antérieures restent inchangées; l'absence de `viewBox` ou un viewBox identique à
`0 0 width height` garde les sorties antérieures.
J38 accepte aussi les couleurs source `#RGB`, normalisées en `#RRGGBB` par
répétition de chaque chiffre (`#fb0` devient `#ffbb00`). Les couleurs `#RRGGBB`
existantes conservent leur graphie et leur casse; les couleurs restent opaques
en sRGB.
J39 accepte aussi `rgb(r,g,b)` avec exactement trois entiers décimaux non
signés ASCII de 0 à 255, séparés par des virgules; les espaces CSS SP, TAB,
CR et LF sont facultatifs autour des nombres et virgules, sans espace entre le
nom de fonction et `(`. Le nom de fonction est insensible à la casse ASCII.
La couleur devient un hexadécimal sRGB opaque `#rrggbb` en minuscules. Dans
cette forme entière, les pourcentages, signes et décimales restent refusés; les
valeurs hors plage sont refusées sans clipping. J42 ajoute séparément la forme
en pourcentage décrite ci-dessous. `rgba()`, la syntaxe moderne sans virgules,
l'alpha après slash, les couleurs système et les autres formats hors profil
restent refusés. Les couleurs numériques sont émises en hexadécimal à six
chiffres, comme attendu par le synthétiseur natif; le mot `transparent` reste
inchangé et conserve son alpha nul.
J40 ajoute les noms de couleurs fixes sRGB de la palette étendue CSS Color 3,
insensibles à la casse ASCII. Les nouveaux noms, comme `orange` ou
`aliceblue`, deviennent un hexadécimal opaque `#rrggbb` en minuscules; les
mots de base déjà admis en minuscules gardent leur forme et `transparent`
reste distinct avec un alpha nul. `currentColor`, les couleurs système,
`inherit`, `hsla()`, les syntaxes avec alpha et `color()` restent refusés;
J45 ajoute uniquement la forme legacy opaque `hsl()` décrite ci-dessous.
J41 étend séparément `opacity`: la valeur numérique sans unité conserve le
parseur historique et son résultat JSON; un nombre décimal ASCII non signé,
éventuellement suivi d'un exposant (dont l'exposant peut porter un signe), puis
immédiatement de `%`, est accepté de `0%` à `100%` et normalisé en `[0, 1]`.
Le signe unaire, les espaces autour du `%`, les valeurs hors plage, non finies
ou sous-débordées sont refusés sans clamp. La valeur normalisée pilote le
contrôle du trait visible sous `preserveAspectRatio="none"` anisotrope; la
décomposition J37 de plusieurs sous-chemins exige toujours une opacité absente
ou égale à `1` après normalisation, donc accepte `100%`. J46 ajoute un
attribut `style` inline strictement borné; J47 accepte un unique déplacement
`translate()`, J48 un unique `scale(s)` uniforme positif et J49 ajoute
`scale(sx,sy)` borné. Les feuilles de
style, sélecteurs et le reste de CSS restent hors profil. J43/J44 ajoutent seulement
l'héritage de présentation limité décrit ci-dessous.
J42 ajoute à `rgb(r,g,b)` la forme legacy homogène `rgb(r%,g%,b%)` : trois
pourcentages décimaux non signés, séparés par des virgules. Les espaces CSS
peuvent entourer les valeurs et virgules, mais `%` doit suivre immédiatement
chaque nombre. Un exposant décimal est facultatif et peut porter son propre
signe; le signe unaire de la mantisse est refusé. Chaque token numérique est
limité à 64 caractères et la valeur absolue de l'exposant à 323; les valeurs
non finies, hors profil ou sous-débordées sont refusées. Chaque canal de `0%`
à `100%` est converti en octet sRGB par arithmétique rationnelle exacte,
sans flottants, en arrondissant vers `+∞` `255 × valeur / 100`, puis émis en
`#rrggbb` minuscule. Ainsi `0%`, `50%` et
`100%` donnent les octets 0, 128 et 255. Les composantes doivent toutes être
en pourcentage; les canaux négatifs ou supérieurs à `100%` sont refusés sans
clipping, comme les composantes mixtes, la syntaxe moderne sans virgules,
slash/alpha, `rgba()` et les tokens hors profil. La forme entière de J39 garde
son comportement.
J45 accepte en plus la syntaxe legacy opaque `hsl(h,s%,l%)`, avec trois
composantes séparées par des virgules et le nom `hsl` insensible à la casse
ASCII. Les espaces CSS SP, TAB, FF, CR et LF sont facultatifs autour des
composantes et des virgules, sans espace avant `(`. Le hue est un nombre
décimal ASCII signé, sans unité et exprimé en degrés; il est normalisé modulo
360. La saturation et la lumière sont des décimaux ASCII à mantisse non
signée, tous deux suivis immédiatement de `%`, et doivent appartenir à
`[0%, 100%]`. Les exposants `e`/`E` sont admis avec signe facultatif; chaque
token numérique est limité à 64 caractères et l'exposant à une valeur
absolue de 323. Les valeurs
non finies, hors de la limite absolue `1 000 000` ou sous-débordées sont
refusées. Chaque couleur est convertie en sRGB `#rrggbb` opaque par calcul
rationnel exact, puis chaque canal est arrondi vers `+∞` à l'octet le plus
proche supérieur. Ainsi `hsl(0,100%,50%)`, `hsl(120,100%,50%)`,
`hsl(240,100%,50%)` et `hsl(0,0%,50%)` donnent respectivement
`#ff0000`, `#00ff00`, `#0000ff` et `#808080`; un hue négatif ou supérieur à
360° s'enroule modulo 360. Les valeurs S/L hors plage sont refusées sans
clamp. La forme moderne sans virgules, slash/alpha, `hsla()`, les unités,
les signes unaires sur S/L et les tokens mal formés ou hors profil restent
refusés. Les couleurs déjà admises, `transparent` compris, gardent leurs
règles et leur représentation.
J43 permet des éléments `<g>` comme enfants directs de `svg`, contenant
uniquement des formes primitives directes. J44 permet aussi d'imbriquer ces
groupes jusqu'à la profondeur XML maximale du document. Chaque groupe peut
porter `fill`, `stroke` et `stroke-width` comme attributs de présentation; ces
valeurs sont héritées par les groupes descendants et les formes. J47 permet
aussi un attribut `transform` avec un unique déplacement `translate()`; J48
permet une mise à l'échelle uniforme `scale(s)` et J49 permet aussi
`scale(sx,sy)`. À chaque
niveau, la valeur du groupe courant remplace celle de ses ancêtres; un attribut
explicite de la forme remplace ensuite la valeur héritée,
puis le style inline de l'élément a priorité. Les formes émises sont aplaties
en préordre documentaire, à la position du groupe. Un `fill="none"` hérité
d'un ancêtre compte comme présentation effective pour le garde J37 des chemins
à plusieurs sous-chemins si aucun groupe descendant, attribut ou style de la
forme ne le remplace. Les gardes J34/J37/J41/J42/J43/J44 et les plafonds
globaux continuent de s'appliquer après résolution. Les SVG sans groupe
conservent leurs sorties JSON antérieures.
L'attribut `opacity` sur `<g>` est refusé, y compris dans son style inline: son
effet de composition sur le groupe n'est pas équivalent à une opacité appliquée
séparément à chaque enfant. Les transformations de groupe autres que le
`translate()` de J47 et les formes `scale()` de J48/J49, les classes, autres
attributs, texte et contenus hors des groupes ou formes autorisés restent refusés.
Un groupe doit contenir au moins une autre forme ou un groupe. Les groupes qui
ne portent aucun attribut de présentation admis peuvent contenir ces
descendants et sont simplement aplatis.

J46 permet sur les formes un `style` vide ou composé uniquement d'espaces
blancs, ou un bloc d'au
plus 8 déclarations et 4 096 caractères. Les déclarations sont séparées par
`;` et contiennent un seul `:`; un unique `;` terminal est permis, mais les
déclarations vides intérieures ou répétées sont refusées. Seuls les espaces
ASCII SP, TAB, CR, LF et FF entourant séparateurs, noms et valeurs sont admis.
Les noms doivent correspondre à `[A-Za-z-]+`, sont insensibles à la casse ASCII
et se limitent à `fill`, `stroke`, `stroke-width` et `opacity`. Toutes les
valeurs sont validées par les parseurs existants avant qu'une propriété répétée
soit remplacée par sa dernière déclaration. Sur un groupe, `style` ne peut
contenir que `fill`, `stroke` et `stroke-width`; seules ces trois propriétés
sont héritées. Les attributs de présentation remplacent les valeurs reçues des
groupes ancêtres et le style inline les remplace à son tour. `class`,
`!important`, feuilles de style et règles CSS, échappements, commentaires,
valeurs/fonctions/URL hors grammaire, propriétés inconnues et déclarations
mal formées sont refusés. Les SVG sans style gardent leurs sorties JSON
antérieures.

J47 admet sur une primitive prise en charge ou un groupe `<g>` un seul attribut
`transform` contenant exactement un `translate(x)` ou `translate(x,y)`. Le
premier argument est obligatoire; le second, s’il est absent, vaut zéro. Les
arguments sont des nombres ASCII unitless, finis et de valeur absolue
≤1 000 000. Le nom de fonction doit être exactement `translate` en minuscules
ASCII, immédiatement suivi de la parenthèse ouvrante; `Translate` et tout
espace entre le nom et `(` sont refusés. Seuls SP, TAB, CR et LF peuvent
entourer l'appel et la liste
d'arguments à l'intérieur des parenthèses; ce sont les seuls espaces permis
dans cette grammaire. Deux arguments sont séparés par une virgule entourée ou
non de ces espaces, ou par un ou plusieurs de ces espaces XML. Les groupes
imbriqués additionnent leurs décalages et celui de la primitive feuille. La
translation s’applique aux coordonnées de l’espace utilisateur avant le mapping
`viewBox`; les centres et coordonnées changent, tandis que les dimensions et
rayons restent inchangés. Tous les résultats restent finis et bornés à
±1 000 000. Le `transform` de la racine, les listes de fonctions, `rotate()`,
`scale()` avec deux facteurs (non admis avant J49), `matrix()`,
`skewX()`/`skewY()`, les unités et la
propriété CSS `transform` restent refusés. Les budgets et gardes existants
continuent de s’appliquer.

J48 autorise sur une primitive prise en charge ou un groupe `<g>` le même
attribut `transform` contenant, à la place de `translate()`, un seul appel
`scale(s)`. Le nom ASCII minuscule doit être exactement `scale`, suivi
immédiatement de `(`. L'unique argument est un nombre ASCII sans unité, fini,
strictement positif et ≤1 000 000; `scale(0)`, les facteurs négatifs ou hors
plage et `scale(sx,sy)` n'étaient pas admis par le profil J48, avant son
extension en J49. Seuls SP, TAB, CR et LF sont permis autour
de l'appel et de l'argument. Un attribut ne peut contenir qu'un seul appel,
`translate()` ou `scale()`. Le `transform` racine, les listes, les autres
fonctions et la propriété CSS `transform` restent refusés.

Les transformations des ancêtres et de l'élément local se composent dans
l'ordre SVG CTM parent × transform local. La mise à l'échelle cumulée agit donc
aussi sur la translation d'un descendant. Avant le mapping `viewBox`, chaque
coordonnée devient `s*x + tx` et `s*y + ty`; les dimensions, rayons et
`stroke-width` sont multipliés par l'échelle cumulée. Les paints et l'opacité ne
changent pas, et un cercle reste un cercle. Pour les paths, la tolérance
d'aplatissement du viewport est divisée par l'échelle cumulée afin de conserver
l'erreur maximale déclarée de 0,25 unité du viewport. Les facteurs, valeurs
dérivées et bornes de forme restent finis, sans sous-débordement non représenté
ni dépassement de ±1 000 000; les quotas de courbes, segments, points et formes
continuent de s'appliquer. Sans `transform`, les sorties admises avant J48 sont
conservées; l'IR `svg_primitive_spec` ne change pas.

J49 étend le même attribut `transform` sur une primitive ou un groupe avec un
appel unique `scale(sx,sy)`. Les facteurs sont des nombres ASCII sans unité,
finis, strictement positifs et ≤1 000 000. La forme `scale(s)` reste uniforme
avec `sx=sy`; dans la forme à deux facteurs, une virgule ou un ou plusieurs
espaces XML SP, TAB, CR et LF séparent les facteurs. Le nom reste exactement
`scale` en minuscules, suivi immédiatement de `(`. Les listes, facteurs nuls ou
négatifs, unités, autres fonctions, CSS `transform` et `transform` sur la
racine restent refusés; il n'y a qu'un appel par attribut.

Les transformations se composent dans l'ordre CTM parent × transform local.
Les translations descendantes sont donc multipliées par l'échelle cumulée de
chaque axe. Avant le mapping `viewBox`, `x`, `width` et `rx` suivent X avec
`sx`; `y`, `height` et `ry` suivent Y avec `sy`. Les points et chemins sont
transformés par axe; un cercle devient une ellipse si l'échelle cumulée de
l'élément ou celle du `viewBox` est anisotrope. Pour les paths, la tolérance de
flattening est divisée par le facteur maximal cumulé X/Y, en plus du facteur
du `viewBox`, afin de maintenir l'erreur à ≤0,25 unité du viewport. Si l'échelle
cumulée de l'élément ou celle du `viewBox` est anisotrope, tout trait visible
et tout `stroke-width` explicite sont refusés; une opacité effective nulle
rend la peinture invisible pour cette garde. Paints et opacités sont préservés.
Les facteurs, coordonnées, dimensions, rayons et bords calculés doivent rester
finis, positifs quand requis, et dans les bornes du profil; les budgets existants
restent applicables. Les transformations uniformes J48 et translations J47
conservent leurs sorties, et `svg_primitive_spec` ne change pas.
Voir le
[guide SVG ↔ primitives](docs/usage/svg-primitive-bridge.md) et les
[grilles J26](docs/acceptance/milestone26.md),
[J27](docs/acceptance/milestone27.md) et
[J32](docs/acceptance/milestone32.md) et
[J33](docs/acceptance/milestone33.md) et
[J34](docs/acceptance/milestone34.md) et
[J35](docs/acceptance/milestone35.md) et
[J36](docs/acceptance/milestone36.md) et
[J37](docs/acceptance/milestone37.md) et
[J38](docs/acceptance/milestone38.md) et
[J39](docs/acceptance/milestone39.md) et
[J40](docs/acceptance/milestone40.md) et
[J41](docs/acceptance/milestone41.md),
[J42](docs/acceptance/milestone42.md),
[J43](docs/acceptance/milestone43.md),
[J44](docs/acceptance/milestone44.md),
[J46](docs/acceptance/milestone46.md),
[J47](docs/acceptance/milestone47.md) et
[J48](docs/acceptance/milestone48.md) et
[J49](docs/acceptance/milestone49.md); les validations restent
**`DEFERRED_USER`**.

Le plugin facultatif `examples/plugins/pdf_vector_reference/` relie le même
`svg_primitive_spec` à une page PDF 1.7 vectorielle canonique de format
`pdf-1.7-owow-vector-v1`, puis n'accepte en analyse inverse que ses propres
sorties canoniques. Il prolonge le parcours
de scènes 2D et de paths J27 vers un format de page imprimable; il ne lit pas
les PDF arbitraires et ne revendique ni PDF/A, ni PDF/UA, ni conformité
industrielle. Le profil standard-library conserve l'ordre, les géométries et
les couleurs/traits admis, avec des caps explicites; texte, images,
transparence, gradients, rectangles arrondis et documents multipages restent
hors profil. Voir le [guide PDF ↔ primitives](docs/usage/pdf-vector-bridge.md)
et la [grille J28](docs/acceptance/milestone28.md). La revue est statique;
les validations comportementales restent **`DEFERRED_USER`**.

J29 étend ce pont par des labels CP1252/WinAnsi positionnés sur la page PDF,
avec la police Type 1 standard Helvetica. Il utilise un artefact
`pdf_text_annotations` séparé et le format
`pdf-1.7-owow-annotated-vector-v1`; l'analyse inverse restitue scène et labels
uniquement depuis une sortie canonique J29. Le profil J28 reste inchangé. Les
limites, glyphes CP1252 absents, caractères de contrôle ou de formatage invisibles
refusés et pertes sont décrits dans le
[guide PDF ↔ primitives](docs/usage/pdf-vector-bridge.md) et la
[grille J29](docs/acceptance/milestone29.md). La revue est statique; les
validations comportementales et visuelles restent **`DEFERRED_USER`**.

J30 ajoute un profil PDF 1.7 multipage distinct,
`pdf-1.7-owow-multipage-vector-v1`, pour des dossiers ordonnés de 2 à 32 pages
vectorielles et annotées. Chaque page combine la scène J28 et les annotations
J29; toutes partagent les mêmes dimensions. Le format JSON
`pdf-vector-document-v1` conserve l'ordre des pages, dessine les formes puis
leurs labels et borne les ressources globales du document. Le lecteur inverse
ne reconnaît que les PDF canoniques produits par ce profil. Les profils et
octets J28/J29 restent inchangés. Les limites et exclusions sont dans le
[guide PDF ↔ primitives](docs/usage/pdf-vector-bridge.md); la revue est statique
et les validations comportementales restent **`DEFERRED_USER`**.

J31 ajoute un profil de rapport distinct, `pdf-1.7-owow-report-v1`, avec un
IR `pdf_report_spec` (`pdf-report-v1`) destiné aux tableaux du Tech Pack :
nomenclature et matériaux, tailles ou paramètres de fabrication, et contrôle
qualité. Chaque dossier ordonné contient de 2 à 32 pages; une page combine
la scène J28, les annotations J29 et des tables à grille fixe. Les colonnes,
lignes et alignements sont fournis explicitement; chaque cellule tient sur une
ligne CP1252, mesurée avec les polices Type 1 Courier/Courier-Bold standard.
La ligne de base est positionnée à `(h − 0,786 × s)/2 + 0,629 × s` depuis
le haut de la ligne, où `h` est sa hauteur et `s` la taille de police.
Le profil borne les tables et leurs textes, rejette les débordements et ne
répartit pas une table entre les pages. J28–J30 et leurs octets restent
inchangés; le lecteur inverse reconnaît seulement les PDF canoniques de ce
nouveau profil. Il ne fournit ni paragraphes à flux, ni retour à la ligne
automatique, ni PDF arbitraire ou balisé. Voir le
[guide PDF ↔ primitives](docs/usage/pdf-vector-bridge.md) et la
[grille J31](docs/acceptance/milestone31.md). La revue est statique et les
validations comportementales restent **`DEFERRED_USER`**.

L'extracteur vidéo J16, facultatif et livré dans le plugin FFmpeg, transforme
une fenêtre MP4 explicite de cinq secondes en exactement 120 PNG ordonnés à
24 fps. Le paramètre entier `window_start_ms` (0–295 000 inclus) choisit son
début; l'opération refuse la fenêtre si elle dépasse la durée mesurée du
conteneur ou du flux vidéo. Le lot `frames` est
compatible avec les opérations vidéo J9/J13. Il ne conserve ni les images hors
fenêtre, ni leur chronologie source exacte, ni le son, ni le bitstream MP4; ce
n'est pas un inverse de la vidéo. Voir le
[guide d'extraction des frames vidéo](docs/usage/video-frame-extraction.md);
toutes les validations fonctionnelles restent **`DEFERRED_USER`**.

## Démarrer

Les principes de conception et la hiérarchie des exigences sont résumés dans
la [culture du projet](CULTURE.md); le
[cahier des charges](CAHIER_DES_CHARGES.md) reste la source autoritaire. Les
comparaisons externes documentées dans le
[registre des benchmarks](BENCHMARKS.md) sont conceptuelles et ne signifient
pas qu’OWOW adopte ces outils ou formats.

Les commandes de checkout, d'installation prévue, d'initialisation d'un
projet et leurs limites sont décrites dans
[Installation et premier projet](docs/usage/installation.md). Le parcours
opérateur est détaillé dans [Utiliser OWOW](docs/usage/operator.md); les
priorités lexicographiques de sélection des routes sont décrites dans
[Lire un plan de transformations](docs/usage/graph-planning.md). Les capacités
natives et plugins sont inventoriés dans
[Inspecter les adaptateurs](docs/usage/adapters.md). Le prévol et l'archivage
d'un travail multimédia distant sont décrits dans le
[runbook multimédia distant](docs/usage/remote-media-workflow.md); ce plan
n'autorise pas de lancement à lui seul. La
[fiche de prévol financier du compte](docs/templates/remote-media-account-preflight.md)
est à remplir avant chaque lancement avec le runbook. `cost_plan.hard_cap_usd`
et `remote-plan budget-guard` sont des contrôles locaux propres au job : ils ne
consultent pas le compte et ne constituent ni un plafond de compte ni un
plafond imposé par Vast.ai. Une estimation du job inférieure ou égale à 5,00 USD
ne garantit donc pas que la dépense totale du compte respecte ce montant. Tant
que 5,00 USD reste le plafond absolu approuvé, si un plafond fournisseur
applicable et vérifiable n'est pas établi ou si l'exposition des ressources et
charges partagées n'est pas bornée, le gate reste fermé et aucune instance ne
doit être créée. Accepter l'incertitude ou le risque ne relève pas le plafond. Seule une
instruction budgétaire ultérieure explicite de l'utilisateur, avec nouveau
montant et date/contexte consignés, peut modifier l'approbation; mettre alors
le plan à jour et refaire les vérifications avant tout lancement.

L'import local `remote-plan archive-stage` valide aussi la structure JSON
Schema 2020-12 du manifeste existant avant un retour idempotent, puis celle du
manifeste fusionné avant sa publication atomique. Ces contrôles complètent les
invariants plan/stage et filesystem : un schéma valide ou un hash local ne
prouve ni la signature, ni l'auteur, ni l'origine distante des fichiers. Si le
validateur local est indisponible ou rejette un manifeste, l'archive échoue
fermée avec un message générique; les détails internes ne sont pas exposés.
Voir la [section manifeste du runbook](docs/usage/remote-media-workflow.md#format-du-manifeste-darchive-j130).

`remote-plan validate-transfer-inventory --inventory FILE` contrôle uniquement
la forme du document `schema_version=1.0.0` historique ou `1.1.0` avec le
schéma local correspondant; la commande
requiert l'extra optionnel `remote-preflight`, sans dépendance de noyau. Elle
n'ouvre ni ne hache les chemins d'artefacts/checkpoints inscrits dans la fiche
et ne modifie aucun fichier. Le rapport sépare `schema_valid` (`true`/`false`/
`null` si l'évaluation est impossible) de `inventory_valid` (schéma, unicités
handler et appartenance des méthodes choisies non nulles), `budget_readiness=not_evaluated`,
`remote_verification=not_evaluated` et `launch_authorized=false`; seul
`inventory_valid=true` rend le code 0. Aucun de ces états ne prouve un budget,
un transfert distant ou l'authenticité, et aucune autorisation de lancement
n'est donnée. `chosen_method` peut rester `null`; si renseigné, il doit figurer
dans `candidate_methods`. La commande ne juge pas les seuils conseillés
(`<1 GB` via proxy, gros ingress SSH), l'optimalité d'une méthode, son support
par l'offre ou son coût. Un choix non nul hors de ses candidates est signalé
par `chosen_method_not_candidate`; l'erreur reste générique sans contenu brut
ni chemin fourni. Voir le
[guide opérateur](docs/usage/operator.md) pour les caps et la distinction avec
les autres étapes de prévol.

La commande facultative
`remote-plan reconcile-transfer-inventory --inventory FILE --plan FILE`
valide les deux documents avec leurs schémas locaux versionnés puis rapproche
les déclarations de l'inventaire soumis avec les identifiants et volumes du
plan. Elle n'altère pas la validation structurelle de
`validate-transfer-inventory`. Une erreur de lecture, de limite ou de schéma
échoue fermé; les IDs et chemins ne sont pas recopiés dans le rapport filtré.

```sh
PROJECT=./workspace/mon-projet
TRANSFER_INVENTORY="$PROJECT/remote-media-transfer-inventory.json"
PLAN="$PROJECT/remote-media-job-plan.json"
owow --project "$PROJECT" remote-plan reconcile-transfer-inventory \
  --inventory "$TRANSFER_INVENTORY" --plan "$PLAN"
```

Elle distingue le statut de concordance du `plan_id` et des comparaisons de
quote (`selected_offer_snapshot.quote_id` contre `provider_offer.quote_id` et
`cost_plan.provider_quote_id`). Des valeurs présentes qui diffèrent produisent
un mismatch; une valeur explicitement nulle ou impossible à évaluer après
validation du schéma reste `not_evaluated`, jamais zéro. L'omission d'une
propriété requise rend le document `schema_invalid` avant les statuts de ligne.

Le rapport filtré, en texte ou JSON, expose `inventory_schema_valid`,
`plan_schema_valid`, `plan_id_status`, `provider_offer_quote_status`,
`cost_plan_provider_quote_status`, `transfer_item_quote_bindings` (v1.1),
`provider_id_binding_status` et `offer_id_binding_status` (v1.1),
`plan_hard_cap_vs_inventory_cap_status` (v1.1),
`storage_rate_binding_status`, `storage_allocation_binding_status`,
`storage_gb_hours_binding_status` et `storage_estimated_cost_binding_status`
(v1.1), `provider_offer_compute_rate_binding_status` (v1.1),
`ingress_volume_status`,
`egress_volume_status`, `reconciliation_scope=submitted_rows_only`,
`budget_readiness=not_evaluated`, `launch_authorized=false`, `status=validated`
ou `blocked` et un code `validation_code` générique. `validated` ne signifie
que les deux documents ont été lus/validés et qu'un rapport a été généré; il
retourne le code `0`, même si un statut de champ indique mismatch,
`not_covered` ou `not_evaluated`. `blocked` couvre les erreurs d'entrée,
schéma, limites ou calcul et retourne le code `2`. Le code `0` ne prouve ni
concordance, ni readiness. Les statuts d'identité/devis
sont `matched`/`mismatch`/`not_evaluated`; les statuts de volume sont
`covered`/`not_covered`/`not_evaluated`. Un volume ne peut être `covered` ou
`not_covered` que si les cinq liens globaux sont tous `matched` :
`plan_id_status`, `provider_offer_quote_status`,
`cost_plan_provider_quote_status`, `provider_id_binding_status` et
`offer_id_binding_status`; chaque ligne soumise de cette direction doit aussi
avoir un binding quote `matched`.

En v1.1 seulement, `transfer_item_quote_bindings` donne par ligne
`item_index` (1-based), `direction` et `offer_quote_binding_status`. Il compare
`transfer_items[*].offer_quote_id` à `selected_offer_snapshot.quote_id` sans
recopier ces IDs. Deux valeurs présentes égales sont `matched`, différentes
`mismatch`; une valeur explicitement `null` est `not_evaluated`. Une propriété
requise omise ou mal typée rend l'inventaire `schema_invalid` avant les statuts
par ligne. La liste décrit le lien ligne/snapshot indépendamment des liens au
plan; si un lien global ne correspond pas, les statuts par ligne restent
rapportés mais les deux directions restent `not_evaluated`. La v1.0 conserve
strictement la forme historique, sans cette liste.

Le plan est limité à 8 MiB, profondeur 32, 100 000 nœuds et 8 MiB de texte
UTF-8 cumulé. L'inventaire conserve les caps J176 : 1 MiB, profondeur 32,
100 000 nœuds et 1 MiB de texte cumulé, avec ses autres limites par chaîne,
objet et tableau.

Pour une fiche v1.1, l'ingress soumis est la somme des
`ingress_wire_bytes_estimated` plus `cost_plan.volumes.model_download_bytes`
une seule fois; elle est comparée à `cost_plan.volumes.ingress_tb × 10^12`.
Le sous-total de téléchargement des modèles est distinct des lignes soumises,
mais déjà compris dans le volume ingress déclaré par le plan. L'egress soumis
est comparé à `cost_plan.volumes.egress_tb × 10^12` à partir de
`egress_wire_bytes_estimated`. Le calcul utilise un décimal exact et renvoie
`covered`, `not_covered` ou `not_evaluated`; aucun champ nécessaire manquant
ou nul n'est traité comme zéro. En v1.0, `byte_count` reste non qualifié et
n'alimente aucun contrôle de volume; les deux statuts de volume restent
`not_evaluated`. Le validateur ne prouve pas que le téléchargement modèle
n'est pas aussi inclus dans les lignes soumises; il rapporte seulement
l'addition définie, sans garantie de non-recouvrement. Si l'un des cinq liens
globaux (`plan_id_status`, `provider_offer_quote_status`,
`cost_plan_provider_quote_status`, `provider_id_binding_status`,
`offer_id_binding_status`) n'est pas `matched`, les deux directions restent
`not_evaluated`. Si une ligne quote n'est pas `matched`, seules les données de
sa direction sont non évaluées; l'autre direction peut être évaluée si ses
propres conditions sont réunies. Une direction sans ligne reste
`not_evaluated`, même si `model_download_bytes` existe.

En J179, le même rapport ajoute `ingress_wire_bytes_delta` et
`egress_wire_bytes_delta`, chacun avec son champ `*_status`. En v1.1, le delta
signé exact d'une direction est la somme `wire_bytes_observed` moins la somme
`wire_bytes_estimated` des lignes soumises. Il n'est calculé que si les cinq
liaisons globales `plan_id_status`, `provider_offer_quote_status`,
`cost_plan_provider_quote_status`, `provider_id_binding_status` et
`offer_id_binding_status` sont toutes `matched`, que chaque ligne soumise de la
direction a un binding quote `matched`, et si chaque total requis de la
direction est présent; sinon le delta est `null` et son statut
`not_evaluated`. `null` reste inconnu et ne vaut jamais zéro. Un delta positif
est `observed_above_estimate`, nul `matched`, et négatif
`observed_below_estimate`. En v1.0, `byte_count` reste non qualifié et produit
`null`/`not_evaluated`. `wire_bytes_observed` est une déclaration locale de
l'utilisateur, pas une télémétrie. Cette comparaison porte sur
`submitted_rows_only`; elle ne prouve ni trafic réseau réel, prix, readiness,
exhaustivité ou facture. Le delta et le volume gardent leurs propres calculs,
mais partagent le gate des cinq liaisons globales et des quotes de chaque
ligne de la direction.

Ce rapprochement couvre uniquement les lignes effectivement soumises; il ne
prouve pas l'exhaustivité, un volume réel ou facturé, la disponibilité ou les
tarifs d'une offre. Il ne lit aucun chemin d'artefact, ne mesure aucun débit,
ne calcule aucun prix et ne valide aucune readiness budgétaire. Le rapport
garde `budget_readiness=not_evaluated` et `launch_authorized=false`. Il ne
remplace pas `remote-plan preflight` et n'autorise aucun lancement.

Les champs décimaux du plan conservent les limites de `costing` : coefficient
d'au plus 256 chiffres, `abs(exponent) <= 1000` et `abs(adjusted) <= 1000`.
Un dépassement échoue fermé avec `status=blocked`,
`validation_code=numeric_out_of_bounds` et code `2`, sans exposer de valeur
brute.

En 1.1.0, une ligne est unique par `(stage_id, artifact_id, direction)` et
représente tous les essais de ce transfert logique. `payload_bytes` est la
taille du contenu utile; `wire_bytes_estimated` et `wire_bytes_observed` sont
des totaux distincts qui couvrent toutes les tentatives, y compris les octets
partiels, retries et reprises. Ces compteurs d'essais restent explicatifs et
ne doivent pas être ajoutés aux totaux wire. `null` signifie valeur inconnue.
Le `byte_count` de la version 1.0.0 reste legacy/non qualifié : aucune
conversion implicite ni inclusion dans les sommes 1.1.0 n'est faite.

Le rapport marque l'interprétation avec `byte_totals_basis=declared_v1_1` ou
`legacy_unqualified_v1_0`, puis ajoute `ingress_payload_bytes`,
`ingress_wire_bytes_estimated`, `ingress_wire_bytes_observed` et leurs
équivalents `egress_*`. Une somme est
`null` si sa direction n'a aucune ligne ou si une valeur correspondante
manque; sinon elle est calculée par addition entière
exacte et doit rester dans la borne signée 64 bits, faute de quoi l'opération
échoue fermé. Ce sont des sommes de valeurs déclarées, pas une mesure de
réseau, une facture, une preuve d'exhaustivité ou une readiness budgétaire.
Pour comparer au plan, `model_download_bytes` est un sous-total déjà compris
dans `ingress_bytes` : ne l'ajoute pas une seconde fois aux sommes ingress.
Voir le [runbook de workflow distant](docs/usage/remote-media-workflow.md#séparer-les-octets-de-payload-et-les-octets-wire-j177).

### Contrôler la cohérence des taux déclarés (J184)

Pour un inventaire `schema_version=1.1.0`,
`reconcile-transfer-inventory` ajoute deux statuts globaux :
`provider_offer_ingress_rate_binding_status` et
`provider_offer_egress_rate_binding_status`. Chacun compare le taux de
`selected_offer_snapshot.rates_usd` à celui de la direction correspondante dans
`provider_offer.rates`. Le rapport ajoute aussi `transfer_item_rate_bindings` :
une entrée par ligne soumise contient uniquement `item_index` (1-based),
`direction` et `applicable_rate_binding_status`, qui compare
`applicable_rate_usd_per_tb` au taux snapshot de cette direction.

Les statuts sont `matched`, `mismatch` ou `not_evaluated`. Les taux sont
comparés exactement en `Decimal`/entiers, sans flottant; zéro est une valeur
valide. Une valeur explicitement `null` donne `not_evaluated`. Une propriété
requise omise ou mal typée bloque d'abord la validation (`schema_invalid`),
sans statuts de binding. Les rapports texte et JSON ne révèlent aucun taux,
identifiant ou chemin. La forme du rapport v1.0 reste strictement historique et
n'inclut aucun de ces champs.

Ces bindings sont des contrôles d'intégrité des déclarations locales. Un
mismatch reste indicatif : il ne bloque ni ne modifie les statuts de volume ou
de delta J183, le statut global, ni aucun calcul de prix, readiness ou
autorisation; `launch_authorized=false` reste inchangé. Le calcul du plan de
coût et du `budget-guard` continue d'utiliser `provider_offer.rates`. Les
bindings ne sont ni une facture ni une preuve que l'offre ou ses taux sont
actuels ou disponibles. Voir aussi les détails dans le [guide opérateur](docs/usage/operator.md), le
[runbook distant](docs/usage/remote-media-workflow.md) et la
[grille J184](docs/acceptance/milestone184.md).

### Vérifier l'identité déclarée du fournisseur et de l'offre (J185)

Pour un inventaire `schema_version=1.1.0`, le rapport ajoute
`provider_id_binding_status` et `offer_id_binding_status`. Ils comparent
`selected_offer_snapshot.provider_id` à `provider_offer.provider_id` et
`selected_offer_snapshot.offer_id` à `provider_offer.offer_id`. Les statuts
sont `matched`, `mismatch` ou `not_evaluated`; aucun identifiant brut n'est
recopié dans les sorties filtrées texte/JSON. `provider_id` est requis et
non-null dans le schéma v1.1; seul `offer_id` est nullable et, s'il est
explicitement `null`, son statut est `not_evaluated`. Une propriété requise
absente ou mal typée bloque le document au niveau du schéma.

Ces liens ajoutent deux conditions au gate global des volumes et deltas,
après les liens du `plan_id` et des quotes : les cinq statuts
`plan_id_status`, `provider_offer_quote_status`,
`cost_plan_provider_quote_status`, `provider_id_binding_status` et
`offer_id_binding_status` doivent être `matched`. Sinon les deux directions
restent `null`/`not_evaluated`. Les bindings de taux J184 restent rapportés et
indépendants de ce gate; les quotes par ligne J183 restent rapportées et
continuent de ne bloquer que leur direction. Un mismatch reste local à un
champ et `status=validated` signifie seulement qu'un rapport a été produit;
`launch_authorized=false` demeure.

J185 ne modifie que le rapport v1.1; la forme historique v1.0 reste
strictement inchangée. Les statuts comparent des déclarations locales et ne
vérifient ni fournisseur ou offre en direct, ni fraîcheur/disponibilité,
prix, readiness ou autorisation.

### Vérifier les vitesses déclarées du plan (J186)

Pour un inventaire `schema_version=1.1.0`,
`reconcile-transfer-inventory` ajoute
`selected_host_ingress_speed_binding_status` et
`selected_host_egress_speed_binding_status`. Ils comparent respectivement
`selected_offer_snapshot.declared_speed_mbps.ingress/egress` aux champs
directionnels `resources.selected_host.ingress_mbps/egress_mbps` du plan. Les
comparaisons numériques sont exactes (`Decimal`/entiers), sans flottant; les
sorties filtrées ne révèlent aucune vitesse. Chaque statut vaut `matched`,
`mismatch` ou `not_evaluated`. Une valeur explicitement `null` donne
`not_evaluated`; une propriété requise absente ou mal typée bloque le document
au niveau du schéma.

Ces bindings J186 sont informatifs : ils ne rejoignent pas le gate des volumes
et deltas J183/J185, ne changent pas les calculs de coût/readiness ou
d'autorisation et ne modifient pas les estimations de durée J180–J182. Ils
vérifient uniquement la cohérence entre deux déclarations locales. Un débit
déclaré ne mesure pas le trafic réel et ne garantit ni débit soutenu ni durée.
Le rapport historique v1.0 reste strictement inchangé; ces statuts sont
présents uniquement en v1.1.

### Comparer les timestamps déclarés du devis (J187)

Pour un inventaire `schema_version=1.1.0`,
`reconcile-transfer-inventory` ajoute `quote_quoted_at_binding_status`,
`quote_revalidated_at_binding_status` et `quote_valid_until_binding_status`.
Ils comparent les trois champs UTC du snapshot — `quoted_at_utc`,
`revalidated_at_utc`, `valid_until_utc` — aux champs correspondants
`quoted_at`, `revalidated_at`, `valid_until` de `provider_offer` dans le plan.
Les valeurs sont normalisées en instants UTC; des timestamps avec des offsets
ou écritures différentes qui représentent le même instant sont `matched`.

Chaque statut vaut `matched`, `mismatch` ou `not_evaluated`. Une valeur
explicitement `null`, ou une chaîne que le comparateur ne peut pas interpréter
après validation du schéma, donne `not_evaluated`. RFC3339 `-00:00` indique
que l'heure UTC est connue mais que le décalage local est inconnu; son instant
est normalisé à UTC+00:00 et peut donc correspondre à la même heure écrite avec
`Z` ou `+00:00`. Une propriété requise absente ou d'un type invalide bloque
l'entrée au niveau du schéma. Les sorties filtrées exposent seulement ces
statuts, jamais les dates.

J187 est informatif : ces comparaisons ne rejoignent pas le gate des volumes
ou deltas et n'évaluent ni fraîcheur, ni validité actuelle, ni disponibilité
du devis. Elles ne consultent aucune offre live. Le rapport v1.0 conserve
strictement sa forme historique; ces champs ne sont présents qu'en v1.1.

### Comparer les plafonds déclarés (J188)

Pour un inventaire `schema_version=1.1.0`,
`reconcile-transfer-inventory` ajoute uniquement
`plan_hard_cap_vs_inventory_cap_status`. Il compare exactement le plafond
`cost_plan.hard_cap_usd` du plan au `cumulative_hard_cap_usd` de l'inventaire :
`within_cap` signifie plan inférieur ou égal au plafond inventaire,
`exceeds_cap` signifie plan supérieur, et `not_evaluated` signifie que le
plafond du plan est explicitement `null` ou n'est pas évaluable. Aucune valeur
de plafond n'est recopiée dans le rapport filtré. Une propriété requise absente
ou d'un type invalide bloque l'entrée comme `schema_invalid` avant les statuts.

Ce statut est informatif : il ne calcule ni coût, ni dépense cumulée,
readiness ou autorisation; il ne gate pas les contrôles de volume ou de delta.
`within_cap` ne prouve pas que le budget réel est suffisant, que le devis est
valide ou que l'offre est disponible en direct. Le rapport v1.0 garde
strictement sa forme historique; ce champ n'existe qu'en v1.1.

### Rapprocher les déclarations de stockage (J189)

Pour un inventaire `schema_version=1.1.0`, `reconcile-transfer-inventory`
ajoute quatre statuts filtrés : `storage_rate_binding_status` compare
`selected_offer_snapshot.rates_usd.storage_usd_per_gb_hour` à
`provider_offer.rates.storage_usd_per_gb_hour`;
`storage_allocation_binding_status` compare
`storage_window.allocation_gb` à `cost_plan.storage.allocation_gb`;
`storage_gb_hours_binding_status` compare
`storage_window.estimated_gb_hours` à `cost_plan.storage.gb_hours`; et
`storage_estimated_cost_binding_status` compare
`storage_window.estimated_storage_usd` à
`cost_plan.line_items_usd.storage`. Chaque statut vaut `matched`, `mismatch`
ou `not_evaluated`, selon une égalité numérique exacte (`Decimal`/entiers).
Une valeur `null` ou non évaluable après validation reste `not_evaluated`;
l'absence d'une propriété requise ou un type invalide bloque l'entrée comme
`schema_invalid`. Le rapport ne révèle aucun montant ni taux brut.

Ces statuts sont informatifs : ils ne calculent pas de coût, facture, dépense
cumulée, readiness ou autorisation et ne modifient pas les gates de volume ou
de delta. Les timestamps revalidés J187 restent des déclarations d'horodatage;
ils ne remplacent ni ne mettent à jour ces estimations numériques. Aucun
fournisseur n'est interrogé; ces comparaisons ne prouvent ni le prix ou
l'allocation réellement facturés, ni la suffisance du budget. Le rapport v1.0
conserve strictement sa forme historique; ces champs ne sont présents qu'en
v1.1.

### Rapprocher le tarif compute déclaré (J190)

Pour un inventaire `schema_version=1.1.0`, `reconcile-transfer-inventory`
ajoute `provider_offer_compute_rate_binding_status`. Il compare exactement
`selected_offer_snapshot.rates_usd.compute_instance_usd_per_hour` à
`provider_offer.rates.compute_instance_usd_per_hour` avec les nombres
`Decimal`/entiers. Le rapport filtré ne contient que `matched`, `mismatch` ou
`not_evaluated`; une valeur explicitement `null` ou non évaluable après le
schéma donne `not_evaluated`. Une propriété requise absente ou d'un type
invalide bloque l'entrée au niveau du schéma (`schema_invalid`). Aucun tarif
brut n'est exposé.

Ce statut est informatif : il ne modifie ni le poste de coût compute, ni les
totaux ou le budget du plan, et ne rejoint aucun gate de volume/delta ou
d'autorisation. Il ne prouve ni l'offre live ni la dépense réellement facturée.
Le rapport historique v1.0 conserve strictement sa forme; le champ n'est
présent qu'en v1.1.

## Estimer les durées directionnelles et copier l'inventaire (J180/J181/J182)

La commande locale `remote-plan estimate-transfer-times --inventory FILE
[--report FILE | --output-inventory FILE]` calcule, pour chaque ligne 1.1, des
secondes idéales et des secondes avec marge à partir de `wire_bytes_estimated`
et du débit déclaré dans `declared_direction_speed_mbps`. `--report` et
`--output-inventory` sont mutuellement exclusifs. Le premier conserve le mode
rapport seul; le second demande une nouvelle copie JSON complète de
l'inventaire v1.1. Elle applique exactement
`ceil(bytes × 8 / (Mbps × 10^6))`; avec une marge `m`, elle calcule
`ceil(bytes × 8 × (100 + m) / (Mbps × 10^6 × 100))`. La marge précède donc
l'unique arrondi supérieur. Le débit observé n'est jamais substitué au débit
déclaré. Les secondes sont des entiers nullable avec état
`estimated`/`not_evaluated`; les lignes sont désignées par index 1-based et
direction, sans ID ni chemin. Une entrée de calcul explicitement `null` reste
inconnue et produit `null`/`not_evaluated`; zéro octet donne 0 seconde et une
marge de 0 % est valide. Une propriété requise omise rend le schéma invalide
(`schema_invalid`/`blocked`). En copie
v1.1, seuls `transfer_items[*].estimate.ideal_seconds` et
`transfer_items[*].estimate.estimated_seconds_with_margin` sont modifiés; les
autres valeurs, champs et l'ordre des propriétés et des tableaux sont préservés
(les espaces JSON peuvent être normalisés). Si `wire_bytes_estimated` ou le
débit déclaré vaut explicitement `null`, les deux champs dérivés copiés sont
`null`; si `margin_percent` vaut `null`, seul `estimated_seconds_with_margin`
est `null` et l'idéal reste calculable lorsque ses autres entrées sont
présentes. Le rapport associe à ces valeurs `not_evaluated`. Les valeurs
source des champs dérivés `ideal_seconds` et
`estimated_seconds_with_margin` sont recalculées et remplacées, même si elles
sont `null`.
Le schéma v1.1 conserve la forme `number|null` et admet les valeurs
fractionnaires historiques; la copie J181 ne matérialise que des secondes
entières plafonnées à `1_000_000_000`, sans changement du schéma v1.1 ni bump
de version.
La version 1.0 reste en mode rapport seul; `--output-inventory` y est refusé
et `byte_count` n'est jamais utilisé.

En v1.1, le schéma requiert la présence de `wire_bytes_estimated`,
`declared_direction_speed_mbps`, de l'objet `estimate` et de tous ses membres
requis. Une propriété exigée omise rend l'entrée `schema_invalid`/`blocked` et
empêche toute copie enrichie. Les valeurs d'entrée explicitement `null` sont
admises et rendent seulement les durées dérivées qu'elles empêchent de calculer
`null`/`not_evaluated`.

Pour les lignes d'un inventaire v1.1 seulement, J182 expose aussi deux états de
binding sans révéler les valeurs :
`offer_quote_binding_status` indique si `offer_quote_id` correspond au
`selected_offer_snapshot.quote_id`, et `direction_speed_binding_status` si le
débit déclaré correspond au `declared_speed_mbps` du snapshot pour la direction
de la ligne. Les états sont `matched`, `mismatch` ou `not_evaluated`. Les IDs
sont comparés sans être recopiés; les nombres sont comparés exactement en
`Decimal`/entiers, sans flottant. Une valeur nécessaire explicitement `null`
ou non évaluable après validation de schéma donne `not_evaluated`; deux valeurs
disponibles mais différentes donnent `mismatch`. Une propriété requise omise
bloque le schéma avant tout statut par ligne.

L'estimation d'une ligne n'est calculée que lorsque ses deux bindings sont
`matched`. Sinon les durées restent `null`/`not_evaluated`; si une copie
`--output-inventory` est demandée, ses anciens champs dérivés pour cette ligne
sont effacés à `null`. Un mismatch reste local à la ligne et ne bloque pas la
production du rapport. La sortie v1.0/report-only conserve exactement sa forme
historique et n'ajoute pas ces états. `status=validated` ne certifie que la
production du rapport, et `launch_authorized` demeure `false`.

La source demeure immuable. L'inventaire complet est validé, le calcul borné et
la sérialisation terminée avant une publication sans écrasement; un échec de
schéma, une durée supérieure à `1_000_000_000` (`duration_out_of_bounds`) ou
une collision ne crée aucune copie d'inventaire. En mode rapport seul, un
`--report FILE` demandé et libre est écrit avant stdout; un résultat bloqué
reste disponible dans ce fichier et comme rapport J180 filtré sur stdout. Une
collision sur `--report` renvoie une erreur générique sur stderr et interrompt
le rapport avant stdout; le fichier existant reste intact. Quand un rapport est
produit, stdout n'expose aucun ID ni chemin; la copie complète n'est écrite
qu'à la destination demandée. `status=validated` ne signifie qu'un rapport
généré, garde `launch_authorized=false` et n'autorise aucun lancement. Les
bindings de J182 vérifient seulement la cohérence interne entre les lignes et
le snapshot sélectionné; ils ne prouvent ni sa fraîcheur, ni une offre live, ni
le débit réel, le prix ou la readiness. Cette estimation n'est ni une mesure de
débit ni une garantie de durée; la validation comportementale reste
**`DEFERRED_USER`**. Voir le [guide opérateur](docs/usage/operator.md) et le
[runbook distant](docs/usage/remote-media-workflow.md). Les critères
documentaires en attente sont dans la [grille J181](docs/acceptance/milestone181.md)
et la [grille J182](docs/acceptance/milestone182.md).

La commande locale
[`remote-plan budget-guard`](docs/usage/operator.md#évaluer-la-garde-budgétaire-locale)
évalue un snapshot J54 et valide localement le snapshot et le rapport contre
leurs schémas embarqués Draft 2020-12. Elle requiert l'extra optionnel existant
`remote-preflight` (`python -m pip install '.[remote-preflight]'` depuis le
checkout), sans resolver réseau; elle ne contacte ni Vast.ai ni aucun service.
Son `continue` n'autorise pas un lancement et ne garantit pas le plafond.
Le prévol `remote-plan preflight` rend aussi son statut dans le code shell :
`0` uniquement pour `ready_for_operator_review`, `1` pour un blocker sémantique
à corriger, `2` pour une erreur d'argument, d'entrée JSON/schéma ou de
validation locale. Son rapport filtré reste disponible pour une invocation
valide; aucune erreur brute n'est exposée. `guard-snapshot` garde `0` pour la
création du fichier et `2` pour une erreur; `budget-guard` conserve ses codes
de recommandation. Les détails et le plafond du test média à 5,00 USD tout
compris sont dans les guides opérateur et distant.
Pour ce prévol, toute tâche de `local_preparation` restée `planned` produit le
blocker actionnable `local_preparation_incomplete`; chaque tâche doit être
attestée `ready` par l'opérateur, tandis qu'une liste vide est acceptable.
Cette attestation ne vérifie pas les fichiers ni l'environnement de l'hôte.
Pour un plan `draft` ou `blocked` conforme au schéma, `planned` donne le code
`1`; un document `preflight_ready` avec une telle tâche échoue à la validation
du schéma et donne le code `2`.

Le prévol exige au moins un artefact `role="deliverable"` et un stage
producteur pour chacun; le stage doit le nommer dans `output_artifact_ids`.
Sinon les blockers actionnables sont `deliverable_artifact_missing` ou
`deliverable_artifact_not_generated`.

Avec `schema_version=1.3.0`, chaque objet de
`deliverable_acceptance_criteria` porte un `criterion_id` stable et une
`description`; chaque artefact livrable indique les critères qu'il satisfait
via `satisfies_criterion_ids`. Le lien est plusieurs-à-plusieurs : chaque
critère doit être lié à au moins un artefact `deliverable` unique et généré, et
chaque artefact `deliverable` doit être lié à au moins un critère. Le contrôle
est inclus dans le check `deliverables`, sans nouveau check ID. La liste de
critères vide donne `deliverable_criteria_missing`; un critère sans artefact
donne `deliverable_criteria_uncovered`; un livrable non lié donne
`deliverable_artifact_unmapped`; une référence inconnue ou portée par un
artefact qui n'est pas `deliverable` donne
`deliverable_criterion_reference_invalid`; des `criterion_id` dupliqués donnent
`deliverable_criterion_id_ambiguous`. Ces blockers sont actionnables (code
shell `1`). Les références de producteur, d'artefact et d'archive restent des
contrôles distincts.

Les plans `1.1.0` et `1.2.0` restent lisibles avec leurs critères textuels
historiques, mais le prévol les bloque avec
`deliverable_criteria_migration_required` (code `1`) jusqu'à leur migration
manuelle en `1.3.0`; ils ne peuvent donc pas contourner le lien critère-livrable.
Les drafts `1.3.0` incomplets peuvent rester valides selon le schéma mais sont
bloqués au prévol. Ces liens sont des déclarations : le prévol ne lit pas les
fichiers et ne juge pas si leur contenu satisfait réellement la description.
Chaque description 1.3.0 doit contenir au moins un caractère non blanc; une
valeur vide ou uniquement blanche est une erreur de schéma/code `2`, sans
trim du texte ni nouveau blocker. Les espaces périphériques des textes valides
sont préservés. Une liste de critères vide reste valide au schéma et produit le
blocker existant `deliverable_criteria_missing` (code `1`). Les anciennes
formes texte 1.1.0/1.2.0 restent lisibles, mais demeurent bloquées par la
migration requise. Aucun nouveau check ID ni dépendance n'est ajouté.
Voir le [runbook multimédia distant](docs/usage/remote-media-workflow.md#relier-les-critères-aux-livrables).

Le `job_brief` reste obligatoire et non vide dans toutes les versions; une
chaîne vide est déjà refusée par la contrainte globale `minLength`. Pour
`schema_version=1.3.0`, il doit aussi contenir un caractère non blanc; un brief
composé uniquement d'espaces échoue à la validation du schéma avec le code `2`,
sans blocker supplémentaire. Le schéma ne rogne ni ne normalise le brief; les
plans `1.1.0` et `1.2.0` gardent leur validation historique. Le template `1.3.0`
fournit déjà un brief valide.

En `schema_version=1.3.0`, chacun des champs requis d'un artefact — `role`,
`kind`, `media_type` et `format` — doit contenir au moins un caractère non
blanc (`pattern: "\\S"`). Une chaîne vide reste déjà refusée par
`minLength`; une valeur composée uniquement d'espaces échoue à la validation du
schéma et retourne le code `2`, sans nouveau blocker ni check ID. Les valeurs
personnalisées restent ouvertes, y compris les rôles et formats futurs. Un
caractère non blanc de toute langue convient, et les espaces périphériques sont
préservés sans trim ni normalisation. Les schémas 1.1.0 et 1.2.0 gardent leurs
règles historiques. `artifacts: []` reste valide dans un draft selon le schéma,
même si les contrôles métier existants peuvent ensuite bloquer le prévol.

En `schema_version=1.3.0`, les descriptions de `local_preparation[]` et les
raisons de `stages[].checkpoints[]` doivent elles aussi contenir un caractère
non blanc (`pattern: "\\S"`). Le texte de
`stages[].prompts[].text` doit être non vide (`minLength: 1`) et non blanc.
Une valeur vide de prompt ou composée uniquement d'espaces dans l'un de ces
champs échoue à la validation du schéma avec le code `2`. Les valeurs sont
conservées telles quelles, sans trim : les espaces périphériques restent
présents lorsque le texte contient aussi un caractère non blanc. Les listes
`local_preparation`, `checkpoints` et `prompts` peuvent rester vides selon le
schéma; les règles métier existantes de préparation et de checkpoint restent
distinctes. Ces contraintes ne modifient pas la validation des plans
`1.1.0`/`1.2.0`. Les précisions sont dans le
[runbook de workflow distant](docs/usage/remote-media-workflow.md#préparer-le-travail-localement).

Le check `artifact_paths` bloque deux artefacts distincts qui ont exactement
la même chaîne `local_path` non nulle si au moins l'un est une sortie déclarée
(`produced_by_stage` non nul), avec le blocker actionnable
`artifact_output_path_collision`. Les artefacts d'entrée seuls peuvent partager
un chemin. Cette comparaison littérale ne normalise pas les chemins et
n'inspecte pas le système de fichiers; les chemins dangereux ou hors de
l'archive du stage restent refusés par le contrôle d'archive séparé.

Chaque stage, local ou distant, doit aussi déclarer au moins un checkpoint :
une liste `checkpoints` vide déclenche le blocker actionnable
`stage_checkpoint_missing` et le check `stage_checkpoints` ne passe que si
toutes les étapes ont un checkpoint. Aucun type d'étape n'est dispensé. Cette
règle est sémantique, donc un draft peut rester valide selon le schéma mais être
bloqué au prévol. Les chemins des checkpoints déclarés sont vérifiés séparément;
le prévol ne confirme pas que les fichiers ont réellement été enregistrés.

Le check `stage_checkpoints` bloque aussi avec `checkpoint_path_collision`
(code actionnable `1`) si deux checkpoints distincts déclarent exactement le
même `local_path`, ou si un checkpoint et un artefact partagent exactement ce
chemin. Les artefacts d'entrée sont inclus; un `local_path` d'artefact nul est
ignoré. La comparaison est littérale : aucune normalisation ni inspection du
système de fichiers. Un chemin de checkpoint peut être un dossier parent du
chemin d'un artefact sans collision; seule l'égalité exacte bloque. Les contrôles
de chemin sûr et de confinement d'archive restent séparés.

Le contrôle `component_downloads` compte une seule fois les composants acquis
par les stages distants. `not_assumed`/`unknown` exigent une taille de transfert
connue et couverte par `model_download_bytes`; `verified` reste une attestation
opérateur sans vérification de cache ou de fichiers. Le contrôle ingress reste
une couverture totale : il inclut les entrées, les modèles/outils/runtimes
téléchargés, les retries et reprises. `model_download` est une sous-phase de
`ingress_transfer`; le prévol exige aussi
`cost_plan.durations_hours.model_download <= cost_plan.durations_hours.ingress_transfer`.
Une sous-phase plus longue ajoute le blocker actionnable
`transfer_subphase_exceeds_ingress` (code `1`) et empêche le check
`transfer_timing` de passer. Ne pas additionner ses secondes une deuxième fois
dans l'ingress ou `instance_active`. La relation n'est vérifiée que si les deux
durées sont présentes et valides. Si `model_download` ou `ingress_transfer`
manque ou est invalide, les blockers de durée existants demeurent sans ajouter
le blocker J71; le check J70
`transfer_timing` peut toujours passer si ses deux directions satisfont leurs
planchers, même si le prévol reste bloqué par cette durée. Le contrôle compare
les durées entrante et sortante aux planchers théoriques calculés
depuis les TB décimaux et les Mbps directionnels déclarés dans le plan. Les
champs absents ou invalides gardent leurs blockers existants. Ces vitesses ne
sont ni une offre live ni une garantie de performance; la borne est nécessaire
mais non suffisante, et les durées doivent garder une marge réaliste pour les
ralentissements. Le [runbook multimédia
distant](docs/usage/remote-media-workflow.md#borne-de-durée-des-transferts-directionnels)
détaille les formules et limites.

Le temps `model_download` doit aussi couvrir son propre volume au débit entrant
déclaré :

```text
cost_plan.durations_hours.model_download × resources.selected_host.ingress_mbps × 10^6 × 3600
    >= cost_plan.volumes.model_download_bytes × 8
```

Un sous-plancher ajoute le blocker actionnable
`model_download_duration_underestimated`; des entrées absentes ou invalides
gardent leurs blockers existants et n'ajoutent pas ce blocker. Ce contrôle est
nécessaire mais ne mesure pas le débit réel.

Le contrôle `component_provenance` exige des valeurs non blanches `name`,
`version`, `license`, `source_uri` et `sha256` pour les composants référencés
par un stage distant, même lorsque `cache_status=verified`; les composants
locaux et non référencés sont exclus. `name` est requis par le schéma : s'il
manque, l'entrée est invalide au code `2`; un nom présent mais composé
uniquement d'espaces produit le blocker actionnable existant
`component_provenance_incomplete` (code `1`). Les autres champs absents, nuls
ou blancs restent bloqués par le contrôle J68 `component_provenance_incomplete`.
Les valeurs restent déclaratives : aucun URI, fichier, hash ou droit de licence
n'est vérifié. `NOASSERTION` consigne l'incertitude de licence, pas une
validation. Pour les composants distants, `source_uri` non vide doit être une
URI absolue syntaxiquement valide, avec tout schéma URI; aucune résolution
réseau n'est faite. Les placeholders null/vide/espaces restent bloqués par J68
(`component_provenance_incomplete`, code `1`); une URI non vide relative ou
malformée donne `component_source_uri_invalid` (code `1`). L'extra optionnel
`remote-preflight` fournit `rfc3986-validator`; s'il manque ou est indisponible,
le prévol échoue avec `schema_validator_unavailable` (erreur code `2`), sans
confondre l'infrastructure absente avec un blocker d'URI.
Voir le [détail et les références RFC 3986/CycloneDX](docs/usage/remote-media-workflow.md#provenance-des-composants-distants).
Les autres détails de préparation locale figurent dans le
[runbook multimédia distant](docs/usage/remote-media-workflow.md#préparer-le-travail-localement).
Les cibles `--target-json` et `desired_outputs` sont validées strictement; les
clés dupliquées, nulls explicites et constantes JSON non standard échouent sans
valeur de repli. Voir [Cibles d'artefacts strictes](docs/usage/operator.md#cibles-dartefacts-strictes)
pour les clés admises et leurs limites.
La commande `remote-plan guard-snapshot` prévole une fois le plan avec
`policy.max_quote_age_seconds`, puis assemble sans modifier les sources un
snapshot J54 depuis le plan et deux fichiers JSON locaux d'observation et de
policy. Elle lie les identifiants et projette les seuls champs budgétaires
autorisés; un blocage sémantique du prévol peut être archivé si les schémas
source et snapshot sont valides. Les deux commandes acceptent
`--max-total-usd AMOUNT` (décimal USD exact, positif et fini), qui compare
seulement le montant à `cost_plan.hard_cap_usd` déclaré sans le modifier; si
le cap déclaré le dépasse,
J53 bloque et le snapshot restera `manual_intervention` chez J55. Pour le futur
clip, passer `--max-total-usd 5.00` au prévol et au snapshot. Ce contrôle ne
revalide pas un prix live ni la dépense réelle et ne crée pas de limite
atomique fournisseur. Les frais, taxes et autres coûts non décrits dans le plan
restent omis; l'override ne les découvre ni ne les ajoute. Depuis J61, les
charges externes du plan v1.2.0 sont itemisées avec un identifiant, une
catégorie contrôlée, un montant exact et une couverture explicite. Les charges
déjà payées (`coverage=prior_confirmed_spend`) sont incluses une seule fois
dans `prior_confirmed_spend_usd`; `coverage=subtotal` ajoute la ligne
`external_charges`, et `coverage=reserve` alloue un montant fini dans la
réserve sans le resommer. L'inventaire doit être attesté et les frais non bornés
restants interdisent un prévol prêt; aucun champ absent ne vaut zéro. J54/J55
confirme les frais planifiés par ID et montant cumulatif; une confirmation
manquante ou inconnue requiert une intervention manuelle. Le ledger de frais
est local, et ne vérifie ni les débits réels ni la facture. Les plans v1.1
restent lisibles mais bloqués jusqu'à mise à jour et revue. Un temporaire
synchronisé dans le répertoire
parent existant est publié atomiquement au chemin final sans écrasement, puis
le parent est synchronisé. Le chemin final n'est pas visible avec un contenu
partiel, mais un arrêt brutal peut laisser un temporaire orphelin. Une erreur
après publication peut renvoyer le code `2` alors que le snapshot complet
existe; vérifier avant de réessayer. Cela ne garantit pas la durabilité si un
`fsync` échoue. Le nettoyage temporaire vérifie dev/inode avant `unlink`, mais
ces deux opérations ne sont pas atomiques face à un processus non coopératif du
même UID; il ne protège pas contre une mutation FS concurrente par ce modèle.
La garantie revendiquée reste visibilité atomique/no-clobber en fonctionnement
normal coopératif. Le snapshot s'évalue séparément avec `budget-guard`; le code
`0` signifie uniquement « fichier créé ». Le test du clip de l'artiste reste
`BLOCKED`; son plan devra garder un plafond total de **5,00 USD**.

Pour créer un premier projet, utilise `python -m owow --project ./mon-projet init`
depuis le checkout, ou `owow --project ./mon-projet init` après installation.
Cette commande prépare uniquement un registre local vide et son manifeste; elle
ne crée ni artefact ni contenu média. Par défaut, l'identifiant et le titre
sont dérivés du nom du dossier; `--project-id` et `--title` permettent de les
remplacer explicitement.

Après l'initialisation, place les fichiers source dans le dossier du projet et
enregistre-les avec `artifact add`, en donnant un chemin relatif et un
`artifact-id`. Sans métadonnées de format explicites, le fichier reste opaque
(`opaque_file`, `application/octet-stream`, `binary`). Cette commande ne
décode, ne copie, ne déplace ni ne modifie les octets source. Le guide
[Installation et premier projet](docs/usage/installation.md) décrit les limites
de chemin et les métadonnées enregistrées. Les sources doivent se trouver dans
un sous-dossier ordinaire du projet; les chemins `.owow/**` et
`project-manifest.json` sont réservés. Les alias hardlink contrôlés sont ceux
du manifeste et des fichiers SQLite gérés `index.sqlite3`, `index.sqlite3-wal`,
`index.sqlite3-shm` et `index.sqlite3-journal`.

Si une source se trouve hors du projet, `artifact import` copie le fichier
local vers un nouveau fichier du projet avant de l'enregistrer comme artefact
humain immuable. Par exemple, depuis `workspace/` :

```sh
owow --project ./uniw artifact import \
  --source ./artiste.mp4 --copy-to inputs/artiste.mp4 --artifact-id artiste-video
```

L'original reste en place et sa copie est créée sous `workspace/uniw/inputs/`.
Les chemins source relatifs sont
résolus depuis le répertoire courant (`../fichier.mp4` fonctionne depuis la
racine du projet). Les URI distantes et chemins avec liens symboliques sont
refusés. L'import ne décode ni n'analyse le média; son URI source reste privée
au registre et n'apparaît pas dans les rapports opérateur. Utilise `export-run`
pour ranger les étapes produites sous `workspace/media/`. Le fichier destination
est visible pendant la copie; une interruption brutale peut laisser une copie
partielle non enregistrée. Les parents créés peuvent rester vides et, si l'état
du registre est incertain, OWOW conserve le fichier créé par prudence. Vérifie
le registre et la destination avant une nouvelle tentative.

Après une exécution, `export-run --run-id ID --output-dir DOSSIER` copie toutes
les sorties vérifiées d'une étape vers un nouveau dossier local. Tu peux ainsi
conserver les étapes d'un flux dans des dossiers ordonnés. Pour un projet situé
dans `workspace/uniw`, les destinations `../media/01_transcription` et
`../media/02_montage` correspondent à `workspace/media/...`; chaque dossier
contient un manifeste avec les artefacts et leurs empreintes. Le
[guide opérateur](docs/usage/operator.md) décrit le parcours et les limites de
reprise après erreur.

## Graphe bidirectionnel

Un parcours réellement fourni entre J9–J11 part d'une spécification JSON
géométrique structurée, crée un mesh `.gltf` du sous-ensemble J10, le rasterise
en 24 PNG, puis peut assembler ces images en MP4 avec le plugin J9 explicite.
Le rasteriseur n'interprète pas un brief en texte libre et ne gère pas les
matériaux, textures ou animations importées. Avec les plugins FFmpeg J9 et
J16, une vidéo peut aussi fournir les métadonnées, une image échantillonnée ou
un lot de 120 PNG d'une fenêtre de cinq secondes choisie. Ce lot ne restitue
pas le flux source, l'audio, les autres frames ni leurs timestamps originaux.
Ces sorties ne permettent pas de retrouver exactement la géométrie ou les
images omises. Les exemples et pertes sont documentés dans
[Exemples opérateur bidirectionnels](docs/architecture/operator_examples.md)
et [Parcours UX](docs/architecture/workflows_bidirectionnels.md).

Pour l'audio, J12 compose aussi un aller-retour du contenu échantillonné : un
score de cues JSON structuré produit un nouveau WAV PCM 16 bits; l'analyse
extrait les mêmes octets d'échantillons avec leurs paramètres de lecture; le
réassemblage écrit un conteneur WAV canonique depuis ces deux artefacts. J136
ajoute, pour chaque WAV J12, un rapport déterministe borné avec crêtes
d'échantillons, RMS, DC et samples à pleine échelle, globalement par canal et
dans des fenêtres d'une seconde. Le rapport ne mesure pas LUFS ou true-peak et
ne conclut pas sur le silence, l'écrêtage perceptuel ou la qualité musicale. La
forme d'origine du header et des chunks RIFF n'est pas récupérée.

Chaque sortie devient un nouvel artefact avec empreinte et provenance; les
sources humaines restent verrouillées. Une opération inverse n'existe que si
un contrat inverse explicite restaure les informations promises. Les pertes,
estimations, coûts inconnus et prérequis manquants doivent rester visibles.

## Sécurité et ressources

La découverte et la planification ne chargent pas de plugin. L'activation
exige un consentement lié au fingerprint du code et des dépendances; elle
reste en processus et ne constitue pas une sandbox. Les budgets d'octets et
les politiques réseau/GPU sont contrôlés par le noyau, mais les estimations
CPU/RSS ne confinent pas un plugin Python tiers. Pour une machine de 8 Go,
commence par les contrats locaux bornés et évite les médias lourds. Les
commandes et limites de consentement sont décrites dans le guide opérateur.
Les politiques de ressources du manifeste et de `--policy-json` sont validées
strictement : les valeurs doivent avoir les types JSON prévus, les champs
inconnus et `null` explicite sont refusés, et seuls les champs omis reçoivent
leurs défauts. Consulte [Politique de ressources stricte](docs/usage/operator.md#politique-de-ressources-stricte)
avant de définir des limites réseau, GPU ou mémoire.

## Validations

La revue de code et de documentation est distincte de l'exécution réelle.
Tous les tests, builds, imports, commandes, plugins, rendus et parcours médias
restent **`DEFERRED_USER`** jusqu'à une demande ultérieure d'utilisation
concrète. Consulte les grilles d'acceptation [J11](docs/acceptance/milestone11.md),
[J12](docs/acceptance/milestone12.md), [J13](docs/acceptance/milestone13.md),
[J136](docs/acceptance/milestone136.md),
[J139](docs/acceptance/milestone139.md),
[J140](docs/acceptance/milestone140.md),
[J137](docs/acceptance/milestone137.md),
[J141](docs/acceptance/milestone141.md),
[J142](docs/acceptance/milestone142.md),
[J151](docs/acceptance/milestone151.md),
[J143](docs/acceptance/milestone143.md),
[J144](docs/acceptance/milestone144.md),
[J14](docs/acceptance/milestone14.md), [J15](docs/acceptance/milestone15.md),
[J16](docs/acceptance/milestone16.md), [J19](docs/acceptance/milestone19.md),
[J20](docs/acceptance/milestone20.md) et
[J21](docs/acceptance/milestone21.md), [J22](docs/acceptance/milestone22.md)
et [J23](docs/acceptance/milestone23.md), ainsi que
[J24](docs/acceptance/milestone24.md), [J25](docs/acceptance/milestone25.md),
[J26](docs/acceptance/milestone26.md) et
[J27](docs/acceptance/milestone27.md), pour le statut précis. Toutes les
validations comportementales restent **`DEFERRED_USER`**. La grille
[J28](docs/acceptance/milestone28.md) et la grille
[J29](docs/acceptance/milestone29.md) suivent les profils PDF vectoriel et
PDF annoté; la [grille J30](docs/acceptance/milestone30.md) suit le profil
PDF vectoriel multipage.

La [grille de maturité avant essai média](docs/acceptance/framework-readiness.md)
relie les conditions de fin du cahier des charges aux preuves locales à examiner
et définit le seuil requis avant d'ouvrir la phase d'essai concret. Elle ne
déclare pas ce seuil atteint; les validations comportementales restent
**`DEFERRED_USER`** jusque-là.
