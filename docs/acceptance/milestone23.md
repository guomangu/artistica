# Grille d’acceptation — Jalon 23

## Portée et statut

Le plugin facultatif `midi_reference` relie un profil borné de Standard MIDI
File (SMF) à un IR JSON d’événements MIDI 1.0, puis permet de réémettre cet IR
en SMF. Il ne lit aucun son, ne joue pas de séquence, ne crée aucune
performance en temps réel et ne communique avec aucun port ou appareil MIDI.
Le profil ne prétend pas interpréter la musique au-delà des événements
explicitement déclarés.

**Toutes les validations comportementales restent `DEFERRED_USER`.** Ce
document est une grille d’acceptation et n’ajoute aucun test exécutable. Aucun
test, build, install, import du package OWOW, CLI, runtime, handler, plugin,
fichier MIDI, audio, port matériel, réseau, modèle IA, VastAI ou téléchargement
n’est utilisé pendant le jalon. Seule la revue statique et `git diff --check`
sont autorisés.

## Contrats, artefacts et cardinalités

| Opération | Entrée → sortie | Attendu statique | Validation comportementale |
| --- | --- | --- | --- |
| `audio.analyze.smf-to-event-ir` | Un artefact `audio.midi_sequence` (`audio/midi`, format `smf`) → un artefact `audio.midi_events` (`application/json`, format `owow-smf-events-v1`) | Lit le sous-ensemble SMF déclaré et conserve les données d’événements prises en charge dans l’IR, avec ticks absolus et ordre stable. | `DEFERRED_USER` — découverte, consentement plugin et analyse SMF. |
| `audio.synthesize.event-ir-to-smf` | Un artefact `audio.midi_events` (`application/json`, format `owow-smf-events-v1`) → un artefact `audio.midi_sequence` (`audio/midi`, format `smf`) | Valide l’IR exact puis produit un nouveau SMF canonique, sans effet de bord. | `DEFERRED_USER` — génération, limites et refus fail-closed. |

Chaque port a une cardinalité d’un artefact et n’accepte aucun paramètre libre.
Le plugin standard-library est optionnel; son handler n’est pas chargé
implicitement. Une sortie est un nouvel artefact et ne remplace pas l’entrée.
Le noyau ne lit ni ne synthétise de son.

L’identifiant logique du schéma est `owow.smf-events/1.0.0`; le payload porte
`schema_version: "1.0.0"` et l’identifiant du format d’artefact est
`owow-smf-events-v1`. La racine contient exactement
`schema_version`, `file_type`, `ticks_per_quarter` et `tracks`. Chaque piste
contient exactement `end_tick` et `events`. Chaque événement comporte un
`tick` absolu entier et une variante déclarée. Les clés JSON dupliquées,
inconnues ou absentes, les nombres non entiers dans les champs entiers,
`NaN`/`Infinity` et les valeurs hors profil sont refusés.

## Profil des événements IR

Les objets d’événement ont exactement les champs indiqués, sans champs
supplémentaires :

| `type` | Statut MIDI 1.0 | Champs spécifiques | Validation attendue |
| --- | --- | --- | --- |
| `note_off` | `0x8n` | `channel`, `data` | Channel 0..15; deux valeurs data 0..127. |
| `note_on` | `0x9n` | `channel`, `data` | Channel 0..15; deux valeurs data 0..127. La vélocité zéro reste `note_on`. |
| `polyphonic_key_pressure` | `0xAn` | `channel`, `data` | Channel 0..15; deux valeurs data 0..127. |
| `control_change` | `0xBn` | `channel`, `data` | Channel 0..15; deux valeurs data 0..127. |
| `program_change` | `0xCn` | `channel`, `data` | Channel 0..15; une valeur data 0..127. |
| `channel_pressure` | `0xDn` | `channel`, `data` | Channel 0..15; une valeur data 0..127. |
| `pitch_bend` | `0xEn` | `channel`, `data` | Channel 0..15; deux valeurs data 0..127, conservées dans l’ordre MIDI LSB puis MSB. |
| `tempo` | Meta `0x51` | `microseconds_per_quarter` | Valeur non nulle de 24 bits; piste 0 uniquement. |
| `time_signature` | Meta `0x58` | `numerator`, `denominator_exponent`, `clocks_per_click`, `thirty_seconds_per_quarter` | `numerator` vaut 1..255; les trois autres champs sont des octets 0..255 conservés; piste 0 uniquement. |
| `key_signature` | Meta `0x59` | `sharps_flats`, `minor` | `sharps_flats` vaut −7..7; `minor` est booléen; piste 0 uniquement. |
| `text_meta` | Meta `0x01`..`0x0F` | `meta_type`, `text` | Type 1..15; texte UTF-8 strict de 0 à 4 096 octets. Les textes vides et caractères de contrôle/NUL valides en UTF-8 sont conservés. |

Les meta-types texte 3 et 5 peuvent notamment porter un nom de piste et des
paroles. Les types tempo, mesure et tonalité ne sont permis que dans la piste
0. Les données déclarées sont préservées, y compris les valeurs brutes des
octets de `pitch_bend` et de la signature rythmique. Les statuts System
Common/Realtime, SysEx, événements incomplets, compte de données invalide,
octets de donnée avec bit supérieur, meta-types non déclarés et toute autre
variante sont refusés, pas supprimés silencieusement.

## Structure SMF, ticks et limites

