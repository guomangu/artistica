# Grille d’acceptation — Jalon 14

## Portée et statut

Cette grille couvre les deux opérations WebVTT facultatives du plugin
`owow.media.ffmpeg-reference` : muxer des cues WebVTT dans un MP4, puis
extraire vers WebVTT une piste MP4 textuelle choisie explicitement. Les
opérations vidéo J9, le pont audiovisuel J13 et les contrats WAV J12 restent
distincts et ne sont pas modifiés par ce jalon.

La revue est statique et compare `examples/plugins/ffmpeg_reference/adapter.json`
(DB `4a0e887`, suivi `84ebaba`), les bindings du handler
`examples/plugins/ffmpeg_reference/ffmpeg_reference/plugin.py` (backend
`9a60ab6`, suivi `99eb9f3`) et les guides README/usage J14 (frontend
`cf31555`, suivi `da3b9f6`). Les IDs, ports,
formats, index, caps, mapping, dépendances et pertes doivent rester alignés.
Cette lecture ne valide aucun JSON Schema et ne prouve pas le comportement de
FFmpeg, ffprobe, des codecs ou du runtime.

**Toutes les validations fonctionnelles, de codec, de contenu, de mapping, de
durée, de ressources et de parcours restent `DEFERRED_USER`.** Aucun média
n’a été créé, extrait ou lu; aucun exécutable système multimédia n’a été
appelé.

Aucun test n’est ajouté ou lancé. Aucun build, installation, import OWOW,
commande CLI, exécution de runtime/handler/plugin, BrowserOS, rendu, modèle
IA, instance VastAI, téléchargement, installation de binaire ou validateur
n’est utilisé. Les contrôles de ce jalon sont des lectures et revues statiques;
`git diff --check` est autorisé.

## Contrats déclarés

| Operation ID | Direction et ports | Effet annoncé |
| --- | --- | --- |
| `video.synthesize.webvtt-to-mp4` | `video` (MP4) + `captions` (`text.subtitle_track` / `text/vtt` / `webvtt`) → `video` (MP4) | Valide un WebVTT strict, copie l’unique flux vidéo et tous les flux audio source explicitement mappés, puis encode les cues en `mov_text`. |
| `video.analyze.mp4-subtitles-to-webvtt` | `video` (MP4) → `captions` (`text.subtitle_track` / `text/vtt` / `webvtt`), paramètre requis `subtitle_stream_index` | Extrait le flux textuel `mov_text` dont l’index global ffprobe est fourni; aucun choix automatique. |

Le manifeste déclare `webvtt`, `text/vtt` et le kind
`text.subtitle_track`; le format est donc connu dans le contexte du plugin et
n’est pas présenté comme opaque. Cela n’ajoute ni lecture sémantique ni
conversion native au noyau. Les deux contrats exigent un consentement explicite
au plugin et une approbation par opération, déclarent un nouvel artefact,
aucun effet de bord, aucun réseau/GPU, aucun coût externe et un cache désactivé.
Les outils et codecs locaux ne sont résolus qu’à l’invocation du handler.

## Profil WebVTT strict

L’entrée et la sortie WebVTT sont limitées à 1 Mio, 4096 cues, 16 Kio de texte
UTF-8 par cue et 1 Mio de texte UTF-8 cumulé. Le profil commence par un en-tête
`WEBVTT` puis une ligne vide; un BOM UTF-8 initial est permis. Les cues n’ont
ni identifiant ni réglage de position. Ils contiennent des timestamps exacts
`HH:MM:SS.mmm` et du texte brut, sans markup, contrôle interdit, `STYLE`,
`REGION` ou `NOTE`. Les cues doivent être ordonnés et non chevauchants; la fin
de chaque cue est strictement après son début et ne dépasse ni la durée du
conteneur ni celle du flux vidéo. Un document mal formé, ambigu ou hors profil
est rejeté plutôt que silencieusement converti.

Les validations comportementales du parseur d’entrée/sortie, des timestamps,
des chevauchements, du compte et de la taille restent **`DEFERRED_USER`**.

## Mux WebVTT → MP4

