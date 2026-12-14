# Pont de conversion SRT ↔ WebVTT (Jalon 21)

Le plugin facultatif `examples/plugins/subtitle_reference/` convertit des
cues de sous-titres déjà horodatés entre un profil strict de SubRip (SRT) et
un profil texte strict de WebVTT. Il utilise uniquement la bibliothèque
standard de Python. Il ne comprend pas le sens des phrases, ne produit pas de
nouveaux cues, et ne lit, ne crée ou ne modifie aucun média audio ou vidéo.
Le handler ne lance aucun sous-processus, n'utilise ni fichier temporaire ni
cache, et ne contacte ni réseau ni GPU.

Les deux directions ont des contrats distincts :

| Contrat | Entrée | Sortie |
| --- | --- | --- |
| `text.convert.srt-to-webvtt` | Un artefact `text.subtitle_track`, `text/plain`, format `srt` | Un artefact `text.subtitle_track`, `text/vtt`, format `webvtt` |
| `text.convert.webvtt-to-srt` | Un artefact `text.subtitle_track`, `text/vtt`, format `webvtt` | Un artefact `text.subtitle_track`, `text/plain`, format `srt` |

`text/plain` est le type texte déclaré pour SRT; aucun type MIME SRT
spécifique n'est inventé. Chaque opération exige exactement un artefact sur
son port d'entrée et produit un artefact sur son port de sortie. Elle ne prend
aucun paramètre. Le plugin reste facultatif et son activation doit être
explicite. Ces contrats ne changent pas les opérations J14 ou J20 du plugin
FFmpeg.

## Encodage et plafonds

- Entrée : au plus 1 Mio d'octets; sortie canonique : au plus 8 Mio.
- Au plus 4096 cues; texte UTF-8 d'un cue : au plus 16 Kio.
- UTF-8 strict uniquement. Un BOM UTF-8 initial est facultatif; aucun autre
  encodage n'est deviné.
- Les séparateurs de lignes LF et CRLF sont acceptés; CR isolé, NUL et
  caractères de contrôle non admis sont refusés. LF/CRLF nécessaires à la
  structure et aux lignes de texte sont traités comme des séparateurs.
- Les sorties sont en UTF-8, avec LF et sans BOM.
- Une entrée SRT sans cue est acceptée seulement si elle fait zéro octet ou ne
  contient que le BOM UTF-8 initial facultatif. Un fichier contenant une ou
  plusieurs lignes vides sans autre contenu est invalide.
- Une entrée WebVTT sans cue est acceptée seulement si, après retrait du BOM
  UTF-8 initial facultatif et normalisation des CRLF, elle est exactement
  `WEBVTT\n\n`. Des lignes vides supplémentaires sont invalides.
- Les sorties vides sont canoniques : SRT émet zéro octet; WebVTT émet
  exactement `WEBVTT\n\n`.

Une entrée invalide, un dépassement ou un texte de cue qui pourrait être
interprété comme balisage fait échouer l'opération. Aucun résultat partiel
n'est exposé.

## Profil SRT accepté

Le fichier se compose de blocs séparés par une ligne vide. Chaque bloc
contient un compteur décimal positif strictement supérieur à celui du bloc
précédent, une ligne temporelle exacte et au moins une ligne de texte non
vide :

```text
1
00:00:01,000 --> 00:00:02,250
Bonjour & bienvenue
```

Les compteurs peuvent avoir des trous : `1`, `3`, `12` sont acceptés dans cet
ordre. Ils doivent rester strictement croissants; répétitions et valeurs hors
ordre sont refusées. Les compteurs ne désignent pas des identifiants de cue
conservés par le format de sortie.

Les deux heures du timestamp comportent exactement deux chiffres de `00` à
`99`; minutes et secondes vont de `00` à `59`, et les millisecondes comportent
exactement trois chiffres. La fin doit être postérieure au début. Les cues
doivent être ordonnés et ne pas se chevaucher. Un cue vide, un champ
supplémentaire, un timestamp différent du profil ou du HTML/style (dont
`<...>`) est refusé. Il n'y a pas d'interprétation de variantes SRT.

## Profil WebVTT accepté

Le fichier commence exactement par `WEBVTT` puis une ligne vide. Chaque cue
contient une ligne temporelle au format strict
`HH:MM:SS.mmm --> HH:MM:SS.mmm`, puis du texte brut non vide. Les heures,
minutes, secondes et millisecondes ont les mêmes bornes et la même précision
que dans le profil SRT ci-dessus. Les cues sont ordonnés et non chevauchants.

