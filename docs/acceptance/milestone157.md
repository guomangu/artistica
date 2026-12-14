# J157 — empaqueter le MP4 J156 après approbation

## Périmètre et méthode

J157 est une opération locale facultative : elle consomme le MP4 audiovisuel
fragmenté de revue J156 et son rapport lié aux octets, puis produit une nouvelle
copie de flux MP4 non fragmentée avec `faststart` et un rapport de provenance
fermé. Une approbation explicite doit nommer les SHA-256 du MP4 et du rapport
exactement consommés. J157 ne modifie pas les entrées, ne filtre ni ne réencode
les flux, et ne promet pas une compatibilité universelle des lecteurs.

La revue de ce jalon est statique : handler, manifeste, paramètres/schéma du
rapport, documentation, plafonds, références d'IDs, contrôle de l'approbation
avant sous-processus et validation de la structure MP4. Elle n'exécute pas le
projet ou ses commandes. Un schéma valide ou une inspection de code ne prouve
pas le comportement réel du codec, du muxeur, des hashes, de la structure ou de
la compatibilité lecteur; ces résultats demeurent **`DEFERRED_USER`**.

## Grille d'acceptation statique

| Critère | État attendu | Revue statique |
| --- | --- | --- |
| Identité et contrat | L'opération `video.synthesize.j156-fragmented-mp4-to-faststart-mp4`, direction `synthesize`, formats, ports, cardinalités, capability, availability et rapport `owow-j157-faststart-package-report-v1` concordent entre handler, manifeste et schémas. | Comparer les IDs et références de bout en bout; contrôler la fermeture des schémas et les caps aux bons niveaux. |
| Entrées J156 hash-bound | Un seul MP4 J156 et un rapport J156 sont requis. Le rapport doit avoir le format et la version exacts; le hash du MP4 reçu correspond à `report.output.sha256`, et `report.output.container_profile` vaut `fragmented_mp4_review`. Ne pas comparer le MP4 J156 au `video_sha256` top-level du rapport J156, qui lie la vidéo silencieuse antérieure J155. Le hash du rapport est calculé sur ses octets exacts. | Vérifier limites, lecture/hash des mêmes octets, parsing JSON strict, format/version et vérifications des champs rapportés contre les probes. |
| Cohérence interne du rapport J156 | `audio.sample_rate_hz`/`channels` coïncident avec `output.audio_sample_rate_hz`/`audio_channels`. `audio.input_duration_ratio` est une fraction réduite égale à `input_pcm_frame_count/sample_rate_hz`; `audio_duration_ms` est le même nombre de millisecondes arrondi ties-away-from-zero depuis ces samples. | Suivre les contrôles d'égalité, de type strict, de ratio canonique et d'arrondi entier; aucune valeur déclarée J156 incohérente ne peut être empaquetée. |
| Gate d'approbation | Aucun défaut d'approbation. `approval` est obligatoire, objet fermé, avec exactement `approved: true`, `video_sha256` et `report_sha256`; les deux hashes doivent égaler les octets exacts des entrées que le handler consommera. Toute absence, clé inconnue, valeur de type invalide ou hash discordant refuse avant le premier sous-processus. L'appel explicite matérialise l'accord mais n'est pas une signature ni une preuve d'identité humaine. | Suivre l'ordre des opérations dans le handler; confirmer que le hash est calculé sur les octets staged puis comparé aux deux valeurs avant ffprobe/ffmpeg, sans test de chaîne seul, approval implicite ou démarrage automatique depuis J156. |
| Profil MP4 J156 observé | Le fichier source est un MP4 reconnu et sa structure fragmentée est mesurée : `moov` avant `moof`, `moof` et `mdat` présents. Le profil du rapport, les hashes et le contenu du conteneur doivent concorder. | Examiner l'analyse bornée des boîtes et les champs reportés; ne pas accepter le seul libellé déclaratif `fragmented_mp4_review`. |
| Flux source | Exactement un flux vidéo et un flux audio AAC-LC, aucun autre flux. Index, codec, profil AAC, dimensions, origines PTS, `time_base`, durées et compteurs vidéo/AAC sont comparés au rapport J156. Les probes `-count_frames` bornent le décodage par `-max_pixels` à 1920×1080 avant de mesurer les frames. Le débit moyen vidéo est borné à 30 fps par arithmétique exacte, sur la source et la sortie. Toute valeur manquante ou divergente échoue fermé. | Vérifier extraction et validation des champs ffprobe, types entiers stricts et égalité exacte des valeurs temporelles par produits croisés rationnels; aucun booléen ne doit passer comme entier. |
| Remux seulement | Mapping `-map` explicite des deux flux validés et `-c:v copy -c:a copy`; le remux ne filtre ni ne décode/réencode les flux. Les probes `ffprobe -count_frames` peuvent décoder pour mesurer les compteurs. Aucun flux implicite, sous-titre/donnée, écrasement ou fallback. Le profil vidéo/audio incompatible avec le muxeur MP4 provoque un échec net. | Inspecter séparément les arguments de remux et de comptage; confirmer l'absence de conversion de secours, retry ou installation. |
| Fichier seekable et faststart | `faststart` s'écrit vers un fichier temporaire neuf et seekable, au chemin absent, avec protection de non-écrasement (`-n`). La sortie n'est jamais un pipe/stdout. La taille est contrôlée pendant puis après l'écriture; dépassement, deadline ou erreur arrête le processus et nettoie le staging. | Vérifier l'ordre des options/chemins, le suivi de taille du fichier durant le processus, arrêt/cleanup et le fait que rien n'est publié avant toutes les validations. |
| Structure de sortie | Sortie MP4 reconnue, non fragmentée, exactement vidéo + AAC-LC et aucun autre flux; `moov` précède `mdat`, aucun `moof`. ffprobe valide également codec, profil, propriétés des flux, PTS, origines, durées et compteurs. | Vérifier le lecteur de boîtes borné (y compris tailles 32/64 bits, ordre, limite de nombre/octet), l'absence de `moof`, le contrôle `moov < mdat` et les comparaisons rationnelles exactes source/sortie. |
| Publication et provenance | MP4 et rapport de sortie fermés sont de nouveaux artefacts, publiés seulement ensemble après succès du remux, parsing MP4/ffprobe, caps, hash final et validation du rapport. Les deux sources sont immuables; aucun artefact partiel ne survit à un échec. Le rapport lie hashes des entrées et sortie, approval, structures observées, flux/propriétés vérifiées, version FFmpeg et politique de métadonnées. | Vérifier staging temporaire, validation du report avant retour, nettoyage en erreur, hashes de l'output, clés exactes contre le JSON Schema et provenance issue des mesures plutôt que des seuls paramètres. |
| Métadonnées et portée | La politique explicite indique que tags de conteneur et chapitres ne sont pas préservés. Un MP4 `mp4_faststart` avec `moov` au début n'est pas une garantie de lecture sur tous appareils ni un master certifié; les payloads de flux ne sont pas indépendamment hashés. | Comparer le rapport, manifeste et docs; retirer toute affirmation plus large que les flux et propriétés réellement contrôlés. |
| Prévol et échecs | Le contrat annonce au plus les listings bornés `-muxers`, `-h muxer=mp4`, `-version`, deux probes, un remux. Le prévol borne ces capacités mais ne garantit pas la compatibilité effective du codec vidéo copié; celle-ci peut échouer au remux, sans fallback ni sortie. Captures et délai sont bornés. | Vérifier nombre de chemins de subprocess, limites de capture par type/cumul, protocoles, threads, deadline et absence d'appel avant gate d'approbation. |
| Caps et ressources | MP4 J156 ≤272 MiB; rapport J156 ≤4 MiB; entrées agrégées ≤276 MiB. MP4 sortie ≤272 MiB; rapport ≤4 MiB; sorties agrégées ≤276 MiB. Staging média simultané ≤544 MiB (MP4 source + MP4 temporaire, rapports exclus); buffers JSON ≤8 MiB. Vidéo ≤300 s/9 000 frames/30 fps moyen; un thread et deadline coopérative ≤600 s. Les écarts AAC/vidéo et AAC/PCM sont recalculés exactement et bornés à 1 024 samples; ils sont comparés au rapport J156. Six processus max; captures subprocess cumulées ≤4 MiB; trois listings ≤512 KiB chacun; probes ≤256 KiB chacune; stderr remux ≤1 MiB. | Comparer valeurs numériques manifestes, constantes, schémas et docs; recalculer les sommes; confirmer que la deadline coopérative ne prétend pas préempter une lecture système déjà bloquée. |
| Utilisation locale/licence | Opération locale après approbation, aucun contact Vast.ai, réseau, SSH, GPU, téléchargement ou installation. Licence FFmpeg dépend de la configuration du build; le projet est LGPL par défaut avec composants optionnels GPL possibles. | Vérifier les affirmations docs et benchmark, sans ajouter de dépendance/code FFmpeg. |

