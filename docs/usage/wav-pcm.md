# Audio local PCM WAV (J12)

Le plugin facultatif `examples/plugins/pcm_wav_reference/` ajoute cinq
opérations locales déterministes pour un profil PCM16 étroit : écrire un WAV
depuis des cues JSON structurés, extraire ses échantillons PCM et ses
métadonnées, produire un rapport de mesures de signal, appliquer un gain
linéaire borné, puis réassembler les échantillons dans un nouveau WAV
canonique.
Le plugin ne lit pas le son sur un périphérique, ne transcrit pas et n'infère
aucune intention ou information musicale depuis de la prose.

## Contrats et parcours

| Opération | Entrées → sorties | Effet |
| --- | --- | --- |
| `audio.synthesize.score-json-to-pcm16-wav` | `score` (`audio.score`, `application/json`, `json`) → `wav` (`audio.recording`, `audio/wav`, `wav`) | Produit un WAV PCM signé 16 bits little-endian depuis le score strict ci-dessous. |
| `audio.analyze.pcm16-wav-to-samples` | `wav` (`audio.recording`, `audio/wav`, `wav`) → `samples` (`audio.pcm_samples`, `application/octet-stream`, `pcm-s16le`) + `metadata` (`analysis_report`, `application/json`, `json`) | Extrait les octets du chunk `data` inchangés et décrit les paramètres du flux. |
| `audio.analyze.pcm16-wav-signal-report` | `wav` (`audio.recording`, `audio/wav`, `wav`) → `report` (`analysis_report`, `application/json`, `owow-pcm16-signal-report-v1`) | Mesure crête d'échantillon, RMS, moyenne DC et samples à pleine échelle globalement par canal et dans des fenêtres fixes d'une seconde. |
| `audio.process.pcm16-wav-linear-gain` | `wav` (`audio.recording`, `audio/wav`, `wav`) → `processed_wav` (`audio.recording`, `audio/wav`, `wav`) | Multiplie exactement les samples PCM16 par le facteur ppm explicite, arrondit sans flottants et refuse tout dépassement de plage. |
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

## Rapport technique de signal PCM16 (J136)

`audio.analyze.pcm16-wav-signal-report` prend un unique WAV qui satisfait
exactement le profil PCM16 J12 (8 Mio et 30 secondes au maximum) et produit
un seul artefact JSON distinct. La source n'est ni remplacée ni modifiée.
L'opération est déterministe et sans dépendance audio : elle travaille sur les
valeurs PCM16 du conteneur et publie le rapport limité à 16 Kio.

Le rapport est versionné par `schema_version=1.0.0` et
`profile=owow.pcm16-wav-signal-report.v1`. Il porte `sample_format=pcm-s16le`,
`sample_rate`, `channels`, `frame_count`, `window_frames` (égal à `sample_rate`,
soit une seconde) et `scale=1000000`. `global_metrics` contient une entrée par
canal, calculée sur tous les samples de ce canal. `windows` contient les
fenêtres dans l'ordre, avec `window_index`, `frame_start` inclusif,
`frame_end_exclusive` exclusif et une entrée `metrics_by_channel` par canal.
Les indices de frame sont relatifs au début du WAV; chaque fenêtre couvre
`sample_rate` frames, sauf la dernière, qui peut ne contenir que le reste.

Exemple de forme pour un WAV stéréo d'une seconde :

```json
{
  "schema_version": "1.0.0",
  "profile": "owow.pcm16-wav-signal-report.v1",
  "sample_format": "pcm-s16le",
  "sample_rate": 48000,
  "channels": 2,
  "frame_count": 48000,
  "window_frames": 48000,
  "scale": 1000000,
  "global_metrics": [
    {
      "channel_index": 0,
      "sample_count": 48000,
      "peak_abs_sample": 16384,
      "peak_full_scale_ppm": 500000,
      "rms_full_scale_ppm": 250000,
      "dc_offset_full_scale_ppm": 0,
      "full_scale_sample_count": 0
    },
    {
      "channel_index": 1,
      "sample_count": 48000,
      "peak_abs_sample": 0,
      "peak_full_scale_ppm": 0,
      "rms_full_scale_ppm": 0,
      "dc_offset_full_scale_ppm": 0,
      "full_scale_sample_count": 0
    }
  ],
  "windows": [
    {
      "window_index": 0,
      "frame_start": 0,
      "frame_end_exclusive": 48000,
      "metrics_by_channel": [
        {
          "channel_index": 0,
          "sample_count": 48000,
          "peak_abs_sample": 16384,
          "peak_full_scale_ppm": 500000,
          "rms_full_scale_ppm": 250000,
          "dc_offset_full_scale_ppm": 0,
          "full_scale_sample_count": 0
        },
        {
          "channel_index": 1,
          "sample_count": 48000,
          "peak_abs_sample": 0,
          "peak_full_scale_ppm": 0,
          "rms_full_scale_ppm": 0,
          "dc_offset_full_scale_ppm": 0,
          "full_scale_sample_count": 0
        }
      ]
    }
  ]
}
```

Chaque métrique par canal possède les champs suivants :

- `channel_index` : index du canal, à partir de zéro;
- `sample_count` : nombre de samples de ce canal dans la portée mesurée. Il
  vaut `frame_count` pour `global_metrics` et
  `frame_end_exclusive - frame_start` pour un bucket;
