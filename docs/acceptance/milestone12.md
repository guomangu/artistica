# Grille d’acceptation — Jalon 12

## Portée et statut

Cette grille couvre le plugin de référence `owow.audio.pcm-wav-reference`,
qui relie un score JSON strict à un WAV PCM16, analyse un profil WAV strict en
échantillons bruts et métadonnées, puis réassemble ces données en un nouveau
WAV canonique.

La revue statique porte sur le manifeste `examples/plugins/pcm_wav_reference/adapter.json`
(DB `76cb094`, suivi `8620cdf`, plafond agrégé `0c695eb`), le handler
`examples/plugins/pcm_wav_reference/pcm_wav_reference/plugin.py` (backend
`026756c`), le guide `docs/usage/wav-pcm.md` (frontend `e422273` et suivi
`e94b4db`) et le README intégré. Les trois operation IDs apparaissent dans le
mapping statique `handlers()` et leurs directions, ports, cardinalités,
formats, caps, profils et déclarations de déterminisme correspondent aux
contrats lus. Cette lecture ne valide pas les JSON Schemas ni le comportement
à l’exécution.

**Toutes les validations fonctionnelles, de format et de conservation exacte
des octets restent `DEFERRED_USER`.** Aucun WAV n’a été généré, lu ou réassemblé
pendant ce jalon. Aucune propriété comportementale, audio ou de cache n’est
déclarée vérifiée.

Aucun test n’a été ajouté ou lancé. Aucun build, installation, import OWOW,
commande CLI, exécution de runtime/handler/plugin, lecture ou rendu audio,
validateur, téléchargement, modèle IA, instance VastAI, dépendance audio ou
périphérique n’a été utilisé. La seule vérification exécutable de cette
contribution est `git diff --check`.

## Opérations déclarées

| Operation ID | Direction et ports | Contenu |
| --- | --- | --- |
| `audio.synthesize.score-json-to-pcm16-wav` | `score` (1 `audio.score` / `application/json` / `json`) → `wav` (1 `audio.recording` / `audio/wav` / `wav`) | Produit un WAV PCM16 canonique depuis un score numérique structuré; aucune prose n’est interprétée. |
| `audio.analyze.pcm16-wav-to-samples` | `wav` (1 `audio.recording` / `audio/wav` / `wav`) → `samples` (1 `audio.pcm_samples` / `application/octet-stream` / `pcm-s16le`) + `metadata` (1 `analysis_report` / `application/json` / `json`) | Analyse la structure d’un RIFF/WAVE PCM16 du profil strict et extrait les bytes du chunk `data`. |
| `audio.synthesize.pcm16-samples-to-canonical-wav` | `samples` (1 `audio.pcm_samples` / `application/octet-stream` / `pcm-s16le`) + `metadata` (1 `analysis_report` / `application/json` / `json`) → `wav` (1 `audio.recording` / `audio/wav` / `wav`) | Vérifie les deux artefacts et écrit un nouveau WAV canonique autour des mêmes bytes PCM. |

Les trois contrats déclarent `deterministic=true`, `cacheable=true`,
`side_effects=false` et `output_policy=new_artifact`. Le manifeste déclare
Python et sa bibliothèque standard seulement, sans réseau, GPU, coût externe,
codec ou bibliothèque audio native. Le registre de ce plugin déclare les
formats `json`, `pcm-s16le` et `wav`; il n’ajoute aucune interprétation à ces
octets. L’activation reste liée au fingerprint et doit être explicite, suivie
d’une invocation explicite de `run`.

## Profil du score JSON

Le score est un objet UTF-8 d’au plus 1 Mio avec les seules clés
`schema_version`, `sample_rate`, `channels`, `duration_ms` et `events`.
`schema_version` vaut `1.0.0`; les nombres sont des entiers JSON et les
booléens ne sont pas acceptés comme entiers. Les clés inconnues, clés JSON
dupliquées, constantes non finies et formes de score hors profil sont
refusées.

