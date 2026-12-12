# Audio local PCM WAV (J12)

Le plugin facultatif `examples/plugins/pcm_wav_reference/` ajoute trois
opérations locales déterministes pour un profil PCM16 étroit : écrire un WAV
depuis des cues JSON structurés, extraire ses échantillons PCM et ses
métadonnées, puis réassembler ces échantillons dans un nouveau WAV canonique.
Le plugin ne lit pas le son sur un périphérique, ne transcrit pas et n'infère
aucune intention ou information musicale depuis de la prose.

## Contrats et parcours

| Opération | Entrées → sorties | Effet |
| --- | --- | --- |
| `audio.synthesize.score-json-to-pcm16-wav` | `score` (`audio.score`, `application/json`, `json`) → `wav` (`audio.recording`, `audio/wav`, `wav`) | Produit un WAV PCM signé 16 bits little-endian depuis le score strict ci-dessous. |
| `audio.analyze.pcm16-wav-to-samples` | `wav` (`audio.recording`, `audio/wav`, `wav`) → `samples` (`audio.pcm_samples`, `application/octet-stream`, `pcm-s16le`) + `metadata` (`analysis_report`, `application/json`, `json`) | Extrait les octets du chunk `data` inchangés et décrit les paramètres du flux. |
| `audio.synthesize.pcm16-samples-to-canonical-wav` | `samples` + `metadata` stricts → `wav` (`audio.recording`, `audio/wav`, `wav`) | Vérifie les paramètres, puis écrit un nouveau header WAV canonique autour des mêmes octets PCM. |

Un parcours aller-retour du contenu peut donc être composé ainsi :
`score JSON → WAV → samples PCM + metadata JSON → WAV canonique`. L'extraction
et le réassemblage conservent exactement les octets d'échantillons. Le
conteneur retourné est un nouveau WAV; le plugin ne promet pas de restituer
octet pour octet le header ni une présentation lexicale du WAV d'origine.

## Score JSON strict

La synthèse accepte un objet JSON UTF-8 d'au plus 1 Mio, aux clés exactes
`schema_version`, `sample_rate`, `channels`, `duration_ms` et `events`.
`schema_version` vaut `1.0.0`. `sample_rate` est un entier entre 8 000 et
48 000 Hz, `channels` vaut 1 ou 2, et `duration_ms` est compris entre 1 et
30 000. Les nombres doivent être des entiers JSON (les booléens ne sont pas
acceptés comme nombres). Le tableau `events` contient de 1 à 64 cues, ayant
chacun exactement les champs `start_ms`, `duration_ms`, `frequency_hz` et
`amplitude`.

```json
{
  "schema_version": "1.0.0",
  "sample_rate": 48000,
  "channels": 2,
  "duration_ms": 1000,
  "events": [
    {"start_ms": 0, "duration_ms": 240, "frequency_hz": 440, "amplitude": 8000},
    {"start_ms": 500, "duration_ms": 240, "frequency_hz": 660, "amplitude": 6000}
  ]
}
```

Chaque cue génère une onde carrée à rapport cyclique de 50 %, avec phase
réinitialisée au début de l'événement. Pour le décalage d'échantillon `n`,
`phase = (n × frequency_hz) % sample_rate`; l'échantillon vaut `+amplitude`
si `2 × phase < sample_rate`, sinon `-amplitude`. Les canaux stéréo contiennent
le même signal dual-mono. Les cues peuvent se chevaucher; leur somme est
saturée dans l'intervalle signed 16 bits `[-32768, 32767]`.

La fréquence doit être entre 20 Hz et `min(4000 Hz, sample_rate//2)`, et
l'amplitude entre 1 et 12 000. Les temps en millisecondes sont arrondis aux
frames par arrondi moitié vers le haut :
`(ms × sample_rate + 500) // 1000`. La durée du score et celle de chaque cue
doivent convertir en au moins une frame; aucun cue ne peut dépasser la durée du
score. Le nombre cumulé de valeurs d'échantillon écrites par les événements,
canaux inclus, ne dépasse pas 2 880 000.

Le document n'accepte ni champs supplémentaires, texte libre, forme d'onde,
enveloppe ou paramètre non déclaré. Il s'agit d'une génération de bips simples
et déterministes, pas d'un synthétiseur musical général. Les octets de score
JSON et les samples WAV sont bornés par les contrats; le WAV PCM est limité à
8 Mio, le flux brut à 5 760 000 octets, et le rapport de métadonnées à 16 Kio.

## Profil WAV accepté

L'analyse accepte uniquement un fichier classique `RIFF`/`WAVE` dont le
contenu est exactement un chunk `fmt ` de 16 octets avec `format tag=1`
(PCM entier) suivi d'un unique chunk `data`. La taille déclarée RIFF doit
correspondre exactement au fichier; aucun chunk supplémentaire, padding ni
octet trailing n'est pris en charge. La fréquence doit être de 8 à 48 kHz,
les canaux mono ou stéréo, la largeur exactement 16 bits, et les paramètres
byte-rate/block-align ainsi que la longueur de `data` doivent être cohérents
et complets. La taille du WAV est plafonnée à 8 Mio et sa durée à 30 secondes.

