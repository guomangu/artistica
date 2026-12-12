# Grille d’acceptation — Jalon 16

## Portée et statut

Cette grille couvre l’opération facultative `video.analyze.mp4-to-png-sequence` du plugin
`examples/plugins/ffmpeg_reference/`. Elle complète l’analyse J9 qui ne retourne qu’une image
échantillonnée et ne remplace ni les opérations d’assemblage J9/J13 ni leurs contrats.

Le profil est fixe : un MP4, exactement 120 PNG ordonnés, cadence 24/1 fps et fenêtre
contiguë de 5 000 ms commençant à `window_start_ms` (entier de 0 à 295000 inclus). La sortie
déclare `min_artifacts=max_artifacts=120`, car le planner produit exactement le minimum du port
et ne prend pas en charge une cardinalité de sortie dynamique. Les fenêtres partielles et les
cadences variables ne sont donc pas représentables par ce contrat.

**Toutes les validations fonctionnelles et de ressources restent `DEFERRED_USER`.** Aucun
média n’est extrait, lu, rendu ou utilisé pendant ce jalon. Aucun test automatisé n’est
ajouté ou lancé. Aucun build, installation, import du package OWOW, CLI, runtime, handler,
plugin, FFmpeg, ffprobe, validateur, téléchargement, modèle IA ou instance VastAI n’est
utilisé. La seule vérification exécutable autorisée est `git diff --check`.

La revue statique intégrée compare le manifeste (`f1d59a4`, merge DB
`cc6efde`), le handler (`62cd56e`, correctif `15c1dc5`, merge backend
`e013548`) et les guides (`bda97f8`, correctif `e0e1c5d`, merges frontend
`3ef476f` et `4a86db6`). Elle recoupe IDs, paramètres, ports, cardinalités,
caps, gates, pertes et gestion du batch. Elle ne valide aucun JSON Schema et ne
prouve aucun comportement FFmpeg ou runtime. La grille a été initialisée dans
`f6a877b` et précisée sur la validation structurelle PNG dans `5697d34`.

## Contrat et prévalidation

| Élément | Attente statique |
| --- | --- |
| Opération | `video.analyze.mp4-to-png-sequence`, direction `analyze`, input `video`, output `frames`. |
| Cardinalité | Un `video.clip` / `video/mp4` / `mp4` produit exactement 120 artefacts `image.raster` / `image/png` / `png` via `AdapterOutputBatch`; ne pas concaténer plusieurs PNG dans un artefact. |
| Paramètres | Entier obligatoire `window_start_ms` en ms, compris entre 0 et 295000 inclus. Fenêtre `[start, start+5000ms)`; son début et sa fin doivent aussi rester dans les durées conteneur et vidéo mesurées. |
| Cadence et mapping | Rééchantillonnage explicite 24/1 fps; sélection explicite de l’unique flux vidéo `0:v:0`; aucun choix automatique ou flux audio en sortie. |
| Entrée MP4 | Jusqu’à 128 Mio, durée ≤300 s, 8 flux maximum, exactement un flux vidéo, dimensions ≤1920×1080; durées conteneur et vidéo présentes, finies, positives; JSON ffprobe ≤1 Mio. |
| Sorties et stockage temporaire | ≤32 Mio par PNG, ≤128 Mio pour le lot et ≤256 Mio pour la copie MP4 + PNG. Compter les octets pendant le décodage/écriture; valider la structure PNG (signature, IHDR/dimensions, bornes et CRC des chunks, IDAT présent, IEND) et exactement 120 sorties avant de retourner le batch. Cela ne décode pas les pixels ni le flux DEFLATE. |
| Processus | `ffmpeg` et `ffprobe` déjà présents localement, résolus seulement lors de l’appel explicite du handler après les gates; arguments séparés sans shell, protocoles locaux `file,pipe`, un thread, délai de processus 60 s. |
| Politique | Plugin facultatif et consentement fingerprinté, approbation par opération, cache désactivé tant que FFmpeg/codecs/build ne sont pas fingerprintés; réseau/GPU non requis, aucun effet de bord et coût externe nul. |

La lecture statique du handler montre que l’entrée est bornée avant copie, que le paramètre est
validé contre 0–295000, et que la fin de fenêtre est comparée à la plus courte des durées finies
et positives du conteneur et de l’unique flux vidéo avant le décodage. Une erreur d’entrée, de
décodage, de validation structurelle, de cardinalité ou de plafond survient avant le retour de
`AdapterOutputBatch`; le handler ne renvoie pas un sous-ensemble réussi. Il garde le
`TemporaryDirectory` vivant par un lease partagé pendant la consommation et ferme le lease en
fin de chaque flux, à l’erreur ou à l’abandon. Le runtime publie les artefacts en séquence : une
panne de stockage à ce stade peut laisser des identifiants partiels sur un run récupérable, mais
ces sorties restent `outputs_final=false` et ne constituent pas un lot complet.

## Pertes, limites et composition

L’opération conserve uniquement les 120 images échantillonnées dans la fenêtre choisie. FFmpeg
peut omettre ou répéter des images selon la cadence source. Le lot ne restitue pas les timestamps
ou PTS exacts, les images hors fenêtre, l’audio, les sous-titres, les métadonnées non exportées,
le conteneur ou le bitstream MP4.