Le contrat et le handler déclarent les limites suivantes :

- cadence de 8 000 à 48 000 Hz; mono ou stéréo; durée de 1 à 30 000 ms;
- 1 à 64 événements, chacun avec exactement `start_ms`, `duration_ms`,
  `frequency_hz` et `amplitude`;
- fréquence de 20 à `min(4 000, sample_rate // 2)` Hz et amplitude de 1 à
  12 000;
- conversion millisecondes→frames par arrondi moitié vers le haut,
  `(ms × sample_rate + 500) // 1000`;
- onde carrée à 50 %, phase réinitialisée au début de chaque événement,
  signal dual-mono en stéréo, somme des chevauchements saturée en PCM signé
  16 bits;
- travail total d’écriture borné à 2 880 000 valeurs d’échantillons; PCM
  maximal de 5 760 000 octets et WAV maximal de 8 Mio.

La synthèse produit des cues simples depuis des nombres déclarés; elle ne
transforme pas un brief textuel, ne compose pas de musique générale, ne lit
aucun périphérique et ne joue aucun son.

## Profil RIFF/WAVE PCM16 et métadonnées

La lecture statique du code décrit un profil accepté classique `RIFF`/`WAVE`
little-endian avec taille RIFF égale à la taille du fichier, un chunk `fmt `
de 16 octets avec format tag 1 PCM entier, puis un unique chunk `data`. Le PCM est signé
16 bits little-endian, mono ou stéréo, à 8–48 kHz; les champs byte-rate,
block-align, taille des données et limites de durée doivent être cohérents.

Le profil refuse les chunks supplémentaires ou dupliqués, l’ordre `data`
avant `fmt `, les chunks impairs nécessitant du padding, les octets finaux,
RIFX, RF64, compression, float, `WAVE_FORMAT_EXTENSIBLE`, `fmt ` d’une autre
taille et toute structure inconnue. Le WAV d’entrée est plafonné à 8 Mio, le
PCM à 5 760 000 octets et le rapport de métadonnées à 16 Kio.

Le rapport `owow.pcm16-wav.v1` a exactement les champs
`schema_version`, `profile`, `sample_format`, `sample_rate`, `channels`,
`sample_width_bytes`, `frame_count` et `pcm_byte_length`. Le réassemblage
revalide ces valeurs et exige
`pcm_byte_length == frame_count × channels × 2`, l’alignement complet des
frames et la durée maximale. Son entrée totale de step est plafonnée à
5 776 384 octets (5 760 000 PCM + 16 384 metadata), en plus des plafonds
individuels de chaque port.

## Grille des preuves et contrôles différés

