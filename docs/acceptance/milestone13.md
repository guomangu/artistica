# Grille d’acceptation — Jalon 13

## Portée et statut

Cette grille couvre les deux contrats J13 du plugin vidéo FFmpeg facultatif :
muxer une séquence de PNG avec un WAV PCM16 explicite vers MP4, puis extraire
une piste audio MP4 choisie explicitement vers un nouveau WAV PCM16.

La revue statique couvre le manifeste intégré
`examples/plugins/ffmpeg_reference/adapter.json` (`c1b0f49`, suivi
`871ac40`), le handler
`examples/plugins/ffmpeg_reference/ffmpeg_reference/plugin.py` (`65e3e29`,
suivi `85f6e60`), le guide `docs/usage/audiovisual-bridge.md` (`32e068c`,
suivis `df95931`, `e2b7967` et `377efd1`) et le README/guides correspondants.
Les quatre operation IDs J9/J13 apparaissent dans `handlers()`; les IDs,
ports, paramètres, caps et pertes ont été comparés statiquement aux contrats
et docs. Cette revue ne prouve ni le comportement à l’exécution ni la
disponibilité des binaires ou codecs système.

**Toutes les validations fonctionnelles, de codec, de durées, de contenu et de
ressources restent `DEFERRED_USER`.** Aucun média n’a été généré, extrait ou
lu. Aucun appel FFmpeg/ffprobe n’a eu lieu.

Aucun test n’est ajouté ou lancé. Aucun build, installation, import OWOW,
commande CLI, exécution de runtime/handler/plugin, média, modèle IA, instance
VastAI, téléchargement, installation de binaire ou validateur n’est utilisé.
Les contrôles de cette contribution restent statiques; `git diff --check` est
autorisé.

## Contrats déclarés

| Operation ID | Direction et ports | Effet annoncé |
| --- | --- | --- |
| `video.synthesize.png-sequence-wav-to-mp4` | `frames` (1–120 `image.raster` / `image/png` / `png`) + `audio` (1 `audio.recording` / `audio/wav` / `wav`) → `video` (1 `video.clip` / `video/mp4` / `mp4`) | Combine des frames ordonnées à 24 fps et un WAV PCM16 strict, puis encode MPEG-4 Part 2 + AAC. |
| `audio.analyze.mp4-stream-to-pcm16-wav` | `video` (1 `video.clip` / `video/mp4` / `mp4`) → `wav` (1 `audio.recording` / `audio/wav` / `wav`) | Extrait la piste audio complète choisie par index global explicite et la convertit en WAV PCM16 canonique. |

Ces directions ne forment pas un inverse exact. Le manifeste désactive le
cache (`cacheable=false`) et marque les sorties comme nouveaux artefacts,
déterminisme faux et approbation humaine requise par opération. Les capacités
ne sont disponibles qu’après consentement explicite au fingerprint du plugin
et approbation de l’opération. Le binaire externe est vérifié à l’entrée du
handler, après les gates, et n’est ni installé ni téléchargé par OWOW.

## Mux PNG + WAV → MP4

Le contrat J13 combine les limites J9/J12 : 1–120 PNG en ordre à 24 images/s,
dimensions maximales 1920 × 1080, 32 Mio par image et 128 Mio d’images
cumulées; le WAV PCM16 strict est plafonné à 8 Mio et 5 760 000 octets PCM.
La durée vidéo ne dépasse pas 5 secondes. L’entrée cumulée déclarée est
142 606 336 octets (136 Mio); le staging temporaire est borné à 384 Mio.

Avant le sous-processus, le handler doit valider que la durée audio est
exactement celle de la séquence avec l’égalité entière
`pcm_frame_count × 24 == image_count × sample_rate`. Aucune piste plus courte
ou plus longue ne doit être tronquée, prolongée avec silence ou décalée. Les
deux mappings vidéo/audio doivent être explicites. La sortie MP4 est limitée
à 256 Mio et contient les flux vidéo MPEG-4 Part 2 et audio AAC. Les PNG et le
WAV source restent intacts; la compression vidéo et l’encodage AAC sont avec
pertes, et les samples PCM d’origine ne sont pas récupérables exactement.

Le manifeste requiert `ffmpeg` avec encodeurs MPEG-4 Part 2/AAC et muxer MP4
disponibles localement. Un seul thread et une deadline de 60 s sont déclarés;
ils ne bornent pas strictement RSS ou CPU du processus natif.

