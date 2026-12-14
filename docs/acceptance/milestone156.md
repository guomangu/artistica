# J156 — muxer localement l'audio J155

## Périmètre et méthode

J156 décrit une opération locale facultative qui ajoute une piste AAC au MP4
vidéo seule J155 à partir du WAV PCM16 explicitement hash-lié. Elle produit un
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
| Entrées J155 et WAV | Entrées : MP4 silencieux, plan J155, rapport J155, WAV PCM16. Le MP4 a exactement un flux vidéo et aucun audio. Les hashes des octets vidéo, plan, rapport et WAV correspondent aux liens du plan/rapport; `output_audio_policy` vaut `video_only_no_audio`. | Vérifier les champs exacts consommés et les contrôles de hash; toute ambiguïté ou rapport non lié échoue fermé. |
| Sources immuables | Les entrées ne sont pas remplacées; sortie MP4 et rapport de sortie sont des artefacts nouveaux, publiés ensemble seulement après validation. | Vérifier staging, cleanup, hash et publication atomique sans artefact partiel. |
| Axe vidéo et offset | Pour `t_video`, la source audio correspond à `t_video + audio_offset_ms` issu du plan J155. Aucune valeur libre ou auto-sync ne substitue cet offset. | Vérifier la provenance du champ et la cohérence de la durée vidéo mesurée. |
| Conversion exacte en samples | Offset ms converti par arithmétique entière/rationnelle; nearest, ties away from zero. Le rapport donne l'erreur résiduelle exacte. Les booléens/flottants et arrondis flottants ne servent pas à décider. | Revue statique des formules signe/égalité et numérateur/dénominateur. |
| Trim, silence, pad et pertes | Offset positif coupe le début; négatif insère un silence initial. Le résultat est tronqué ou complété pour suivre la durée vidéo; samples coupés/insérés/paddés sont distinctement rapportés. | Vérifier les bornes, compteurs, branchements signe et l'ordre des traitements. |
| Profil d'entrée/sortie | WAV strict PCM16 mono/stéréo, 8–48 kHz, fréquence/canaux conservés. Une vidéo seulement copiée, un AAC natif ciblé explicitement à 320 000 bit/s après prévol; un MP4 avec exactement un flux vidéo et un flux AAC. Pas de sous-titres/données/métadonnées implicites. | Contrôler `-map` explicites, prévol/sélection des codecs et validation finale; absence de fallback silencieux. |
| Échec fermé | AAC/MP4/codec vidéo incompatibles ou capacités requises manquantes échouent sans installation, téléchargement, retry opaque ou artefact partiel. | Vérifier prévalidation, erreurs, cleanup et comportement d'échec dans le handler. |
| Rapport fermé et provenance | Le JSON est borné et fermé, lie hashes d'entrées et de sortie, profil AAC, fréquence/canaux, compteurs, tailles, durées, offset, erreur d'arrondi, pertes et mesures muxées. | Comparer les clés requises/permises au schéma et au rapport construit par handler. |
| Caps et ressources | MP4 silencieux ≤256 MiB; WAV ≤128 MiB; plan ≤1 MiB; rapport J155 ≤4 MiB; entrées agrégées ≤389 MiB. Sortie MP4 ≤272 MiB + rapport ≤4 MiB (sorties ≤276 MiB); staging média ≤656 MiB; buffers JSON ≤9 MiB; durée ≤300 s; 1 thread; deadline coopérative ≤600 s. | Les limites doivent concorder entre constantes, manifeste, schéma, README, guide et grille. Le rapport est dans le budget JSON, hors staging média. La deadline ne prétend pas préempter une lecture système bloquée. |
| Portée et pertes | L'AAC est une compression avec perte. Le muxage n'est pas du mastering, ne certifie pas la synchronisation labiale ou la qualité perceptuelle, et n'active ni GPU ni Vast.ai. | Vérifier les affirmations docs et les limites du rapport. |

## Scénarios comportementaux à différer

| Scénario | Résultat requis | État |
| --- | --- | --- |
| Hash de vidéo, plan, rapport ou WAV périmé; champ de liaison manquant | Refus sans résultat partiel; aucune source ne change. | `DEFERRED_USER` |
| Offset nul, positif, négatif, fraction de sample et égalité exacte au demi-sample | Arrondi correct ties-away; résidu exact et sens trim/silence conforme. | `DEFERRED_USER` |
| Offset positif plus long que le WAV, WAV plus court que la vidéo, audio plus long | Traitement borné selon la politique de coupe/bourrage; pertes enregistrées et compteurs cohérents. | `DEFERRED_USER` |
| WAV PCM16 mono/stéréo aux limites de fréquence/taille/durée | Le profil est respecté ou l'entrée hors limite est rejetée. | `DEFERRED_USER` |
| Entrée MP4 audio déjà présente, multi-vidéo, codec copiable absent, AAC/muxer absent | Refus fermé; aucune conversion vidéo de secours ni audio/sous-titres implicites. | `DEFERRED_USER` |
| Sortie AAC avec priming/bourrage, durée de flux inattendue, compteurs incohérents ou sortie au-delà du cap | Refus avant publication; aucun MP4 ou rapport tronqué. | `DEFERRED_USER` |
| Deadline dépassée ou source modifiée pendant le traitement | Abandon et nettoyage; aucune source modifiée ni artefact de sortie publié. | `DEFERRED_USER` |

## Limites de validation

- Aucun test ou build n'est ajouté/exécuté; aucun import ou runtime OWOW/plugin/CLI.
- Aucun MP4/WAV utilisateur n'est ouvert; aucun FFmpeg/ffprobe réel, réseau,
  API/Vast.ai, SSH, modèle, téléchargement ou GPU n'est utilisé.
- Le comportement réel du codec, le muxage, la latence AAC, l'alignement des
  échantillons et la qualité d'écoute restent **`DEFERRED_USER`**.