Le profil suit les restrictions texte du WebVTT utilisé par J14, avec le
contrôle d'esperluette nécessaire à la conversion : seul `&amp;` exact est
accepté dans le texte WebVTT pour représenter le caractère `&`, puis il est
décodé en texte SRT. Un `&` brut/non échappé, toute référence différente de
`&amp;` et toute référence mal formée sont refusés. Lors du sens SRT→WebVTT,
chaque `&` du texte SRT est encodé en `&amp;`. Les marqueurs `<` et `>` et le
balisage sont refusés afin qu'un cue ne devienne pas du markup.

Les identifiants de cue, réglages de ligne, positionnement, blocs `STYLE`,
`REGION` et `NOTE`, balisage, texte de contrôle et autres extensions hors
profil sont refusés. Les lignes vides qui pourraient terminer un cue ou créer
un bloc ambigu ne sont pas acceptées dans son texte. Un résultat hors profil
échoue sans supprimer ou réécrire silencieusement les informations.

## Forme de sortie, pertes et aller-retour

Les timestamps et leur précision à la milliseconde sont conservés. Les lignes
de texte restent dans leur ordre; l'entité WebVTT `&amp;` est normalisée en
`&` dans SRT et toute esperluette SRT est écrite comme `&amp;` dans WebVTT.
Le SRT de sortie numérote les cues de 1 à N, sans conserver les valeurs ni les
trous des compteurs d'entrée. Le WebVTT de sortie n'émet ni identifiants ni
réglages.

Les sorties sont canoniques : le BOM est retiré, les fins de ligne deviennent
LF, et le séparateur temporel est une virgule en SRT ou un point en WebVTT.
Les compteurs SRT, graphies d'entités et détails lexicaux du document source
ne peuvent donc pas être récupérés octet par octet. Le texte temporel est
réutilisable dans le graphe, mais ce contrat n'annonce pas une réversibilité
lexicale complète.

Exemple conceptuel, sans commande ni conversion exécutée :

```text
SRT source :
7
00:00:01,000 --> 00:00:02,250
Bonjour & bienvenue

WebVTT canonique :
WEBVTT

00:00:01.000 --> 00:00:02.250
Bonjour &amp; bienvenue

SRT de retour :
1
00:00:01,000 --> 00:00:02,250
Bonjour & bienvenue
```

Le pont est une conversion de format pour des cues existants. Il ne transforme
pas une prose libre en sous-titres, ne transcrit pas de son et ne résume pas
une vidéo.

## Références et validations différées