| Domaine | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Type et pistes | `file_type` vaut 0 ou 1. Type 0 exige exactement une piste; Type 1 exige de 1 à 16 pistes. L’ordre des pistes est préservé. | `DEFERRED_USER` — types, compte de pistes et ordre. |
| Division | PPQ de 1 à 32 767; une division SMPTE ou autre valeur est refusée. | `DEFERRED_USER` — PPQ et refus SMPTE. |
| En-tête | Un `MThd` initial de longueur exactement 6 octets, puis le nombre déclaré de chunks `MTrk`. Les IDs, longueurs et frontières doivent être exacts. | `DEFERRED_USER` — longueur, troncature et mismatch du compte de pistes. |
| Chunks et fin | Seuls les chunks `MTrk` déclarés sont admis, dans l’ordre; chunk inconnu, padding, octets/trailing bytes ou contenu après le dernier chunk sont refusés. | `DEFERRED_USER` — chunks inconnus, frontières et trailing bytes. |
| End-of-Track | Chaque piste exige exactement un EOT terminal `FF 2F 00`; aucun octet ni événement ne peut suivre. Le tick du EOT est conservé dans `end_tick`, non dans `events`. `end_tick` ne peut précéder le dernier événement. | `DEFERRED_USER` — EOT manquant, mal formé, multiple/non terminal et tick de fin. |
| Ordre et égalités | Dans chaque piste, les ticks absolus sont non décroissants. Les événements partageant un tick conservent leur ordre source, sans tri. | `DEFERRED_USER` — tick décroissant et ordre à tick égal. |
| Bornes d’événements | Au plus 4 096 événements IR par piste et 32 768 au total. Le seul EOT obligatoire est hors de ces quotas, car il est représenté par `end_tick`. | `DEFERRED_USER` — limites par piste/globales et règle de comptage du EOT. |
| Ticks et VLQ | `tick`, `end_tick` et tout delta sont compris entre 0 et 268 435 455. Les VLQ d’entrée valides de 1 à 4 octets sont lues, même non minimales; VLQ tronquées, de plus de quatre octets ou hors borne sont refusées. | `DEFERRED_USER` — limites, VLQ minimales/non minimales, troncature et overflow. |
| Running status | Le lecteur accepte un running status légal pour les événements Channel Voice et le perd à un événement meta. Le writer émet toujours un statut complet. | `DEFERRED_USER` — cas valide, absent ou invalide. |

Entrée et sortie sont bornées à 8 MiB. Le texte meta est plafonné à 4 096
octets UTF-8 par événement. Les Type 2, SMPTE, SysEx, types meta non déclarés,
chunks supplémentaires et contenus après les pistes déclarées restent hors
profil et doivent échouer avant la publication d’une sortie. Le writer
réencode les VLQ en forme minimale et reconstruit les chunks avec leurs
longueurs exactes.

## Aller-retour et pertes

Le retour SMF → IR → SMF doit préserver `file_type`, PPQ, nombre et ordre de
pistes, toutes les variantes et données déclarées, chaque tick absolu, l’ordre
des événements y compris à tick égal, et chaque `end_tick`. Il ne promet pas
une identité octet par octet du fichier binaire: le running status est émis
comme statut complet et les VLQ sont réémises en forme minimale. Les
représentations non minimales et l’organisation lexicale des chunks ne sont
pas restituées. Toute donnée non supportée est refusée; elle n’est ni ignorée
ni aplatie.

Le plugin n’est pas un lecteur/synthétiseur, séquenceur ou outil de matériel
MIDI. Il ne produit pas d’audio, ne joue rien en temps réel, ne convertit pas
les notes en son et ne prédit pas de hauteur/timbre depuis un fichier audio.
Les estimations de ressources déclarées ne confinent pas le CPU/RSS.

La spécification SMF de la [MIDI Association](https://midi.org/standard-midi-files-specification)
sert de référence conceptuelle. La documentation
[Mido Reader/Writer](https://mido.readthedocs.io/en/latest/midi_files.html)
est une comparaison d’interface; sa licence MIT est référencée dans le
[dépôt Mido](https://github.com/mido/mido/blob/main/LICENSE). OWOW ne reprend
ni code, texte, asset ou dépendance Mido.

## Revue et validations différées

| Élément à recouper statiquement | Validation comportementale |
| --- | --- |
| Manifeste, package, IDs/directions, kinds/MIME/formats, cardinalités, paramètres, profil et limites concordent. | `DEFERRED_USER` |
| Parseur SMF borné: MThd/MTrk, longueurs exactes, Type 0/1, PPQ, division, VLQ, running status et EOT strict. | `DEFERRED_USER` |
| Parseur JSON IR exact: champs, duplication, types stricts, limites, ordre, ticks et variantes d’événement. | `DEFERRED_USER` |
| Les flags de réversibilité suivent le schéma: SMF → IR est `reversible: false` / `known_loss` pour la forme binaire; IR → SMF est `reversible: true` / `none`, son inverse parser restituant exactement l’IR structurée. | `DEFERRED_USER` |
| Roundtrip structuré des données déclarées, ticks égaux, ordre source et `end_tick`; différence lexicale binaire documentée. | `DEFERRED_USER` |
| Refus fail-closed des événements/métadonnées non déclarés, Type 2, SMPTE, SysEx, chunks ou trailing bytes. | `DEFERRED_USER` |
| Sources immuables, nouvel artefact, aucune dépendance/effet audio ou matériel MIDI. | `DEFERRED_USER` |

Aucune validation comportementale ou automatisée n’est marquée réussie. La
revue de cette grille et le contrôle Git statique ne vérifient ni la
conversion réelle ni l’intégration runtime.
