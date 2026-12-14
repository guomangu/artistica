# J156 — muxer localement l'audio J155

## Périmètre et méthode

J156 décrit une opération locale facultative qui ajoute une piste AAC au MP4
vidéo seule J155 à partir du WAV PCM16 J145 explicitement hash-lié et au profil
writer canonique (RIFF/WAVE PCM16LE, en-tête de 44 octets, `fmt␠` de 16 octets
directement suivi par `data`, aucun chunk additionnel). Elle produit un
nouveau MP4 et un rapport de provenance fermé; elle ne modifie aucune entrée,
ne lance aucune correction labiale et ne contacte jamais Vast.ai. J155 étant
actuellement contractuel seulement, la disponibilité d'artefacts J155 valides
est une précondition externe.

La revue de ce jalon est statique : handler, manifeste, schéma, docs, caps,
références d'IDs et calculs entiers sont examinés sans exécution. La conformité
JSON seule ne prouve pas les liens de hashes, les streams réels, la durée ou le
compte de samples. Tous les scénarios comportementaux restent
**`DEFERRED_USER`**.

## Grille d'acceptation statique

| Critère | État attendu | Revue statique |
| --- | --- | --- |
| Identité et contrat | L'opération `video.synthesize.j155-silent-mp4-wav-to-mp4`, direction `synthesize`, rapport `owow-j156-silent-video-audio-mux-report-v1` et capability correspondent dans handler/manifeste/schéma/docs. | Confirmer les IDs, versions, ports, cardinalités, formats, availability et références. |
| Entrées J155 et WAV | Entrées : MP4 silencieux, plan J155, rapport J155, WAV PCM16 J145 canonique. Le WAV est RIFF/WAVE PCM16LE avec en-tête de 44 octets, chunk `fmt␠` de 16 octets juste suivi de `data`, sans autre chunk. Le MP4 a exactement un flux vidéo et aucun audio. Les hashes des octets vidéo, plan, rapport et WAV correspondent aux liens du plan/rapport; `output_audio_policy` vaut `video_only_no_audio`. | Vérifier le format strict, les champs consommés et les contrôles de hash; toute disposition additionnelle, ambiguïté ou rapport non lié échoue fermé. |
| Sources immuables | Les entrées ne sont pas remplacées; sortie MP4 et rapport de sortie sont des artefacts nouveaux, publiés ensemble seulement après validation. | Vérifier staging, cleanup, hash et publication atomique sans artefact partiel. |
| Axe vidéo et offset | Pour `t_video`, la source audio correspond à `t_video + audio_offset_ms` issu du plan J155. Aucune valeur libre ou auto-sync ne substitue cet offset. | Vérifier la provenance du champ et la cohérence de la durée vidéo mesurée. |
| Conversion exacte en samples | Offset ms converti par arithmétique entière/rationnelle; nearest, ties away from zero. Le rapport donne l'erreur résiduelle exacte. Les booléens/flottants et arrondis flottants ne servent pas à décider. | Revue statique des formules signe/égalité et numérateur/dénominateur. |
| Trim, silence, pad et pertes | Offset positif coupe le début; négatif insère un silence initial. Le résultat est tronqué ou complété pour suivre la durée vidéo; samples coupés/insérés/paddés sont distinctement rapportés. | Vérifier les bornes, compteurs, branchements signe et l'ordre des traitements. |
| Profil d'entrée/sortie | WAV J145 canonique RIFF/WAVE PCM16LE, en-tête de 44 octets, `fmt␠` de 16 octets directement suivi de `data`, sans chunk supplémentaire; mono/stéréo à 8–48 kHz, fréquence/canaux conservés. La vidéo J155 ≤1920×1080/9 000 frames est copiée; un AAC natif LC ciblé à 320 000 bit/s est encodé après prévol. MP4 avec exactement un flux vidéo et un AAC. Pas de sous-titres/données/métadonnées implicites. | Contrôler le profil WAV strict, `-map` explicites, le profil vidéo, la configuration AAC et la validation finale; absence de fallback silencieux. |
| Sortie de revue fragmentée | MP4 fragmenté avec `frag_keyframe+empty_moov+default_base_moof`. Compatibilité de lecteur non évaluée; aucune promesse de master final. | Vérifier options muxeur et réserves dans handler/manifeste/docs. |
| Échec fermé et périmètre du prévol | Le prévol borne `-filters`, `-encoders`, `-muxers` et vérifie les filtres `atrim`/`adelay`/`apad`/`asetpts`, l'encodeur AAC et le muxeur MP4. L'option `aac_low` et le débit exact par fréquence/canaux ne sont pas prévalidés; leur rejet ou un codec vidéo incompatible échoue sur l'unique invocation d'encodage. Aucun install, téléchargement, retry ou fallback, aucune sortie partielle. | Distinguer les capacités vérifiées par listings des incompatibilités détectées à l'encodage, avant toute publication. |
| Rapport fermé et provenance | Le JSON est borné et fermé, lie hashes d'entrées et de sortie, `container_profile: fragmented_mp4_review`, AAC LC, cible 320 000 et bitrate mesuré ≤512 000 bit/s, fréquence/canaux, compteurs, tailles, durées, offset, erreur d'arrondi, pertes et mesures muxées. Les durées racine `video_duration_ms`/`audio_duration_ms` sont les valeurs déclarées du plan J155; la mesure J155 est `output_duration_ms`, le flux vidéo J156 exact est `video.duration_ts × video.time_base` et le pad/trim cible la vidéo sondée. L'écart AAC/vidéo est ≤1 024 échantillons/fréquence audio et figure comme ratio exact dans `output.audio_minus_video_duration`. | Comparer clés requises/permises, unités, caps, provenance des durées et invariant de delta au schéma et au rapport construit par handler. |
| Caps et ressources | MP4 silencieux ≤256 MiB; WAV ≤128 MiB; plan ≤1 MiB; rapport J155 ≤4 MiB; entrées agrégées ≤389 MiB. Sortie MP4 ≤272 MiB + rapport ≤4 MiB (sorties ≤276 MiB); staging média ≤656 MiB; buffers JSON ≤9 MiB; durée ≤300 s; 1 thread; deadline coopérative ≤600 s. Processus ≤6; captures ≤4 MiB cumulées; 3 listings ≤512 KiB chacun; 2 ffprobe ≤256 KiB chacun; stderr encodeur ≤1 MiB. | Les limites doivent concorder entre constantes, manifeste, schéma, README, guide et grille. Le rapport est dans le budget JSON, hors staging média. La deadline ne prétend pas préempter une lecture système bloquée. |
| Portée et pertes | L'AAC est une compression avec perte. Le muxage n'est pas du mastering, ne certifie pas la synchronisation labiale ou la qualité perceptuelle, et n'active ni GPU ni Vast.ai. | Vérifier les affirmations docs et les limites du rapport. |

