# J136 — rapport technique PCM16 par canal et par seconde

## Grille d’acceptation statique

| Critère | État statique | Preuve relue |
| --- | --- | --- |
| L’opération `audio.analyze.pcm16-wav-signal-report` est déclarée et liée à un handler; elle prend un WAV PCM16 J12 (`audio/wav`, `wav`) et produit exactement un port `report` de type `analysis_report`, `application/json`, format `owow-pcm16-signal-report-v1`. | ☑ Revue statique | `examples/plugins/pcm_wav_reference/adapter.json`; `examples/plugins/pcm_wav_reference/pcm_wav_reference/plugin.py` (`handlers`, `_wav_signal_report_handler`). |
| Une seule entrée est acceptée, aucun paramètre n’est admis, et le WAV passe le parseur strict J12 : RIFF/WAVE PCM format tag 1, 16 bits, mono/stéréo, 8–48 kHz, ≤8 MiB, PCM ≤5 760 000 octets, durée ≤30 s. | ☑ Revue statique | `_one_reader`, `_empty_parameters`, `_parse_strict_wave`; `max_input_bytes` et `resource_limits` du manifeste. |
| Le rapport respecte `schema_version=1.0.0`, `profile=owow.pcm16-wav-signal-report.v1`, `sample_format=pcm-s16le`; il décrit `sample_rate`, `channels`, `frame_count`, `window_frames=sample_rate` et `scale=1 000 000`. | ☑ Revue statique | `_signal_report`; `owow.pcm_wav.report_fields` du manifeste; `docs/usage/wav-pcm.md`. |
| `global_metrics` contient exactement une métrique par canal et couvre toutes les frames `[0, frame_count)`. Les canaux sont mesurés séparément, sans moyenne pouvant annuler une opposition de phase stéréo. | ☑ Revue statique | `_signal_metrics`, assemblage de `global_metrics`; `channel_metrics_independent`; guide PCM. |
| Chaque fenêtre possède un index ordonné, une plage exacte semi-ouverte `[frame_start, frame_end_exclusive)`, des métriques par canal, couvre une seconde (`sample_rate` frames) ou le reste final plus court; les fenêtres sont contiguës, non chevauchantes et couvrent le WAV complet. | ☑ Revue statique | Assemblage `windows` dans `_signal_report`; `window_frames_per_bucket`, `window_count_maximum`; guide PCM. |
| Les métriques sont entières et finies : `sample_count`, crête absolue d’échantillon, crête et RMS normalisés en millionièmes de pleine échelle, moyenne DC signée, compte exact des samples `-32768` ou `32767`. Les ratios utilisent 32768 comme pleine échelle et un arrondi entier au plus proche, égalités à l’écart de zéro; le RMS est calculé sans flottant. `sample_count` vaut `frame_count` pour l’ensemble et `frame_end_exclusive - frame_start` par bucket; `full_scale_sample_count <= sample_count`. | ☑ Revue statique | `_round_half_up_ratio`, `_rms_full_scale_ppm`, `_signal_metrics`; formules et plages du manifeste; guide PCM. |
| Un signal entièrement nul donne zéro pour `peak_abs_sample`, `peak_full_scale_ppm`, `rms_full_scale_ppm`, `dc_offset_full_scale_ppm` et `full_scale_sample_count`; `sample_count` demeure le nombre de frames analysées, donc non nul. Le rapport est un JSON de 16 KiB maximum, déterministe/cacheable; une erreur de profil ou de sérialisation ne présente aucun rapport partiel. | ☑ Revue statique | `_signal_report`, `_encode_json`, `execution` et `report_maximum_bytes` du manifeste. |
| La source reste un artefact séparé et inchangé. Le compteur pleine échelle est uniquement un indicateur sur les samples; il ne prouve pas un écrêtage audible. Le rapport ne prétend pas mesurer LUFS, true peak, silence, qualité perçue, rythme ou paroles, et ne modifie pas le WAV. | ☑ Revue statique | Handler en lecture seule; `reversibility`, `execution`, notes du manifeste et guide PCM. |
| Le handler et le manifeste n’ajoutent ni binaire audio, ni bibliothèque native, dépendance, installation, réseau, GPU ou modèle; le calcul reste dans la bibliothèque standard Python et ses bornes déclarées. | ☑ Revue statique | Imports du plugin; `requirements` et `resource_limits`; `BENCHMARKS.md`. |
| Le benchmark compare seulement les idées : FFmpeg `astats` et librosa RMS; leurs licences, limites et versions Python sont documentées, sans code ni dépendance repris. | ☑ Revue documentaire | `BENCHMARKS.md`; sources upstream FFmpeg et librosa qui y sont référencées. |

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| WAV PCM16 J12 valide, mono puis stéréo | Un seul rapport versionné; global_metrics contient chaque canal et le WAV source reste inchangé. | `DEFERRED_USER` |
| WAV malformé, format/compression/canaux/fréquence/durée/taille hors profil, lecteur invalide ou port incorrect | Échec fermé, sans rapport publiable. | `DEFERRED_USER` |
| Signal nul à plusieurs cadences/canaux | Métriques d’amplitude et `full_scale_sample_count` à zéro; `sample_count` égal au nombre de frames analysées; JSON fini, sans NaN ni Infinity. | `DEFERRED_USER` |
| Samples aux valeurs `-32768` et `32767`, puis valeurs voisines | Le compteur pleine échelle inclut uniquement les deux valeurs exactes et reste indépendant par canal. | `DEFERRED_USER` |
| Deux canaux de signes opposés | Chaque canal conserve ses propres métriques; aucune annulation par agrégation stéréo. | `DEFERRED_USER` |
| WAV plus long qu’une seconde, durée exacte et durée avec reste final | Buckets `[start,end)` contigus d’une seconde; dernière plage plus courte si nécessaire; union égale `[0,frame_count)`. | `DEFERRED_USER` |
| Rétablir exactement la même entrée et le même profil | Rapport identique, entiers calculés sans flottants et compatible avec la déclaration cacheable. | `DEFERRED_USER` |
| Rapport au maximum des caps J12 | Le JSON complet reste ≤16 KiB; tout dépassement de sérialisation échoue sans sortie partielle. | `DEFERRED_USER` |

## Limites de validation

- J136 a été examiné statiquement seulement; cette grille ne certifie pas les résultats numériques d’exécution.
- Aucun test automatisé, build, installation, import ou runtime OWOW n’a été exécuté. Aucun fichier audio n’a été ouvert ou traité et aucun outil audio n’a été lancé.
- Aucun appel API/Vast.ai, SSH, modèle, téléchargement ou GPU n’a été utilisé; le jalon n’inclut pas d’interface ni de revue BrowserOS.
- Les sorties, calculs, caps, immutabilité, compatibilité du runtime/cache et cas limites restent **`DEFERRED_USER`** pour la phase de tests concrets après achèvement explicite du développement.
- Readiness globale : **NON ÉVALUÉE**; gate fermé.