La description du texte SubRip et de ses compteurs/timestamps est référencée
auprès de la [Bibliothèque du Congrès](https://www.loc.gov/preservation/digital/formats/fdd/fdd000569.shtml).
Le profil WebVTT plus large est défini dans la
[spécification W3C WebVTT](https://www.w3.org/TR/webvtt/). Le modèle général
Reader/Writer de [pycaption](https://github.com/pbs/pycaption) sous
[Apache-2.0](https://github.com/pbs/pycaption/blob/main/LICENSE) a été
examiné comme référence conceptuelle; sa dépendance et sa portée générale ne
sont pas ajoutées. Aucun code ou asset n'est repris.

La documentation et la grille [d'acceptation J21](../acceptance/milestone21.md)
décrivent les contrôles attendus. Les validations de parsing, des tailles, des
allers-retours et des pertes restent **`DEFERRED_USER`**. Aucun test, build,
import OWOW, CLI, runtime, handler, plugin ou média n'a été exécuté.

## Transcript audio structuré et export WebVTT (J137)

Le plugin facultatif accepte aussi l'artefact JSON versionné
`owow-audio-transcript-v1`, décrit par le schéma fermé
[JSON Schema Draft 2020-12](../../examples/plugins/subtitle_reference/audio-transcript.schema.json).
Le document source porte `schema_version: "1.0.0"`, une `duration_ms`
déclarée et jusqu'à 4096 segments; une liste de segments vide est valide.
Chaque segment contient `start_ms`, `end_ms` et `text`, avec éventuellement
des mots temporisés, `speaker_id` et `confidence_ppm`. Chaque mot contient ses
propres `start_ms`, `end_ms`, `text` et éventuellement `confidence_ppm`.
Les confiances sont des entiers en parties par million entre 0 et 1 000 000.

L'opération `text.convert.audio-transcript-to-webvtt` exige le paramètre
`granularity`, explicitement égal à `segment` ou `word`; aucun mode implicite
n'est choisi. `segment` émet un cue par segment et ne projette ni la voix, ni
la confiance, ni les mots individuels. `word` émet un cue par mot et exige
une liste de mots pour chaque segment. Ces valeurs restent dans le JSON source
conservé séparément; le WebVTT est un export dérivé et n'est pas le document de
correction. Corriger le transcript consiste à éditer puis sauvegarder ce JSON
source avant de refaire l'export.

Le plugin n'infère et ne corrige aucun texte ni minutage : il utilise
uniquement les données fournies. Le JSON est UTF-8 strict et plafonné à 1 Mio;
les champs et types sont fermés, les booléens ne comptent pas comme des
entiers, les contrôles et le markup non pris en charge sont refusés. Les
temps sont des entiers en millisecondes, chaque début précède sa fin et reste
dans la durée déclarée; les segments exportables sont triés et non
chevauchants. Toute annotation `words` fournie est également validée dans les
deux modes : leurs bornes sont des entiers millisecondes non négatifs avec
`start_ms < end_ms`, dans la durée et le segment parent, et les mots sont
ordonnés et non chevauchants. Le mode
`segment` ne projette pas ces mots, mais ne les ignore pas lors de la
validation. La somme des mots annotés dans tous les segments est limitée à
4096, quel que soit le mode; le plafond reste aussi de 4096 cues exportés,
16 Kio UTF-8 par cue et 8 Mio pour le WebVTT canonique. Les caractères `&`
sont encodés `&amp;` comme dans l'autre conversion du plugin.

Le schéma applique `maxItems: 4096` séparément à chaque tableau `segments` ou
`words`. Ce mot-clé limite la longueur d'un tableau donné, pas la somme de
tableaux `words` imbriqués dans plusieurs segments; le plafond cumulatif de
4096 annotations est donc contrôlé par le handler. Voir la documentation
officielle JSON Schema sur les [contraintes de tableaux et `maxItems`](https://json-schema.org/understanding-json-schema/reference/array).

Le JSON source et le WebVTT dérivé doivent être archivés comme deux artefacts
distincts pour conserver les champs qui n'existent pas dans WebVTT et rendre
les corrections révisables. Ce pont n'analyse pas un fichier audio et ne
produit pas de transcription; l'exactitude des paroles et de leurs temps reste
à la charge de l'auteur ou d'un outil amont.

Les contrôles comportementaux de J137–J138 restent **`DEFERRED_USER`**. Aucun
test, build, import, exécution de plugin, fichier média ou outil audio n'a été
utilisé pour cette documentation.

## Patch de correction versionné du transcript (J141)

Le plugin subtitle accepte un patch JSON distinct, validé par le schéma fermé
[JSON Schema Draft 2020-12 du patch](../../examples/plugins/subtitle_reference/audio-transcript-correction.schema.json).
Sa forme `owow-audio-transcript-correction-v1` exige `schema_version`
`1.0.0`, `source_sha256` et une liste `corrections` bornée à 4096 entrées.
`source_sha256` contient 64 chiffres hexadécimaux minuscules et doit être
calculé sur les octets exacts du document source. Espaces, ordre des clés et
fins de ligne font donc partie de l'empreinte; le moindre changement de source
rend le patch périmé.

Chaque correction contient un JSON Pointer `path`, la valeur courante
`expected` et la nouvelle valeur `value`. Seules ces cibles existent :

- `/segments/i/text`, `/segments/i/start_ms`, `/segments/i/end_ms`;
- `/segments/i/words/j/text`, `/segments/i/words/j/start_ms`,
  `/segments/i/words/j/end_ms`.

Les indices `i` et `j` sont des nombres décimaux canoniques à base zéro qui
désignent des éléments existants; aucun ID ni autre chemin n'est accepté. Les
corrections ne peuvent toucher que le texte et les bornes temporelles des
segments ou mots. Les chemins répétés, clés ou cibles inconnues, hash périmé,
valeur `expected` qui ne correspond pas exactement à la source, type différent
du champ ciblé (notamment booléen à la place d'un entier) et données non
conformes sont refusés. Aucun tri, remplissage ou remplacement silencieux
n'a lieu.

Exemple illustratif (le hash de 64 `a` est une valeur fictive à remplacer par
le SHA-256 réel, sinon l'opération le refusera) :

~~~json
{
  "schema_version": "1.0.0",
  "source_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "corrections": [
    {
      "path": "/segments/0/text",
      "expected": "J'ai vu la lune",
      "value": "J'ai vu la Lune"
    },
    {
      "path": "/segments/0/words/1/end_ms",
      "expected": 2200,
      "value": 2210
    }
  ]
}
~~~

Le source et le patch sont deux entrées de provenance, conservées sans
modification. L'opération valide d'abord chacun, vérifie le hash et chaque
valeur attendue, applique toutes les corrections en mémoire sur une copie,
puis revalide intégralement le transcript résultant. Elle ne publie un nouvel
artefact JSON que si toute l'opération réussit; aucune sortie partielle
n'est émise. Les deux entrées et leur hash restent disponibles pour corriger
ou reprendre cette étape. Aucun ASR, modèle, génération de texte ou
d'horodatage n'est appelé.

Le fichier source est limité à 1 Mio, le patch à 1 Mio (2 Mio cumulés), la
liste à 4096 corrections et la sortie JSON à 1 Mio. Les limites et tous les
contrôles restent **`DEFERRED_USER`** jusqu'à une validation comportementale.

## Remplacement complet d'une liste de mots (J142)

Le patch garde la version `schema_version: "1.0.0"` et ses chemins
scalaires existants. La version `1.1.0` ajoute uniquement la cible
`/segments/i/words`, qui remplace la liste facultative entière du segment.
Un lecteur strict v1.0 continue d'accepter les anciens patchs v1.0 et refuse
la version v1.1 ou ce nouveau chemin; aucune migration implicite n'a lieu.

Pour ce chemin, `expected` vaut `null` si `words` est absent, sinon contient
l'array de mots complet actuellement présent, avec les mêmes objets dans le
même ordre. `value` est une nouvelle liste complète de 0 à 4096 objets mot,
ou `null` pour retirer le champ facultatif. Un mot a `start_ms`, `end_ms` et
`text`, avec `confidence_ppm` facultatif. La liste n'est ni fusionnée avec
l'ancienne ni triée automatiquement.

Exemple de remplacement en v1.1 (le hash fictif doit être remplacé par le
SHA-256 exact de la source; les mots doivent tenir dans le segment ciblé) :

~~~json
{
  "schema_version": "1.1.0",
  "source_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "corrections": [
    {
      "path": "/segments/0/words",
      "expected": [
        {"start_ms": 1200, "end_ms": 1500, "text": "J'ai", "confidence_ppm": 910000},
        {"start_ms": 1510, "end_ms": 1800, "text": "vu"}
      ],
      "value": [
        {"start_ms": 1200, "end_ms": 1500, "text": "J'ai", "confidence_ppm": 910000},
        {"start_ms": 1510, "end_ms": 1820, "text": "vu"},
        {"start_ms": 1830, "end_ms": 2050, "text": "ça"}
      ]
    }
  ]
}
~~~

Le même chemin peut ajouter `words` avec `expected: null`, ou supprimer la
liste existante avec `value: null`. Un patch sans correction, une correction
où `expected` et `value` sont identiques, un chemin répété, ou des chemins
parent/enfant qui se chevauchent (par exemple `/segments/0/words` et
`/segments/0/words/0/text`) est refusé. Un patch v1.1 peut combiner le
remplacement d'une liste avec d'autres cibles indépendantes; aucune autre
cible ne peut être modifiée implicitement.

Après toutes les corrections, le transcript entier est revalidé : chaque
tableau local contient au plus 4096 mots et le total de mots annotés dans tous
les segments ne dépasse pas 4096. Les types et intervalles doivent rester
valides, chaque mot dans son segment parent, et les segments comme les mots
ordonnés et non chevauchants. Aucun résultat n'est émis si une seule règle
échoue; la source et le patch restent inchangés et présents comme provenance.

## Réutilisation des ancres dans un plan vidéo (Jalon 151)

Le plugin facultatif `scene_transcript_plan_reference` peut relier un plan
scène/transcript au document `owow-audio-transcript-v1` utilisé ici. Les
indexes de segment et, le cas échéant, de mot sont explicitement choisis dans
le JSON de plan; son bord `start`/`end` désigne le timestamp correspondant du
transcript. Le validateur recontrôle les références et les règles de temps,
d'ordre et de bornes du transcript. Les temps restent en millisecondes
entières; les PTS vidéo et leur `time_base` sont conservés séparément. Les
corrections J141/J142 créent un nouveau transcript dont le hash diffère; il
faut alors réviser les hashes et références du plan avant de le valider.

Le plan ne génère ni ne corrige texte ou minutage, et l'étape ne lit aucun
audio. Le hash lie les octets du transcript choisi sans prouver qu'il
correspond aux paroles ou à la musique; un SHA-256 n'est pas une signature ni
une preuve d'authenticité. Il n'y a pas de synchronisation labiale, phonème ou
inférence de rythme. Voir le [guide vidéo](video-frame-extraction.md#plan-de-scènes-relié-au-transcript-jalon-151)
et le [guide audiovisuel](audiovisual-bridge.md#plan-editable-de-scènes-et-transcript-jalon-151).
Le comportement réel reste **`DEFERRED_USER`**.
