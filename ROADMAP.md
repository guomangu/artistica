# Roadmap OWOW — framework universel de contenu

- [x] **Jalon 1 — Architecture bidirectionnelle & contrats** (`DONE`)
  - Définir les artefacts universels, capacités de plugins, transformations
    aller/retour, provenance, immutabilité humaine et limites de réversibilité.
    Livré : contrat de graphe, workflows et 4 schémas JSON; contrôle statique
    propre. Les validations d'exécution restent différées jusqu'à la fin.
- [x] **Jalon 2 — Noyau du graphe & registre de projets** (`DONE`)
  - Planification de chemins, manifestes, checkpoints, cache et reprise à toute
    étape; aucun lancement du projet pendant le développement. Livré : moteur
    de planification, registre de plugins, stockage JSON/SQLite et formateur;
    revue statique propre, exécutions différées.
- [x] **Jalon 3 — Adaptateurs déterministes multimodaux** (`DONE`)
  - Définir un socle utile pour texte, images, audio, vidéo, 3D/CAO et
    documents, avec dépendances optionnelles et capacités explicites. Livré :
    dix handlers déterministes texte/JSON/CSV/SVG, sondages structurels bornés
    PNG/JPEG/WAV/glTF/GLB/STL et inventaire lazy des plugins. Les codecs,
    rendus vidéo et décodages 3D restent des plugins facultatifs indisponibles.
    Revue statique propre; aucun test ni lancement.
- [x] **Jalon 4 — Moteur d'exécution multimodal borné et reprise** (`DONE`)
  - Exécuter explicitement les étapes planifiées, relier les ports aux artefacts,
    écrire sorties et provenance, enregistrer chaque étape et reprendre un plan
    depuis un checkpoint. Livré : runtime explicite, batches multi-sorties,
    quotas, approbations par digest, checkpoints vérifiés, publication no-clobber
    progressive et reprise sûre des runs interrompus. Revue statique achevée;
    aucun test, import ou lancement. Les opérations multimédias restent
    facultatives et dépendent des plugins disponibles.
- [x] **Jalon 5 — Interface opérateur, lifecycle plugins & réutilisation** (`DONE`)
  - Fournir les commandes de découverte, aperçu, planification, consentement,
    exécution, pause/reprise et export, avec kit de création de plugins et
    exemples bidirectionnels couvrant texte, vidéo et 3D via le graphe. Relier
    explicitement les entrypoints consentis aux handlers; fournir un
    `ExecutionContext` et une clé d'idempotence stable avant d'autoriser les
    effets de bord; intégrer le cache inter-runs uniquement lorsque hashes,
    versions, provenance et sorties vérifiées concordent. Les codecs/IA restent
    optionnels et désactivés pendant le développement. Livré : CLI/service,
    activation liée au fingerprint, gate approbation exact, pause sûre,
    `skipped_cache` persistant et grilles d'acceptation. Revue statique achevée;
    les validations comportementales restent différées.
- [x] **Jalon 6 — Packaging reproductible, sécurité & préparation à la livraison** (`DONE`)
  - Auditer les frontières d'import, chemins, fichiers, limites mémoire, coûts,
    provenance et extensions; compléter les guides, l'inventaire des capacités
    natives/optionnelles et la grille de validation différée. Ajouter un
    `pyproject.toml`, un chemin d'installation sans dépendance multimédia lourde
    et des instructions reproductibles pour checkout et environnement installé;
    documenter les limites de confinement et vérifier statiquement les messages,
    schémas, licence des inspirations et parcours de démarrage. Livré : paquetage
    Python sans dépendance runtime, six schémas installés comme ressources,
    guides checkout/installation, audits chemins/stockage/plugins et grille
    d'acceptation. Revue statique achevée; aucun import ou lancement d'OWOW,
    aucun test, build ou installation. Les validations comportementales restent
    `DEFERRED_USER`.
- [x] **Jalon 7 — Initialisation CLI d'un premier projet** (`DONE`)
  - Ajouter une commande `owow --project PATH init` qui crée le manifeste
    versionné et le registre SQLite avec des valeurs sûres par défaut, sans
    écraser un dossier, manifeste ou registre existant. Documenter checkout et
    installation. Livré : identifiant et titre dérivés/surchargés, politiques
    humaines et ressources prudentes, création stricte no-clobber, messages
    filtrés, guide et grille statique. Les validations comportementales restent
    `DEFERRED_USER`; aucun test, build, import ou lancement d'OWOW.
- [x] **Jalon 8 — Enregistrement local d'artefacts humains** (`DONE`)
  - Ajouter `owow --project PATH artifact add` pour enregistrer un fichier
    régulier déjà présent dans le projet, avec métadonnées explicites ou une
    description opaque prudente. Calculer taille et SHA-256 par blocs, refuser
    URI distantes, liens symboliques, chemins hors projet et conflits, puis
    conserver `owner=human`, `locked=true`, `overwrite_policy=never`. Ne pas
    copier, modifier ou supprimer les octets source. Le rapport CLI omet le
    chemin. Compléter guide et grille; validations fonctionnelles
    `DEFERRED_USER`. Priorité : I=10, A=10, E=5, S=20; sans cette étape, le
    premier parcours exigeait encore un script Python après `init`. Livré :
    commande `artifact add`, API stockage fd-relative et SHA-256 streaming,
    protection contre chemins/symlinks/hardlinks gérés, verrou humain, rapport
    filtré, guide et grille statique. Revue statique achevée; validations
    comportementales `DEFERRED_USER`.