## Extraction MP4 → WAV PCM16

L’appel doit fournir exactement `audio_stream_index`, `sample_rate` et
`channels`, sans sélection implicite de « première piste » :

- `audio_stream_index` est l’index global rapporté par ffprobe, borné de 0 à 7
  avec le plafond de huit flux;
- `sample_rate` est de 8 000 à 48 000 Hz;
- `channels` vaut 1 ou 2.

L’opération prend un MP4 borné à 128 Mio, 300 s, 1920 × 1080 et huit flux.
L’index choisi doit désigner une piste audio existante et valide dont la durée
complète est connue et au plus 30 secondes. La durée du conteneur et celle de
la piste choisie doivent être présentes et finies, chacune dans son plafond.
Le profil de source accepte une cadence de 1 à 192 000 Hz et de 1 à 8 canaux; les paramètres
explicites définissent une sortie J12 de 8 000 à 48 000 Hz et mono/stéréo.
Aucun segment partiel n’est annoncé; une piste plus longue ou une durée
inconnue doit échouer sans publier de sortie. Le WAV PCM16 canonique est
limité à 8 Mio et le payload PCM à 5 760 000 octets. L’inspection ffprobe est
bornée à 1 Mio de JSON; le staging temporaire est limité à 160 Mio. Un seul
thread et une deadline de 60 s sont déclarés, sans confinement RSS/CPU du
décodeur natif.

La conversion d’un codec MP4 compressé, le rééchantillonnage et le changement
de canaux ou de profondeur peuvent perdre ou modifier des samples. Le WAV
résultant ne conserve ni les bytes codés d’origine, ni tags/timestamps,
ni les autres pistes ou chunks du conteneur MP4.

## Prérequis, sécurité et ressources

Les deux opérations requièrent localement `ffmpeg`; l’analyse de piste requiert
aussi `ffprobe`. Les protocoles déclarés sont locaux `file`/`pipe`, sans
réseau, GPU, modèle ou coût externe. Les arguments doivent être transmis sans
shell, les choix de piste et d’entrées doivent être explicites, et la
découverte, l’aperçu ou la planification ne doivent lancer aucun binaire.
L’absence de binaire ou de codec doit échouer avant de présenter une sortie
comme réussie (`handler_failed`/`failed`), après consentement et gate requis.

Les plafonds de bytes, dimensions, streams, threads, temps déclaré et disque
temporaire ne constituent pas une sandbox ni une garantie dure de mémoire ou
CPU pour FFmpeg et ses codecs natifs. Les estimations de temps/mémoire ne sont
pas mesurées. Le cache est désactivé car la version/configuration des outils,
codecs et muxers système n’est pas incluse dans un fingerprint OWOW vérifié.

## Grille des preuves et contrôles différés