Le port `frames` est compatible avec les entrées J9/J13 (jusqu’à 120 PNG); le réassemblage
emploie aussi une cadence fixe de 24 fps. Le chemin MP4→PNG→MP4 ne restaure donc ni audio, ni
timings d’origine, ni octets ou qualité d’encodage vidéo. Aucun OCR, ASR, transcription, résumé
ou interprétation sémantique n’est effectué.

Les déclarations d’un thread et d’un délai ne sandboxent pas le CPU/RSS du décodeur natif.
Les échéances autour des processus/chunks ne peuvent pas interrompre une lecture ou écriture
locale bloquée. Le profil temporaire est une limite applicative, pas un confinement système.

## Revue statique et validations différées

| Domaine | Preuve statique constatée | Validation comportementale |
| --- | --- | --- |
| Manifeste et binding | Le manifeste et `handlers()` déclarent `video.analyze.mp4-to-png-sequence`, direction `analyze`, input `video`, output `frames`, formats MP4/PNG et cardinalité fixe 120; le paramètre requis et la capability concordent. Les bindings des opérations J9/J13/J14 existantes restent présents. | `DEFERRED_USER` — découverte, planification, consentement plugin et approbation de l’opération. |
| Fenêtre et prévalidation | `_validate_frame_window` refuse les clés inconnues, booléens, non-entiers et bornes hors 0–295000. Le handler borne/copie le MP4, valide le MP4 ISO, 1–8 flux, indices bornés, exactement un flux vidéo, tailles, dimensions ≤1920×1080 et les durées conteneur/vidéo; il vérifie la fenêtre contre la plus courte durée avant FFmpeg. Les arguments sélectionnent explicitement `0:v:0`, `-ss`, `-t 5` et le filtre `fps=24`. | `DEFERRED_USER` — fenêtres valides/hors durée, MP4 absent, durées invalides, flux multiples, bornes et paramètres mal formés. |
| Batch PNG et intégrité structurelle | `_stream_stdout` borne la sortie par chunks; `_stage_png_sequence` découpe `image2pipe` et valide signature, IHDR/dimensions cohérentes, limites et CRC des chunks, IDAT non vide contigu, IEND vide/terminal, tailles et cardinalité exacte 120. Il ne décompresse pas les pixels ni le flux DEFLATE. | `DEFERRED_USER` — ordre, cadence, PNG tronqué/structurellement invalide, compte incorrect, dépassements, échec/timeout. |
| Staging, lease et publication | L’agrégat sortie est compté pendant le drain et le total entrée + sortie pendant l’écriture temporaire. Tout le batch est préparé avant retour. Le `finally` du staging ferme le lecteur stdout (qui termine le processus/reader); `_PNGSequenceLease` garde le répertoire jusqu’à consommation des 120 streams; fermeture prématurée/erreur appelle cleanup du lease et du `TemporaryDirectory`; les streams lisent par chunks bornés. Le runtime publie séquentiellement, avec états partiels explicitement non finaux après panne stockage. | `DEFERRED_USER` — vérifier le nettoyage effectif, les abandons et crashs en staging/publication; aucun scénario n’a été exécuté. |
| Processus, cache et sécurité | `ffprobe`/`ffmpeg` ne sont résolus qu’à l’appel handler; `_stream_stdout` utilise argv séparé avec `shell=False`, environnement réduit, `file,pipe`, un thread, délai de 60 s et arrêt du processus en dépassement. Cache désactivé; le manifeste annonce aucune sandbox CPU/RSS ni interruption garantie d’I/O bloquée. | `DEFERRED_USER` — intégrité, provenance, mesures ressources et comportement réel des processus sur médias autorisés. |
| Pertes, composition et références | Manifest/docs déclarent images non retenues, audio, PTS/timestamps, métadonnées et bitstream comme pertes; le batch est typé pour `frames` J9/J13. Les sources FFmpeg image2/cadence et licence variable selon build sont citées; aucun code/binaire/asset n’est copié. | `DEFERRED_USER` — comparer MP4→PNG→MP4 et vérifier les différences réelles; aucun média n’est utilisé dans ce jalon. |

Cette revue statique ne valide aucun JSON Schema et ne prouve aucun comportement des décodeurs,
codecs, FFmpeg/ffprobe ou runtime. Elle n’établit pas non plus de mesure CPU/RSS ni une
validation pixel/DEFLATE des PNG.

## Références et licences

La documentation officielle décrit les muxers d’images `image2`/`image2pipe` et les options de
cadence : [formats FFmpeg](https://ffmpeg.org/ffmpeg-formats.html) et
[documentation ffmpeg](https://ffmpeg.org/ffmpeg.html). FFmpeg indique une licence LGPL 2.1 ou
ultérieure, avec des composants facultatifs GPL susceptibles de modifier les obligations du
build utilisé : [licence et mentions légales](https://ffmpeg.org/legal.html). Ces liens servent
de référence; aucun code, binaire ou asset FFmpeg n’est repris.

## Statut de validation

La revue statique intégrée est terminée selon les sources et merges cités ci-dessus. Aucun test,
build, installation, import OWOW, CLI, runtime, handler, plugin, FFmpeg, ffprobe, média,
validateur, téléchargement ou modèle IA n’a été exécuté. Toutes les validations fonctionnelles,
de codec, de performance, visuelles et de composition restent **`DEFERRED_USER`** jusqu’à
l’achèvement du projet et une demande ultérieure de l’utilisateur.
