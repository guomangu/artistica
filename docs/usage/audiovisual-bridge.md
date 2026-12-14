# Pont PNG, WAV, MP4 et AAC (Jalons 13, 135, 143–157)

Le plugin facultatif `examples/plugins/ffmpeg_reference/` ajoute deux
opérations audiovisuelles à J9 au jalon J13, une conversion audio par fenêtres
au J135, une analyse R128 étendue aux jalons J143–144, des repères visuels
scdet au J146, des PTS exacts au J147, des clips séparés J150, des plans
d'édition J151–152, puis le muxage J156 et son empaquetage approuvé J157. Le
manifeste décrit les formats et prérequis; ces capacités ne sont pas disponibles
si le plugin n'est pas explicitement activé.

| Opération | Entrées → sortie | Paramètres et effet |
| --- | --- | --- |
| `video.analyze.mp4-scene-cuts` | `video` (MP4) → `report` JSON de candidats | Exige `video_stream_index` et `threshold_milli`; J147 ajoute un PTS entier exact par événement, sans thumbnail ni vidéo dérivée. |
| `video.synthesize.selected-scene-intervals-to-mp4` | `video` (MP4) + `interval_report` (J149) → `clips` ordonnés + `report` | Encode les seuls indexes explicitement choisis dans les bornes PTS sources; clips de revue avec perte, sans audio. |
| `video.synthesize.j156-fragmented-mp4-to-faststart-mp4` | MP4 fMP4 J156 + rapport J156 + approbation hash-bound → MP4 `faststart` + rapport | Exige l'approbation explicite liée aux deux SHA-256; copie les flux vidéo/AAC, vérifie `moov` avant `mdat` et l'absence de `moof`, sans réencodage ni fallback. |
| `video.package.selected-scene-transcript-edit-plan` | MP4 + rapport J149 + transcript + plan source JSON → rapport de plan vérifié | Lie une scène à une ancre explicite; aucun rendu. |
| `video.package.multi-source-scene-transcript-edit-plan` | 2–8 MP4 + 2–8 rapports J149 + transcript + plan source → rapport hash-bound | Lie plusieurs sources par hashes explicites, sans rendu, coupe ni audio. |
| `video.synthesize.png-sequence-wav-to-mp4` | `frames` (1–120 PNG) + `audio` (WAV PCM16 strict J12) → `video` (MP4) | Muxe explicitement la séquence à 24 fps et le WAV dans un MP4 contenant vidéo MPEG-4 Part 2 et audio AAC. |
| `audio.analyze.mp4-stream-to-pcm16-wav` | `video` (MP4) → `wav` (WAV PCM16 strict J12) | Extrait un flux audio choisi par son index global explicite, puis le convertit au `sample_rate` et au nombre de `channels` demandés. |
| `audio.analyze.aac-adts-window-to-pcm16-wav` | `audio` (AAC ADTS standalone) → `wav` (WAV PCM16 strict J12) | Décode une fenêtre définie par `start_ms` et `duration_ms`; `sample_rate` et `channels` sont fournis explicitement. |
| `audio.analyze.aac-adts-loudness-r128` | Un `audio.recording` AAC ADTS mono ou stéréo → `report` JSON `analysis_report` | Mesure les valeurs d'entrée R128, sans sortie audio. |
| `audio.process.aac-adts-r128-normalize-linear` | AAC ADTS + rapport R128 v1.1 + cibles explicites → WAV PCM16 + rapport JSON de normalisation | Applique une normalisation linéaire mesurée; refuse le fallback dynamique et un vrai pic supérieur à la cible. |

## Séquence PNG avec audio vers MP4

L'entrée image reprend le profil J9 : 1 à 120 PNG, dimensions communes
jusqu'à 1920 × 1080, au plus 32 Mio par frame et 128 Mio cumulés. La cadence
est fixe à 24 images/seconde; la séquence ne dépasse pas 5 secondes. Chaque
image est transmise dans l'ordre indiqué par les artefacts du port `frames`.

Le port `audio` exige un WAV conforme au profil strict J12 : RIFF/WAVE PCM
entier signé 16 bits little-endian, chunk `fmt ` de 16 octets avec format tag
1, suivi du seul chunk `data`, fréquence 8–48 kHz, un ou deux canaux. Les
chunks supplémentaires, l'ordre différent, le format extensible, les floats,
la compression, les données incohérentes et les WAV hors limites sont refusés.
Le fichier WAV est limité à 8 Mio et ses échantillons PCM à 5 760 000 octets.

Avant FFmpeg, la durée doit correspondre exactement à celle de la séquence :
si `N` est le nombre d'images, `pcm_frame_count * 24` doit être égal à
`N * sample_rate`. Une durée plus courte ou plus longue est refusée; le plugin
ne tronque pas, ne complète pas avec du silence et ne décale pas la piste. Le
muxage utilise un mapping explicite des entrées vidéo et audio. Il encode la
vidéo en MPEG-4 Part 2 selon J9 et compresse le PCM en AAC. AAC est avec perte :
les échantillons d'origine ne peuvent pas être récupérés exactement depuis le
MP4, même lorsque les durées correspondent.

Les caps de J9 s'appliquent : taille MP4 de sortie jusqu'à 256 Mio, un thread,
deadline enfant de 60 secondes et dossier temporaire plafonné à 384 Mio. Le
staging utilise jusqu'à 128 Mio pour la séquence PNG et 8 Mio pour le WAV,
soit un total d'entrée de 136 Mio (142 606 336 octets); la sortie MP4 est
envoyée en flux et reste soumise au plafond de 256 Mio. Les sources restent
inchangées; chaque résultat est un nouvel artefact. Le
handler rejette une entrée ou sortie dépassant ses caps; une sortie
incomplète échoue et n'est pas présentée comme un artefact final.

## MP4 vers un flux WAV PCM16 choisi

L'opération d'analyse exige ces trois paramètres et n'en déduit aucun :

- `audio_stream_index` : index entier global de 0 à 7 du flux dans le MP4,
  tel que déclaré par ffprobe; le profil inspecte au plus huit flux. Les indices
  locaux `a:0`/« première piste audio » ne sont pas substitués automatiquement;
- `sample_rate` : fréquence de sortie entre 8 000 et 48 000 Hz;
- `channels` : 1 ou 2 canaux.

Le handler inspecte les métadonnées structurelles du MP4, vérifie que l'index
existe et désigne un flux audio, puis utilise un `-map` explicite. Un index
absent, invalide ou non-audio échoue. L'opération extrait la piste sélectionnée
en entier; elle n'accepte pas d'offset ni de segment partiel. Si la durée
complète de cette piste dépasse 30 secondes, elle échoue avant l'extraction.
Les champs ffprobe `sample_rate`, `channels` et `duration` de la piste ainsi
que `format.duration` du conteneur doivent être présents et numériques; les
deux durées doivent être positives et finies. Elles sont vérifiées
indépendamment : la durée du conteneur est au plus 300 secondes et celle de
la piste sélectionnée au plus 30 secondes; aucune égalité entre ces durées
n'est exigée. La piste source est limitée à une fréquence positive d'au plus
192 000 Hz et à 1–8 canaux. Un champ absent, non numérique, non fini ou hors
profil est refusé. La sortie reste limitée à 8–48 kHz et un ou deux canaux
selon les paramètres explicites.
Les MP4 source gardent les plafonds J9 : 128 Mio, dimensions jusqu'à
1920 × 1080 et au plus 8 flux. La sortie WAV
doit rester sous 8 Mio et le PCM sous 5 760 000 octets; les caps sont
revérifiés avant que l'artefact soit considéré final. Le MP4 d'entrée (128
Mio au maximum) et la sortie WAV (8 Mio au maximum), soit 136 Mio cumulés
(142 606 336 octets), utilisent le stockage temporaire plafonné à 160 Mio.
L'usage reste limité à un thread et le
délai enfant à 60 secondes.

Le rééchantillonnage, le downmix des sources multicanales vers mono/stéréo et
la conversion en PCM signé 16 bits créent une nouvelle représentation; ils ne
restituent pas les bytes compressés du MP4. Une conversion de fréquence, de
layout/canaux ou de profondeur peut modifier ou combiner les échantillons.
Aucune normalisation ou interprétation sémantique du son n'est déclarée. Le
résultat ne préserve pas les tags, le codec, les timestamps ni les autres
pistes du conteneur source.

## AAC ADTS standalone vers une fenêtre WAV PCM16 (Jalon 135)