`RIFX`, `RF64`, compression, WAV à échantillons flottants,
`WAVE_FORMAT_EXTENSIBLE`, `fmt ` d'une autre longueur, chunks additionnels,
ordre `data` avant `fmt ` et toute taille incohérente sont refusés. Les
échantillons sont exportés sous forme de bytes bruts `pcm-s16le`; ils ne sont
ni normalisés, convertis, filtrés ou lus.

Le document de métadonnées est strict, limité à 16 Kio et possède exactement
les champs suivants :

```json
{
  "schema_version": "1.0.0",
  "profile": "owow.pcm16-wav.v1",
  "sample_format": "pcm-s16le",
  "sample_rate": 48000,
  "channels": 2,
  "sample_width_bytes": 2,
  "frame_count": 48000,
  "pcm_byte_length": 192000
}
```

Le réassemblage vérifie le profil, la fréquence, les canaux, le nombre de
frames et la taille effective des octets PCM; il exige
`pcm_byte_length == frame_count × channels × 2` et la durée maximale. Il
refuse le metadata JSON incomplet, contradictoire ou avec champs libres.
Le runtime borne au total les deux entrées du réassemblage à 5 776 384 octets
(5 760 000 octets PCM + 16 384 octets de métadonnées); chaque entrée garde
également sa propre limite individuelle.
La sortie écrit un nouveau conteneur WAV PCM classique. L'ordre des chunks,
les bytes du header d'origine, chunks texte/métadonnées, padding et toute
structure lexicale ne sont pas préservés; ce profil strict rejette déjà les
chunks supplémentaires.

## Dépendances et ressources

Le plugin n'utilise que la bibliothèque standard Python et n'ajoute ni
bibliothèque audio native, codec, modèle, réseau, GPU, périphérique de lecture
ou coût externe. L'API standard `wave` sait écrire le PCM non compressé
nécessaire ici, mais cette opération fixe volontairement le profil classique
`WAVE_FORMAT_PCM` tag 1. La bibliothèque `wave` prend également en charge
certains WAV IEEE-float; son support des headers PCM
`WAVE_FORMAT_EXTENSIBLE` date de Python 3.12. Comme le projet cible Python
3.10, ce plugin n'accepte aucune de ces variantes et vérifie lui-même son
profil classique.

Les caps bornent la mémoire d'échantillons et le nombre d'opérations d'écriture
déclarées sur un poste de 8 Go. L'estimation CPU et mémoire du manifeste n'est
pas une mesure : le manifeste estime 30 secondes et 128 Mio de mémoire de pointe
pour la synthèse, et 10 secondes/128 Mio pour l'analyse et le réassemblage.
Ces valeurs n'imposent aucune limite dure de temps ou de RSS. Le plugin est un
handler Python en processus, sans sandbox. Le cache est déclaré éligible pour
les opérations déterministes; un hit ne peut être retenu que si les hashes des
entrées/sorties et les fingerprints runtime, plugin, version, paramètres et
environnement concordent. Aucune réutilisation de cache n'a été exécutée ou
observée pendant ce jalon. L'activation du plugin est explicite et liée au
fingerprint; une commande `run` explicite est nécessaire.

La bibliothèque native [libsndfile](https://github.com/libsndfile/libsndfile/blob/master/docs/index.md)
prend en charge davantage de formats, mais elle n'est pas ajoutée au framework
et n'est pas une dépendance du plugin. Elle est distribuée sous LGPL 2.1 ou
LGPL 3 selon la version/configuration; aucune bibliothèque, code ou asset
libsndfile n'est repris.

La revue du code et du guide est statique. Aucun WAV n'a été lu ou généré, et
aucun périphérique audio, validateur, handler ou plugin n'a été lancé. Les
validations fonctionnelles restent **`DEFERRED_USER`** jusqu'à une demande
ultérieure d'utilisation concrète.

## Utilisation ultérieure du plugin

Le plugin de référence est fourni dans `examples/`, sans installation dans le
paquet OWOW et sans dépendance installée automatiquement. Pour l'utiliser plus
tard, garde le manifeste `adapter.json` avec le package Python
`pcm_wav_reference/` dans un emplacement local de plugins, puis inspecte-le et
consens à son fingerprint. Chaque commande `python -m owow` est un nouveau
processus; le `run` qui exécute le plan doit fournir à nouveau le manifeste et
son digest de consentement. Ces commandes ne sont pas exécutées pendant J12.

Référence : documentation officielle Python [`wave`](https://docs.python.org/3/library/wave.html).