Le mux exige exactement un MP4 et un artefact WebVTT, sans paramètres
supplémentaires. La source doit être un MP4 ISO reconnu (QuickTime MOV refusé),
de taille maximale 128 Mio, au plus huit flux, exactement un flux vidéo et une
résolution ne dépassant pas 1920 × 1080. La durée du conteneur et celle de
l’unique flux vidéo doivent toutes deux être présentes, finies, positives et
au plus 300 secondes. Les cues sont vérifiés avant le sous-processus contre la
plus courte de ces deux durées.

Le mapping attendu est explicite : `0:v:0`, `0:a?` et `1:s:0`. La vidéo et
tous les flux audio source sont copiés (`-c:v copy`, `-c:a copy`); la piste de
sous-titres est encodée en `mov_text`. Les flux source autres que vidéo/audio,
les pistes de sous-titres déjà présentes, chapitres et métadonnées non
sélectionnés ne sont pas conservés. Une source avec jusqu’à sept flux audio
peut donner au plus neuf flux dans l’artefact produit (une vidéo, sept audios,
un sous-titre). La sortie MP4 est plafonnée à 256 Mio; les entrées temporaires
MP4 + VTT à 129 Mio.

L’artefact MP4 source et le VTT restent intacts. Le VTT est normalisé puis
réencodé : ses octets, fins de ligne et représentation originale ne sont pas
récupérables. Le conteneur neuf n’est pas une restauration exacte du MP4
source. Une incompatibilité de codec/muxer doit échouer sans publier une
sortie annoncée comme réussie.

## MP4 → WebVTT

L’extraction exige uniquement le paramètre entier `subtitle_stream_index`
entre 0 et 7, interprété comme index global ffprobe puis mappé explicitement
avec `-map 0:<index>`. L’index doit désigner un flux de sous-titres dont le
codec est exactement `mov_text`; l’index absent, hors profil, non-subtitle,
un flux bitmap ou tout autre codec est refusé. Il n’y a ni sélection implicite
ni OCR, transcription, résumé ou interprétation sémantique.

L’entrée doit respecter le profil MP4 du mux : 128 Mio, huit flux,
1920 × 1080, durée conteneur et durée du flux vidéo présentes, finies,
positives et ≤300 secondes. La sortie WebVTT entière est plafonnée à 1 Mio et
validée avant d’être exposée comme artefact `text.subtitle_track` /
`text/vtt` / `webvtt`; une sortie incomplète ou hors profil échoue.

L’extraction ne conserve pas les paquets `mov_text`, les octets du conteneur,
les autres flux ou les métadonnées non représentées. L’aller-retour
`WebVTT → mov_text → WebVTT` est normalisé et potentiellement avec pertes;
aucune identité des octets ou récupération des styles/positions/langues non
représentés n’est promise.

## Dépendances et ressources

Les opérations requièrent `ffprobe` et `ffmpeg` déjà présents localement, avec
démultiplexeur/encodeur WebVTT, encodeur `mov_text` et muxer MP4 compatibles.
OWOW ne les fournit, ne les installe et ne les télécharge pas. La découverte,
l’aperçu et la planification ne doivent lancer aucun binaire ni probe; un
binaire ou codec absent fait échouer le handler après les gates requis.

Le profil déclare protocoles locaux `file`/`pipe`, arguments séparés sans
shell, environnement réduit, un thread et une échéance de sous-processus de
60 secondes. Le staging temporaire est plafonné à 129 Mio pour le mux et
128 Mio pour l’extraction (tous deux sous le plafond général de 160 Mio). Le
rapport ffprobe est plafonné à 1 Mio. Les budgets ne sandboxent
pas le décodeur natif et ne garantissent pas de limite dure CPU/RSS. Les
échéances vérifiées autour des processus/chunks ne peuvent pas interrompre une
lecture de source ou une écriture locale bloquée. Le cache reste désactivé,
car les versions/builds/codecs système ne sont pas fingerprintés.