- [x] **Jalon 9 — Adaptateur vidéo local optionnel** (`DONE`)
  - Combler l'écart relevé par l'audit : le noyau planifie des opérations vidéo,
    mais aucun adaptateur ne sait encore les réaliser. Fournir un plugin de
    référence sans modèle ni dépendance Python média, qui s'appuie uniquement
    sur des exécutables FFmpeg/ffprobe déjà présents : assembler une séquence
    d'images en vidéo et analyser une vidéo en métadonnées et image échantillonnée.
    Les opérations doivent être CPU/locales, borner leurs entrées/sorties,
    déclarer précisément les codecs/conteneurs requis et échouer proprement
    avant le sous-processus si l'exécutable manque. Ne télécharger, installer
    ou lancer aucun outil pendant le développement; aucune validation
    comportementale avant la fin. Priorité audit : I=9, A=10, E=6, S=15.
    Livré : plugin `examples/plugins/ffmpeg_reference/` avec assemblage de
    1–120 PNG en MP4 à 24 fps (maximum 5 s) et analyse d'un MP4 vers un rapport
    JSON et une image PNG au milieu. Entrées, dimensions, pixels, durée, flux,
    tailles et sortie sont bornés dans le handler; l'activation est explicite,
    le cache est désactivé et les pertes sont déclarées. Si un outil manque,
    le run échoue (`handler_failed`) avant Popen. Le code est statiquement revu;
    aucune validation comportementale n'a été exécutée. FFmpeg sert de référence
    d'intégration externe (outil multimédia et interfaces de flux documentés;
    licence LGPL 2.1+ par défaut avec composants/builds GPL possibles) :
    [documentation ffmpeg](https://ffmpeg.org/ffmpeg.html),
    [documentation ffprobe](https://ffmpeg.org/ffprobe.html),
    [licence FFmpeg](https://github.com/FFmpeg/FFmpeg/blob/master/LICENSE.md).
    Aucun code, binaire ou dépendance FFmpeg ne sera repris ou livré.
- [x] **Jalon 10 — Création et analyse de scènes glTF autonomes** (`DONE`)
  - Combler le second écart visible dans le parcours utilisateur : le noyau ne
    fait encore que sonder glTF/GLB et ne crée ni n'analyse la géométrie.
    Fournir un adaptateur déterministe CPU, sans modèle ni dépendance 3D Python,
    qui synthétise un mesh glTF 2.0 depuis une spécification JSON bornée et
    déconstruit un sous-ensemble déclaré de glTF autonome en rapport structuré.
    Déclarer explicitement les primitives, buffers/accessors, tailles, limites,
    pertes et formats non pris en charge; refuser les buffers/ressources
    externes et les fichiers hors budget. Pas de rendu vidéo ou d'interprétation
    sémantique dans ce jalon. Priorité audit : I=9, A=10, E=6, S=15. Référence
    officielle : [spécification glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html);
    son dépôt publie des sources sous plusieurs licences, dont CC-BY-4.0 pour
    les sources de la spécification; OWOW ne copie ni code ni texte de la spec :
    [licences Khronos glTF](https://github.com/KhronosGroup/glTF/blob/main/LICENSE.adoc).
    Livré : plugin `examples/plugins/gltf_reference/` qui synthétise un mesh
    TRIANGLES à partir de JSON structuré et analyse un sous-ensemble glTF 2.0
    autonome avec buffer base64. Les caps JSON/glTF/buffer, sommets/triangles,
    types d'indices uint16, champs, offsets/accessors et pertes sont alignés
    entre manifeste, handler et docs. Revue statique achevée; aucun JSON Schema,
    plugin ou rendu n'a été exécuté; validations comportementales `DEFERRED_USER`.
- [x] **Jalon 11 — Rasteriseur CPU glTF vers images** (`DONE`)
  - Fermer le raccord manquant entre le mesh glTF de J10 et le packager vidéo
    de J9 : produire une séquence déterministe de 24 PNG orbitaux à partir du
    profil glTF J10, directement réutilisable par le port d'images de J9. Le
    renderer sera écrit avec la bibliothèque standard, sans application 3D,
    codec, modèle, dépendance ajoutée, GPU, réseau ou téléchargement. Limiter la
    sortie à 320×320 et 24 frames, rejeter plus de 256 triangles ou dépasser un
    budget de 500 000 pixels testés par frame, et borner les octets PNG de chaque
    image ainsi que le total. La sortie forme un batch ordonné de 24 nouveaux
    artefacts PNG; matériaux, textures, animations importées et GLB restent hors
    profil. Toute entrée incompatible échoue avant publication finale. Priorité
    audit : I=10, A=10, E=9, S=11,1. Benchmark évalué : le manuel Blender décrit
    le rendu headless avec contrôle des threads, mais Blender est une
    application séparée sous GPL-3.0; ce chemin est écarté pour garder le rendu
    autonome et léger sur le poste 8 Go. Aucun code, binaire, asset ou addon
    Blender n'est repris : [documentation Blender](https://docs.blender.org/manual/en/latest/advanced/command_line/render.html),
    [licence Blender](https://github.com/blender/blender/blob/main/COPYING).
    Livré dans `examples/plugins/gltf_raster_reference/` : contrat
    `scene3d.render.gltf-to-png-sequence`, 24 PNG RGB8 de 320×320 ordonnés,
    sortie `AdapterOutputBatch` compatible avec J9. Le profil limite le glTF à
    8 Mio, son buffer à 4 Mio, 10 000 sommets, 256 triangles et des coordonnées
    absolues ≤1 000 000; chaque frame teste au plus 500 000 pixels candidats.
    Chaque PNG est ≤512 Kio et le lot ≤12 Mio. Les faces dégénérées sont
    refusées; consentement plugin et approbation par opération sont requis; le
    cache est désactivé car zlib n'est pas fingerprintée. Pas de confinement dur
    CPU/RSS; une panne du stockage pendant la publication séquentielle peut
    laisser des sorties non finales. Revue statique achevée; validations
    fonctionnelles et visuelles `DEFERRED_USER`. Commit d'intégration :
    `ae4aeb2`.
- [x] **Jalon 12 — Audio PCM WAV local bidirectionnel** (`DONE`)
  - Combler le dernier grand trou natif constaté dans l'audit multimodal : WAV
    n'est encore que sondé structurellement. Ajouter un plugin local en
    bibliothèque standard qui crée un WAV PCM16 canonique depuis un score JSON
    borné et déconstruit un WAV PCM16 strict en métadonnées et échantillons PCM
    exploitables, avec une opération de réassemblage vers WAV. Plafonner durée,
    fréquence d'échantillonnage, canaux, nombre d'événements, tailles d'entrée
    et de sortie; signaler les pertes de conteneur et refuser les formats
    compressés, flottants ou hors profil. Aucun échantillon ne sera joué et
    aucune compréhension de parole ou musique ne sera promise. Pas de modèle,
    paquet audio, périphérique, réseau ou téléchargement. Priorité audit :
    I=9, A=10, E=8, S=11,25. Benchmark : le module Python `wave` standard gère
    PCM non compressé et IEEE float, et n'a supporté WAVE_FORMAT_EXTENSIBLE PCM
    qu'à partir de Python 3.12; OWOW reste compatible Python 3.10, donc le
    contrat visera un sous-ensemble WAV classique explicite :
    [documentation Python wave](https://docs.python.org/3/library/wave.html).
    libsndfile couvre bien plus de formats mais reste une bibliothèque native
    sous LGPL 2.1 ou LGPL 3; elle est écartée du noyau léger :
    [présentation et licence libsndfile](https://github.com/libsndfile/libsndfile/blob/master/docs/index.md).
    Livré dans `examples/plugins/pcm_wav_reference/` : score JSON structuré
    vers WAV PCM16, analyse WAV vers octets PCM exacts et métadonnées, puis
    réassemblage WAV canonique. Le profil strict accepte seulement RIFF/WAVE
    PCM16 classique; durée ≤30 s, 8–48 kHz, mono/stéréo, événements ≤64,
    échantillons PCM ≤5 760 000 octets, métadonnées ≤16 384 octets et entrées
    agrégées ≤5 776 384 octets. La forme d'onde est un signal carré à 50 %,
    sans lecture audio ni interprétation de prose, musique ou parole. Revue
    statique achevée; toutes validations comportementales restent
    `DEFERRED_USER`. Aucun test, build, import ou lancement OWOW/audio.
- [x] **Jalon 13 — Pont audiovisuel PNG/WAV ↔ MP4** (`DONE`)
  - Fermer le raccord entre le renderer 3D→PNG de J11, le synthétiseur WAV
    structuré de J12 et le packager vidéo silencieux de J9. Étendre le plugin
    FFmpeg optionnel par deux contrats distincts : assembler une séquence PNG
    et une piste WAV bornée en MP4 audiovisuel; extraire d'un MP4 une piste
    audio sélectionnée explicitement vers WAV PCM16 canonique, compatible avec
    J12. Préserver les opérations vidéo existantes. Borner conteneur, durée,
    fréquence, canaux, résolution, threads, mémoire temporaire, délai et
    octets; rejeter les flux ambigus/absents et les durées incompatibles avant
    publication. Déclarer la recompression AAC avec perte à l'assemblage et le
    rééchantillonnage éventuel à l'extraction; aucune promesse de fidélité du
    bitstream original. FFmpeg ne sera ni installé ni lancé pendant le
    développement. Priorité audit : I=9, A=10, E=6, S=15. Benchmark officiel :
    le mapping explicite des flux et le muxer RIFF/WAVE fournissent les
    primitives d'interopérabilité; les builds FFmpeg peuvent intégrer des
    composants GPL et leur licence varie selon la configuration. OWOW gardera
    FFmpeg optionnel, externe, avec consentement explicite et sans binaire/code
    repris : [documentation FFmpeg](https://ffmpeg.org/ffmpeg.html),
    [formats FFmpeg](https://ffmpeg.org/ffmpeg-formats.html),
    [licence et configurations FFmpeg](https://ffmpeg.org/legal.html).
    Livré dans `examples/plugins/ffmpeg_reference/` avec
    `video.synthesize.png-sequence-wav-to-mp4` et
    `audio.analyze.mp4-stream-to-pcm16-wav`. Le mux exige avant FFmpeg la
    durée exacte `pcm_frame_count × 24 == image_count × sample_rate`, mappe les
    flux PNG/WAV explicitement et limite l'entrée agrégée à 136 Mio. Il crée
    un MP4 MPEG-4 Part 2 + AAC, jusqu'à 256 Mio; l'encodage est déclaré avec
    pertes. L'extraction choisit un index audio global 0–7 explicitement,
    refuse les pistes complètes de plus de 30 s, les flux source hors 192 kHz/8
    canaux ou durées absentes/non finies, puis crée du WAV PCM16 J12 entre
    8–48 kHz mono/stéréo, sans prétendre restaurer le bitstream compressé.
    Les opérations FFmpeg externes restent optionnelles, avec approbation par
    opération et cache désactivé; budgets d'entrées, de sortie, de staging,
    threads et délai sont documentés, sans confinement dur CPU/RSS. Revue
    statique achevée et `git diff --check` propre; toutes validations
    comportementales restent `DEFERRED_USER`. Aucun test, build, import,
    lancement OWOW, exécution FFmpeg/ffprobe ou média.
- [x] **Jalon 14 — Sous-titres WebVTT ↔ piste texte MP4** (`DONE`)
  - Le nouvel audit confirme que le graphe relie maintenant 3D→PNG→MP4 et
    MP4→WAV, mais n'a pas encore d'arête de texte temporel entre contenu écrit
    et vidéo. Étendre le plugin FFmpeg optionnel par deux contrats : MP4 +
    fichier WebVTT borné → MP4 avec piste texte `mov_text`, en conservant les
    flux vidéo/audio explicitement mappés; MP4 → WebVTT depuis un flux de
    sous-titres textuel sélectionné explicitement par index global. Borner
    octets, nombre de cues, durées et index de flux; valider les cues avant
    mux, refuser les flux bitmap/non textuels, les index ambigus et les
    timestamps hors durée vidéo; protéger toutes les opérations par consentement
    et approbation explicite. Documenter les pertes de styles/métadonnées et le
    fait que ce flux ne fait ni OCR, ni transcription, ni résumé. Les sorties
    VTT sont des textes horodatés réutilisables dans le graphe; le MP4 source
    reste immuable. Priorité audit : I=10, A=10, E=6, S=16,7, car la vidéo↔texte
    est un manque explicite du parcours demandé et réutilise le plugin externe
    déjà consenti sans modèle ni dépendance ajoutée. Benchmark FFmpeg : les
    formats WebVTT sont déclarés muxés/démuxés/encodés/décodés; `-map` permet
    de choisir manuellement les streams plutôt que le choix automatique. Les
    builds et codecs disponibles varient, et la licence FFmpeg dépend de sa
    configuration : [formats FFmpeg](https://ffmpeg.org/ffmpeg-formats.html),
    [formats et codecs pris en charge](https://ffmpeg.org/general.html),
    [mapping manuel](https://ffmpeg.org/ffmpeg.html),
    [licence FFmpeg](https://ffmpeg.org/legal.html). Aucun code ou binaire
    externe n'est repris. Livré dans `examples/plugins/ffmpeg_reference/`
    sous les contrats `video.synthesize.webvtt-to-mp4` et
    `video.analyze.mp4-subtitles-to-webvtt`. Le premier ajoute un WebVTT strict
    en `mov_text`, copie l'unique vidéo et tous les flux audio mappés; le second
    exige l'index global 0–7 d'un flux `mov_text` et émet un artefact texte
    `text/vtt`. Le profil d'entrée accepte uniquement des MP4 ISO déclarés et
    refuse QuickTime MOV, les flux bitmap, les cues avec markup/styles/settings,
    et les cues désordonnés ou chevauchants. Les durées conteneur et vidéo
    doivent être toutes deux présentes, finies, positives et ≤300 s; la fin
    d'un cue ne peut dépasser la plus courte. Le mux conserve les flux vidéo et
    audio explicitement mappés mais omet les autres flux, chapitres et
    métadonnées. Consentement plugin, approbation par opération, cache désactivé,
    caps, pertes et limites d'isolation sont déclarés. Revue statique achevée,
    `git diff --check` propre; validations comportementales `DEFERRED_USER`.
    Aucun test, build, import, lancement OWOW ou appel FFmpeg/ffprobe.
- [x] **Jalon 15 — Maillage Wavefront OBJ ↔ glTF embarqué** (`DONE`)
  - L'audit constate que le seul créateur de mesh de référence consomme une
    géométrie JSON structurée; il n'existe pas encore de chemin depuis un
    fichier 3D textuel interopérable ni vers celui-ci. Étendre les adaptateurs
    3D par deux opérations déterministes stdlib : parser un sous-ensemble
    Wavefront OBJ textuel vers un glTF 2.0 autonome, et déconstruire le profil
    glTF embarqué vers un OBJ canonique. Cela ajoute un chemin texte structuré
    →maillage→PNG→MP4 via J11/J9 et un retour maillage→texte, sans prétendre
    interpréter la prose naturelle. Borner octets, sommets, triangles et
    coordonnées; supporter seulement des sommets `v` et faces triangulaires
    `f` à indices positifs; refuser matériaux/MTL externes, textures, UV,
    normales, groupes, quads/n-gons, courbes, indices négatifs ou directives
    inconnues plutôt que perdre silencieusement des données. Reutiliser les
    caps glTF existantes, rendre les pertes float32 explicites et garder les
    sorties compatibles avec le rasterizer seulement dans son profil ≤256
    triangles. Priorité audit : I=10, A=10, E=6, S=16,7, car la géométrie OBJ
    textuelle est un point d'entrée courant et le maillage rejoint directement
    le chemin rendu local. Benchmark : la Library of Congress décrit OBJ comme
    un format ASCII structuré, orienté échange, dont `v`/`f` sont les records
    les plus courants; les références `tinyobjloader` sous licence MIT montrent
    l'étendue MTL/freeform/attributs, mais C++/C natif ajoute une intégration
    superflue pour le profil local borné. OWOW implémentera son propre sous-
    ensemble Python stdlib sans copier leur code ni leurs assets :
    [description OBJ de la Library of Congress](https://www.loc.gov/preservation/digital/formats/fdd/fdd000507.shtml),
    [référence TinyObjLoader](https://github.com/tinyobjloader/tinyobjloader),
    [licence MIT](https://github.com/tinyobjloader/tinyobjloader/blob/release/LICENSE).
    Livré dans `examples/plugins/obj_reference/` avec
    `scene3d.synthesize.wavefront-obj-to-gltf` et
    `scene3d.analyze.embedded-gltf-to-wavefront-obj`. Le profil UTF-8 strict
    limite l'entrée à 8 Mio, 100 000 lignes physiques et 64 Kio par ligne;
    rejette tout BOM et n'accepte que `v` et `f` triangulaires à indices
    positifs déjà déclarés, avec 3–10 000 sommets, 1–10 000 triangles et
    coordonnées ≤1 000 000. La sortie respecte le profil embedded glTF J10,
    buffer ≤4 Mio et JSON ≤8 Mio; l'export OBJ refuse les coordonnées hors
    profil et conserve les valeurs float32 avec neuf chiffres significatifs.
    Manifest, handler, guide et grille statique sont intégrés dans le commit
    `50cb243`. La composition J11 exige toujours ≤256 triangles et rejette
    séparément les faces dégénérées. `git diff --check` propre; validations
    fonctionnelles `DEFERRED_USER`. Aucun test, build, import OWOW, CLI,
    runtime, rendu, modèle, VastAI, outil média ou téléchargement.
- [x] **Jalon 16 — Extraction vidéo vers séquence d'images** (`DONE`)
  - Le dernier audit du plugin FFmpeg constate que `video.analyze.metadata-and-frame`
    ne produit qu'une seule frame médiane, ce qui ne permet pas de poursuivre
    un montage vidéo en tant que séquence d'images réutilisable. Ajouter une
    opération d'analyse MP4→PNG ordonnés avec fenêtre et cadence explicites,
    jusqu'à 120 images, pour pouvoir reprendre le graphe depuis un extrait
    vidéo et recomposer ces images par J9 ou J13. Mapper explicitement le flux
    vidéo; borner conteneur, dimensions, durée, entrée/sortie agrégées, octets
    par image, espace temporaire, délai et threads; rejeter les fenêtres hors
    durée et les lots incomplets plutôt que publier une séquence partielle.
    Déclarer la perte du bitstream, des timestamps non sélectionnés, de l'audio
    et des représentations originales. L'extraction reste un plugin FFmpeg
    externe facultatif avec consentement/approbation explicites; ne jamais
    lancer ou installer FFmpeg durant le développement. Aucun OCR,
    transcription, résumé ou reconstruction de contenu n'est inféré.
    Priorité audit : I=9, A=10, E=6, S=15. Le muxer image2 de FFmpeg peut
    émettre une séquence numérotée; sa documentation montre aussi l'extraction
    échantillonnée en cadence constante. Les constructions et codecs FFmpeg
    peuvent avoir des licences différentes selon les options compilées :
    [documentation image2](https://ffmpeg.org/ffmpeg-formats.html),
    [documentation FFmpeg](https://ffmpeg.org/ffmpeg.html),
    [licence FFmpeg](https://ffmpeg.org/legal.html). Aucun code, binaire ou
    asset externe ne sera repris. Livré dans `examples/plugins/ffmpeg_reference/`
    sous `video.analyze.mp4-to-png-sequence`: une fenêtre MP4 ISO de cinq
    secondes, commencée entre 0 et 295 000 ms, produit exactement 120 PNG
    ordonnés à 24 fps. Le handler exige un flux vidéo unique, mappe `0:v:0`,
    borne MP4 à 128 Mio, dimensions à 1920×1080, PNG à 32 Mio chacun/128 Mio
    cumulés, staging à 256 Mio, délai à 60 s et un thread. Il valide les
    signatures, chunks, IHDR/dimensions, CRC, IDAT/IEND et la cardinalité avant
    de retourner `AdapterOutputBatch`; il ne décompresse pas les pixels. Les
    fichiers temporaires restent jusqu'au drainage des sorties et sont fermés
    en erreur/abandon. Le cache est désactivé et les pertes de cadence/audio/
    timestamps sont explicites. Le commit d'intégration est `11b0fcb`;
    `git diff --check` propre, validations comportementales `DEFERRED_USER`.
    Aucun test/build/import/CLI/runtime/handler/plugin/FFmpeg/ffprobe/média,
    modèle, VastAI ou téléchargement.
- [x] **Jalon 17 — STL binaire ↔ glTF embarqué** (`DONE`)
  - Le white paper demande des exports STL pour goodies et impression 3D, mais
    OWOW ne fait actuellement qu'identifier la structure STL; la seule
    conversion de maillage prend OBJ. Ajouter un plugin Python standard-library
    optionnel qui lit un sous-ensemble binaire STL borné vers le glTF autonome
    J10 et exporte ce profil glTF en STL binaire. Accepter de 1 à 10 000
    triangles et 3 à 10 000 sommets distincts, limiter les coordonnées à
    ±1 000 000 et le STL à 500 084 octets, vérifier que le fichier binaire fait
    exactement `84 + 50*N`
    octets et refuser le texte ASCII, les attributs couleur/non nuls et tout
    fichier tronqué ou surlong. Dédupliquer les sommets float32 identiques
    uniquement si le mesh reste dans la limite J10 de 10 000 sommets; préserver
    ordre et winding des triangles. Rejeter les normales non finies; les
    normales valides d'entrée, l'en-tête, les unités absentes et métadonnées ne
    seront pas conservées. Borner le glTF d'entrée à 8 Mio et son buffer
    embedded à 4 Mio, conformément à J10. Pour l'export, produire des normales
    de facettes depuis les triangles ou zéro pour une face dégénérée; ne revendiquer ni
    étanchéité, ni manifold, ni qualité/imprimabilité du mesh. Documenter les
    pertes, l'ambiguïté d'unité STL et les caps J11/J10, sans charger de slicer,
    CAD, modèle ou outil externe. Priorité audit : I=9, A=10, E=7, S=12,9.
    La Library of Congress décrit STL comme un maillage de facettes triangulées
    et note la prévalence de la forme binaire; `numpy-stl` (BSD-3-Clause) et
    Trimesh (MIT, Python avec dépendances optionnelles) offrent des références
    plus larges, mais OWOW garde son plugin borné en bibliothèque standard.
    Aucun code, binaire ou asset n'est repris :
    [description STL binaire de la Library of Congress](https://www.loc.gov/preservation/digital/formats/fdd/fdd000505.shtml),
    [description STL générale](https://www.loc.gov/preservation/digital/formats/fdd/fdd000504.shtml),
    [numpy-stl et sa licence](https://github.com/wolph/numpy-stl),
    [Trimesh](https://github.com/mikedh/trimesh),
    [spécification glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html).
    Aucun test ou outil média ne sera exécuté; validations `DEFERRED_USER`.
    Livré dans `examples/plugins/stl_reference/` avec
    `scene3d.synthesize.binary-stl-to-gltf` et
    `scene3d.analyze.embedded-gltf-to-binary-stl`. Le parseur accepte seulement
    les 80 octets d'en-tête + compte little-endian + records binaires exacts
    (1–10 000 triangles; ≤500 084 octets), refuse attributs non nuls et
    marqueurs `COLOR=`/`MATERIAL=` insensibles à la casse, et déduplique les
    sommets par leurs 12 octets float32 tout en gardant +0/-0 distincts. Le
    profil J10 impose jusqu'à 10 000 sommets distincts, coordonnées ≤1 000 000,
    buffer glTF ≤4 Mio et JSON ≤8 Mio. Le retour régénère normales unitaires
    et en-tête; un triangle dégénéré reçoit une normale nulle. Aucune garantie
    d'unité/manifold/étanchéité/imprimabilité. Manifeste, handler, guides et
    grille statique sont intégrés dans `b1afbbe`; `git diff --check` propre,
    validations `DEFERRED_USER`. Aucun test/build/import/CLI/runtime/handler/
    plugin/média/CAD/slicer/modèle/VastAI/téléchargement.
- [x] **Jalon 18 — STL ASCII ↔ glTF embarqué** (`DONE`)
  - Le plugin STL facultatif ajoute les deux opérations inverses
    `scene3d.synthesize.ascii-stl-to-gltf` et
    `scene3d.analyze.embedded-gltf-to-ascii-stl`, en bibliothèque standard.
    L'entrée ASCII 7-bit sans BOM est bornée à 8 Mio, 100 000 lignes physiques
    et 64 Kio par ligne; le profil accepte `solid`, facettes triangulaires
    strictes et `endsolid`, sans commentaires ni extension silencieusement
    ignorée. Les lignes vides sont comptées dans le plafond; le nom final est
    indépendant et facultatif, mais s'il existe il doit correspondre au nom
    initial. Les normales source sont validées puis perdues. Les sommets sont
    bornés à ±1 000 000, quantifiés en float32 et dédupliqués par triplet de 12
    octets : les collisions et sous-débordements sont déclarés, `+0` et `-0`
    restent distincts. Le retour sérialise un ASCII canonique à normales
    recalculées (zéro si dégénéré). Le profil glTF J10 conserve ses caps JSON/
    buffer de 8/4 Mio; aucune unité, étanchéité ou imprimabilité n'est
    inférée. Manifeste, handler, README, guides et grille statique sont
    intégrés au commit `c47bb8d`: 6 fichiers dans 5 répertoires contenant les
    fichiers. `git diff --check 6a5b1aa..HEAD` est propre; validations
    comportementales `DEFERRED_USER`. Aucun test/build/import/CLI/runtime/
    handler/plugin/média/CAD/slicer/modèle/VastAI/téléchargement.
    Benchmark : la Library of Congress décrit la variante ASCII comme texte
    structuré à facettes triangulées; `numpy-stl` (BSD-3-Clause) et Trimesh
    (MIT) servent de repères sans reprise de code, asset ou dépendance :
    [description STL ASCII de la Library of Congress](https://www.loc.gov/preservation/digital/formats/fdd/fdd000506.shtml),
    [fiche STL binaire](https://www.loc.gov/preservation/digital/formats/fdd/fdd000505.shtml),
    [numpy-stl et sa licence](https://github.com/wolph/numpy-stl),
    [Trimesh](https://github.com/mikedh/trimesh),
    [spécification Khronos glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html).
- [x] **Jalon 19 — 3MF Core mesh ↔ glTF embarqué** (`DONE`)
  - L'audit du white paper relève que les goodies et exports d'impression
    demandent `.3mf`, tandis que les seuls ponts actuels de maillage ciblent
    OBJ et STL. Ajouter un plugin Python standard-library facultatif avec
    deux opérations explicites glTF J10→3MF Core et 3MF Core→glTF J10; aucune
    extension 3MF, bibliothèque native, dépendance, modèle, CAD ou slicer.
    Cibler un seul objet triangulaire `model` et un seul élément `build`, sans
    matériaux, composants, transform, métadonnées, thumbnail, protection,
    ressources externes ou extensions. Le package OPC ZIP contient exactement
    les trois parties canoniques `[Content_Types].xml`, `_rels/.rels` et
    `3D/3dmodel.model`; plafonner le ZIP à 8 Mio, le total décompressé à
    8 Mio (manifestes compris), le XML modèle à 8 Mio et chaque manifeste/
    relations à 16 Kio. Refuser les
    entrées ZIP dupliquées, chiffrées, hors méthode Store/Deflate ou hors
    plafond; borner chaque lecture décompressée, puis refuser DTD, entités,
    extensions/éléments/attributs inconnus et toute relation ou cible externe.
    Accepter le glTF strict J10 (JSON ≤8 Mio, buffer embedded ≤4 Mio) et un
    maillage 3MF `model` à 4–10 000 triangles/sommets, coordonnées finies et
    plafonnées après conversion. Vérifier les arêtes manifold à exactement
    deux faces et leur orientation cohérente; chaque composante connexe doit
    avoir une orientation extérieure et un volume signé positif avant émission
    ou acceptation d'un objet 3MF de type `model`. Les faces dégénérées sont
    refusées. Convertir unités explicitement (glTF
    mètres, 3MF valeurs d'unité déclarée ou millimètre par défaut), aligner
    les axes glTF Y-up avec le repère fabrication 3MF Z-up et inverser le
    winding si la transformation d'axes a un déterminant négatif. Préserver
    l'ordre et les positions dans la précision float32 J10; déclarer pertes
    lexicales, métadonnées, scène, unités et conventions d'axes. Ne réparer ni
    ne promettre l'absence d'auto-intersections, la fabricabilité réelle ou
    l'interopérabilité d'extensions. Priorité audit : I=9, A=10, E=9, S=10.
    La spécification actuelle 3MF Core v1.4.0 décrit un package ZIP/OPC, des
    parties XML liées, des unités, meshes triangulaires et contraintes de
    topologie. `lib3mf` (BSD-2-Clause) illustre un lecteur/écrivain large mais
    apporte une implémentation C++ et des dépendances natives; OWOW garde un
    profil local borné sans reprendre code, binaire ou asset :
    [spécification 3MF Core v1.4.0](https://github.com/3MFConsortium/spec_core/blob/master/3MF%20Core%20Specification.md),
    [catalogue officiel des spécifications 3MF](https://3mf.io/spec/),
    [lib3mf](https://github.com/3MFConsortium/lib3mf),
    [licence BSD-2-Clause de lib3mf](https://github.com/3MFConsortium/lib3mf/blob/master/LICENSE),
    [glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html).
    Livré dans `examples/plugins/three_mf_reference/` sous deux opérations
    distinctes glTF J10↔3MF Core mesh. Le plugin standard-library accepte un
    ZIP/OPC borné à trois parties exactes et 8 Mio, ainsi que 8 Mio décompressés;
    contrôles CRC, couverture exacte des membres locaux/centraux, offsets
    contigus, noms ASCII, flags ZIP à zéro et ordre d'entrée arbitraire. Le XML
    n'accepte que les URI OPC/3MF prévues, tout préfixe lié à l'URI exacte,
    aucun DTD/entité/commentaire/PI/texte libre, et une profondeur ≤16. Les
    conversions d'unités/axes et le winding sont explicites; validation fermée
    par arêtes et volume positif par composante avant et après quantification
    float32. Les coques négatives restent refusées; aucune garantie
    d'auto-intersection, de manifoldness aux sommets ou de fabricabilité.
    Manifeste, plugin, README, guides et grille : 7 fichiers dans 4 dossiers
    contenant des fichiers. Intégré au SHA `0417e4b`; `git diff --check
    a7a6891..HEAD` propre. Les validations comportementales restent
    `DEFERRED_USER`; aucun test/build/install/import/CLI/runtime/handler/plugin,
    outil CAD/slicer, média, modèle, VastAI ou téléchargement.
- [x] **Jalon 20 — WebVTT → vidéo de cartons textuels** (`DONE`)
  - L'audit guidé par `CULTURE.md` constate une lacune directe dans la demande
    « texte → vidéo » : J14 ajoute des sous-titres à une vidéo existante, mais
    aucun chemin ne produit de vidéo lorsqu'un texte horodaté est la seule
    source visuelle. Ajouter au plugin FFmpeg facultatif une opération de
    synthèse qui reçoit le WebVTT strict J14, génère un fond uni local puis
    grave les cues avec le filtre `subtitles`; conserver aussi les cues comme
    piste MP4 `mov_text`, pour réutiliser l'extraction inverse J14. Le résultat
    est un carton vidéo silencieux à 640×360, 24 fps, durée ≤30 s; l'entrée VTT
    reste ≤1 Mio/4096 cues, la sortie MP4 ≤63 Mio et le staging agrégé ≤64 Mio.
    Il ne résume, n'interprète
    ni n'illustre la prose. Exiger FFmpeg/ffprobe déjà présents, le filtre
    `subtitles` compilé avec `libass`, l'encodeur `mpeg4`, `mov_text` et le
    muxer MP4; vérifier les capacités avant lancement et échouer sans publier
    si un prérequis manque. Plafonner à un thread, 64 Mio de staging et 60 s;
    aucune installation, aucun modèle, réseau, GPU ou outil média exécuté
    pendant le développement. L'inverse MP4→WebVTT restitue les cues
    textuels admissibles, pas le fond, les pixels, le style, les octets source
    ni le conteneur exact. Priorité audit : I=10, A=10, E=7, S=14,3.
    Benchmark officiel FFmpeg : source `color`, filtre `subtitles` (dépendant
    de libass), WebVTT et licence LGPL 2.1+ avec composants optionnels GPL;
    le build système demeure sous le contrôle de l'opérateur. Aucun code,
    binaire, asset ou dépendance FFmpeg n'est repris. OpenTimelineIO est un
    format/API d'interchange éditorial sous Apache-2.0; son modèle de montage
    général est pertinent mais plus coûteux et ne résout pas seul le chemin
    texte seul→vidéo, donc reporté pour réévaluation ultérieure. Aucun code,
    schéma ou dépendance OTIO n'est repris. Sources :
    [dépôt FFmpeg](https://github.com/FFmpeg/FFmpeg),
    [filtres FFmpeg](https://ffmpeg.org/ffmpeg-filters.html),
    [formats FFmpeg](https://ffmpeg.org/ffmpeg-formats.html),
    [licences FFmpeg](https://ffmpeg.org/legal.html),
    [OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO),
    [licence Apache-2.0](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/main/LICENSE.txt).
    Intégré au SHA `803f9ef`: handler FFmpeg, manifeste, README, deux guides
    d'usage et grille d'acceptation — 6 fichiers dans 7 répertoires hors racine.
    Le profil brûlé rejette les cues contenant accolades ou antislashs, ainsi
    que ceux qui ne couvrent aucun PTS à 24 fps; ces restrictions ne changent
    pas J14. Le résultat est entièrement stagé et validé par ffprobe avant
    exposition, avec indices de flux et durée contrôlés. Revue statique et
    `git diff --check 5854ea9..HEAD` propres; toutes les validations
    comportementales restent `DEFERRED_USER`. Aucun test/build/import/CLI/
    runtime/handler/plugin, FFmpeg/ffprobe, rendu, média, modèle, VastAI ou
    téléchargement n'a été lancé.
- [x] **Jalon 21 — Sous-titres SRT ↔ WebVTT** (`DONE`)
  - L'audit post-J20 du white paper trouve une sortie de distribution
    explicitement promise en `subtitles/*.srt`, alors que seul WebVTT est
    reconnu. Ajouter le plugin facultatif `subtitle_reference`, en bibliothèque
    standard, avec `text.convert.srt-to-webvtt` et
    `text.convert.webvtt-to-srt`; aucune installation, aucun modèle, FFmpeg,
    réseau ou GPU. Profil UTF-8 seulement (BOM UTF-8 optionnel), LF/CRLF lus et
    UTF-8/LF canonique écrit; entrée ≤1 Mio, sortie ≤8 Mio, ≤4096 cues et
    ≤16 Kio de texte par cue. SRT utilise des index positifs strictement
    croissants et horodatages `HH:MM:SS,mmm` (heures `00`–`99`); les cues sont
    triés et non chevauchants, et la sortie les renumérote. Le profil WebVTT
    refuse identifiants, settings, STYLE/REGION/NOTE, markup, overlaps,
    caractères `<`/`>` et références de caractère hors `&amp;`; les ampersands
    textuels sont échappés/décodés explicitement. Les heures et millisecondes
    admissibles sont préservées, mais BOM, fins de ligne, compteurs et graphie
    des temps sont normalisés. Styles et positionnement ne sont pas convertis;
    les deux formats restent du texte temporel, pas des vidéos. Les directions
    sont déclarées séparément dans le graphe; le contrat annonce les pertes
    lexicales et reste borné. Priorité
    audit : I=9, A=10, E=5, S=18. La Bibliothèque du Congrès décrit les
    compteurs, horodatages et sous-titres SRT comme un format texte courant;
    WebVTT/W3C autorise des réglages, blocs et cues qui dépassent ce sous-ensemble.
    Le benchmark `pycaption` propose un modèle Reader/Writer multi-format sous
    Apache-2.0, mais sa dépendance et sa portée générale sont écartées; aucun
    code n'est repris. Sources :
    [description SRT de la Bibliothèque du Congrès](https://www.loc.gov/preservation/digital/formats/fdd/fdd000569.shtml),
    [spécification W3C WebVTT](https://www.w3.org/TR/webvtt/),
    [pycaption](https://github.com/pbs/pycaption),
    [licence Apache-2.0 pycaption](https://github.com/pbs/pycaption/blob/main/LICENSE).
    Intégré au SHA `f24936d`: handler et package stdlib, manifeste, README,
    deux guides d'usage et grille d'acceptation — 7 fichiers dans 7 sous-dossiers
    (8 chemins avec la racine). Les deux sens valident le texte et les temps
    avant exposition; sorties UTF-8/LF bornées, `&amp;` exact dans WebVTT, SRT
    vide et WebVTT vide traités selon les formes canoniques documentées. Les
    styles, positions, chevauchements et détails lexicaux hors profil sont
    refusés/perdus explicitement; aucun changement aux opérations J14/J20.
    Revue statique et `git diff --check fe06c90..HEAD` propres; toutes les
    validations comportementales restent `DEFERRED_USER`. Aucun test/build/
    import/CLI/runtime/handler/plugin, média, modèle, VastAI ou téléchargement
    n'a été lancé.
- [x] **Jalon 22 — Pont de cues karaoké ↔ ASS** (`DONE`)
  - L'audit du white paper retrouve en T8 une sortie `*.ass` produite depuis
    `timeline_sync.json`, sans chemin ASS dans OWOW. Ajouter un plugin Python
    standard-library facultatif avec trois arêtes composables : projection des
    mots de `timeline_sync.json` v2 vers un format canonique
    `owow.karaoke-cues/1.0.0`, synthèse de ce format vers un profil ASS, puis
    extraction du même profil ASS vers les cues. Le JSON canonique conserve le
    texte, les débuts/fins et l'identifiant de voix, mais pas les phonèmes,
    beats, sections, audio source ou plan de coupe. L'ASS utilise un dialogue
    par mot et `\kf` pour le balayage karaoké; son profil strict refuse styles,
    overrides, commentaires et commandes non générés par OWOW. Les temps ASS
    sont au centième de seconde : projection `ROUND_HALF_UP`, écart maximal de
    5 ms par borne, 10 ms par durée, et refus d'intervalles qui deviennent
    nuls. Entrée ≤1 Mio, sortie ≤8 Mio, durée <100 h, ≤4096 mots, texte
    ≤1 Kio par mot et ≤8 lanes actives simultanément. Les cues reçoivent des
    lignes d'affichage déterministes. Aucun rendu, libass, FFmpeg, modèle, installation,
    réseau ou GPU. Priorité audit : I=10, A=10, E=8, S=12,5. Aegisub documente
    les tags karaoke `\k`/`\kf` avant chaque syllabe et leur durée en
    centisecondes; le white paper ne fournit que des bornes au niveau mot, donc
    OWOW n'invente aucune synchronisation phonémique. `pysubs2` confirme le
    bénéfice d'un modèle de cues et d'une conversion ASS, mais sa portée
    générale et sa dépendance sont écartées; licence MIT vérifiée, aucun code,
    texte ou dépendance repris. Références :
    [manuel Aegisub — tags ASS](https://aegisub.org/docs/latest/ass_tags/),
    [documentation pysubs2](https://pysubs2.readthedocs.io/en/latest/).
    Toutes validations comportementales restent `DEFERRED_USER`; aucun test,
    build, import, CLI, runtime, handler, plugin, rendu ou conversion média ne
    sera lancé pendant le développement.
    Livré dans `examples/plugins/karaoke_reference/` avec les contrats
    `text.karaoke.timeline-sync-to-cues`, `text.karaoke.cues-to-ass` et
    `text.karaoke.ass-to-cues`. Le format IR conserve exactement la durée,
    les cues et les speakers dans l'aller-retour; `OWOWDurationCS` restitue la
    piste même sans événement. L'ASS fixe huit styles et huit lanes actives au
    plus, `\kf` au niveau mot, et le parser vérifie byte à byte le profil
    régénéré. Le texte de cue refuse aussi U+2028/U+2029; les clés dupliquées,
    les clés racine/mot hors schéma, les dépassements et les temps non
    représentables sont rejetés sans réordonnancement. 7 fichiers dans 4
    sous-dossiers ont été
    intégrés au SHA `a1d1134`; `git diff --check 860e048..HEAD` est propre.
    Revue statique achevée; toutes validations comportementales restent
    `DEFERRED_USER`. Aucun test/build/install/import/CLI/runtime/handler/plugin,
    FFmpeg/libass/rendu/média/modèle/VastAI/téléchargement n'a été exécuté.
- [x] **Jalon 23 — Standard MIDI File ↔ événements JSON** (`DONE` — SHA `cab8fbc`)
  - L'audit post-J22 confirme un autre manque direct du white paper : T2c
    livre `vocals_aligned.mid`, T2d référence MIDI/pitch, mais OWOW ne lit ni
    n'écrit encore de fichier MIDI. Ajouter un plugin standard-library
    facultatif avec deux arêtes explicites : analyse SMF → IR événementiel JSON
    et synthèse IR → SMF. Le profil cible les types 0 et 1 synchrones, PPQ
    seulement; Type 2 asynchrone, division SMPTE, SysEx et événements meta hors
    profil sont refusés explicitement. Type 0 exige une piste; Type 1 accepte
    1–16 pistes, avec événements ordonnés par tick et pistes conservées. Le
    profil préserve `end_tick`, le PPQ, l'ordre à tick égal, les sept classes
    de messages Channel Voice, track name, lyrics UTF-8, tempo, time signature
    et key signature; tempo/métrique sont limités à la première piste.
    `end_of_track` devient la durée de piste; les delta-time et running-status
    sont ré-émis sous forme canonique. Les VLQ, longueurs de chunks, nombres de
    pistes/messages, timestamps et payloads texte sont strictement bornés;
    seules les entrées/sorties UTF-8/SMF du sous-ensemble déclaré sont traitées.
    Entrée et sortie ≤8 Mio, ≤16 pistes, ≤4 096 événements/piste et ≤32 768
    événements au total; PPQ 1–32 767 et ticks ≤268 435 455. Aucun audio n'est
    synthétisé ou écouté, aucune transcription MIDI depuis WAV, modèle, port
    MIDI, subprocess, réseau, GPU ou outil n'est utilisé. Priorité audit :
    I=10, A=10, E=9, S=11,1. La MIDI Association décrit SMF comme un échange de
    données horodatées, multi-pistes, avec tempos et mesures. Mido sert de
    benchmark Reader/Writer multi-type sous MIT; son chargement généraliste en
    mémoire et sa dépendance ne sont pas repris. Aucun code, texte ou
    dépendance tierce n'est copié. Sources :
    [MIDI Association — Standard MIDI Files](https://midi.org/standard-midi-files),
    [documentation Mido — fichiers MIDI](https://mido.github.io/mido/files/midi.html),
    [licence MIT Mido](https://github.com/mido/mido/blob/main/LICENSE).
    Intégré dans `examples/plugins/midi_reference/` avec les contrats
    `audio.analyze.smf-to-event-ir` et `audio.synthesize.event-ir-to-smf`.
    7 fichiers dans 4 sous-dossiers plus le README racine. Revue statique des
    handlers, manifestes, guides et grille achevée; les flags de réversibilité
    distinguent explicitement la perte de représentation binaire de SMF→IR de
    la conservation de l'IR structurée par IR→SMF. `git diff --check` propre.
    Toutes validations comportementales restent `DEFERRED_USER`; aucun test,
    build, install, import, CLI, runtime, handler, plugin, MIDI, audio, modèle,
    VastAI ou téléchargement n'a été exécuté.
- [x] **Jalon 24 — DXF R12 ↔ IR géométrique 2D** (`DONE` — SHA `5db4bb3`)
  - L'audit post-J23 confirme une lacune directement demandée par le white
    paper : T5B exige un export DXF pour les pièces CAD, et T9 produit
    `drawing.dxf`, alors qu'aucun adaptateur DXF n'est présent dans le graphe.
    Ajouter un plugin optionnel standard-library avec une opération d'analyse
    DXF ASCII R12 vers un IR JSON géométrique 2D canonique et une opération
    inverse qui émet un profil DXF R12 documenté. Le profil cible les primitives
    géométriques 2D bornées et les polylignes simples; il doit rejeter
    explicitement les entités/version/features hors profil, les coordonnées 3D
    et les unités physiques qu'il ne peut pas préserver. Aucun moteur CAD,
    modèle, rasterizer, dépendance tierce ni processus externe. Déclarer les
    pertes de sérialisation et les hypothèses géométriques; ne pas prétendre
    fabriquer un STEP ou valider une pièce imprimable.
  - Priorité post-audit : DXF I=9, A=10, E=6, S=15,0; PDF/documents I=8, A=9,
    E=7, S=10,3; maillages PLY I=7, A=8, E=5, S=11,2; STEP/IGES exacts I=9,
    A=10, E=10, S=9,0. DXF est retenu pour sa demande explicite et sa portée
    2D bornable. Autodesk documente le R12 comme AC1009 et les entités/group
    codes de son DXF; `ezdxf` fournit un benchmark R12 Reader/Writer sous MIT.
    Sa couverture générale et ses dépendances ne sont pas reprises. Aucun code,
    texte ni dépendance tierce n'est copié. Sources :
    [référence officielle Autodesk DXF R12](https://damassets.autodesk.net/content/dam/autodesk/www/developer-network/platform-technologies/autocad-dxf-archive/acad_r12_dxf.pdf),
    [documentation ezdxf R12 Writer](https://ezdxf.readthedocs.io/en/stable/addons/r12writer.html),
    [licence MIT ezdxf](https://github.com/mozman/ezdxf/blob/master/LICENSE).
    Intégré dans `examples/plugins/dxf_reference/` avec les contrats
    `scene2d.analyze.dxf-r12-to-geometry-ir` et
    `scene2d.synthesize.geometry-ir-to-dxf-r12`. 7 fichiers dans 5 dossiers
    contenant des fichiers. La revue primaire statique confirme le handler,
    les groupes/manifeste, les guides, la grille et les liens README; le contrat
    d'analyse référence son opération partenaire tout en déclarant ses pertes,
    et les limites d'extents/vue initiale sont documentées. `git diff --check`
    est propre. Les validations comportementales restent `DEFERRED_USER`;
    aucun test, build, install, import OWOW, CLI, runtime, handler, plugin,
    conversion DXF/CAD, modèle, VastAI ou téléchargement n'a été exécuté.
- [x] **Jalon 25 — PLY ASCII ↔ Wavefront OBJ triangulaire** (`DONE` — SHA `4fb2a01`)
  - L'audit post-J24 constate que le graphe sait déjà transformer un OBJ
    triangulaire vers le glTF autonome J10 et l'inverse, puis que le rasteriseur
    J11 peut relier certains meshes à des images et à la vidéo. Il manque un
    pont depuis les maillages PLY courants. Ajouter un plugin facultatif
    standard-library qui convertit un profil PLY ASCII 1.0 triangulaire vers
    l'OBJ strict déjà accepté par J15 et le reconvertit vers un PLY ASCII
    canonique. Les deux contrats réutilisent les formats `ply-ascii-1.0` et
    `obj` afin de composer dans le graphe vers/depuis le glTF J10. Le profil
    couvre seulement les positions X/Y/Z et indices de faces triangulaires;
    versions binaires, nuages de points, faces non triangulaires, couleurs,
    normales, autres propriétés/éléments, matériaux et unités ne sont pas
    inférés. Les bornes doivent rester compatibles avec le mesh OBJ : 8 Mio,
    100000 lignes physiques, 65536 octets par ligne, 10000 sommets et triangles,
    coordonnées absolues ≤1 000 000. Aucun rendu n'est inclus; J11 garde son
    plafond distinct de 256 triangles et ses contrôles de triangles dégénérés.
    Aucun modèle, téléchargement ou dépendance tierce.
  - Priorité post-audit : PLY ASCII↔OBJ I=8, A=10, E=5, S=16,0; SVG géométrique
    ↔IR J24 I=8, A=9, E=7, S=10,3; PDF/documents I=9, A=10, E=9, S=10,0;
    STEP/IGES B-Rep exacts I=9, A=10, E=10, S=9,0. PLY est retenu pour créer
    un chemin de mesh 3D entrant et sortant qui compose avec OBJ→glTF J10 puis
    le renderer J11, sans dupliquer l'adaptateur glTF. La Library of Congress
    décrit PLY comme format de mesh/point cloud à éléments et propriétés, avec
    encodages ASCII et binaires. Le benchmark `plyfile` Reader/Writer utilise
    NumPy et sa licence est GPL-3.0-or-later; aucune dépendance ou code n'est
    repris. La topologie indexée `POSITION`/triangles de glTF est le contrat de
    composition retenu. Sources :
    [Library of Congress — PLY](https://www.loc.gov/preservation/digital/formats/fdd/fdd000501.shtml),
    [python-plyfile — dépôt et licence GPL-3.0-or-later](https://github.com/dranjan/python-plyfile),
    [spécification Khronos glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html).
    Validations comportementales `DEFERRED_USER`; aucun test, build, install,
    import OWOW, CLI, runtime, handler, plugin, conversion de mesh, rendu,
    modèle, VastAI ou téléchargement ne sera exécuté pendant le développement.
- [x] **Jalon 26 — SVG → JSON de primitives** (`DONE` — SHA `37a99a4`)
  - L'audit post-J25 constate que le noyau sait synthétiser six formes SVG
    depuis `svg_primitive_spec` et sonder la structure XML, mais ne décompose
    aucune forme dessinée. Ajouter un plugin facultatif en bibliothèque
    standard qui analyse un sous-ensemble SVG géométrique et émet exactement
    le JSON `svg_primitive_spec` que l'opération native
    `svg.synthesize.primitives` sait déjà convertir en SVG. Le graphe offre
    ainsi le parcours SVG → JSON de primitives → SVG, sans dupliquer le
    synthétiseur natif.
  - Limiter le profil à une racine SVG simple avec `width`/`height` numériques
    sans unité et un `viewBox` absent ou égal à `0 0 width height`; enfants
    directs parmi `rect`, `circle`, `ellipse`, `line`, `polygon` et `polyline`;
    formes, attributs de géométrie et styles simples admis par le synthétiseur
    natif uniquement. Refuser DTD/entités, ressources externes, XML actif,
    chemins, groupes, transformations, texte, CSS, filtres, animations et
    attributs inconnus. Borne proposée : 8 Mio, 1000 formes, 10000 points,
    profondeur XML 16 et coordonnées absolues ≤1 000 000. Aucune unité
    physique n'est inférée; les commentaires, ordre/forme lexicale XML et
    représentation d'attributs sont perdus. Toute forme hors profil est
    refusée plutôt que supprimée.
  - Priorité post-audit : extraction SVG→spécification native I=9, A=10,
    E=6, S=15,0; PDF/documents I=9, A=10, E=9, S=10,0; STEP/IGES B-Rep exacts
    I=9, A=10, E=10, S=9,0. SVG est retenu pour fermer le trajet d'analyse et
    de synthèse d'un format vectoriel déjà présent dans le noyau, avec une
    sortie directement consommée par son synthétiseur. La spécification W3C
    définit les six formes géométriques prises en charge comme primitives SVG;
    `svgpathtools` (MIT) sert de benchmark pour les chemins Bézier, mais son
    paquet requiert NumPy, svgwrite et SciPy, et reste hors dépendance. Aucun
    code ou texte n'est repris. Sources : [W3C SVG 2 — formes de base](https://www.w3.org/TR/SVG2/shapes.html),
    [svgpathtools — dépôt et licence MIT](https://github.com/mathandy/svgpathtools),
    [déclaration des dépendances de svgpathtools](https://github.com/mathandy/svgpathtools/blob/master/setup.py).
  - Contrat prévu `scene2d.analyze.svg-to-primitives`; port de sortie
    `svg_primitive_spec`, `application/json`, format `json`, compatible avec
    `svg.synthesize.primitives`. Plugin facultatif, sans dépendance, processus
    externe, réseau ou GPU. Validations comportementales `DEFERRED_USER`; aucun
    test, build, install, import OWOW, CLI, runtime, handler, plugin,
    conversion SVG, rendu, modèle, VastAI ou téléchargement ne sera lancé
    pendant le développement.
- [ ] **Jalon 27 — Chemins SVG vers polylignes** (`IN_PROGRESS`)
  - L'audit post-J26 constate que le parcours SVG→primitives→SVG couvre les
    six éléments de base du synthétiseur natif, mais exclut `<path>`, forme
    centrale pour les logos et dessins vectoriels. Étendre l'analyse SVG avec
    un profil borné des commandes M/m, L/l, H/h, V/v, C/c, S/s, Q/q, T/t et
    Z/z; émettre des `polyline`/`polygon` compatibles avec le JSON natif.
  - Aplatir les courbes Bézier cubiques et quadratiques de façon déterministe
    avec une tolérance géométrique maximale documentée de 0,25 unité du
    `viewBox`, une profondeur de subdivision au plus 16, au plus 256 segments
    par courbe, 10000 commandes/segments de chemin et 10000 points agrégés.
    Refuser les arcs elliptiques A/a,
    sous-chemins multiples, commandes inconnues, transformations, unités,
    styles et entités hors du profil J26. Limiter le nombre de commandes et
    les nombres aux caps existants; toutes les sorties restent des artefacts
    neufs, sans texte sémantique ou rendu.
  - Priorité post-audit : chemins SVG M/L/H/V/C/S/Q/T/Z I=10, A=10, E=9,
    S=11,1; PDF/documents I=9, A=10, E=9, S=10,0; STEP/IGES B-Rep exacts
    I=9, A=10, E=10, S=9,0. Le chemin SVG est retenu pour traiter la primitive
    `path` que J26 exclut; les courbes Bézier deviennent explicitement des
    segments approchés, sans ajout de moteur ou dépendance. W3C SVG 2 décrit
    la grammaire des commandes; `svgpathtools` (MIT) offre un benchmark plus
    général de chemins et Bézier mais requiert NumPy, svgwrite et SciPy, et
    n'est pas ajouté. Aucun code, texte ou asset n'est repris. Sources :
    [W3C SVG 2 — chemins](https://www.w3.org/TR/SVG2/paths.html),
    [svgpathtools — dépôt et licence MIT](https://github.com/mathandy/svgpathtools),
    [dépendances de svgpathtools](https://github.com/mathandy/svgpathtools/blob/master/setup.py).
  - Contrat prévu `scene2d.analyze.svg-to-primitives` enrichi avec le profil
    `path`; sortie `svg_primitive_spec` consommée par
    `svg.synthesize.primitives`. Aucun changement de contrat préexistant au
    noyau n'est nécessaire. Toutes les validations comportementales restent
    `DEFERRED_USER`; aucun test, build, install, import OWOW, CLI, runtime,
    handler, plugin, conversion SVG, rendu, modèle, VastAI ou téléchargement
    ne sera exécuté pendant le développement.
- [ ] **Validation comportementale après achèvement** (`DEFERRED_USER`)
  - Tests, exécution locale et intégrations de médias ne seront lancés qu'après
    la fin du développement et sur demande ultérieure de l'utilisateur.
- [ ] **Cycle d'amélioration continue** (`IN_PROGRESS` — Jalon 27)
  - Cycle post-J6 : J7 bootstrap `init` (I=9, A=9, E=2, S=40,5), puis J8
    enregistrement local d'artefacts (I=10, A=10, E=5, S=20). Le dernier audit
    conserve le graphe bidirectionnel, la provenance, les verrous humains, le
    consentement explicite et les limites locales documentées. Aucun
    `BENCHMARKS.md` ni benchmark configuré dans `.env`; [DVC](https://github.com/treeverse/dvc)
    (Apache-2.0) et [`dvc add`](https://doc.dvc.org/command-reference/add)
    confirment l'intérêt du suivi explicite par checksum, adapté à OWOW avec
    SHA-256 et sans dépendance/cache/copie externe. L'import externe par copie
    (I=8, A=9, E=7, S=10,3) est différé pour éviter la duplication de gros
    médias; l'import récursif de dossiers (I=7, A=8, E=8, S=7) est différé pour
    garder l'usage des ressources prévisible. Le sandboxing dur des plugins
    (I=8, A=9, E=10, S=7,2) reste hors du noyau tant qu'aucun besoin d'exécuter
    des plugins non fiables n'est défini. L'audit J9 a constaté que le graphe
    pouvait planifier des opérations vidéo sans adaptateur de référence; le
    jalon ajoute un plugin local facultatif sans modèle. L'audit suivant
    constate que glTF/GLB ne sont que sondés et ne produisent aucune géométrie;
    J10 ajoute une synthèse et une analyse déterministes d'un sous-ensemble
    autonome glTF. Le nouvel audit constate que les scènes créées n'ont pas de
    renderer, donc ne peuvent pas encore rejoindre le packager vidéo; J11
    ajoute un rasteriseur déterministe glTF→PNG en bibliothèque standard vers
    J9. Le dernier audit confirme que l'audio WAV reste sondé sans lire ni
    produire les échantillons; J12 ajoute une chaîne PCM locale structurée pour
    fabriquer, extraire et réassembler des WAV bornés. Le nouvel audit constate
    que le packager vidéo et le WAV restent isolés malgré leurs contrats
    composables; J13 raccorde image + audio vers MP4 puis extrait une piste
    audio explicitement choisie vers WAV borné. Le nouvel audit relève une
    lacune ciblée dans le besoin de vidéo↔texte : les sous-titres textuels
    horodatés n'étaient ni extraits en VTT ni muxés comme piste textuelle. J14
    ajoute ces deux arêtes sans OCR, transcription ou résumé. Le nouvel audit
    constate qu'aucun adaptateur ne prend une géométrie 3D sous forme de fichier
    textuel standard; J15 ajoute OBJ triangulaire borné ↔ glTF autonome afin de
    créer/inspecter du contenu 3D textuel et de rejoindre le renderer. J15 est
    intégré; la revue statique couvre les contrats et limites, les validations
    fonctionnelles restant différées. Le nouvel audit constate que l'analyse
    vidéo ne fournit qu'une image médiane; J16 ajoute un lot fixe de 120 PNG à
    24 fps pour une fenêtre vidéo de cinq secondes, composable avec J9/J13.
    Après J16, l'audit du white paper relève que STL est sondé sans parcours de
    conversion pour la fabrication. J17 a ajouté le sous-ensemble STL binaire ↔
    glTF J10 avec pertes et limites d'imprimabilité explicites. Le nouvel audit
    constate que le noyau reconnaît aussi STL ASCII, mais que cette variante
    reste sans création/analyse; J18 a livré une grammaire ASCII triangulaire
    stricte ↔ glTF, avec noms asymétriques explicites, caps et pertes
    documentés. Le nouvel audit constate que le white paper demande le format
    industriel 3MF alors que le graphe ne le traverse pas encore. J19 a livré
    un profil 3MF Core mesh ↔ glTF J10 en ZIP/XML standard-library, avec
    conversion explicite d'unités/axes et contrôle des prérequis topologiques
    d'un objet 3MF `model`; extensions, matériaux, CAD précis, auto-intersections
    et validation par slicer restent hors profil. L'audit interne fondé sur
    `CULTURE.md` et l'examen des références publiques a sélectionné J20 pour
    relier WebVTT à une vidéo de cartons textuels et garder une piste texte
    extractible. J20 est intégré au SHA `803f9ef`, avec revue statique des six
    fichiers touchés; les essais média restent différés. Le prochain audit
    continue à partir des besoins réels du white paper et de `CULTURE.md`.
    L'audit post-J20 cible le SRT manquant de la chaîne de distribution T8;
    J21 l'a relié à WebVTT par un plugin stdlib strict, sans dépendance, avec
    normalisations et pertes documentées. Il est intégré au SHA `f24936d` après
    revue statique; validations comportementales différées. Le prochain audit
    repart des autres besoins non couverts du white paper et de `CULTURE.md`.
    J22 traite le pont ASS manquant de T8 par une projection
    `timeline_sync.json` → cues canoniques → ASS, avec extraction inverse
    strictement limitée au profil généré. Il est intégré au SHA `a1d1134` après
    revue statique des sept fichiers dans quatre sous-dossiers; aucune
    validation comportementale n'a été exécutée. Le cycle repart maintenant
    d'un nouvel audit des besoins utiles du white paper et de `CULTURE.md`.
    L'audit post-J22 sélectionne J23 pour relier les fichiers MIDI T2c/T2d à
    un IR d'événements réversible et borné. J23 est intégré au SHA `cab8fbc`;
    la revue primaire confirme les liens du
    README, les métadonnées de réversibilité, les références croisées et un
    `git diff --check` propre. Les validations comportementales restent
    différées. L'audit post-J23 compare les lacunes DXF/CAD, PDF/documents,
    PLY et STEP/IGES avec les besoins réels. DXF R12 est sélectionné en J24
    (I=9, A=10, E=6, S=15,0) pour couvrir un format explicitement livré dans
    les plans CAD/Tech Pack du white paper. `CULTURE.md` demande de préserver
    l'architecture composable, éviter les dépendances sans nécessité, auditer
    la documentation et différer les validations comportementales comme le
    demande l'utilisateur. Aucun `BENCHMARKS.md` ni dépôt benchmark n'est
    configuré dans `.env`; le benchmark public ezdxf est consulté pour son
    modèle R12 Reader/Writer et sa licence MIT, sans reprendre de code. Le
    backlog suivant garde PDF/documents, PLY et STEP/IGES à réévaluer après J24.
    J24 est intégré au SHA `5db4bb3`; les quatre worktrees sont propres et
    synchronisés. La revue primaire a aligné la référence du contrat inverse
    et documenté l'absence d'étendues/vue dans la sortie. Aucun test ou outil
    CAD n'a été exécuté. Le cycle repart maintenant d'un audit post-J24 de
    `CULTURE.md`, du white paper et du graphe multimodal existant.
    L'audit post-J24 note une architecture de contrats plugin composables et
    bornés, mais aucune opération géométrique n'extrait les vertex/face d'un
    PLY; le SVG natif se limite à une sonde structurelle et à la synthèse de
    formes. Le white paper demande des exports CAD/PDF, tandis que le cahier
    des charges vise aussi les maillages 3D. Le détour PLY↔OBJ réutilise le
    chemin J15↔J10↔J11 existant sans ajouter un parseur glTF concurrent.
    Aucun `BENCHMARKS.md` ni dépôt benchmark n'est configuré dans `.env`.
    La référence PLY de la Library of Congress confirme les éléments vertex et
    face; `plyfile` est un benchmark généraliste GPL-3.0-or-later avec NumPy,
    non retenu comme dépendance. I=8, A=10, E=5, S=16,0; PDF/documents
    (9×10)/9=10,0; SVG (8×9)/7=10,3; STEP/IGES exacts (9×10)/10=9,0.
    Aucun code ou texte de référence n'est repris.
    Le texte libre→géométrie sémantique, matériaux, textures, CAD précis,
    rendu vidéo intégré et autres codecs seront évalués avant toute sélection.
    Aucun code, cache, asset ou dépendance DVC n'est repris; l'inspiration
    locale Musicamical n'a pas de licence globale vérifiée.
    J25 est terminé au SHA `4fb2a01`; le plugin PLY/OBJ, son manifeste, ses
    guides et sa grille sont intégrés dans 7 fichiers répartis sur 5 dossiers
    contenant des fichiers. Les quatre worktrees sont propres/synchronisés;
    la revue statique primaire et `git diff --check` sont propres, tandis que
    toutes les validations comportementales restent `DEFERRED_USER`. Aucun
    test, build, import, plugin, conversion de média, rendu, modèle, VastAI ou
    téléchargement n'a été exécuté. L'audit post-J25 retient SVG→JSON de
    primitives native pour rendre la géométrie des formes analysable et
    composable avec le synthétiseur SVG natif déjà présent. Le benchmark W3C
    définit les formes simples; `svgpathtools` MIT montre une couverture plus
    générale des chemins mais ajoute NumPy, svgwrite et SciPy. I=9, A=10,
    E=6, S=15,0; PDF/documents=10,0 et STEP/IGES exacts=9,0. Aucun code,
    texte, asset ou dépendance benchmark n'est repris.
    J26 est intégré au SHA `37a99a4`; l'analyse SVG vers
    `svg_primitive_spec` est raccordée au synthétiseur natif pour un trajet
    bidirectionnel borné. 7 fichiers sont intégrés dans 5 dossiers contenant
    des fichiers; dépôt et quatre worktrees propres/synchronisés; revue
    statique primaire et `git diff --check` propres. Les validations
    comportementales restent `DEFERRED_USER`; aucun test, build, import,
    runtime, handler, plugin, conversion ou rendu n'a été exécuté. L'audit
    post-J26 note que les chemins SVG (`<path>`) restent exclus, alors que le
    cahier des charges et le white paper demandent des workflows vectoriels.
    J27 sélectionne les lignes et courbes Bézier vers polylignes, avec
    approximation géométrique, tolérance, profondeur et budget de points
    explicites. Le benchmark W3C SVG 2 fournit la grammaire; `svgpathtools`
    MIT confirme l'étendue générale mais ajoute NumPy, svgwrite et SciPy.
    I=10, A=10, E=9, S=11,1; PDF/documents=10,0; STEP/IGES exacts=9,0.
    Aucun code, texte, asset ou dépendance benchmark n'est repris.

## Contraintes permanentes

- Aucun modèle d'IA ni instance VastAI pendant le développement.
- Ne pas lancer le projet ni les tests avant la fin du développement.
- Concevoir le workflow comme un graphe orientable et composable, pas comme un
  tunnel T0→T9 uniquement.
- Le white paper est une spécification produit subordonnée à ces contraintes.
