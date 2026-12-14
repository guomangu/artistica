# Extraire une fenêtre vidéo en PNG (J16)

Le plugin FFmpeg facultatif
`examples/plugins/ffmpeg_reference/` ajoute
`video.analyze.mp4-to-png-sequence`, une opération d'analyse qui extrait un
lot ordonné de PNG depuis une fenêtre MP4 explicitement positionnée. Elle
complète l'opération J9 `video.analyze.metadata-and-frame`, qui ne fournit
qu'une frame médiane. Pour choisir une fenêtre, J146 ajoute des candidats
`scdet`, puis J147 conserve le PTS signé int64 exact de chaque frame candidate
et le `time_base` du flux; un PTS négatif peut être valide si la source a une
origine temporelle négative. Ces repères doivent être inspectés et corrigés par l'utilisateur
avant leur usage. J16 n'accepte toutefois que `window_start_ms` pour sa fenêtre
de cinq secondes; convertir un PTS en millisecondes est explicite et ne garantit
pas le repérage de la même frame. Le rapport de scènes ne contient aucune image
ni vidéo dérivée; voir le [guide audiovisuel](audiovisual-bridge.md#marqueurs-de-changement-de-plan-dans-un-mp4-jalon-146).

## Fenêtre et sortie fixe

| Élément | Contrat |
| --- | --- |
| Entrée | Un artefact `video.clip`, `video/mp4`, format `mp4` |
| Paramètre requis | `window_start_ms`, entier de 0 à 295 000 inclus, en millisecondes |
| Fenêtre | De `window_start_ms` à `window_start_ms + 5000` ms, fin exclue |
| Cadence | Fixe à 24/1 images par seconde |
| Sortie | Port `frames` contenant exactement 120 `image.raster`, `image/png`, format `png` |
| Flux sélectionné | Explicitement `0:v:0`; aucun autre flux vidéo ou audio n'est utilisé |

Le planner/runtime OWOW planifie actuellement le nombre d'artefacts de sortie
à partir du minimum déclaré par le port. Le contrat J16 fixe donc
`min_artifacts=max_artifacts=120`; il ne permet pas de choisir un nombre
variable d'images. La cadence est également fixe plutôt que paramétrable. La
seule sélection utilisateur est le début de fenêtre. La vidéo et son unique
flux vidéo doivent tous deux avoir une durée mesurée finie, positive et
suffisante pour contenir la fenêtre entière; aucune coupe ou prolongation
silencieuse n'est faite. La plage du paramètre garantit de rester sous le
plafond de durée de 300 secondes; chaque fenêtre est aussi contrôlée contre les
durées réellement mesurées du conteneur et du flux vidéo.

Les 120 sorties sont produites et vérifiées structurellement en staging avant
que le handler retourne le batch. La vérification contrôle pour chaque PNG la
signature, IHDR et dimensions, les limites des chunks et leur CRC, la présence
d'au moins un chunk IDAT et un chunk IEND terminal. OWOW ne décompresse pas
indépendamment les données de pixels PNG. Une sortie absente, supplémentaire,
tronquée ou hors profil fait échouer l'étape sans retourner un batch de frames
incomplet. Le runtime
publie toutefois les artefacts vérifiés séquentiellement : une panne du
stockage pendant cette publication peut laisser des identifiants d'artefacts
partiels liés au run. Le rapport les marque comme non finaux (`outputs_final=false`);
ils ne doivent pas être considérés comme une séquence terminée.

## Profil d'entrée et plafonds

Le handler exige un MP4 reconnu et exactement un flux vidéo. Il refuse les
entrées qui dépassent les limites ci-dessous, ou dont les métadonnées requises
sont absentes ou hors profil.

| Limite | Valeur maximale |
| --- | ---: |
| Taille du MP4 | 128 Mio |
| Durée du conteneur et du flux vidéo | 300 s |
| Flux | 8 |
| Flux vidéo | exactement 1 |
| Largeur / hauteur | 1920 × 1080 |
| Réponse JSON ffprobe | 1 Mio |
| PNG individuel | 32 Mio |
| PNG cumulés par lot | 128 Mio |
| Répertoire temporaire du plugin | 256 Mio |
| Threads FFmpeg | 1 |
| Délai de sous-processus | 60 s |

Le répertoire temporaire du plugin contient une copie bornée de l'entrée et
les fichiers PNG préparés. Le runtime utilise séparément son propre staging
pour publier les artefacts; cet espace temporaire de publication peut
s'ajouter au plafond du répertoire du plugin. Les fichiers sont consommés en
chunks bornés et le répertoire du plugin reste présent pendant la consommation
du batch, puis est nettoyé à la fin ou en cas d'erreur/abandon.

Les exécutables système `ffprobe` et `ffmpeg` doivent déjà être présents. La
découverte, l'inspection, l'aperçu et la planification ne les recherchent pas
et ne lancent aucun processus. Le chemin de chaque exécutable est vérifié au
début du handler, après le consentement au fingerprint du plugin et
l'approbation explicite de l'opération. Aucun outil, codec ou binaire n'est
installé ou téléchargé automatiquement. Les protocoles sont limités à `file`
et `pipe`, les arguments sont transmis séparément sans shell, et aucun réseau
ni GPU n'est nécessaire.

L'estimation de mémoire et le nombre de threads ne confinent pas le CPU ou le
RSS du décodeur natif FFmpeg. La deadline est vérifiée autour des
sous-processus et entre les lectures/écritures; une lecture source ou une
écriture locale bloquée n'est pas interrompue par une limite in-process. Ces
caps réduisent la taille des données et la charge déclarée sans fournir une
sandbox système.

Le cache de cette opération est désactivé : OWOW ne fingerprint pas
l'exécutable FFmpeg, sa configuration ni ses codecs compilés. Un build local
peut manquer du démultiplexeur ou du décodeur nécessaire et le handler échouera
alors fermé, sans artefact final.

## Composition et pertes

Le port de sortie `frames` est du même type que celui pris en entrée par
`video.synthesize.png-sequence-to-mp4` (J9) et
`video.synthesize.png-sequence-wav-to-mp4` (J13). Le lot de 120 images peut
donc servir de source à ces opérations après consentement et planification
explicites. Les assembleurs J9/J13 utilisent eux aussi une cadence fixe de
24 fps; cette composition ne restitue pas les timestamps d'origine.

L'extraction rééchantillonne la fenêtre à 24 fps. Selon la cadence source,
FFmpeg peut écarter ou répéter des images. Le résultat ne conserve que la
fenêtre choisie; il ne représente pas les autres frames, leurs timestamps
exacts, les flux audio ou sous-titres, les métadonnées non sélectionnées ni
les octets/paquets du conteneur MP4. Cette analyse ne restaure pas le MP4 et
n'est pas l'inverse de son assemblage. Aucune reconnaissance visuelle, OCR,
transcription, résumé ou interprétation sémantique n'est effectuée.

## Références et validations différées

Le profil s'appuie sur les options FFmpeg documentées pour les séquences
d'images et la cadence : [formats FFmpeg](https://ffmpeg.org/ffmpeg-formats.html)
et [interface FFmpeg](https://ffmpeg.org/ffmpeg.html). Les codecs disponibles
et les obligations de redistribution varient selon le build; consulter les
[considérations légales FFmpeg](https://ffmpeg.org/legal.html). Aucun code,
binaire ou asset FFmpeg n'est repris ou fourni.

Aucune extraction, lecture média, commande FFmpeg/ffprobe ou validation
comportementale n'est exécutée pendant le développement. Les validations de
fenêtre/cadence, intégrité structurelle des 120 PNG, plafonds, mapping,
erreurs de codec et composition J9/J13 restent **`DEFERRED_USER`** jusqu'à
une demande ultérieure.