## Scénarios comportementaux à différer

| Scénario | Résultat requis | État |
| --- | --- | --- |
| Hash de vidéo, plan, rapport ou WAV périmé; champ de liaison manquant | Refus sans résultat partiel; aucune source ne change. | `DEFERRED_USER` |
| Offset nul, positif, négatif, fraction de sample et égalité exacte au demi-sample | Arrondi correct ties-away; résidu exact et sens trim/silence conforme. | `DEFERRED_USER` |
| Offset positif plus long que le WAV, WAV plus court que la vidéo, audio plus long | Traitement borné selon la politique de coupe/bourrage; pertes enregistrées et compteurs cohérents. | `DEFERRED_USER` |
| WAV PCM16 mono/stéréo aux limites de fréquence/taille/durée | Le profil est respecté ou l'entrée hors limite est rejetée. | `DEFERRED_USER` |
| WAV PCM16 autrement valide mais avec chunk RIFF additionnel ou en-tête non canonique | Refus fermé; aucune sortie partielle. | `DEFERRED_USER` |
| Entrée MP4 audio déjà présente, multi-vidéo, codec copiable absent, AAC/muxer absent | Refus fermé; aucune conversion vidéo de secours ni audio/sous-titres implicites. | `DEFERRED_USER` |
| Sortie AAC avec priming/bourrage, durée de flux inattendue, compteurs incohérents ou sortie au-delà du cap | Refus avant publication; aucun MP4 ou rapport tronqué. | `DEFERRED_USER` |
| Deadline dépassée ou source modifiée pendant le traitement | Abandon et nettoyage; aucune source modifiée ni artefact de sortie publié. | `DEFERRED_USER` |

## Limites de validation

- Aucun test ou build n'est ajouté/exécuté; aucun import ou runtime OWOW/plugin/CLI.
- Aucun MP4/WAV utilisateur n'est ouvert; aucun FFmpeg/ffprobe réel, réseau,
  API/Vast.ai, SSH, modèle, téléchargement ou GPU n'est utilisé.
- Le comportement réel du codec, le muxage, la latence AAC, l'alignement des
  échantillons et la qualité d'écoute restent **`DEFERRED_USER`**.