| Domaine | Preuve statique lue | Validation comportementale |
| --- | --- | --- |
| Manifeste et handlers | Le manifeste `c1b0f49`/`871ac40` déclare les deux opérations J13, leurs ports et caps; le mapping `handlers()` dans `65e3e29`/`85f6e60` contient les mêmes operation IDs. Les docs `df95931`/`e2b7967`/`377efd1` reflètent les caps finales et les durées indépendantes. Aucun JSON Schema n’est validé. | `DEFERRED_USER` — vérifier la découverte après activation consentie, le planning bidirectionnel, les IDs de handler et les gates d’approbation exacts. |
| Durée exacte du mux | Vérifier statiquement la formule entière avant invocation FFmpeg, l’ordre des images, le mapping explicite des deux entrées et le refus des durées incompatibles sans crop/pad/offset. | `DEFERRED_USER` — essayer durées égales et divergentes, limites à 1/120 frames, cadence/PCM aux bornes et confirmer l’échec avant subprocess. |
| Format WAV d’entrée | Comparer au profil strict J12 : RIFF/WAVE PCM16 tag 1, `fmt ` 16 octets puis un `data` unique, cadence 8–48 kHz, mono/stéréo, sans chunks non pris en charge; confirmer le cap 8 Mio et PCM 5 760 000 octets. | `DEFERRED_USER` — vérifier WAV compatible et refuser compressé, float, extensible, taille/chunk incohérents, samples désalignés ou data invalide. |
| Index de piste audio | Le handler exige exactement les trois paramètres; l’index global borné 0–7 est passé explicitement à `-map 0:<index>`. Il vérifie une piste audio choisie, ses durées finies/dans les bornes, la durée complète ≤30 s et la source 1–192 000 Hz/1–8 canaux; la sortie cible reste J12. Aucun choix automatique ni extraction partielle n’est codé. | `DEFERRED_USER` — essayer indexes présents/absents/non-audio, MP4 multi-pistes, durées inconnues, valeurs sources limites et frontière 30 s; confirmer mapping et erreur sûre. |
| Sorties, caps et publication | Le muxer utilise MP4 en stdout, un plafond de 256 Mio et le validateur de signature J9; l’extraction stage le PCM borné, vérifie le compte de frames puis émet un WAV avec header PCM16 canonique `fmt `→`data`. Les handlers préparent/stagent les flux avant la publication du runtime; un crash pendant publication reste soumis aux statuts/IDs non finaux du runtime. `TemporaryDirectory` nettoie dans les sorties/erreurs normales du générateur; un arrêt brutal du processus ne garantit pas le nettoyage. | `DEFERRED_USER` — valider files et caps aux frontières, échec codec, timeout/cancel, fermeture du générateur, nettoyage normal et absence de sorties finales partielles en cas d’échec handler; vérifier les IDs provisoires après crash de publication et la préservation des sources. |
| Activation, binaire et approbation | Vérifier absence de lookup/invocation FFmpeg/ffprobe pendant découverte/planification, fingerprint explicitement consenti et approbation par opération avant handler; binaire absent renvoie un état d’échec handler, pas un plan prétendument bloqué. | `DEFERRED_USER` — confirmer l’ordre de consentement/gate, comportement avec outils/encodeurs manquants, messages sans divulgation et arrêt de subprocess. |
| Ressources, protocole et cache | Vérifier arguments séparés sans shell, protocoles locaux `file,pipe`, un thread, 60 s et staging borné; réseau/GPU désactivés et cache faux. La deadline est vérifiée entre opérations/chunks et autour des sous-processus; un `ArtifactReader.read()` ou une écriture locale qui bloque n’est pas préempté. Aucune isolation dure RSS/CPU ne doit être revendiquée. | `DEFERRED_USER` — mesurer les consommations locales, confirmer deadlines/caps/processus et vérifier l’absence de hit cache. |
| Pertes et aller-retour | Vérifier que AAC/MPEG-4 sont déclarés avec pertes, que l’extraction PCM est une conversion de format et que ni le MP4 original ni le PNG/WAV source ne sont écrasés ou restaurés exactement. | `DEFERRED_USER` — construire un parcours PNG+WAV→MP4→WAV sur données de test isolées et comparer les différences; aucune exécution n’a lieu pendant ce jalon. |

## Limites à conserver

Ce pont n’est pas un montage audiovisuel général. Il accepte une séquence PNG
J9 et un WAV PCM16 J12 aux profils et durées exacts; il n’infère ni ne choisit
automatiquement de piste audio. L’extraction ne traite que la piste complète
explicitement indexée. Ni le MP4, ni l’audio compressé, ni les images d’origine
ne sont reconstruisibles exactement après les codecs avec pertes.

FFmpeg et ffprobe sont des exécutables système tiers : le manifeste ne garantit
ni leur présence, leurs encodeurs/muxers, ni leur configuration/licence locale.
Les plafonds applicatifs ne sandboxent pas les décodeurs natifs. Un timeout
déclaré ne garantit pas de borne dure CPU/RSS ou d’interruption d’une I/O
bloquée.

## Statut de validation

La revue statique finalisée couvre le manifeste intégré `c1b0f49`/`871ac40`,
le handler `65e3e29`/`85f6e60` et les guides
`32e068c`/`df95931`/`e2b7967`/`377efd1`; les commits ci-dessus sont intégrés
dans `main`.
Elle compare les IDs, ports, paramètres, caps et pertes déclarés aux
structures visibles, sans valider de JSON Schema. Aucun appel ffmpeg/ffprobe,
import ou lancement OWOW, génération, extraction, consommation de ressources
ou propriété comportementale/fichier n’est déclaré vérifié. Tous les contrôles
fonctionnels restent **`DEFERRED_USER`** jusqu’à l’achèvement et une demande
ultérieure de validation concrète.
