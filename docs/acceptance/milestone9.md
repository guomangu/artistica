# Revue d’acceptation — Jalon 9

## Portée et statut

Cette grille couvre le plugin de référence vidéo local, optionnel, qui assemble
une séquence PNG en MP4 et inspecte un MP4 pour produire des métadonnées
structurelles et une seule image échantillonnée. La revue statique porte sur
le handler intégré (`1acf565`), les versions du manifeste (`82abf7c`,
`831246d`) et les guides (`430d908`, `de80d9f`, `b8b9611`, synchronisés dans
`a37584d`). Les fichiers source déclarent un handler par operation ID du
manifeste; les limites déclarées ont été comparées manuellement aux plafonds
visibles dans le code. **Aucun validateur JSON Schema n’a été exécuté** : cette
lecture ne prouve pas la conformité formelle à tous les schémas ni l’exécution
réelle.

**Toutes les validations fonctionnelles restent `DEFERRED_USER`.** Aucun test
n’est ajouté ou lancé. Aucun build, installation, import du package OWOW, CLI,
application, runtime, handler, plugin, serveur, BrowserOS, média, modèle d’IA,
instance VastAI, téléchargement, rendu ou appel de FFmpeg/ffprobe n’est
effectué. BrowserOS est sans objet pour ce plugin CLI/local. Les validations
comportementales attendront l’achèvement du projet et une demande ultérieure de
l’utilisateur.

## Contrats actuellement déclarés

Le manifeste version `0.1.0` déclare deux opérations avec consentement humain
requis, sans réseau, sans GPU et sans cache :

| Opération | Entrées → sorties déclarées | Limites déclarées | Pertes et portée |
| --- | --- | --- | --- |
| `video.synthesize.png-sequence-to-mp4` | De 1 à 120 PNG ordonnés → un MP4 | 32 Mio/image, 128 Mio cumulés, 1920×1080 et `-max_pixels=2073600`, 24 images/s, durée maximale 5 s, sortie 256 Mio, un thread de filtre/codec, délai global 60 s. Les PNG sont copiés vers un répertoire temporaire privé; leurs lectures sont bornées en blocs. | Cadence fixe et encodage avec perte; les timings originaux, octets PNG et métadonnées non déclarées ne sont pas restitués. Aucun inverse exact n’est déclaré. |
| `video.analyze.metadata-and-frame` | Un MP4 → rapport JSON et une PNG échantillonnée au milieu | Entrée 128 Mio, durée maximale 300 s, 1920×1080 et `-max_pixels=2073600`, 8 flux, JSON 1 Mio, image 16 Mio, un thread de filtre/codec, délai global 60 s. Le MP4 est copié en blocs vers un répertoire temporaire privé. | Le rapport garde seulement un sous-ensemble structurel; une seule frame est extraite. Pas d’audio, OCR, transcription, résumé sémantique ou reconstruction de la vidéo. |

Le manifeste exige des exécutables système `ffmpeg` et/ou `ffprobe` déjà
fournis par l’opérateur. Ce ne sont pas des dépendances Python et aucune
installation n’est automatique. La découverte, l’inspection et la
planification ne vérifient ni n’exécutent de binaire. Après activation
explicitement consentie, le handler résout le binaire requis au début de
l’opération, avant de créer un sous-processus; un binaire absent lève alors une
erreur sûre. Le résultat runtime peut être `failed`; cette grille ne promet
pas un statut `blocked`. La présence du binaire ne garantit ni encodeur ni
muxer compatibles; leur indisponibilité peut faire échouer le processus.

Le manifeste estime la mémoire minimale à 512 Mio et le pic à 1024 Mio, sans
coût externe, réseau ni GPU. Ces chiffres sont des estimations non mesurées et
ne constituent pas des limites RSS. Le manifeste déclare des plafonds d’espace
temporaire (384 Mio pour la synthèse, 160 Mio pour l’analyse); le code borne
explicitement les fichiers source copiés et envoie les résultats par stdout,
mais ne pose pas de quota disque du système de fichiers.

