# Pont SMF MIDI ↔ IR d'événements (Jalon 23)

Le plugin optionnel `examples/plugins/midi_reference/` fournit deux opérations
distinctes :

| Contrat | Entrée → sortie | Rôle |
| --- | --- | --- |
| `audio.analyze.smf-to-event-ir` | `audio.midi_sequence` (`audio/midi`, format `smf`) → `audio.midi_events` (`application/json`, format `owow-smf-events-v1`) | Analyse le sous-ensemble déclaré de Standard MIDI File et produit des événements à ticks absolus. |
| `audio.synthesize.event-ir-to-smf` | `audio.midi_events` (`application/json`, format `owow-smf-events-v1`) → `audio.midi_sequence` (`audio/midi`, format `smf`) | Sérialise le même sous-ensemble en SMF Type 0 ou 1. Cette opération écrit un fichier MIDI; elle ne synthétise pas de son. |

Les deux directions utilisent seulement la bibliothèque standard Python et
produisent un nouvel artefact sans modifier la source. Il n'y a ni lecture
audio, ni lecture temps réel, ni port/appareil MIDI, ni rendu sonore, ni
conversion de notes en audio. Un événement `note_on` reste une donnée MIDI :
le plugin n'en déduit pas la hauteur ou le timbre d'un son.

## IR et événements déclarés

L'identifiant logique du schéma est `owow.smf-events/1.0.0`; le payload porte
`schema_version: "1.0.0"` et l'identifiant de format d'artefact est
`owow-smf-events-v1`. La racine contient exactement `schema_version`,
`file_type`, `ticks_per_quarter` et `tracks`. Chaque piste contient exactement
`end_tick` et `events`. `file_type` vaut `0` ou `1`; `ticks_per_quarter` vaut de 1 à
32 767. Chaque événement porte un `tick` absolu entier et son ordre dans le
tableau fait foi, aussi lorsque plusieurs événements partagent le même tick.
Les débuts doivent être non décroissants : aucune permutation silencieuse
n'est appliquée. Les clés JSON dupliquées, inconnues ou absentes, les nombres
non entiers dans les champs entiers ainsi que `NaN`/`Infinity` sont refusés.

Le profil d'événement est fermé :

| `type` | Famille de statut | Champs autres que `tick` | Longueur/valeurs |
| --- | --- | --- | --- |
| `note_off` | `0x8n` | `channel`, `data` | 2 octets : note et vélocité |
| `note_on` | `0x9n` | `channel`, `data` | 2 octets : note et vélocité; vélocité zéro reste `note_on` |
| `polyphonic_key_pressure` | `0xAn` | `channel`, `data` | 2 octets : note et pression |
| `control_change` | `0xBn` | `channel`, `data` | 2 octets : numéro de contrôleur et valeur |
| `program_change` | `0xCn` | `channel`, `data` | 1 octet : programme |
| `channel_pressure` | `0xDn` | `channel`, `data` | 1 octet : pression |
| `pitch_bend` | `0xEn` | `channel`, `data` | 2 octets dans l'ordre MIDI LSB puis MSB; pas de conversion en valeur signée |
| `tempo` | méta `0x51` | `microseconds_per_quarter` | entier non nul de 24 bits; piste 0 uniquement |
| `time_signature` | méta `0x58` | `numerator`, `denominator_exponent`, `clocks_per_click`, `thirty_seconds_per_quarter` | `numerator` vaut 1..255; les trois autres champs préservent un octet brut chacun; piste 0 uniquement |
| `key_signature` | méta `0x59` | `sharps_flats`, `minor` | `sharps_flats` vaut −7..7; `minor` est booléen; piste 0 uniquement |
| `text_meta` | méta `0x01`..`0x0F` | `meta_type`, `text` | `meta_type` vaut 1..15 et `text` est une chaîne UTF-8 d'au plus 4 096 octets |

Chaque message Channel Voice a également `channel` compris entre 0 et 15;
`data` est un tableau d'octets MIDI 7 bits, donc chaque valeur vaut 0..127 et
sa longueur dépend du type comme indiqué. Les clés supplémentaires, manquantes
ou de mauvaise forme sont refusées. Le texte meta est encodé en UTF-8 strict;
par exemple, le type 3 est utilisé comme nom de piste et le type 5 comme
paroles; une chaîne vide est permise. Les types tempo, mesure et tonalité
n'apparaissent que dans la piste 0. Les messages et méta-événements admis sont
conservés sans les trier aux ticks égaux.

Exemple illustratif d'IR Type 1 :