## Scénarios comportementaux différés

| Scénario | Résultat requis | État |
| --- | --- | --- |
| Approval absent, faux, clé supplémentaire, type erroné ou hash MP4/rapport périmé | Refus avant tout processus et aucune sortie. | `DEFERRED_USER` |
| Rapport J156 invalide, périmé ou profil non fMP4; boîte fragmentée absente/ordre incohérent | Refus fermé, aucune source modifiée et aucun artefact partiel. | `DEFERRED_USER` |
| Flux manquant, additionnel, inversé, codec/profil différent, métadonnée temporelle absente ou divergente | Refus; aucun flux n'est converti ou mappé implicitement. | `DEFERRED_USER` |
| Source standard au lieu de fMP4 ou structure fMP4 malformée/ambiguë/dépassant les caps | Refus fermé durant prévalidation. | `DEFERRED_USER` |
| Codec vidéo non accepté par le conteneur, muxer MP4 ou option `faststart` absent | Échec de listing/remux sans retry, fallback, installation ni publication. | `DEFERRED_USER` |
| MP4 de sortie avec `moof`, `moov` absent/après `mdat`, flux ou PTS/durée/counts changés | Rejet avant publication du MP4 et du rapport. | `DEFERRED_USER` |
| Sortie dépassant 272 MiB, captures/logs dépassant leur cap ou deadline dépassée | Sous-processus arrêté autant que possible; staging nettoyé, aucune publication. | `DEFERRED_USER` |
| Métadonnées de conteneur ou chapitres | Leur omission est reflétée dans le rapport; les flux source restent inchangés. | `DEFERRED_USER` |

## Limites de validation

- Aucun test ou build n'est ajouté/exécuté; aucun import ou runtime OWOW/plugin/CLI.
- Aucun MP4/AAC/WAV utilisateur n'est ouvert; aucun FFmpeg/ffprobe réel,
  réseau, API/Vast.ai, SSH, modèle, téléchargement ou GPU n'est utilisé.
- L'acceptance est une grille et une revue statique, pas une preuve du mux réel.
  L'approbation, les hashes, l'absence de partials, le support codecs et les
  lecteurs réels restent **`DEFERRED_USER`**.