Les plafonds mémoire annoncés sont des estimations. Les streams stdout sont
lus en blocs de 64 Kio dans une file de deux blocs, puis le total d’octets est
contrôlé par sortie. Les commandes statiquement observées utilisent des listes
d’arguments, `shell=False`, `stdin=DEVNULL`, `stderr=DEVNULL`, et une liste
blanche de protocoles `file,pipe`; elles fixent les threads de codec et filtre
à un. La deadline de 60 s est vérifiée entre les opérations et les chunks,
ainsi qu’autour des processus. Elle ne peut pas interrompre un appel
`ArtifactReader.read()` ou une écriture locale bloquée par ce contrôle
in-process. À expiration détectée, erreur ou fermeture d’un générateur, le
handler termine le sous-processus et, sous POSIX, son groupe, puis nettoie ses
répertoires temporaires. Ces garde-fous ne garantissent ni un plafond RSS ni
une isolation CPU; aucun sandbox du décodeur multimédia n’est revendiqué. Les
paramètres opérateur ne sont pas exposés comme options FFmpeg libres.

## Grille des preuves et vérifications différées

| Domaine | Preuve statique observée | Validation fonctionnelle |
| --- | --- | --- |
| Manifeste et registre | Lecture statique : les deux operation IDs sont retournés par `handlers()` et correspondent aux contrats; directions, ports, cardinalités et entrypoint sont visibles dans le manifeste. La découverte/planification ne sonde pas les exécutables. Aucune validation JSON Schema n’a été lancée. | `DEFERRED_USER` — vérifier les capacités, les erreurs de manifeste, l’absence de capacités si le plugin n’est pas chargé et l’échec runtime si un binaire manque. |
| Activation et consentement | Le code retourne seulement le mapping de handlers sans lookup au chargement du module. Le lookup `shutil.which` est appelé dans le handler, après le cycle de consentement du runtime. Plugin en processus, sans sandbox. | `DEFERRED_USER` — confirmer l’ordre réel consentement/import/processus et les invalidations du fingerprint. |
| Binaire absent ou codec indisponible | `_resolve_binary` vérifie le fichier exécutable au début de chaque handler et avant tout `Popen`; une absence lève une erreur sûre avant le sous-processus. Le runtime traduit cette exception en `handler_failed`/`failed`. Le codec/muxer n’est pas sondé à la découverte : un échec FFmpeg renvoie un message système masqué. | `DEFERRED_USER` — vérifier les messages et états run avec binaire absent, encodeur/muxer incompatible et processus échoué. |
| Invocation subprocess | Lecture statique : arguments sous forme de liste, `shell=False`, chemins et options contrôlés, `-protocol_whitelist file,pipe`, environnement enfant réduit, réseau/GPU non requis, aucun média fourni sur stdin. La deadline est vérifiée pendant le drainage stdout et autour des processus; l’enfant est arrêté lorsqu’elle est observée (groupe POSIX si disponible). Elle ne préempte pas une I/O locale bloquée (voir Entrées). | `DEFERRED_USER` — vérifier arguments réels, restrictions protocolaires, réseau, chemins et arrêt du processus sur timeout/erreur. |
| Entrées et signatures | Les readers `ArtifactReader` sont lus par blocs de 64 Kio et copiés dans un répertoire temporaire. Le handler contrôle signature/IHDR et tailles PNG, dimensions, cardinalité/ordre, taille et signature MP4 avant appel. La deadline vérifiée entre chunks n’interrompt pas un `read()` ou un write local qui reste bloqué. | `DEFERRED_USER` — vérifier fichiers malformés, dépassements, changement de source, erreurs disque, annulation et nettoyage temporaires. |
| Flux et sorties | stdout est drainé par blocs de 64 Kio vers une file plafonnée à deux blocs; le total est plafonné à 256 Mio MP4, 1 Mio JSON ou 16 Mio PNG. L’encodeur ne passe pas `-fs`: la limite exacte est appliquée par le reader; au dépassement, l’itération échoue et le processus/groupe est arrêté. Les sorties sont mises en stage avant leur publication; si le handler échoue, les stages non publiés sont nettoyés. Le runtime expose `outputs_final` et les ID d’outputs partiels; un crash pendant une publication multi-sorties peut néanmoins laisser des artefacts partiels identifiés et non finaux. | `DEFERRED_USER` — vérifier dépassements, fermeture anticipée, publication multi-sorties, statut non final, reprise et no-clobber. |
| Ressources, réseau et cache | Le manifeste déclare cache désactivé; aucun binaire ni dépendance média Python n’est fourni. Codec/filter threads sont à un et `-max_pixels` vaut 2 073 600 pixels (1920×1080). Les tailles staging limitent les fichiers temporaires observés, mais aucun quota disque ou RSS/CPU système n’est revendiqué au-delà des caps applicatifs. | `DEFERRED_USER` — mesurer les consommations locales et confirmer l’interruption au dépassement; les mesures ne valent pas garantie de confinement. Vérifier qu’aucun cache n’est réutilisé. |
| Exactitude et limites sémantiques | Vérifier que l’analyse n’annonce que des métadonnées structurelles et une frame médiane; aucun audio, OCR, transcription ou résumé n’est annoncé. Vérifier la mention des pertes, l’absence d’inverse exact, et qu’un chemin MP4→frame→nouvelle vidéo ne prétend pas restituer la vidéo source. | `DEFERRED_USER` — comparer visuellement les échantillons et inspecter les métadonnées pour quelques fichiers compatibles, uniquement après la demande de validation. |
| Documentation et installation | Les guides donnent une procédure manuelle sans installation automatique, identifient les exécutables système requis, décrivent `handler_failed`/`failed` si un binaire manque et rappellent limites, consentement, ressources et pertes. | `DEFERRED_USER` — suivre le guide localement après achèvement et autorisation; vérifier les messages sans divulgation de chemins ou données brutes. |