- `peak_abs_sample` : maximum absolu des échantillons, de 0 à 32 768;
- `peak_full_scale_ppm` : crête d'échantillon rapportée à 32 768;
- `rms_full_scale_ppm` : racine carrée de la moyenne des carrés, rapportée à
  32 768;
- `dc_offset_full_scale_ppm` : moyenne signée des échantillons, rapportée à
  32 768;
- `full_scale_sample_count` : nombre exact de samples de ce canal dont la
  valeur vaut `-32768` ou `32767`, toujours inférieur ou égal à
  `sample_count`.

Les trois rapports `*_full_scale_ppm` sont des entiers en millionièmes de
pleine échelle : `round_half_away_from_zero(ratio × 1 000 000)`. Le ratio de
crête est explicitement `peak_abs_sample / 32768`; le ratio RMS est
`sqrt(sum(sample²) / sample_count) / 32768`; le ratio DC est
`sum(sample) / sample_count / 32768`. Le calcul utilise une arithmétique
entière et un arrondi au plus proche, les égalités étant éloignées de zéro.
Ainsi, pour un signal nul, `peak_abs_sample`, les trois mesures ppm et
`full_scale_sample_count` valent zéro. `sample_count` conserve le nombre réel
de frames/samples par canal dans la portée. Toutes les valeurs restent finies
et en JSON, sans `null`, NaN ni infini. Les canaux sont toujours mesurés
séparément : aucune moyenne stéréo susceptible d'annuler deux signaux en
opposition de phase n'est produite.

`full_scale_sample_count` signale uniquement les samples aux deux valeurs
extrêmes du PCM16; ce compte ne prouve pas qu'un fichier est écrêté ou mauvais à
l'écoute. Ces statistiques ne mesurent pas la sonie perçue LUFS, le true peak,
un silence selon un seuil, le rythme, les paroles ou une qualité musicale. Le
rapport est un dérivé technique et n'est pas une correction du WAV. Voir aussi
le [benchmark conceptuel FFmpeg `astats` et librosa RMS](../../BENCHMARKS.md).

### Schéma JSON du rapport (J139)

Le plugin publie le schéma fermé JSON Schema Draft 2020-12
[`pcm16-signal-report.schema.json`](../../examples/plugins/pcm_wav_reference/pcm16-signal-report.schema.json)
pour le profil `owow.pcm16-wav-signal-report.v1`. Il fixe la version, le profil,
le format d'échantillons et l'échelle, ainsi que les types et plages des
champs numériques. Il borne notamment les canaux (`channels` vaut 1 ou 2),
les index de canaux, les tableaux de métriques à deux éléments au plus, les
fenêtres à trente au plus, et chaque objet aux clés déclarées. Le schéma
refuse les champs supplémentaires, mais ne modifie ni le writer ni le JSON
émis. Le manifeste et le handler gardent le plafond sérialisé du rapport à
16 Kio.

Le schéma contrôle la forme et les limites locales; il ne garantit pas à lui
seul les relations entre champs. Le producteur doit aussi assurer que
`frame_count <= sample_rate × 30`, que le nombre d'entrées de métriques
correspond à `channels` et que les index de canal sont contigus. Il doit
garantir `window_frames == sample_rate`, que le nombre de fenêtres vaut
`ceil(frame_count / window_frames)`, et que leurs intervalles contigus couvrent
exactement `frame_count` avec un dernier bucket éventuellement plus court. Il
doit relier `sample_count` à `frame_count` ou à la longueur de l'intervalle de
frames et garder
`full_scale_sample_count <= sample_count`. Les égalités des métriques avec
leurs formules, leur calcul par canal et leur cohérence avec le WAV source
restent aussi des invariants sémantiques; JSON Schema ne les affirme pas.
Le schéma seul ne valide donc ni le contenu PCM d'origine ni le comportement
du handler. Ces vérifications fonctionnelles restent **`DEFERRED_USER`**.

## Gain linéaire borné (J140)

`audio.process.pcm16-wav-linear-gain` prend un unique WAV qui satisfait le
profil PCM16 J12 et produit un nouvel artefact WAV canonique. Le WAV source
reste distinct et inchangé. Le seul paramètre permis est `gain_ppm`, entier
dans l'intervalle inclusif `[0, 4 000 000]`; booléens et champs
supplémentaires sont refusés, et aucune valeur par défaut n'est choisie.
`gain_ppm=1 000 000` représente un gain unité.

Chaque échantillon signé est multiplié par `gain_ppm`, puis divisé par
1 000 000 par arithmétique entière : le résultat est arrondi à l'entier le
plus proche, avec les égalités éloignées de zéro pour les valeurs positives
comme négatives. Avant de sérialiser la sortie, l'opération vérifie tous les
échantillons transformés dans tous les canaux. Si l'un dépasse la plage PCM16
`[-32768, 32767]`, l'opération entière échoue : elle ne tronque, ne limite et
ne publie aucun artefact partiel. Le WAV exporté garde la taille de données
PCM de la source. Le WAV source et le nouveau WAV restent chacun ≤8 Mio; les
octets PCM sont plafonnés à 5 760 000 et la durée à 30 secondes.

L'arrondi entier des échantillons peut changer des valeurs et perdre de
l'information par quantification; cette étape n'est pas réversible en général.
Ce gain n'est ni une normalisation, ni un limiteur, ni un égaliseur, ni une
promesse de mastering ou d'amélioration perceptuelle. Aucun écrêtage n'est
appliqué pour forcer une sortie dans la plage. La validation comportementale
reste **`DEFERRED_USER`**.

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