| Domaine | Preuve statique lue | Validation comportementale |
| --- | --- | --- |
| Manifeste et mapping | Les trois opérations et leurs directions `synthesize`/`analyze` sont déclarées dans `adapter.json`; `handlers()` expose les mêmes operation IDs. Les formats, ports et cardinalités simples sont cohérents entre contrat et mapping. Aucun JSON Schema n’est validé. | `DEFERRED_USER` — vérifier la découverte et le planning avec activation explicitement consentie; confirmer les blocages si plugin ou formats manquent. |
| Score → WAV | Le handler borne la lecture JSON, rejette les clés dupliquées et constantes non finies, exige les clés exactes, exclut les booléens numériques, valide chaque cue et les caps d’échantillons avant de préparer une unique sortie WAV. | `DEFERRED_USER` — exercer cas valides et invalides, valeurs frontières, arrondis, overlap/saturation, répétabilité et tailles limites; vérifier le header et les échantillons produits. |
| Analyse WAV → samples + metadata | Le parseur lit une entrée bornée et vérifie RIFF/WAVE, taille RIFF, chunks exacts `fmt `→`data`, format PCM tag 1, largeur, cadence, canaux, byte-rate, block-align, taille, durée et plafond. Il retourne les bytes `data` inchangés et construit les métadonnées de profil. | `DEFERRED_USER` — vérifier les octets d’échantillons par comparaison, les métadonnées et le rejet de fichiers tronqués, incohérents, compressés, flottants, extensibles, avec chunks additionnels ou hors plafond. |
| Réassemblage | Le handler borne séparément samples et metadata, exige les clés exactes/version/profil attendus, compare la longueur PCM effective à `frame_count × channels × 2`, puis passe le payload PCM sans modification au writer standard. Le manifeste inclut les 16 Kio metadata dans le plafond agrégé de 5 776 384 octets; le guide intégré expose aussi cette somme. | `DEFERRED_USER` — vérifier les entrées valides/incohérentes, la frontière agrégée, les champs inconnus, la longueur annoncée et l’égalité exacte des bytes PCM après réanalyse. |
| WAV canonique et pertes | Le writer utilise `wave` standard; le code vérifie statiquement une sortie de longueur `44 + len(pcm)`. Le contrat et le guide annoncent un conteneur neuf `fmt ` de 16 octets puis `data`. Ils ne promettent pas de restaurer les octets, en-têtes ou disposition d’un conteneur antérieur. | `DEFERRED_USER` — inspecter le RIFF produit et confirmer l’ordre/cadences, l’identité des bytes PCM et les différences de conteneur après analyse puis réassemblage. |
| Ressources, cache et sécurité | Les lectures du handler sont bornées; le manifeste déclare les coûts externes, réseau et GPU à zéro, trois opérations déterministes/cacheables, sorties en nouveaux artefacts et aucune dépendance native. Les estimations de temps/mémoire ne sont pas une limite dure CPU/RSS; le plugin in-process n’est pas sandboxé. Le guide indique les fingerprints requis par le cache; aucun cache hit n’a été observé. | `DEFERRED_USER` — profiler sur machine autorisée, confirmer la mémoire/temps observés, consentement/fingerprint, invalidation et hit uniquement après validation complète des entrées/sorties/environnement. |
| Documentation et références | Le README et le guide décrivent le parcours, les limites, la perte de conteneur, `wave` Python et l’absence de dépendance libsndfile. La bibliothèque `wave` est standard; libsndfile est seulement citée et n’est ni ajoutée ni copiée. | `DEFERRED_USER` — revue ultérieure des parcours concrets et des détails de comportement sur environnement isolé. |

## Parcours aller-retour et limites

Le parcours composable est
`score JSON → WAV PCM16 → samples pcm-s16le + metadata JSON → WAV canonique`.
L’analyse puis le réassemblage promettent de préserver exactement les bytes
PCM du chunk `data`; la synthèse initiale crée ses propres échantillons.
Le WAV réassemblé est un nouvel artefact avec le profil canonique. Il ne
reconstitue ni les octets du conteneur d’origine, ni les chunks, ni une forme
lexicale du score initial; l’analyse ne retrouve pas le score JSON à partir
du signal.

Le profil ne couvre pas la lecture audio, les périphériques, la transcription,
l’interprétation de prose, le WAV compressé, flottant, extensible, RIFX/RF64,
les chunks arbitraires ou une synthèse musicale générale. Les plafonds et
estimations déclarés n’imposent pas de confinement dur du CPU, du temps ou du
RSS à un handler Python en processus.

## Statut de validation

La revue statique couvre les fichiers intégrés nommés plus haut aux commits
`026756c`, `8620cdf`, `0c695eb`, `e422273` et `e94b4db`. Elle compare les IDs,
ports, profils, caps et pertes déclarés à la structure visible du code; elle
ne démontre pas la conformité JSON Schema ni la réussite à l’exécution. Aucun
handler n’a été importé ou lancé. Toute vérification d’octets, de WAV généré,
de comportement d’erreur, de consommation de ressources, de cache ou de
parcours réel demeure **`DEFERRED_USER`** jusqu’à l’achèvement et une demande
ultérieure de validation concrète.
