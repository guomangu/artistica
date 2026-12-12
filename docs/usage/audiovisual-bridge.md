# Pont PNG, WAV et MP4 (Jalon 13)

Le plugin facultatif `examples/plugins/ffmpeg_reference/` ajoute deux
opérations au packager vidéo J9, sans remplacer ses contrats existants. Elles
composent les images J11 et l'audio PCM J12 autour d'un MP4 local. Le
manifeste décrit les formats et prérequis; les capacités ne sont pas
disponibles si le plugin n'est pas explicitement activé.

| Opération | Entrées → sortie | Paramètres et effet |
| --- | --- | --- |
| `video.synthesize.png-sequence-wav-to-mp4` | `frames` (1–120 PNG) + `audio` (WAV PCM16 strict J12) → `video` (MP4) | Muxe explicitement la séquence à 24 fps et le WAV dans un MP4 contenant vidéo MPEG-4 Part 2 et audio AAC. |
| `audio.analyze.mp4-stream-to-pcm16-wav` | `video` (MP4) → `wav` (WAV PCM16 strict J12) | Extrait un flux audio choisi par son index global explicite, puis le convertit au `sample_rate` et au nombre de `channels` demandés. |

## Séquence PNG avec audio vers MP4

L'entrée image reprend le profil J9 : 1 à 120 PNG, dimensions communes
jusqu'à 1920 × 1080, au plus 32 Mio par frame et 128 Mio cumulés. La cadence
est fixe à 24 images/seconde; la séquence ne dépasse pas 5 secondes. Chaque
image est transmise dans l'ordre indiqué par les artefacts du port `frames`.

Le port `audio` exige un WAV conforme au profil strict J12 : RIFF/WAVE PCM
entier signé 16 bits little-endian, chunk `fmt ` de 16 octets avec format tag
1, suivi du seul chunk `data`, fréquence 8–48 kHz, un ou deux canaux. Les
chunks supplémentaires, l'ordre différent, le format extensible, les floats,
la compression, les données incohérentes et les WAV hors limites sont refusés.
Le fichier WAV est limité à 8 Mio et ses échantillons PCM à 5 760 000 octets.

Avant FFmpeg, la durée doit correspondre exactement à celle de la séquence :
si `N` est le nombre d'images, `pcm_frame_count * 24` doit être égal à
`N * sample_rate`. Une durée plus courte ou plus longue est refusée; le plugin
ne tronque pas, ne complète pas avec du silence et ne décale pas la piste. Le
muxage utilise un mapping explicite des entrées vidéo et audio. Il encode la
vidéo en MPEG-4 Part 2 selon J9 et compresse le PCM en AAC. AAC est avec perte :
les échantillons d'origine ne peuvent pas être récupérés exactement depuis le
MP4, même lorsque les durées correspondent.

Les caps de J9 s'appliquent : taille MP4 de sortie jusqu'à 256 Mio, un thread,
deadline enfant de 60 secondes et dossier temporaire plafonné à 384 Mio. Le
staging utilise jusqu'à 128 Mio pour la séquence PNG et 8 Mio pour le WAV,
soit un total d'entrée de 136 Mio (142 606 336 octets); la sortie MP4 est
envoyée en flux et reste soumise au plafond de 256 Mio. Les sources restent
inchangées; chaque résultat est un nouvel artefact. Le
handler rejette une entrée ou sortie dépassant ses caps; une sortie
incomplète échoue et n'est pas présentée comme un artefact final.

## MP4 vers un flux WAV PCM16 choisi

L'opération d'analyse exige ces trois paramètres et n'en déduit aucun :

- `audio_stream_index` : index entier global de 0 à 7 du flux dans le MP4,
  tel que déclaré par ffprobe; le profil inspecte au plus huit flux. Les indices
  locaux `a:0`/« première piste audio » ne sont pas substitués automatiquement;
- `sample_rate` : fréquence de sortie entre 8 000 et 48 000 Hz;
- `channels` : 1 ou 2 canaux.