```json
{
  "schema_version": "1.0.0",
  "file_type": 1,
  "ticks_per_quarter": 480,
  "tracks": [
    {
      "end_tick": 1920,
      "events": [
        {"tick": 0, "type": "tempo", "microseconds_per_quarter": 500000},
        {"tick": 0, "type": "time_signature", "numerator": 4, "denominator_exponent": 2, "clocks_per_click": 24, "thirty_seconds_per_quarter": 8},
        {"tick": 0, "type": "key_signature", "sharps_flats": 0, "minor": false}
      ]
    },
    {
      "end_tick": 1920,
      "events": [
        {"tick": 0, "type": "text_meta", "meta_type": 3, "text": "Lead"},
        {"tick": 0, "type": "note_on", "channel": 0, "data": [60, 96]},
        {"tick": 480, "type": "note_off", "channel": 0, "data": [60, 64]}
      ]
    }
  ]
}
```

Un SMF Type 0 a exactement une piste; Type 1 a de 1 à 16 pistes. L'ordre des
pistes est conservé. `end_tick` représente la fin de piste par l'unique
événement End-of-Track final `FF 2F 00`, qui est émis à ce tick et n'est pas
répété dans `events`. `end_tick` ne peut précéder le dernier événement de la
piste. L'événement EOT n'est pas compté dans le plafond des événements IR.

## Profil binaire et limites

L'en-tête SMF doit commencer par `MThd` et avoir exactement une longueur de 6
octets. La division doit déclarer des ticks par quart (PPQ) de 1 à 32 767;
la division SMPTE est refusée. Le nombre et l'ordre des chunks `MTrk` doivent
correspondre à l'en-tête. Aucun chunk inconnu, Type 2, SysEx, autre statut
System Common/Realtime, méta-événement hors profil ou octet final
supplémentaire n'est accepté. Chaque piste doit
contenir exactement un End-of-Track terminal; aucun événement après lui
n'est permis.

Les entrées et sorties sont limitées à 8 Mio. Un IR contient au plus 4 096
événements listés par piste et 32 768 au total, sans compter le seul EOT final
de chaque piste. `tick`, `end_tick` et chaque delta sont des entiers non
négatifs au plus égaux à 268 435 455. Chaque VLQ d'entrée est bornée à un à
quatre octets; les séquences VLQ interrompues, trop longues ou qui débordent
cette borne sont refusées. Les encodages VLQ valides non minimaux peuvent être
lus; l'écriture les réduit à leur représentation minimale canonique.

Le lecteur accepte un running status légal pour les messages Channel Voice,
mais refuse un statut manquant ou une reprise invalide. Les méta-événements
terminent l'état running-status. Le writer sérialise chaque statut complet et
n'utilise pas de running-status. Les longueurs des chunks et de tous les
événements doivent correspondre exactement à leurs données; aucun contenu
inconnu n'est sauté pour récupérer un fichier partiellement pris en charge.

## Aller-retour et pertes

L'analyse `SMF → IR` est à perte sur la représentation binaire, mais conserve
toutes les valeurs et données structurées déclarées, incluant l'ordre,
l'organisation des pistes et `end_tick`. La synthèse `IR → SMF` restaure
l'IR structurée exactement (`file_type`, PPQ, événements et fins de piste),
mais écrit une nouvelle représentation binaire canonique. Dans le profil
accepté, l'aller-retour Type 0/1 préserve le type de fichier,
PPQ, l'ordre et les valeurs des événements déclarés, les ticks absolus, les
champs des méta-événements admis, les pistes et chaque `end_tick`. Le fichier
SMF écrit est canonique : les deltas VLQ sont recalculés depuis les ticks
absolus, les VLQ sont minimales et chaque message Channel Voice porte son
status explicite. Le résultat ne promet donc pas une égalité octet par octet
avec la source, notamment pour le running-status et les choix d'encodage des
deltas. Tous les événements hors profil sont refusés plutôt que supprimés;
les formats Type 2 et SMPTE, SysEx et les méta-événements non déclarés ne sont
pas représentés.

Cette passerelle n'est pas un séquenceur, lecteur ou synthétiseur. Elle ne
transforme pas MIDI en audio et ne crée pas de performance à partir de texte.
Ses limites portent sur le format SMF et les messages explicitement listés,
pas sur une interprétation musicale générale. Les plafonds d'octets, pistes,
événements et ticks bornent la taille des données, mais ne constituent pas une
garantie d'isolation CPU/RSS du processus. Les contrats et adaptateurs J9 à J22
restent inchangés.

La [MIDI Association — Standard MIDI Files](https://midi.org/standard-midi-files-specification)
sert de référence conceptuelle pour les fichiers horodatés multi-pistes. La
[documentation Mido Reader/Writer](https://mido.readthedocs.io/en/latest/midi_files.html)
sert de comparaison Reader/Writer; sa
[licence MIT](https://github.com/mido/mido/blob/main/LICENSE) a été vérifiée.
OWOW ne reprend aucun code, texte ni asset et n'ajoute pas Mido en dépendance.
Toutes les validations fonctionnelles et les conversions restent
**`DEFERRED_USER`**.
