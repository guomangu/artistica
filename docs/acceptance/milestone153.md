# J153 — proxy audiovisuel multi-source

## Revue statique indépendante

**Revue statique candidate terminée** — validation comportementale différée;
aucun test exécutable n’a été ajouté ou lancé. README et guides concordent avec
les caps et champs de rapport corrigés.

## Grille d’acceptation statique

| Critère | État | Revue |
| --- | --- | --- |
| Nouvelle opération FFmpeg locale opt-in, distincte de J151/J152; IDs, capability, direction, ports, cardinalités, formats et entrypoint concordants. | PASS statique | `video.synthesize.multi-source-scene-transcript-plan-to-mp4`; une sortie `video` et un rapport fermé/versionné, sans modifier J151/J152. |
| Associations exactes, indépendantes de l’ordre des ports multi-valués. | PASS statique | 2–8 MP4 sont associés bijectivement à leurs rapports J149 par SHA des octets exacts; transcript, plan source J152 et rapport J152 sont vérifiés par leurs hashes. Le SHA du rapport J152 ne remplace pas le hash des octets du plan. Toutes les sources/entrées J152 sont résolues avant rendu. |
| Provenance de la musique normalisée J145. | PASS statique | WAV PCM16 exact hashé contre `output_wav_sha256` du rapport J145; format, canaux et sample rate vérifiés. La durée audio est `pcm_frame_count / sample_rate_hz` depuis le WAV. Le champ décimal J145 `source_duration_seconds` est informatif et n’est pas utilisé comme autorité temporelle. |
| Conversion exacte des intervalles vidéo et gaps sur un profil de sortie explicite. | PASS statique | `-copyts` conserve l’origine des flux; pour chaque source utilisée, la configuration `showinfo` est appariée par ordinal avec son `time_base` J149/ffprobe et son premier PTS entier signé `stream_start_pts`. Les branches `trim=start_pts/end_pts` utilisent ainsi le même time_base vérifié. Chaque intervalle conserve sa provenance PTS/time_base J149; les frontières absolues début/fin sont converties indépendamment sur la grille FPS par arrondi au plus proche, égalités éloignées de zéro, sans cumul de durées arrondies. Le nombre d’images vidéo est déterminé par les frames PCM exactes × cadence; les gaps avant, internes et de fin sont dérivés des index de frontière et colorés explicitement. Les scènes vides, overlaps après quantification ou fin hors durée audio sont refusés. Le rapport donne les erreurs rationnelles d’arrondi, la durée de transcript/audio (tolérance ≤1 image) et l’écart exact vidéo/audio muxé (tolérance ≤1 image +1024 échantillons PCM). |
| Paramètres fermés et injection FFmpeg évitée. | PASS statique | Profil obligatoire `owow-av-mpeg4-q5-yuv420p-bt709-sdr-aac128-v1`; les 8 paramètres explicites sont fermés, sans défaut. Dimensions paires 160×90 minimum et 1920×1080 maximum, cadence rationnelle réduite en [1,30] images/s, `pixel_format=yuv420p`, `fit_mode=contain` sans recadrage, couleur gap canonique `#RRGGBB`. Les options demandent MPEG-4 Part 2 qscale 5 et AAC cible 128 kb/s à 48 kHz, BT.709 SDR; le qscale et le débit cible sont des réglages, pas des mesures du fichier. HDR, metadata couleur absentes/inconnues, sources non progressives ou pixel formats inconnus sont refusés avant conversion; chaque source doit avoir SAR exactement 1:1 et une rotation display nulle (tag absent ou angle zéro accepté), sinon échec explicite. Aucune valeur libre n’est interpolée dans FFmpeg. |
| Rapport de sortie hash-bound et validation structurelle complète. | PASS statique | Les hashes lient MP4/catalogues, transcript, plan et rapport J152, WAV et rapport J145. Le code valide le conteneur, exactement les flux vidéo/audio, codecs, dimensions, cadence moyenne, compte de frames mesuré, durées, démarrage à PTS zéro et tolérances rationnelles avant publication. `audio_bitrate_kbps` consigne uniquement la cible AAC configurée, non un débit mesuré. Le rapport ne certifie pas la qualité perceptuelle ni la synchronisation labiale. |
| Capacités locales et échec fermé. | PASS statique | Le prévol est limité aux cinq listings `-filters`, `-encoders`, `-muxers`, `-h muxer=mp4` et `-h full`; les démuxeurs MP4/WAV et le device `lavfi` ne font pas l’objet de listings séparés, leur absence est détectée par l’unique invocation FFmpeg et provoque un échec fermé sans fallback/retry ni artefact. Le handler choisit l’alias legacy `-filter_complex_script` si `-h full` l’annonce; sinon il passe le filtergraph par la forme générique moderne `-/filter_complex`, non sondée séparément. Si l’invocation unique est rejetée, aucun retry/fallback ni artefact partiel. Aucun outil, codec ou filtre n’est installé/téléchargé; un profil couleur/HDR absent du sous-ensemble déclaré est refusé. |
| Caps et publication atomique. | PASS statique | README/guides corrigés : MP4 ≤128 Mio/source, ≤512 Mio agrégés, ≤300 s et ≤8 flux/source; rapports J149 ≤256 Kio/source, ≤2 Mio cumulés; transcript ≤1 Mio, plan J152 ≤512 Kio, report J152 ≤1 Mio, WAV PCM16 mono/stéréo à 8 000–192 000 Hz et ≤128 Mio, report J145 ≤4096 octets, entrée totale 675 811 328 octets. Maximum 128 scènes, 300 s, 9000 frames, sortie MP4 ≤256 Mio, rapport ≤512 Kio, total sortie 268 959 744 octets. Staging MP4+WAV+sortie = 896 Mio, plus script ≤512 Kio, soit 940 048 384 octets. Mémoire estimée 1024 Mio, non limite OS; 1 thread/encode, 5 listings FFmpeg ≤1 Mio chacun, ≤9 ffprobe ≤1 Mio, pré-encode ≤13 Mio de captures, stderr encode ≤2 Mio, sorties capturées ≤16 Mio, au plus 15 processus enfants, deadline globale coopérative 3600 s; lecture synchrone bloquée non préemptée. Aucun artefact avant validation complète; échec sans vidéo ni rapport partiels. |
| Pertes, licences et limites d’usage. | PASS statique | Proxy de revue avec perte, pas master. Les conversions de résolution/cadence/pixels, frontières et règles audio sont documentées; aucune promesse de jugement subjectif ni lip-sync. La licence FFmpeg dépend du build et des composants activés. |