Le handler inspecte les métadonnées structurelles du MP4, vérifie que l'index
existe et désigne un flux audio, puis utilise un `-map` explicite. Un index
absent, invalide ou non-audio échoue. L'opération extrait la piste sélectionnée
en entier; elle n'accepte pas d'offset ni de segment partiel. Si la durée
complète de cette piste dépasse 30 secondes, elle échoue avant l'extraction.
Les champs ffprobe `sample_rate`, `channels` et `duration` de la piste ainsi
que `format.duration` du conteneur doivent être présents et numériques; les
deux durées doivent être positives et finies. Elles sont vérifiées
indépendamment : la durée du conteneur est au plus 300 secondes et celle de
la piste sélectionnée au plus 30 secondes; aucune égalité entre ces durées
n'est exigée. La piste source est limitée à une fréquence positive d'au plus
192 000 Hz et à 1–8 canaux. Un champ absent, non numérique, non fini ou hors
profil est refusé. La sortie reste limitée à 8–48 kHz et un ou deux canaux
selon les paramètres explicites.
Les MP4 source gardent les plafonds J9 : 128 Mio, dimensions jusqu'à
1920 × 1080 et au plus 8 flux. La sortie WAV
doit rester sous 8 Mio et le PCM sous 5 760 000 octets; les caps sont
revérifiés avant que l'artefact soit considéré final. Le MP4 d'entrée (128
Mio au maximum) et la sortie WAV (8 Mio au maximum), soit 136 Mio cumulés
(142 606 336 octets), utilisent le stockage temporaire plafonné à 160 Mio.
L'usage reste limité à un thread et le
délai enfant à 60 secondes.

Le rééchantillonnage, le downmix des sources multicanales vers mono/stéréo et
la conversion en PCM signé 16 bits créent une nouvelle représentation; ils ne
restituent pas les bytes compressés du MP4. Une conversion de fréquence, de
layout/canaux ou de profondeur peut modifier ou combiner les échantillons.
Aucune normalisation ou interprétation sémantique du son n'est déclarée. Le
résultat ne préserve pas les tags, le codec, les timestamps ni les autres
pistes du conteneur source.

## Prérequis, consentement et limites

Les opérations utilisent `ffmpeg` et `ffprobe` déjà installés localement par
l'opérateur et disponibles sur son `PATH`; OWOW ne fournit, n'installe et ne
télécharge aucun binaire ni codec. La découverte, l'inspection, l'aperçu, la
planification et l'activation du plugin ne lancent pas ces outils. À
l'invocation explicite de `run`, le plugin vérifie ses prérequis puis lance
uniquement des arguments séparés sans shell, dans un environnement réduit,
avec les protocoles locaux `file`/`pipe`, des threads bornés, un timeout et
des limites de bytes/fichiers temporaires. Une absence de binaire ou de codec
fait échouer le handler (`handler_failed`) plutôt que de produire une sortie
annoncée comme réussie. Ces opérations n'exigent ni réseau, ni GPU, ni modèle,
ni service distant ou coût externe.

Le consentement explicite au fingerprint du plugin et l'approbation humaine
par opération sont tous deux requis. Le cache est désactivé : la version, la
configuration et les codecs du binaire système ne sont pas fingerprintés.
Un timeout et une limite de fichier temporaire n'imposent pas de plafond dur
de CPU ou de RSS et ne sandboxent pas le décodeur multimédia. Les estimations
de ressources du manifeste ne sont pas des garanties d'isolation. La licence
d'un build FFmpeg dépend de sa configuration : la distribution indique LGPL
2.1 ou ultérieure par défaut, et des composants optionnels sous GPL 2 ou
ultérieure peuvent changer la licence applicable. OWOW ne redistribue pas le
binaire.

Cette documentation et le code sont revus statiquement. Aucune commande
FFmpeg/ffprobe, opération OWOW, génération, extraction ou lecture audio/vidéo
n'a été exécutée pour ce jalon. Les validations des durées, mappings, codecs,
fichiers complets, caps et résultats réels restent **`DEFERRED_USER`**.

Références : documentation officielle [FFmpeg CLI](https://ffmpeg.org/ffmpeg.html),
[formats FFmpeg](https://ffmpeg.org/ffmpeg-formats.html) et
[licences FFmpeg](https://ffmpeg.org/legal.html). Aucun code, binaire ou asset
FFmpeg n'est repris ou livré.