## Licence des exécutables

La documentation rappelle que FFmpeg est sous LGPL 2.1 ou ultérieure par
défaut et que des configurations/composants optionnels GPL peuvent modifier
la licence du binaire. OWOW ne fournit ni ne redistribue ces exécutables; la
licence et la configuration du binaire local restent à vérifier par
l’opérateur. Voir les [considérations légales officielles de
FFmpeg](https://www.ffmpeg.org/legal.html).

## Risques à ne pas masquer

La déclaration « sans réseau » dans un manifeste ne confine pas à elle seule
un processus tiers. Le code limite les protocoles déclarés à `file,pipe` et
reçoit des fichiers locaux préparés; `file` laisse l’accès au système de
fichiers du processus et cette liste ne constitue pas un sandbox. Elle ne
neutralise pas une vulnérabilité dans FFmpeg, ses codecs natifs, chargeurs ou
bibliothèques système. Le décodeur FFmpeg est un processus natif et ses limites
RSS/CPU ne sont pas garanties par OWOW.

Une image extraite au milieu d’une vidéo est une réduction très partielle. La
synthèse fixe une cadence et produit un encodage avec perte. La provenance
permet de retrouver les artefacts source du run, mais ne rend pas les sorties
inversibles. Aucun rendu 3D, décodage audio ou interprétation du contenu vidéo
n’est fourni par ce jalon.

## Statut de validation

La revue de ce jalon est documentaire et statique. `git diff --check` est le
seul contrôle autorisé des changements. Aucun comportement, disponibilité
d’outil, compatibilité codec, timeout réel, limite de sortie, nettoyage de
sous-processus ou rendu n’est déclaré vérifié. Tous ces critères restent
`DEFERRED_USER` jusqu’à une demande ultérieure de validation concrète.