## Scénarios comportementaux réservés

| Scénario | Résultat attendu | État |
| --- | --- | --- |
| 2–8 MP4/catalogues remis dans des ordres d’artefacts indépendants, avec plan J152 multi-source | Appariement par hashes; proxy audiovisuel dans l’ordre exact du plan et rapport de provenance correspondant. | `DEFERRED_USER` |
| Plan source modifié après J152, rapport J152 obsolète, hash ou référence J149/transcript/source/audio erroné | Échec fermé avant encodage, sans sortie partielle. | `DEFERRED_USER` |
| WAV ne correspondant pas à `output_wav_sha256`, WAV PCM16 invalide ou champs J145 incohérents | Rejet; l’exacte durée PCM provient des frames du WAV et du sample rate. | `DEFERRED_USER` |
| PTS aux frontières de trames, fractions de time_base/fps, gaps et time_base hétérogènes | Arithmétique déterministe, rapport d’arrondi et delta A/V exact; rejeter les cas dépassant la tolérance contractuelle. | `DEFERRED_USER` |
| Codec/filtre/muxer manquant, HDR/couleur non prise en charge, processus échoué, cap ou deadline dépassé | Refus explicite; aucune installation, aucun fallback, aucune sortie partielle. | `DEFERRED_USER` |
| MP4 proxy final | Valider conteneur, codecs/streams, profil dimensions/cadence, durées des pistes et rapport; pas d’inférence de lip-sync ou qualité perceptuelle. | `DEFERRED_USER` |

## Limites de validation

- Revue statique uniquement : `git diff --check`, parsing JSON et analyse AST
  sans import du projet, après intégration du handler/manifeste/docs.
- Aucun test exécutable, build, import/runtime OWOW, lecture de média,
  FFmpeg/ffprobe réel, réseau/API, GPU, modèle/téléchargement, Vast.ai ou SSH.
- Le rendu, la qualité, les arrondis observés, la tolérance audio/vidéo,
  l’absence réelle d’artefacts partiels et la compatibilité des builds sont
  **`DEFERRED_USER`**.