Les capacités exactes et conditions de redistribution varient selon le build
FFmpeg et ses composants; le plugin ne livre ni binaire ni codec. Aucun code,
binaire, texte ou asset FFmpeg n’est repris. Références officielles :
[formats FFmpeg](https://ffmpeg.org/ffmpeg-formats.html),
[formats et codecs disponibles](https://ffmpeg.org/general.html),
[interface FFmpeg](https://ffmpeg.org/ffmpeg.html) et
[licences FFmpeg](https://ffmpeg.org/legal.html).

## Grille des preuves et contrôles différés

| Domaine | Revue statique | Validation comportementale |
| --- | --- | --- |
| Manifeste, formats et handlers | Comparer les deux operation IDs, directions, ports, cardinalités, paramètres, formats, caps et gates du manifeste aux bindings `handlers()`. Confirmer `webvtt`/`text.subtitle_track`, output new artifact et cache disabled. Aucun JSON Schema n’est validé. | `DEFERRED_USER` — confirmer la découverte, le consentement plugin, l’approbation par opération, le planning et les blocages si le plugin/codec manque. |
| Mux et mapping | Lire les checks MP4 ISO/brand, les deux durées, l’unicité vidéo, l’ordre des prévalidations et les arguments `-map 0:v:0`, `-map 0:a?`, `-map 1:s:0`, copie vidéo/audio, encodage `mov_text`, omission des autres flux/chapitres et cap 9. | `DEFERRED_USER` — muxer une fixture avec zéro et plusieurs pistes audio, valider le nombre/ordre/codecs des flux et vérifier refus des MOV, brand inconnu, multi-vidéo, durées manquantes/non finies/incompatibles, caps et erreurs codec avant publication. |
| Parseur WebVTT | Comparer les plafonds 1 Mio/4096 cues/16 Kio/cue, l’en-tête strict, UTF-8, timestamps, ordre sans chevauchement, rejet IDs/settings/markup/STYLE/REGION/NOTE/contrôles et cue-end ≤ minimum des deux durées. | `DEFERRED_USER` — essayer textes valides/invalides, BOM, tailles et frontières, cues hors durée, chevauchants, non ordonnés, ids/settings/blocs/styles/contrôles, UTF-8 invalide et sorties FFmpeg hors profil. |
| Extraction et sortie | Confirmer paramètre global obligatoire 0–7, mapping explicite, codec `mov_text` seul, plafond de sortie et validation complète avant exposition de `text.subtitle_track`/`text/vtt`/`webvtt`. | `DEFERRED_USER` — tester index présents/absents/non-subtitle, MOV, codecs bitmap/autres, sorties mal formées, tronquées, trop grandes ou non représentables; confirmer aucun artefact final sur échec. |
| Processus, ressources, sécurité | Confirmer `Popen` argv sans shell, protocoles `file,pipe`, environnement limité, un thread, deadline 60 s, caps bytes/temp et nettoyage normal; l’absence de sandbox CPU/RSS et d’interruption des I/O bloquantes est explicitée. | `DEFERRED_USER` — mesurer les ressources locales, deadlines, terminaison de sous-processus et nettoyage sous erreurs/arrêt, sans confondre estimations et garanties système. |
| Pertes, licences et non-régression | Comparer les pertes annoncées (normalisation VTT, flux/chapitres omis, profils MOV/codecs refusés) et vérifier que les opérations J9/J13 ne sont pas remplacées. Références FFmpeg et variation de licence par build sont indiquées; aucun code/binaire n’est livré. | `DEFERRED_USER` — valider parcours VTT→MP4→VTT et différences observées avec médias de test autorisés; aucune exécution ne se déroule durant ce jalon. |

## Statut de validation

La revue statique porte sur le manifeste intégré `4a0e887`/`84ebaba`, le
handler intégré `9a60ab6`/`99eb9f3` et les guides intégrés
`cf31555`/`da3b9f6`. Elle a comparé les IDs, ports, paramètres, formats,
durées, mapping, caps, gates et pertes visibles dans ces fichiers; elle ne
valide pas de JSON Schema et ne prouve pas l’exécution réelle.

Aucun test, build, import OWOW, commande CLI, handler/plugin, FFmpeg, ffprobe,
média, conversion ou mesure comportementale n’a été exécuté. Les seules
validations prévues dans cette grille restent **`DEFERRED_USER`** jusqu’à
l’achèvement du projet et une demande ultérieure de l’utilisateur.
