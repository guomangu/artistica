# Grille d’acceptation — Jalon 16

## Portée et statut

Cette grille couvre l’opération facultative `video.analyze.mp4-to-png-sequence` du plugin
`examples/plugins/ffmpeg_reference/`. Elle complète l’analyse J9 qui ne retourne qu’une image
échantillonnée et ne remplace ni les opérations d’assemblage J9/J13 ni leurs contrats.

Le profil est fixe : un MP4, exactement 120 PNG ordonnés, cadence 24/1 fps et fenêtre
contiguë de 5 000 ms commençant à `window_start_ms`. La sortie déclare
`min_artifacts=max_artifacts=120`, car le planner produit exactement le minimum du port et
ne prend pas en charge une cardinalité de sortie dynamique. Les fenêtres partielles et les
cadences variables ne sont donc pas représentables par ce contrat.

**Toutes les validations fonctionnelles et de ressources restent `DEFERRED_USER`.** Aucun
média n’est extrait, lu, rendu ou utilisé pendant ce jalon. Aucun test automatisé n’est
ajouté ou lancé. Aucun build, installation, import du package OWOW, CLI, runtime, handler,
plugin, FFmpeg, ffprobe, validateur, téléchargement, modèle IA ou instance VastAI n’est
utilisé. La seule vérification exécutable autorisée est `git diff --check`.

## Contrat et prévalidation attendus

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

Une erreur d’entrée, de décodage, de validation structurelle, de cardinalité ou de plafond doit
survenir avant que le handler retourne `AdapterOutputBatch`; le handler ne produit pas un sous-ensemble réussi.
Il doit garder son répertoire temporaire accessible pendant la consommation des flux et le nettoyer
à la fin normale, en erreur ou à l’abandon. Le runtime publie les artefacts en séquence : une
panne de stockage à ce stade peut laisser des identifiants partiels sur un run récupérable, mais
ces sorties doivent rester `outputs_final=false` et ne sont pas un lot complet.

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

| Domaine | Preuve statique à recouper après intégration | Validation comportementale |
| --- | --- | --- |
| Manifeste et binding | Même ID, direction, formats, ports, cardinalités exactes, paramètres et capacités; les opérations J9/J13 préexistantes restent présentes. | `DEFERRED_USER` — découverte, planification, consentement plugin et approbation de l’opération. |
| Fenêtre et prévalidation | `window_start_ms` entier de 0 à 295000 inclus; sélection `[start,start+5s)` avant FFmpeg; validation que le début et la fin tiennent dans les durées conteneur/vidéo mesurées, puis validation du MP4, dimensions, nombre de flux, vidéo unique et mapping `0:v:0`. | `DEFERRED_USER` — fenêtres valides/hors durée, MP4 absent, durées invalides, flux multiples, bornes et paramètres mal formés. |
| Batch PNG et ressources | `image2pipe` découpé et validé structurellement par signature, IHDR/dimensions, limites/CRC des chunks, présence d’IDAT et IEND; exactement 120. Limites par image et agrégées comptées en production; batch préparé avant retour; lecture par chunks et nettoyage du répertoire lors d’erreur/abandon. Aucun décodage des pixels/DEFLATE n’est revendiqué. | `DEFERRED_USER` — ordre, cadence, PNG tronqué/structurellement invalide, compte incorrect, dépassements, échec/timeout et nettoyage. |
| Runtime et publication | Aucune sortie du handler avant validation du lot complet; distinguer un échec pré-publication des artefacts partiels non finaux dus à un crash de stockage séquentiel. | `DEFERRED_USER` — reprise/crash dans staging et publication; aucune simulation n’a lieu ici. |
| Sécurité, cache et pertes | Outils résolus seulement au run explicite, aucun shell/réseau/GPU, cache désactivé, limites de sandbox explicitées; compatibilité J9/J13 et pertes temporelles/audio/bitstream décrites. | `DEFERRED_USER` — intégrité, provenance, mesure des ressources et comparaison MP4→PNG→MP4 sur médias autorisés. |
| Références | Documentation officielle FFmpeg image2/cadence et page légale citées; variations de licences selon le build mentionnées; aucun code, binaire ou asset repris. | `DEFERRED_USER` — confirmer la configuration et la licence du binaire réellement choisi. |

Cette grille ne valide aucun JSON Schema et ne prouve pas le comportement des décodeurs, codecs,
FFmpeg/ffprobe ou runtime. Après l’intégration, ajouter ici les commits exacts du manifeste,
handler et documentation, ainsi que l’identifiant du commit d’intégration de cette grille.

## Références et licences

La documentation officielle décrit les muxers d’images `image2`/`image2pipe` et les options de
cadence : [formats FFmpeg](https://ffmpeg.org/ffmpeg-formats.html) et
[documentation ffmpeg](https://ffmpeg.org/ffmpeg.html). FFmpeg indique une licence LGPL 2.1 ou
ultérieure, avec des composants facultatifs GPL susceptibles de modifier les obligations du
build utilisé : [licence et mentions légales](https://ffmpeg.org/legal.html). Ces liens servent
de référence; aucun code, binaire ou asset FFmpeg n’est repris.

## Statut de validation

Aucun test, build, installation, import OWOW, CLI, runtime, handler, plugin, FFmpeg, ffprobe,
média, validateur, téléchargement ou modèle IA n’a été exécuté. Toutes les validations
fonctionnelles, de codec, de performance, visuelles et de composition restent
**`DEFERRED_USER`** jusqu’à l’achèvement du projet et une demande ultérieure de l’utilisateur.