`audio.analyze.aac-adts-window-to-pcm16-wav` prend un unique artefact
`audio.recording` déclaré `audio/aac`, format `aac`, et produit un nouvel
artefact `audio.recording` en WAV PCM16 J12. Elle ne modifie pas la source et
ne lit qu'une fenêtre par appel. Cette capacité est réservée au flux AAC brut
ADTS : le démuxeur `aac` de FFmpeg décrit ce format comme un flux AAC ADTS
unique. M4A/MP4 est un conteneur différent et est refusé, même s'il contient
un codec AAC; un suffixe `.aac` ou une déclaration `audio/aac` ne prouve pas
la structure réelle du fichier. Le précontrôle confirme le format `aac`, un
unique flux d'index 0 de type audio et le codec AAC. Voir la
[documentation des formats FFmpeg](https://ffmpeg.org/ffmpeg-formats.html).

Les paramètres sont tous obligatoires et aucun n'est deviné :

- `start_ms` : entier de 0 à 300 000, début de fenêtre depuis le début du
  flux;
- `duration_ms` : entier de 1 à 30 000;
- `sample_rate` : entier de 8 000 à 48 000 Hz;
- `channels` : entier égal à 1 ou 2.

La durée de la source doit être connue, finie, positive et au plus 300 s; le
fichier source ne dépasse pas 128 Mio. La fréquence source doit être dans le
profil 1–192 kHz et le flux déclarer 1–8 canaux. Si une durée de flux est
présente, elle doit être valide et la fenêtre doit tenir dans la borne audio
effective. La somme `start_ms + duration_ms` ne peut pas dépasser la durée
mesurée. Une fenêtre hors durée, un flux absent ou supplémentaire, un format
malformé, une durée non bornée ou une valeur invalide fait échouer l'étape
sans WAV partiel.

Chaque appel donne un WAV complet plafonné à 8 Mio, avec au plus 5 760 000
octets PCM. Les limites d'exécution sont un thread, 60 secondes pour la copie,
le précontrôle et le décodage, et 160 Mio de fichiers temporaires; ces limites
ne sont pas un confinement CPU/RSS. Les deux bornes doivent s'aligner
exactement sur des trames PCM : `start_ms * sample_rate` et
`duration_ms * sample_rate` doivent être divisibles par 1 000. Par exemple,
à 44,1 kHz les offsets et durées sont des multiples de 10 ms; à 48 kHz toute
valeur entière en millisecondes s'aligne. Une valeur non alignée est refusée
avant publication, sans arrondi ni troncature; le WAV doit contenir exactement
le nombre de trames demandé.

Pour une piste longue, déclare une étape et un artefact WAV distincts par
fenêtre. Par exemple, une piste de 90 secondes peut être couverte par trois
étapes contiguës (`start_ms=0`, `30000`, `60000`, chacune avec
`duration_ms=30000`). Si la dernière fenêtre est plus courte, sa durée doit
être explicitement indiquée, positive et alignée sur la fréquence de sortie.
Chaque sortie conserve ses
propres paramètres et sa provenance; on peut donc reprendre ou corriger une
fenêtre sans réécrire la source ni les WAV des autres étapes. Le workflow
n'effectue pas d'analyse musicale, transcription, normalisation ou
amélioration sonore.

FFmpeg et ffprobe doivent déjà être installés localement. Le handler les
résout après le consentement au plugin et l'approbation distincte de
l'opération; aucun téléchargement, installation automatique, réseau, GPU ou
coût externe n'est requis. L'entrée est copiée de façon bornée et l'opération
utilise les protocoles file/pipe seulement. Le cache reste désactivé, car la
version et les codecs des exécutables locaux ne sont pas fingerprintés.
Le décodage AAC, le rééchantillonnage, le changement de canaux et la
quantification PCM16 sont avec perte : le WAV ne restitue pas les octets AAC,
les tags ni les métadonnées source.

## Rapport de loudness R128 depuis AAC ADTS mono ou stéréo (Jalons 143–144)

`audio.analyze.aac-adts-loudness-r128` prend exactement un artefact
`audio.recording` déclaré `audio/aac`, format `aac`, et renvoie seulement un
artefact `analysis_report` en JSON (`owow-aac-adts-loudness-r128-report-v1`).
L'opération n'a pas de paramètres. ffprobe doit confirmer un flux brut ADTS
(`format_name: aac`), un unique stream d'index 0, codec AAC, exactement un ou
deux canaux (`channels` vaut 1 ou 2) et une durée mesurée finie, strictement
positive et ≤300 s. L'entrée source fait au plus 128 Mio. Les flux avec zéro
ou plus de deux canaux sont refusés. M4A/MP4 ne satisfait pas ce profil, et
une extension ou un media type déclaré ne prouve pas la structure réelle.

Le handler appelle FFmpeg avec `loudnorm=dual_mono=false:print_format=json`,
puis dirige le signal vers le muxer `null`. L’option `dual_mono` est donc
explicitement désactivée : une source mono ne reçoit pas de compensation
dual-mono. Les mesures sont celles d'entrée uniquement : `input_i`,
`input_lra`, `input_tp` et `input_thresh`; les mesures `output_*` de FFmpeg
ne sont pas publiées.

Le producteur émet désormais `schema_version: "1.1.0"`; le rapport contient
la `source_duration_seconds` canonique, `source_sha256` (64 chiffres
hexadécimaux minuscules du SHA-256 des octets source exacts), `channels`
(1 ou 2), `metric_scale: "centi"` et les quatre
entiers `input_*` ou `null`. Le hash est calculé pendant l'unique staging de
la source; le fichier média n'est pas relu. Chaque entier exprime 1/100 de
l'unité native : LUFS pour `input_i` et `input_thresh`, LU pour `input_lra`,
dBTP pour `input_tp`. Chaque chaîne décimale est lue comme Decimal puis
multipliée par 100 exactement : aucune valeur n'est arrondie. `-inf` ou `N/A`
devient `null` pour indiquer qu'une mesure n'est pas disponible; toute autre
valeur non finie ou conversion non exacte est refusée. Le schéma fermé accepte
également les anciens rapports `1.0.0`, qui n'ont ni `source_sha256` ni
`channels`; `1.1.0` les exige.
Le schéma JSON fermé est fourni par le
[plugin FFmpeg](../../examples/plugins/ffmpeg_reference/aac-adts-loudness-r128-report.schema.json).
Il décrit la structure, tandis que le handler valide les relations de durée,
les formes canoniques et la correspondance des mesures.

L'entrée/staging reste ≤128 Mio et ≤300 s; la réponse JSON de ffprobe est
plafonnée à 1 Mio, la capture combinée stdout/stderr de FFmpeg à 64 Kio et le
rapport final à 4096 octets. Un thread et une deadline globale de 600 s
couvrent staging, validation, analyse et publication. Une erreur de processus,
un résultat `loudnorm` manquant, multiple, incomplet, tronqué ou invalide, ou
un dépassement de cap/timeout échoue sans rapport partiel. L'opération exige
ffmpeg/ffprobe préinstallés par l'opérateur; rien n'est installé ou téléchargé.
La source reste immuable, aucun audio n'est écrit ou retourné, et les limites
de bytes/deadline ne confinent pas durement CPU ou RSS des processus natifs.

Le rapport mesure des propriétés R128, pas une qualité subjective, une
préférence musicale ou une conformité de mastering; il ne normalise ni ne
corrige le son. FFmpeg indique que `loudnorm` peut suréchantillonner à 192 kHz
pour la mesure de true peak en mode dynamique. Ici, toute sortie du filtre est
jetée. Tous les comportements réels restent **`DEFERRED_USER`**.

## Normalisation linéaire depuis un rapport R128 (Jalon 145)

`audio.process.aac-adts-r128-normalize-linear` prend un unique AAC ADTS
mono/stéréo et son rapport `owow-aac-adts-loudness-r128-report-v1` produit
par J144 (`schema_version: "1.1.0"`). Le handler vérifie le SHA-256 des octets
AAC exacts, la durée et les canaux du rapport avant d'utiliser ses mesures.
Les rapports historiques v1.0.0, les hash périmés et les métriques absentes,
nulles, non finies ou incohérentes sont refusés.

Les paramètres sont tous obligatoires, entiers et sans champ supplémentaire :

| Paramètre | Plage | Unité |
| --- | ---: | --- |
| `target_i_centi_lufs` | -7000 à -500 | centi-LUFS |
| `target_lra_centi_lu` | 100 à 5000 | centi-LU |
| `target_tp_centi_dbtp` | -900 à 0 | centi-dBTP |

Ces valeurs sont converties exactement en décimales pour les options
`I`, `LRA` et `TP`; les valeurs R128 d'entrée alimentent respectivement
`measured_I`, `measured_LRA`, `measured_TP` et `measured_thresh`. La commande
fixe `linear=true` et `dual_mono=false`. Un résultat n'est accepté que si
`normalization_type` vaut `linear`, si les statistiques requises sont
cohérentes et si `output_tp` ne dépasse pas la cible. Un fallback dynamique,
un rapport FFmpeg absent/incomplet ou une sortie WAV invalide échoue sans
publier d'artefact.

La sortie est un nouveau WAV PCM16 qui conserve la fréquence et les canaux de
la source. La source et le rapport R128 ne sont jamais modifiés; le WAV est
entièrement écrit en temporaire, validé et haché avant retour, sans réencodage
AAC ni sortie partielle.
Le WAV ne dépasse pas 128 Mio, ni le volume PCM calculé depuis la durée, le
taux et les canaux si ce plafond est plus strict. Une deadline globale de
600 s et un thread au plus sont déclarés. Le rapport
`owow-aac-adts-r128-normalization-report-v1` porte `schema_version: "1.0.0"`
et garde les empreintes SHA-256 de la source, du rapport d'analyse et du WAV,
les cibles et les statistiques FFmpeg; son schéma JSON fermé est livré dans
le plugin. Les caps ne confinent pas durement le CPU ou le RSS des processus
FFmpeg.

Le décodage AAC et la conversion PCM16 perdent de l'information, mais aucun
AAC n'est réencodé. `linear=true` applique un gain constant et refuse le
fallback dynamique; l'opération n'est pas un mastering perceptuel et n'ajoute
ni contenu ni dynamique au signal. Les comportements réels restent
**`DEFERRED_USER`**.

## Marqueurs de changement de plan dans un MP4 (Jalon 146)

L’opération locale facultative `video.analyze.mp4-scene-cuts` inspecte un seul
MP4 et un flux vidéo choisi par son index global explicite
`video_stream_index`. `threshold_milli` est également obligatoire : c’est un
entier de 0 à 100 000, où 1 000 représente une unité de l’échelle scdet
0–100. Aucun index ni seuil n’est choisi par défaut. ffprobe vérifie les
métadonnées et la durée du conteneur ainsi que du flux choisi; FFmpeg applique
le filtre `scdet` à ce flux.

La seule sortie est l’artefact JSON
`owow-mp4-scene-cuts-report-v1` en `schema_version: "1.0.0"`, selon le
[schéma fermé du rapport](../../examples/plugins/ffmpeg_reference/mp4-scene-cuts-report.schema.json).
Le rapport lie `source_sha256` aux octets exacts du MP4 et contient
`source_duration_seconds` sous forme canonique, `video_stream_index`, le
`time_base` rationnel, le seuil et une liste ordonnée de candidats. La source
reste inchangée. Chaque candidat conserve
`timestamp_seconds` comme chaîne décimale canonique exacte et `score_milli`
comme entier dans [0, 100 000]. Le temps doit être strictement croissant; le
rapport contient au plus 4 096 candidats. Les timestamps invalides, répétés,
non monotones, les sorties de filtre ambiguës ou tronquées et les dépassements
font échouer l’étape sans rapport partiel. Aucun thumbnail ni fichier vidéo
dérivé n’est produit.

| Limite | Valeur maximale |
| --- | ---: |
| MP4 source / staging temporaire | 128 Mio |
| Durée du conteneur et du flux choisi | 300 s |
| Flux source | 8 |
| JSON ffprobe | 1 Mio |
| Capture FFmpeg totale | 3 Mio |
| Rapport JSON | 512 Kio |
| Candidats dans le rapport | 4 096 |
| Threads et délai total | 1 thread, 600 s |

Chaque ligne événement scdet/showinfo est limitée à 256 octets; au plus 4 096
paires consomment donc 2 Mio de la capture. Le plafond de 3 Mio inclut les
lignes de configuration et autres diagnostics FFmpeg. Le rapport de 512 Kio
couvre les 4 096 candidats avec timestamps de 32 caractères, score à six
chiffres et PTS int64 signé de 20 caractères, plus son enveloppe JSON.

Les protocoles FFmpeg sont limités à `file` et `pipe`. Les exécutables
`ffprobe`/`ffmpeg` et le filtre `scdet` doivent déjà être présents dans le build
local; OWOW ne fournit, n’installe ni ne télécharge ces outils. La disponibilité
du filtre et la licence applicable dépendent de la configuration du binaire
FFmpeg local; le guide des adaptateurs détaille ces limites.

### PTS exacts par événement (Jalon 147)

Le producteur émet maintenant `schema_version: "1.1.0"` pour le même format
`owow-mp4-scene-cuts-report-v1`; le schéma fermé conserve la lecture des
rapports historiques `1.0.0`, dont les candidats ne portaient pas de PTS.
Chaque candidat `1.1.0` contient `pts`, un entier signé int64 en unités du
`time_base` du flux source, ainsi que `timestamp_seconds`, conservé pour
l’affichage, et `score_milli`. Un PTS et un temps décimal peuvent être
négatifs si l’origine temporelle du flux source l’est. Le couple PTS/
`time_base` désigne le repère exact dans le flux source.

Pour l’obtenir, le filtre `scdet=sc_pass=1` transmet les frames candidates à
`showinfo`, qui journalise leur PTS entier dans le time base de son pad
d’entrée. FFmpeg est invoqué avec `-copyts` sans `-start_at_zero` afin de
préserver les offsets temporels source. Le handler apparie les événements
scdet et les lignes showinfo par ordre et cardinalité; il vérifie que le time
base effectif de la chaîne de filtres est identique à celui renvoyé par
ffprobe pour le flux choisi. Tout
PTS absent, invalide, hors int64, répété ou désordonné, toute discordance de
nombre, un time base différent ou des logs absents, ambigus ou tronqués font
échouer l’opération sans rapport partiel. Les candidats et leurs repères
restent à examiner par l’utilisateur.

L’extraction J16 accepte encore seulement `window_start_ms` pour le début
d’une fenêtre de cinq secondes; un PTS n’est pas un paramètre direct de cette
opération. Convertir un PTS en millisecondes est un choix explicite, et cette
résolution plus grossière ne garantit pas la sélection exacte de la même
frame. Conserver PTS et `time_base` dans le rapport permet de garder le repère
source exact, indépendamment de cette conversion.

Ces scores sont des repères visuels de bas niveau, pas une compréhension
sémantique de la scène. Un flash, une variation lumineuse ou un mouvement
rapide peut produire un faux positif; l’utilisateur choisit, déplace ou
supprime les marqueurs après inspection. Le PTS avec son `time_base` reste le
repère exact de la frame retenue. Pour utiliser J16, qui ne prend qu’un
`window_start_ms` à la milliseconde pour une fenêtre de cinq secondes,
l’utilisateur choisit explicitement la conversion depuis le timestamp
d’affichage; cette précision ne garantit pas de retrouver la même frame. La
fenêtre doit aussi tenir dans la durée. Les comportements réels restent
**`DEFERRED_USER`**.

## Aperçus des coupes explicitement choisies (Jalon 148)

`video.analyze.mp4-selected-scene-previews` extrait un lot d'images de revue
à partir d'un MP4 et d'un rapport de coupes J147 `1.1.0`. L'utilisateur
fournit obligatoirement `candidate_indexes`, une liste d'au moins un et au
plus 32 indexes zéro-based dans `candidates`, en ordre strictement croissant,
sans répétition. Un index absent ou mal formé fait échouer l'étape; aucune
coupe n'est sélectionnée automatiquement. Les PTS viennent uniquement du
rapport choisi, jamais d'un timestamp libre.

Avant le décodage, le handler compare le SHA-256 des octets MP4 exacts, l'index
global du flux vidéo et le `time_base` du rapport à ceux mesurés sur le MP4
courant. `timestamp_seconds` reste une valeur décimale d'affichage du rapport;
le PTS entier interprété avec son `time_base` est l'autorité pour la position
exacte. La sélection FFmpeg `select` évalue son expression avec des `double`;
seuls les PTS entiers dans [-2^53, 2^53] sont donc acceptés, puis chaque PTS
showinfo est comparé aux valeurs demandées. `-copyts` conserve les
timestamps source; une différence de `time_base`, une frame manquante,
supplémentaire, réordonnée ou une image PNG invalide échoue sans batch final.
Le traitement ne décode ni ne publie de flux audio ou de sous-titres.

Pour éviter un scan séquentiel de tout le fichier, le handler fait au plus un
seek par candidat. Il calcule en arithmétique entière exacte
`seek_us = floor(PTS × time_base_num × 1 000 000 / time_base_den)`, puis refuse
un résultat qui ne tient pas dans un int64 `AV_TIME_BASE` ou ne passe pas le
parseur borné. Le nombre de microsecondes est formaté en secondes décimales
avec une précision de 1 µs. `-ss <secondes>` est placé avant `-i`, avec
`-seek_timestamp 1`, `-copyts`, `-accurate_seek` et `-t 3` avant l'entrée.
Cette fenêtre de trois secondes réduit le démultiplexage; le seek ne choisit
pas la frame. Le filtre `select` compare encore exactement le PTS demandé,
puis `showinfo` confirme un seul PTS et le `time_base` attendu par processus.
Un PTS, un `time_base` ou un départ non représentable échoue fermé. Chaque
candidat utilise un processus FFmpeg distinct; la deadline de 600 s est
globale aux 1–32 lancements, au staging et aux validations. La stratégie évite
le décodage séquentiel intégral, mais peut redécoder un GOP et lance jusqu'à
32 processus. Une erreur sur un seul candidat annule le batch complet.

Le résultat est un PNG par index demandé, dans le même ordre, et un rapport
fermé `owow-mp4-scene-preview-report-v1`, `schema_version: "1.0.0"`, conforme au
[schéma du rapport](../../examples/plugins/ffmpeg_reference/mp4-scene-preview-report.schema.json).
Le rapport lie `source_sha256` et `scene_report_sha256`, `video_stream_index`,
`time_base` et la liste `candidate_indexes` zéro-based, puis chaque
`candidate_index`, PTS, hash SHA-256 et dimensions de PNG dans `frames`. La
source reste intacte;
les sorties ne sont retournées qu'après la validation complète du lot.

| Limite | Valeur maximale |
| --- | ---: |
| MP4 source / staging disque du plugin (MP4 + PNG) | 128 / 256 Mio |
| Durée du conteneur et du flux choisi | 300 s |
| Flux source | 8 |
| Dimensions vidéo source codées | 1920 × 1080 au plus |
| PNG après rotation automatique | 1920 px par côté, 2 073 600 pixels au total |
| Index de candidats demandés | 32 |
| PNG individuel / PNG cumulés | 16 / 128 Mio |
| Rapport final en mémoire, hors staging disque | 256 Kio |
| Sorties PNG + rapport | 128 Mio + 256 Kio |
| Threads et échéance globale | 1 thread, 600 s pour au plus 32 processus FFmpeg |

La limite 1920 × 1080 reprend le profil source vidéo existant pour borner le
coût du décodage; la rotation automatique FFmpeg peut produire des images en
1080 × 1920, permises par la limite de côtés et d'aire. Chaque image est
convertie en RGB24 8 bits : le report n'est pas une copie sans perte du pixel
format source et ne conserve pas les composantes HDR. L'aperçu expose seulement les frames
ponctuelles choisies; ce n'est ni une sélection sémantique, ni un storyboard,
ni une validation de plans. Les changements lumineux, les flashs et le
mouvement peuvent rendre les candidats scdet peu pertinents. L'utilisateur
doit examiner les images et choisir la suite du montage. La disponibilité des
codecs et la licence dépendent du build FFmpeg local; aucun outil ou modèle
n'est installé automatiquement. Les comportements réels restent
**`DEFERRED_USER`**. Voir aussi le [guide des aperçus vidéo](video-frame-extraction.md#aperçus-de-coupes-choisies-jalon-148).

## Catalogue d'intervalles des scènes retenues (Jalon 149)

`video.analyze.mp4-selected-scene-intervals` reçoit exactement un MP4, un
rapport de scènes J147 v1.1, un rapport d'aperçus J148 v1.0 et de 1 à 32 PNGs
correspondantes dans l'ordre déclaré par J148. L'opération n'accepte aucun
paramètre de sélection supplémentaire. Elle compare les SHA-256 des octets
exacts du MP4 et des deux rapports, le flux global et son `time_base`, les
indexes de candidats et les hashes/dimensions des PNGs. Une seule sortie est
produite : le rapport JSON fermé `owow-mp4-scene-intervals-report-v1`,
`schema_version: "1.0.0"`; aucune vidéo ou image dérivée n'est générée.

Chaque intervalle est semi-ouvert `[start_pts, end_pts_exclusive)` dans les
unités entières d'un unique `time_base` déclaré au niveau supérieur du
rapport et partagé par tous les intervalles. Son début est le PTS J147 du candidat
choisi. S'il existe un candidat suivant dans la liste J147 complète, la fin
exclusive est son PTS, qu'il ait ou non un aperçu dans J148; la fin n'est donc
pas calculée à partir du prochain index retenu. Pour le dernier candidat
J147, la fin provient des valeurs ffprobe du flux : son champ `start_pts` plus
`duration_ts`.
`start_pts` et `duration_ts` sont requis comme entiers exacts int64 et
`duration_ts` doit être positif; leur somme doit tenir en int64. Le
`time_base` ffprobe doit correspondre aux deux rapports. Une valeur `N/A`, un
champ absent ou mal typé, une divergence de time_base, un débordement ou une
durée d'intervalle non positive entraîne un échec fermé. Aucun endpoint n'est
estimé à partir d'une durée décimale.

Le rapport lie `source_sha256`, `scene_report_sha256` et
`preview_report_sha256`, l'index vidéo global, le `time_base` commun,
`stream_start_pts` et le `stream_duration_ts`. Chaque entrée conserve
`candidate_index`, `start_pts`, `end_pts_exclusive`, `duration_pts` (la
différence entière positive, jusqu'à `uint64`), `preview_sha256` et les
dimensions vérifiées. Ces empreintes permettent de rattacher le plan aux
entrées exactes sans encoder de média dans le rapport. Pour corriger les
scènes retenues, l'utilisateur change les indexes puis régénère J148 et J149;
il n'y a ni choix automatique, ni découpage vidéo, ni placement audio.

| Cap J149 | Valeur maximale |
| --- | ---: |
| MP4 source / durée / flux / dimensions codées | 128 Mio / 300 s / 8 / 1920 × 1080 |
| Rapport scène J147 / rapport preview J148 | 512 / 256 Kio |
| Aperçus PNG | 32; 16 Mio par PNG, 128 Mio cumulés; RGB24 8 bits, côtés ≤1920, aire ≤2 073 600 pixels |
| Entrées cumulées maximales | 256 Mio + 768 Kio |
| JSON ffprobe / rapport final | 1 Mio / 256 Kio |
| Threads / protocole / deadline | 1 / `file` et `pipe` / 600 s globale |
| Staging disque temporaire | 128 Mio (MP4 seul); rapports en mémoire, PNGs validées en streaming |

Le délai global de 600 s couvre la copie/hash du MP4, la lecture des rapports,
un unique ffprobe borné, la validation streaming/CRC des PNGs et la
sérialisation. Le handler utilise ffprobe local pour les métadonnées et borne
le staging temporaire; il n'appelle pas FFmpeg pour découper ou transcoder.
La sortie ne contient que les intervalles et leur provenance. La validation
comportementale reste **`DEFERRED_USER`**. La source primaire consultée le
2026-12-14 décrit `start_pts` et `duration_ts` dans le `time_base` du flux :
[source Doxygen ffprobe](https://ffmpeg.org/doxygen/trunk/ffprobe_8c_source.html).

## Clips autonomes depuis les intervalles J149 (Jalon 150)

`video.synthesize.selected-scene-intervals-to-mp4` consomme le MP4 source et
le catalogue exact J149 v1.0. Le paramètre `candidate_indexes` est obligatoire
et contient de 1 à 32 indexes zéro-based du tableau `intervals`, strictement
croissants et distincts. Il n'y a pas de sélection implicite. Avant l'encodage,
le handler compare les hashes exacts du MP4 et du catalogue, le hash source du
rapport, l'index global du flux vidéo, le `time_base` et chaque intervalle
sélectionné. Les hashes J147/J148 déjà reliés au catalogue sont recopiés dans
la provenance J150; aucun média source ni rapport précédent n'est réécrit.

Chaque intervalle `[start_pts, end_pts_exclusive)` est traité dans les unités
entières du `time_base` source, avec une borne de fin exclusive. Le seek
d'entrée est calculé par plancher à la microseconde depuis le PTS de début;
il borne la recherche sans définir la coupe. `trim` sélectionne les frames
avec les PTS exacts du catalogue, puis `setpts=PTS-STARTPTS` s'applique pour
que le fichier autonome commence à zéro. Le rapport garde les bornes
sources et l'origine des nouveaux timestamps. Un clip est produit par index
demandé, dans le même ordre. Si une entrée, une borne ou un encodage échoue,
l'ensemble du lot est rejeté sans publier de clip partiel. La sortie ne
comporte aucune piste audio source, aucun choix sémantique et aucun assemblage
final.

J149 accepte des PTS int64, mais J150 n'accepte les `start_pts` et
`end_pts_exclusive` que dans `[-2^53, 2^53]`, et `duration_pts` doit être au
plus `2^53`. Tout intervalle hors de ce profil échoue fermé, sans arrondi.
Toutes les bornes sont vérifiées avant le premier encodage.
Chaque encodage inclut une branche `showinfo` bornée qui vérifie le
`time_base` du filtre et son premier PTS; cette capture entre dans le budget
de logs de l'encodage.

Le profil est l'encodeur natif logiciel FFmpeg `mpeg4` avec `-q:v 5`, format
pixel `yuv420p`, muxeur MP4 fragmenté (fMP4) et un thread. Les octets sortent
sur stdout borné pour imposer le cap de taille avant staging. Le handler
prévalide que le binaire local annonce l'encodeur et le muxeur, puis échoue
sans fallback s'ils manquent. `-q:v 5` est un quantizer et ne fixe pas le
débit, la taille finale ni une qualité perceptuelle. MPEG-4 avec `yuv420p` est
une conversion avec perte : ces fichiers sont des proxies autonomes pour révision et
correction, pas des masters. Pour tout rendu final, repartez du MP4 original
et des PTS exacts J149 plutôt que de réencoder un proxy. Le profil n'utilise
pas le GPU/NVENC et n'exige pas `libx264`; la licence exacte dépend de la
configuration FFmpeg locale (LGPL 2.1+ par défaut, avec des composants
optionnels GPL).

Le rapport JSON fermé et hash-bound
`owow-mp4-selected-scene-interval-clips-report-v1` v1.0.0 relie les hashes de
la source et du catalogue, les hashes J147/J148 du catalogue, le flux et le
`time_base`, les indexes explicites, `timestamp_origin` égal à
`zero_based_after_source_pts_trim` et le profil
`ffmpeg-mpeg4-qv5-yuv420p-fragmented-mp4`. Chaque clip est
associé à son index, ses bornes et sa durée PTS sources, son SHA-256, sa taille,
ses dimensions, son codec, son format pixel, son `output_time_base` et son
`output_start_pts` mesuré égal à zéro. Le schéma fermé est
[`mp4-selected-scene-interval-clips-report.schema.json`](../../examples/plugins/ffmpeg_reference/mp4-selected-scene-interval-clips-report.schema.json);
les égalités de provenance et les invariants de lot sont contrôlés par le
handler.

ffprobe confirme un conteneur lisible, une sortie avec le seul flux vidéo
(sans audio ni sous-titres), le codec, le pixel format, les dimensions, le
`output_time_base` et le début à zéro. Il ne valide
pas le nombre total de frames ni la couverture complète de la borne de fin;
le rapport atteste l'intervalle source demandé et son lien au proxy avec
perte, pas la couverture de chaque frame. Le rendu final doit donc repartir de
la source originale et des PTS J149.

| Cap J150 | Maximum |
| --- | ---: |
| MP4 source / durée / flux / dimensions codées | 128 Mio / 300 s / 8 / 1920 × 1080 |
| Rapport J149 / clips sélectionnés | 256 Kio en mémoire / 32 |
| Clip de sortie / sorties cumulées | 256 / 512 Mio |
| Staging temporaire plugin (source + clips) | 640 Mio (128 + 512 Mio) |
| Rapport de sortie en mémoire | 256 Kio |
| JSON ffprobe source / par clip | 1 Mio / 64 Kio |
| Logs FFmpeg (hors octets MP4) | listings stdout/stderr ≤1 Mio chacun, 2 Mio cumulés; encodages stderr (showinfo inclus) ≤64 Kio chacun, 2 Mio cumulés; diagnostics ≤4 Mio au total |
| Processus / threads / protocole / deadline | 34 FFmpeg max (2 listings + 32 encodes avec showinfo); 33 ffprobe max (source + sorties); 1 / `file` et `pipe` / 3 600 s |

La deadline de 3 600 s couvre la copie bornée, les deux vérifications des
capacités encodeur/muxeur, un ffprobe source, un ffprobe par clip (33 au plus),
jusqu'à 32 encodages séquentiels avec leur branche `showinfo`, les hashes, les
captures de logs bornées et la publication
atomique. Le coût de décodage dépend des index et keyframes du fichier; si le
délai expire, le lot complet échoue. La compatibilité des fMP4 avec le lecteur ou le logiciel de montage
de l'utilisateur doit être vérifiée.

Ces valeurs sont des maxima de rejet, pas un benchmark ni une garantie de
temps, de qualité, de RSS ou de coût. Une liste d'indexes corrigée permet de
recalculer seulement les scènes concernées. L'opération demeure un traitement
local : elle ne contacte jamais Vast.ai. Lors d'un traitement distant futur,
les modèles et tout le lot devront être préparés dans une seule session/job
planifié; ne démarrez pas une instance par clip. Les validations de qualité et
de compatibilité réelles restent **`DEFERRED_USER`**.

## Plan éditable de scènes et transcript (Jalon 151)

`video.package.selected-scene-transcript-edit-plan` appartient au plugin
facultatif `examples/plugins/scene_transcript_plan_reference/`. Les ports
d'entrée sont `video`, `interval_report`, `transcript` et `plan`; le dernier
est `data.timeline`. Le plan source est un JSON
`owow-scene-transcript-edit-plan-v1` (`schema_version: "1.0.0"`). La sortie
`report` est un `analysis_report` au format
`owow-scene-transcript-edit-plan-report-v1`. Le MP4, le catalogue, le
transcript et les octets exacts du plan restent des entrées distinctes et
immuables.

Le plan fermé et versionné est décrit par le
[schéma du plan source](../../examples/plugins/scene_transcript_plan_reference/edit-plan.schema.json);
le rapport par son
[schéma de provenance](../../examples/plugins/scene_transcript_plan_reference/selected-scene-transcript-edit-plan-report.schema.json).
Le document source porte `format: "owow-scene-transcript-edit-plan-v1"`,
`schema_version: "1.0.0"` et les propriétés `source_sha256`,
`interval_report_sha256`, `transcript_sha256`, `video_stream_index`,
`time_base` et `entries`, en plus de `format` et `schema_version`.
Le plan lie les SHA-256 du MP4, du catalogue et du transcript, l'index global
du flux vidéo et le `time_base` de J149. Il contient 1 à 32 entrées dans
l'ordre voulu du montage. Les `candidate_index` doivent être uniques, mais
peuvent être arbitraires pour permettre le réordonnancement non linéaire des
scènes. Chaque entrée nomme un intervalle J149 et un `segment_index` du
transcript; `word_index` est soit `null` pour ancrer le segment, soit l'index
explicite d'un mot. Le champ `anchor_edge` choisit `start` ou `end` de ce
segment/mot; aucun ancrage
n'est déduit du contenu. `offset_ms` est signé dans [-86 400 000,
86 400 000] et `timeline_start_ms` doit être fourni dans [0, 359 999 999] et
rester inférieur ou égal au `duration_ms` du transcript. Le handler résout
le temps de l'ancre depuis le transcript et vérifie exactement
`timeline_start_ms = anchor_ms + offset_ms`, sans arrondi. Il refuse les
hashes périmés, références/indexes invalides, clés inconnues, doublons et
valeurs numériques booléennes. Le rapport garde les bornes vidéo en PTS
entiers avec leur `time_base`; les temps transcript et placements restent en
millisecondes entières. Ces unités distinctes ne sont pas converties l'une
dans l'autre. Le placement forme un seul track, sans transitions ni overlays;
chaque scène utilise l'intervalle J149 complet à sa vitesse d'origine. Les
gaps sont permis; les chevauchements et les fins hors de la durée du transcript
sont refusés. Les lignes suivent l'ordre de montage et leurs
`timeline_start_ms` sont strictement croissants.

Les contrôles de durée et de chevauchement utilisent des entiers exacts, sans
`float` ni arrondi. Pour `time_base = num/den`, une ligne de début
`timeline_start_ms` et durée vidéo `duration_pts` a une borne de fin mise à
l'échelle `end_scaled = timeline_start_ms * den + duration_pts * num * 1000`.
Le handler exige `end_scaled <= transcript.duration_ms * den`; pour chaque
ligne suivante il vérifie `next_timeline_start_ms * den >= end_scaled`. Le
`time_base` de J149 reste l'autorité et la durée vidéo n'est pas arrondie en
millisecondes.

L'opération hache les octets du MP4 en flux sans le décoder, puis compare le
hash exact, les métadonnées de flux/time_base et les intervalles fournis par
J149; elle ne relance pas ffprobe. Les SHA-256 lient des octets précis, mais
ne constituent ni une signature ni une preuve d'authenticité. Les plafonds du
manifeste sont : MP4 128 Mio, catalogue 256 Kio, transcript 1 Mio, plan 256 Kio, rapport de sortie
256 Kio et 135 790 592 octets cumulés pour les entrées. Le transcript conserve
ses limites J137 de 4096 segments et 4096 mots cumulés, et son `duration_ms`
ne dépasse pas 359 999 999.

L'utilisateur conserve et modifie le plan source séparément. Pour changer la
scène, l'ancre, l'offset ou la position, il édite explicitement le JSON puis
relance la validation; un changement du MP4, du catalogue ou du transcript
requiert un plan recalé sur les nouveaux hashes. Le plan ne reçoit aucun audio
et ne prouve donc pas que le transcript correspond à la musique; un rendu
ultérieur devra lier explicitement un audio et sa provenance. Cette étape
n'infère pas de synchro labiale, phonèmes, BPM, rythme, intention artistique
ni choix narratif. Elle ne rend, ne coupe ou ne réencode aucune vidéo et ne
traite pas l'audio. Elle ne publie le rapport qu'après validation complète;
une erreur n'émet pas de sortie partielle. La deadline globale de 600 s est
vérifiée de façon coopérative entre les lectures synchrones; elle ne peut pas
préempter une lecture bloquée et ne constitue pas une borne système dure. Elle
ne contacte pas Vast.ai. Les validations de
comportement et la pertinence artistique restent
**`DEFERRED_USER`**.

## Plan multi-source de scènes relié au transcript (Jalon 152)

Le plugin facultatif
`examples/plugins/multi_source_scene_transcript_plan_reference/` expose
`video.package.multi-source-scene-transcript-edit-plan` (`direction: package`,
capability `video.package.multi-source-scene-transcript-edit-plan`). Il prend
2 à 8 MP4, 2 à 8 catalogues J149, un transcript J137/J141/J142 et un plan
source JSON; il produit un rapport JSON hash-bound sans média. Le contrat
utilise les ports `videos`, `interval_reports`, `transcript` et `plan`, puis
`report` en sortie. Il ne modifie pas le contrat J151, qui continue de traiter
un seul couple MP4/catalogue.

Le plan `owow-multi-source-scene-transcript-edit-plan-v1` v1.0.0 contient une
liste `sources` explicite de 2 à 8 couples, indexée par `source_index` de 0 à
n−1. Chaque couple lie `source_sha256`, `interval_report_sha256`,
`video_stream_index` et `time_base`. Les champs `source_index` des entrées
renvoient à cette liste; chaque entrée nomme aussi un `candidate_index` J149,
un segment, un mot facultatif, son bord `start`/`end`, un `offset_ms` et un
`timeline_start_ms`. Les candidats peuvent être réordonnés et réutilisés si
l'utilisateur les indique dans des entrées distinctes. Les entrées sont dans
l'ordre du montage et au moins deux sources distinctes doivent y être
utilisées.

Les ports `videos` et `interval_reports` ont chacun une cardinalité de 2 à 8,
mais le runtime les résout indépendamment. Il ne forme pas de paires en
associant leurs positions : les candidats de chaque port sont ordonnés
indépendamment par identifiant d'artefact. Le handler calcule le SHA-256 exact
de chaque MP4 en flux, puis associe les rapports J149 par leur
`source_sha256` et compare le hash exact du rapport au plan. Il refuse les
hashes MP4 dupliqués, les catalogues manquants ou multiples et toute paire
ambiguë. Les `source_index` du plan, jamais l'ordre des tableaux runtime,
déterminent le montage.

Chaque source conserve son index global de flux, son `time_base` et ses PTS
entiers exacts. L'opération ne convertit pas les PTS d'une vidéo vers le
`time_base` d'une autre; tous les placements sont exprimés en millisecondes
entières du transcript. Les scènes utilisent l'intervalle J149 complet à
vitesse d'origine sur une seule piste, sans transition ni overlay. Les gaps
sont permis. Les départs de montage sont strictement croissants; les
chevauchements et toute fin après la durée du transcript échouent par
comparaison rationnelle exacte avec le `time_base` propre à chaque ligne. Les
candidats réutilisés restent des placements distincts. Aucune conversion par
flottant ni arrondi des PTS n'est appliqué.

Les caps sont 128 Mio par MP4 et 512 Mio cumulés; 256 Kio par rapport J149 et
2 Mio cumulés; transcript 1 Mio; plan 512 Kio; rapport de sortie 1 Mio et
toutes les entrées 540 540 928 octets au plus. Chaque catalogue a au plus 32
intervalles; le plan comprend 2–256 entrées et utilise au moins deux sources.
Le transcript reste borné à 4096 segments, 4096 mots cumulés et 359 999 999
ms; `offset_ms` est limité à ±86 400 000 ms. La mémoire estimée est de 256
Mio sans staging média; c'est une estimation déclarée, pas un plafond système.
La deadline globale coopérative est de 600 s, vérifiée entre lectures; elle
n'interrompt pas une lecture bloquée.

Le MP4 est lu uniquement pour le hash, sans staging, décodage ou ffprobe.
J149 fournit les hashes et métadonnées de flux; les octets J147/J148 ne sont
pas relus, et un SHA-256 ne prouve pas l'authenticité. Aucun audio n'est fourni
pour attester que le transcript provient de la musique. L'étape ne rend, ne
coupe ni ne modifie les médias. La normalisation des dimensions, fps et
couleurs entre vidéos est une étape nécessaire avant tout futur rendu. La
qualité comportementale reste **`DEFERRED_USER`**.

Schémas fermés plugin-owned :
[`multi-source-scene-transcript-edit-plan.schema.json`](../../examples/plugins/multi_source_scene_transcript_plan_reference/multi-source-scene-transcript-edit-plan.schema.json)
et
[`multi-source-scene-transcript-edit-plan-report.schema.json`](../../examples/plugins/multi_source_scene_transcript_plan_reference/multi-source-scene-transcript-edit-plan-report.schema.json).

## Prérequis, consentement et limites

Les opérations utilisent `ffmpeg` et `ffprobe` déjà installés localement par
l'opérateur et disponibles sur son `PATH`; OWOW ne fournit, n'installe et ne
télécharge aucun binaire ni codec. La découverte, l'inspection, l'aperçu, la
planification et l'activation du plugin ne lancent pas ces outils. À
l'invocation explicite de `run`, le plugin vérifie ses prérequis puis lance
uniquement des arguments séparés sans shell, dans un environnement réduit,
avec les protocoles locaux `file`/`pipe`, des threads bornés, un timeout et
des limites de bytes/fichiers temporaires. Une absence de binaire ou de codec
fait échouer le handler (`handler_failed`) plutôt que de produire une sortie
annoncée comme réussie. Ces opérations n'exigent ni réseau, ni GPU, ni modèle,
ni service distant ou coût externe.

Le consentement explicite au fingerprint du plugin et l'approbation humaine
par opération sont tous deux requis. Le cache est désactivé : la version, la
configuration et les codecs du binaire système ne sont pas fingerprintés.
Un timeout et une limite de fichier temporaire n'imposent pas de plafond dur
de CPU ou de RSS et ne sandboxent pas le décodeur multimédia. Les estimations
de ressources du manifeste ne sont pas des garanties d'isolation. La licence
d'un build FFmpeg dépend de sa configuration : la distribution indique LGPL
2.1 ou ultérieure par défaut, et des composants optionnels sous GPL 2 ou
ultérieure peuvent changer la licence applicable. OWOW ne redistribue pas le
binaire.

Cette documentation et le code sont revus statiquement. Aucune commande
FFmpeg/ffprobe, opération OWOW, génération, extraction ou lecture audio/vidéo
n'a été exécutée pour ces jalons. Les validations des durées, mappings,
formats ADTS, codecs, fenêtres, fichiers complets, caps et résultats réels
restent **`DEFERRED_USER`**.

Références : documentation officielle [FFmpeg CLI](https://ffmpeg.org/ffmpeg.html),
[formats FFmpeg](https://ffmpeg.org/ffmpeg-formats.html) et
[licences FFmpeg](https://ffmpeg.org/legal.html). Aucun code, binaire ou asset
FFmpeg n'est repris ou livré.

---

## Pont WebVTT et MP4 (Jalon 14)

Le plugin facultatif `examples/plugins/ffmpeg_reference/` ajoute deux
opérations texte distinctes. Elles relient un artefact WebVTT à une piste de
sous-titres MP4, sans modifier les opérations vidéo J9, audio-vidéo J13 ou WAV
J12. Le format est déclaré `webvtt`, `text/vtt`, et son kind de sortie est
`text.subtitle_track`. Cette déclaration permet au registre de reconnaître
ces formats et ce type d'artefact comme non opaques lorsque le manifeste du
plugin est consulté;
elle ne rend pas leur analyse ou conversion native au noyau. Sans activation
explicite du plugin et prérequis compatibles, aucun chemin d'opération n'est
disponible.

| Opération | Entrées → sortie | Effet |
| --- | --- | --- |
| `video.synthesize.webvtt-to-mp4` | `video` (MP4) + `captions` (WebVTT) → `video` (MP4) | Valide des cues bornés puis ajoute une piste textuelle `mov_text`; mappe explicitement et copie l'unique flux vidéo et tous les flux audio source. |
| `video.analyze.mp4-subtitles-to-webvtt` | `video` (MP4) → `captions` (`text.subtitle_track`, `text/vtt`, `webvtt`) | Extrait en VTT brut le flux `mov_text` sélectionné par l'index global explicite `subtitle_stream_index`. |

Le plugin subtitle facultatif fournit aussi une étape texte en amont : le
transcript JSON éditable `owow-audio-transcript-v1` peut être exporté en
WebVTT avec le choix explicite `granularity=segment` ou `granularity=word`.
Le fichier WebVTT dérivé peut alors alimenter les opérations vidéo ci-dessus.
Conserve le JSON source à côté du VTT : voix, confiance et données de mots
peuvent ne pas apparaître dans l'export, et une correction doit repartir du
transcript structuré. Toutes les annotations de mots présentes sont validées
dans les deux modes : leurs bornes doivent être entières, dans la durée et le
segment parent, avec `0 <= start_ms < end_ms`, et leurs intervalles triés et
non chevauchants. En mode
`segment`, elles restent absentes du VTT, mais ne sont pas ignorées par la
validation. Le total est plafonné à 4096 mots annotés dans tous les segments;
`maxItems: 4096` dans le schéma limite chaque tableau individuellement, tandis
que le handler contrôle le total cumulatif. Cette étape transporte uniquement
le texte et les temps fournis; elle ne transcrit ni n'analyse l'audio. Le
[guide du transcript et de l'export](subtitle-bridge.md) décrit le format, le
schéma versionné et les contrôles.

Avant d'exporter ce transcript vers WebVTT, l'opération
`text.correct.audio-transcript-patch` peut appliquer un patch JSON borné au
texte ou aux temps de segments et mots existants. Le patch référence le hash
SHA-256 exact du transcript, chaque correction vérifie `expected`, et les
cibles répétées ou hors allowlist sont refusées. La source et le patch restent
des entrées/provenances distinctes; seul un transcript corrigé entièrement
revalidé devient un nouvel artefact. Aucun ASR ni modèle n'intervient. Les
plafonds (1 Mio par entrée, 2 Mio cumulés, 4096 corrections, 1 Mio en sortie)
et le format du patch sont détaillés dans le
[guide des sous-titres](subtitle-bridge.md). Le contrôle comportemental reste
**`DEFERRED_USER`**.

Depuis J142, un patch v1.1 peut aussi remplacer la liste `words` complète d'un
segment, en vérifiant l'array source attendu ou `null` si la propriété est
absente. Un `null` de remplacement retire le champ. La correction est
appliquée avec les autres cibles indépendantes avant la revalidation complète
des temps, de l'ordre et des plafonds de mots; les patchs v1.0 gardent leur
allowlist scalaire stricte. Les chemins identiques, parents/enfants qui se
chevauchent et patchs sans effet sont refusés. La sortie complète seule peut
alimenter les étapes WebVTT/vidéo suivantes.

### Profil WebVTT vers MP4

L'entrée WebVTT est limitée à 1 Mio, 4096 cues et 16 Kio de texte par cue.
Le validateur accepte uniquement un profil strict : en-tête `WEBVTT` en UTF-8,
cues sans identifiant, réglage, markup ou caractère de contrôle. Les styles
`STYLE`, régions `REGION` et notes `NOTE` sont refusés. Les timestamps doivent
être valides; les cues doivent être triés par leur début, ne pas se chevaucher
et rester dans les durées permises. Une entrée ambiguë, mal formée, trop
longue ou contenant des cues hors durée échoue avant le muxage. Ce traitement
valide et transporte des cues déjà fournis : il ne transforme pas de prose en
texte horodaté et ne produit pas de transcription.

Le plugin exige exactement un flux vidéo source; plusieurs flux vidéo sont
refusés. Il vérifie la durée du conteneur et celle de ce flux vidéo : les deux
doivent être présentes, finies, positives et d'au plus 300 secondes. Chaque
cue doit se terminer au plus tard à la plus courte de ces deux durées. Le
conteneur doit être un MP4 reconnu : `format_name` FFmpeg doit inclure le token
`mp4`, un `major_brand` doit être présent et reconnu par l'allowlist de marques
majeures/compatibles ISO MP4 du plugin. La marque QuickTime `qt` et les
MOV QuickTime sont refusés; l'extension du fichier ne détermine pas son format.
Il mappe explicitement `0:v:0`, tous les flux audio de la source MP4 et `1:s:0`
(la source WebVTT). La vidéo et les flux audio sont copiés sans
réencodage; seuls les cues sont encodés en piste `mov_text`. Le MP4 source est
limité à 128 Mio, huit flux, 1920 × 1080 et 300 secondes; le résultat peut
contenir jusqu'à neuf pistes (une vidéo, jusqu'à sept audio et une sous-titre)
et est plafonné à 256 Mio. Les flux de données, images, sous-titres préexistants,
pièces jointes, chapitres et métadonnées non explicitement mappés ne sont pas
préservés. Copier certains flux ne signifie pas conserver octet pour octet le
conteneur source. Les artefacts MP4 de sortie et WebVTT sont nouveaux; les
artefacts source ne sont ni modifiés ni écrasés.

### MP4 vers WebVTT

L'extraction requiert `subtitle_stream_index`, index global entier compris
entre 0 et 7. Le plugin ne choisit jamais automatiquement la première piste.
Le conteneur MP4 doit inclure exactement un flux vidéo; les durées du conteneur
et de ce flux vidéo doivent être présentes, finies, positives et d'au plus
300 secondes. Il applique la même validation stricte du format MP4 et du brand
que le mux ci-dessus; le profil MOV QuickTime est refusé. L'index doit désigner
un flux de sous-titres textuel dont le codec déclaré est `mov_text`; un flux
absent, un index non entier/hors profil, les sous-titres bitmap ou tout autre
codec sont refusés. Le conteneur doit respecter le profil MP4 J9 : jusqu'à
128 Mio, 8 flux et 1920 × 1080. Le plugin extrait
en WebVTT brut, valide ensuite sa sortie avec le même profil strict : en-tête
UTF-8, aucun identifiant/réglage/markup/caractère de contrôle, cues ordonnés et
non chevauchants, bornés par la plus courte des durées finies du conteneur et
du flux vidéo. La sortie est limitée à 1 Mio, 4096 cues et 16 Kio par cue avant
de l'exposer sous forme d'artefact `text.subtitle_track`, `text/vtt`, `webvtt`.

Il n'y a pas d'OCR, de transcription, de résumé ou d'interprétation
sémantique. Les styles, positions, réglages, métadonnées de langue ou autres
informations que le profil ne représente pas sont rejetés ou perdus; seuls les
cues textuels admissibles sont visés. Un aller-retour possible est
`WebVTT → piste mov_text → WebVTT`, mais il n'est pas déclaré exact : les
capacités des codecs disponibles varient, des informations de style/position
ou métadonnées peuvent manquer, et la sérialisation peut changer. L'extraction
ne reconstitue ni les octets du conteneur, ni une piste bitmap, ni les
informations qui ne sont pas représentées dans le profil.

### Dépendances, ressources et validations différées

Comme les opérations J9/J13, les nouvelles opérations utilisent les exécutables
système `ffmpeg` et `ffprobe`, uniquement s'ils sont déjà présents localement.
OWOW ne les installe ni ne les télécharge. Le plugin reste inactif jusqu'au
consentement explicite lié à son fingerprint; chaque opération nécessite
également l'approbation humaine prévue par son contrat. Le cache est désactivé
tant que les versions, configurations et codecs du binaire système ne sont pas
fingerprintés. Si `ffmpeg`, `ffprobe` ou le codec requis est absent, l'opération
échoue dans le handler (`handler_failed`) plutôt que de produire une sortie
annoncée comme valide.

Le profil est borné à un thread, une deadline enfant de 60 secondes et 160 Mio
de stockage temporaire; l'entrée MP4 muxée est limitée à 128 Mio, WebVTT à
1 Mio, la sortie MP4 à 256 Mio et les métadonnées ffprobe à 1 Mio. Les
protocoles sont limités à `file` et `pipe`; les sous-processus reçoivent des
arguments séparés sans shell et un environnement restreint. La deadline
contrôle le sous-processus; les lectures/écritures locales bloquantes ne sont
pas interrompables de façon dure. Le précontrôle et ces plafonds ne sandboxent
pas le décodeur et ne garantissent pas une borne dure de CPU ou de RSS. La
disponibilité de `mov_text` et WebVTT dépend de la configuration du build
FFmpeg. Les licences
varient aussi selon les composants compilés : FFmpeg est sous LGPL 2.1 ou
ultérieure par défaut, et des composants optionnels sous GPL 2 ou ultérieure
peuvent modifier la licence applicable. OWOW ne fournit ni binaire ni codec.

Revue et documentation seulement : aucune commande FFmpeg/ffprobe, opération
OWOW, conversion, extraction ou lecture de média n'a été exécutée pour J14.
Les comportements, mappings, refus, codecs, tailles, délais, ressources,
préservation des flux et pertes restent **`DEFERRED_USER`** jusqu'à validation
ultérieure demandée par l'utilisateur.

Références officielles : [formats FFmpeg](https://ffmpeg.org/ffmpeg-formats.html),
[formats et codecs disponibles](https://ffmpeg.org/general.html),
[interface FFmpeg](https://ffmpeg.org/ffmpeg.html) et
[licences FFmpeg](https://ffmpeg.org/legal.html). Aucun code, texte, binaire ou
asset de FFmpeg n'est repris ou livré.

## Création d'une vidéo noire depuis des cues WebVTT (Jalon 20)

Le plugin facultatif `examples/plugins/ffmpeg_reference/` ajoute
`video.synthesize.webvtt-to-burned-mp4`. L'entrée est un unique artefact
`text.subtitle_track` / `text/vtt` / `webvtt`, validé selon le profil strict
J14 : au plus 1 Mio, 4096 cues, 16 Kio de texte par cue, UTF-8, cues triés et
non chevauchants, sans identifiants, styles, régions, notes, réglages ou
markup. Un document sans cue est refusé. Les timestamps doivent rester valides
et le dernier cue doit finir après zéro et au plus à 30 secondes.

Le profil J20 ajoute des refus propres au rendu gravé, sans modifier le
validateur ni les opérations de sous-titres J14. À 24 fps, chaque cue doit
occuper au moins un instant d'image. Pour ses bornes en millisecondes, le
handler exige :

```text
ceil(start_ms * 24 / 1000) < ceil(end_ms * 24 / 1000)
```

Un cue qui ne satisfait pas cette inégalité est refusé, car il ne couvre aucun
frame PTS. Le texte de chaque cue gravé contenant `{`, `}` ou `\` est aussi
refusé afin d'écarter les directives d'override ASS; le profil WebVTT/J14 reste
inchangé.

L'opération construit un fond noir uni, silencieux, 640 × 360 pixels à 24 fps.
La durée est le nombre entier de frames obtenu en arrondissant vers le haut la
fin du dernier cue à une frontière de frame :

```text
frame_count = ceil(last_cue_end_ms × 24 / 1000)
duration_seconds = frame_count / 24
1 ≤ frame_count ≤ 720
```

Le même fichier WebVTT alimente le filtre de rendu FFmpeg `subtitles`/libass et
l'encodeur de sous-titres `mov_text`; la sortie contient donc les cues gravés dans
l'image et une piste texte que l'extraction J14 peut lire. Le filtre reçoit
uniquement un nom relatif constant, `captions.vtt`, depuis un répertoire de
travail temporaire isolé. Aucun chemin d'entrée fourni par l'utilisateur ni
contenu WebVTT n'est interpolé dans l'expression du filtre. Les processus sont
appelés avec des arguments séparés, sans shell, protocoles limités à `file` et
`pipe` et environnement restreint. Le précontrôle de capacités au moment de
`run` exige `ffmpeg`, `ffprobe`, le périphérique d'entrée `lavfi`, les filtres
`color` et `subtitles` construits avec libass, les encodeurs vidéo `mpeg4`
(MPEG-4 Part 2) et sous-titres `mov_text`, ainsi que le muxeur MP4. La piste
`mov_text` doit aussi être produite et vérifiée avant publication; son
indisponibilité fait échouer le handler. L'initialisation réelle du filtre peut échouer si les
polices locales ou leur provider manquent; dans ce cas, aucun artefact n'est
publié. Aucun outil de découverte de polices distinct n'est utilisé, et la
substitution des glyphes dépend de la configuration locale. L'encodage vidéo
est avec perte. La découverte, l'aperçu et le plan ne lancent ni binaire ni
vérification système. Aucun exécutable ou codec n'est fourni, installé ou
téléchargé automatiquement.

Le handler valide le VTT et calcule les bornes avant le sous-processus. Il
stague au plus 1 Mio de VTT et une sortie MP4 d'au plus 63 Mio, soit 64 Mio
agrégés de fichiers temporaires. La vidéo complète est conservée et validée
avant qu'un octet d'artefact ne soit exposé : le flux MP4 doit être complet,
reconnu par les vérifications structurelles, puis confirmé par `ffprobe` avec
une vidéo MPEG-4 Part 2 (`mpeg4`) de 640 × 360 à 24 fps, une piste
`mov_text`, aucun audio et une durée finie, positive et ≤30 s. Un dépassement
de taille, une sortie tronquée, un flux manquant, un codec ou filtre absent ou
une sortie invalide fait échouer
l'opération sans sortie finale.

Le plugin et l'opération demandent leurs consentements explicites. Le cache
reste désactivé tant que l'exécutable FFmpeg, ses codecs/libass, ses polices
locales et leur configuration ne sont pas fingerprintés. Un thread et une
deadline de 60 secondes sont déclarés; la deadline est vérifiée entre les
opérations et les chunks, mais une lecture d'artefact ou une écriture disque
bloquée n'est pas interrompue durement. Les caps d'entrée/sortie et estimations
ne sandboxent pas le décodeur et ne garantissent pas une borne CPU/RSS. Aucun
réseau ou GPU n'est requis.

Ce parcours part de cues horodatés déjà écrits. Il ne comprend aucune
génération sémantique, interprétation de prose, création de scène ou audio. Le
fond est toujours noir, l'audio absent et le rendu dépend des fontes et du
fallback glyphique présents localement. Les cues textuels sont préservés dans
la piste `mov_text` sous le profil J14, mais la gravure, la composition des
glyphes, leur placement et l'arrondi de durée aux frames empêchent une
restitution visuelle, lexicale ou temporelle strictement exacte. Cette
opération est une création avec pertes, pas une conversion inverse du texte
en vidéo originale.

Les validations comportementales, de codecs/polices, de rendu, de durée, de
limites, de sécurité du sous-processus et d'absence de sortie partielle restent
**`DEFERRED_USER`**. Aucune commande FFmpeg/ffprobe, aucun rendu ni aucune
conversion n'a été exécuté pendant le développement.

## Proxy audiovisuel multi-source de revue (Jalon 153)

Le plugin FFmpeg local facultatif ajoute
`video.synthesize.multi-source-scene-transcript-plan-to-mp4`. Il transforme
un plan J152 validé, ses vidéos, ses catalogues J149, son transcript et le WAV
PCM16 normalisé J145 en un seul MP4 proxy contenant l'image et le son. Cette
opération est distincte des validations J151/J152 : leurs contrats et leurs
sources restent inchangés.

| Port | Cardinalité | Contenu et vérification |
| --- | ---: | --- |
| `videos` | 2–8 | MP4 d'origine; chaque fichier reste associé au J149 correspondant par SHA-256 exact. |
| `interval_reports` | 2–8 | Catalogues d'intervalles J149 liés aux octets du MP4, avec flux, PTS et time_base. |
| `transcript` | 1 | Transcript J137/J141/J142; hash des octets comparé au rapport J152. |
| `edit_plan` | 1 | Plan source JSON éditable J152; ses octets exacts sont hachés et comparés au rapport J152. |
| `edit_report` | 1 | Rapport fermé de validation J152; doit lier le SHA-256 du plan source exact, le transcript et les sources requises. |
| `audio` | 1 | WAV PCM16 normalisé J145, lié au rapport de normalisation. |
| `normalization_report` | 1 | Rapport J145; `output_wav_sha256` doit égaler le hash des octets PCM WAV fournis. |
| `video` | 1 | MP4 proxy audiovisuel avec perte, publié après validation de sortie. |
| `report` | 1 | Rapport de provenance fermé et versionné, lié aux entrées et à la sortie. |

La planification ne déduit aucune association depuis l'ordre des ports
multivalués. Elle relie par hashes chaque MP4 à son rapport J149, vérifie les
empreintes et références du plan source et du rapport J152, puis valide la
provenance WAV/rapport J145. Le hash de plan est calculé sur les octets exacts
de `edit_plan`; le seul hash du rapport ne remplace pas cette vérification.
Toutes les scènes et gaps J152 sont rendus dans leur ordre de timeline.
Les SHA-256 relient les octets mais ne sont pas des signatures et ne prouvent
pas que le transcript provient du WAV musical.
Le profil exige exactement huit paramètres, sans défaut ni clé additionnelle :
`profile_id`, `width_px`, `height_px`, `fps_num`, `fps_den`, `pixel_format`,
`fit_mode` et `gap_color`. `profile_id` vaut
`owow-av-mpeg4-q5-yuv420p-bt709-sdr-aac128-v1`; le profil fixe MPEG-4 Part 2
natif qscale 5, AAC natif à 128 kb/s et audio de sortie à 48 kHz. Les
dimensions de sortie sont paires, 160–1920 × 90–1080; la cadence est une fraction
réduite de 1–30 fps (`fps_num` 1–30000, `fps_den` 1–1001). `pixel_format` est
uniquement `yuv420p`; `fit_mode` vaut obligatoirement `contain`, sans crop,
avec padding. `gap_color` est un code RGB majuscule canonique `#RRGGBB`, pour
les gaps en tête, entre scènes et à la fin.

Les entrées MP4 doivent avoir une piste vidéo progressive, SDR, avec primaires,
transfert et matrice BT.709 explicites, plage `tv` ou `pc`, et un format YUV
8 bits de la liste `yuv420p,yuv422p,yuv444p,nv12,nv21,yuyv422,uyvy422`; les
formats `yuvj420p,yuvj422p,yuvj444p` ne sont admis qu'en plage `pc`. La
conversion de plage et la matrice BT.709 sont indiquées explicitement à
`scale`; la sortie est BT.709 limité (`tv`) en `yuv420p`. Les entrées RGB,
BT.601, HDR, inconnues, entrelacées ou hors liste sont rejetées. Aucun
retagging de couleur et aucun format de substitution ne sont utilisés.
L'autorotation implicite est désactivée avec `-noautorotate`. Une display
matrix et tag de rotation absents ou explicitement nuls sont admis; une
rotation non nulle ou des side data inconnues/ambiguës sont refusées. Le SAR
doit être explicitement `1:1`; anamorphique ou inconnu est refusé. Le rapport
atteste `sample_aspect_ratio: "1:1"` et `display_rotation_degrees: 0` pour
chaque source acceptée.

La durée de la piste audio est calculée exactement comme
`pcm_frame_count / sample_rate_hz` depuis le WAV; `source_duration_seconds`
du rapport J145 décrit l'AAC d'origine, est arrondi et reste informatif. Le
WAV PCM16 mono/stéréo doit avoir un `sample_rate_hz` de 8 000 à 192 000 Hz;
il est rééchantillonné explicitement à 48 kHz et encodé AAC sans `-shortest`.
Le nombre de frames vidéo est l'arrondi au plus proche de
`pcm_frame_count × fps_num / fps_den`, avec égalité demi-frame éloignée de
zéro. Chaque début absolu du plan J152 et chaque fin PTS J149 sont arrondis
indépendamment à la grille vidéo; les durées et gaps découlent de ces indexes
absolus, sans somme de durées arrondies. Une scène vide après arrondi, un
chevauchement arrondi, une borne hors grille audio/PCM ou un dépassement sont
refusés. Un gap trailing complète en couleur la vidéo jusqu'au nombre total
de frames. Le rapport indexe un gap leading avec `position: "leading"` et
`before_entry_index: 0`; un gap interne référence l'entrée qui le suit et un
gap trailing porte `before_entry_index: null`.

Le rapport J153 consigne les erreurs d'arrondi start/end/durée comme ratios
exacts réduits, les frames PCM/rate/durée, les échantillons/rate de sortie,
les durées vidéo et AAC mesurées ainsi que les écarts rationnels exacts. La
durée transcript/audio doit différer d'au plus une frame de sortie; la durée
vidéo/AAC muxée doit rester dans une frame vidéo plus 1024 échantillons. Ces
tolérances vérifient les durées structurelles, pas la synchronisation labiale.
L'étape n'infère pas de phonèmes, BPM, intention ou qualité perceptuelle.

Le rapport fermé/versionné est
`owow-multi-source-audiovisual-preview-report-v1` v1.0, défini par le [schéma
plugin-owned](../../examples/plugins/ffmpeg_reference/multi-source-audiovisual-preview-report.schema.json).
Le bloc `output` conserve toujours `profile_id`, `fit_mode` et `gap_color`,
même si aucun gap n'est présent; il enregistre aussi
`filter_graph_input_mode`. Cette valeur est `filter_complex_script` si `-h full`
l'annonce, sinon `slash_filter_complex` pour l'option moderne
`-/filter_complex`; le handler ne sonde pas séparément la prise en charge du
préfixe moderne. Si l'option sélectionnée est rejetée par le build, l'unique
invocation échoue sans fallback ni artefact. `audio_bitrate_kbps: 128` est la
valeur AAC configurée, pas un débit mesuré. `muxed_audio_minus_input_delta` conserve le delta rationnel signé AAC
muxé moins PCM d'entrée; le delta vidéo moins AAC muxé est également mesuré.
`audio.declared_source_duration_seconds` garde la durée J145 comme métadonnée
d'origine informative; la durée audio est toujours calculée depuis les frames
PCM/sample rate exacts et non depuis cette chaîne.
Il lie les hashes du plan/rapport J152, transcript, WAV/rapport de
normalisation, hash AAC historique du rapport J145, chaque source/catalogue
J149 et le MP4 final. Le champ `source_aac_sha256` est une provenance héritée;
les octets AAC ne sont pas un input. Les ratios exacts utilisent numerator et
denominator sous forme de chaînes entières canoniques, sans conversion en
float.

Le handler vérifie le conteneur, exactement un flux vidéo et un flux audio AAC,
l'absence de sous-titres, codecs, dimensions, cadence, frames, durées, hashes
et caps de sortie avant de rendre les deux artefacts. Sources
et plans restent immuables; une erreur ne publie aucun artefact partiel.
FFmpeg/ffprobe doivent déjà être installés localement. Le prévol explicite
consiste en cinq sorties bornées à 1 Mio chacune : `-filters`, `-encoders`,
`-muxers`, `-h muxer=mp4` et `-h full`; ce n'est pas un inventaire exhaustif
des capacités du build. Les démuxeurs MP4/WAV et le périphérique d'entrée
`lavfi` sont vérifiés par l'unique invocation d'encodage. S'ils manquent,
cette invocation échoue sans retry, fallback ni artefact partiel. Le
filtergraph est UTF-8 dans un fichier de staging borné à 512 Kio et
passé avec l'option legacy `-filter_complex_script` si annoncée, sinon avec
`-/filter_complex`. Aucune interpolation libre dans la ligne de commande et
aucun fallback d'encodage. Jusqu'à neuf sorties ffprobe sont limitées à 1 Mio
chacune; le stderr d'encodage est limité à 2 Mio et les sorties de processus
capturées à 16 Mio au total. Il y a au plus 15 sous-processus enfants, un seul
encodage, un thread et une échéance monotone globale coopérative de 3600 s.
La limite d'entrées est 675 811 328 octets. Les MP4 font ≤128 Mio par source
et ≤512 Mio agrégés, chaque catalogue J149 ≤256 Kio et 2 Mio cumulés; les
autres caps sont transcript 1 Mio, plan J152 512 Kio, rapport J152 1 Mio,
WAV 128 Mio et rapport J145 4096 octets. Sources: 2–8, jusqu'à 32 intervalles
par catalogue; le plan contient 2–128 placements, max 300 s et 9000 frames.
La sortie MP4 est ≤256 Mio, rapport ≤512 Kio, sortie agrégée
≤268 959 744 octets et staging exact ≤940 048 384 octets (896 Mio +512 Kio
de script filtergraph).
L'estimation mémoire est 1024 Mio, pas une limite RSS de l'OS. La deadline
coopérative ne peut pas préempter une lecture synchrone bloquée.

Le prévol consulte uniquement les cinq sorties `-filters`, `-encoders`,
`-muxers`, `-h muxer=mp4` et `-h full`; il ne certifie pas exhaustivement les
capacités du build. Les démuxeurs MP4/WAV et le périphérique `lavfi` sont
validés par l'unique invocation d'encodage. Si l'un d'eux manque, ou si
l'option de filtergraph choisie est rejetée, cette invocation échoue sans
retry, fallback, installation, téléchargement, encodeur alternatif, GPU ni
artefact partiel.
La licence dépend du build FFmpeg : LGPL par défaut, des composants optionnels
peuvent relever de GPL.

Cette sortie est un proxy audiovisuel de revue avec perte, pas un master ni
une preuve de couverture perceptuelle ou de lip-sync. Les transformations de
résolution, cadence, pixels, frontières et audio sont déclarées dans le
rapport; pour corriger le résultat, modifier les sources/plan et régénérer le
proxy depuis les sources originales. Les caps ne sont pas une garantie de
temps, de qualité, de facturation ni une borne CPU/RSS native.

Les validations comportementales, la lecture de média, le rendu et la qualité
restent **`DEFERRED_USER`**. Aucun test/build/import/runtime, outil FFmpeg réel,
média, réseau, GPU, Vast.ai, SSH, modèle ou téléchargement n'est utilisé
pendant le développement. Voir la [grille statique J153](../acceptance/milestone153.md).
