# Pont `timeline_sync` ↔ ASS karaoké (Jalon 22)

Le plugin facultatif `examples/plugins/karaoke_reference/` projette des cues
de mots horodatés vers un profil ASS restreint. Le parcours fourni est :

```text
timeline_sync.json v2 → cues canoniques OWOW → ASS canonique → cues canoniques OWOW
```

Les trois opérations ont des contrats distincts :

| Contrat | Entrée → sortie | Rôle |
| --- | --- | --- |
| `text.karaoke.timeline-sync-to-cues` | `data.timeline` (`application/json`, format `json`) → `text.karaoke_cues` (`application/json`, format `owow-karaoke-cues-v1`) | Convertit les mots du profil `timeline_sync` v2 vers l'IR de cues. |
| `text.karaoke.cues-to-ass` | `text.karaoke_cues` (`application/json`, format `owow-karaoke-cues-v1`) → `text.subtitle_track` (`text/plain`, format `ass`) | Écrit le profil ASS canonique OWOW. |
| `text.karaoke.ass-to-cues` | `text.subtitle_track` (`text/plain`, format `ass`) → `text.karaoke_cues` (`application/json`, format `owow-karaoke-cues-v1`) | Parse uniquement le profil ASS canonique émis par OWOW. |

Chaque opération prend un artefact en entrée et produit un nouvel artefact;
aucune ne reçoit de paramètre. Le plugin utilise uniquement la bibliothèque
standard de Python. Il ne lance pas de processus, n'utilise ni fichier
temporaire ni cache, et ne lit pas d'audio, ne rend pas les sous-titres et ne
contacte ni réseau ni GPU. Il n'interprète pas le sens des paroles.

## Source `timeline_sync` v2 et IR des cues

L'entrée est un objet JSON UTF-8 du schéma `schema_version: "2.0.0"`, avec
`duration_sec` strictement positif et inférieur à 100 heures, et `words`. Les
champs racine connus du profil sont
`schema_version`, `audio_source`, `bpm`, `duration_sec`, `beats`, `downbeats`,
`sections`, `words` et `shot_cut_grid`. Seuls la durée et les mots alimentent
les cues; `audio_source`, `bpm`, beats/downbeats, sections et grille de plans
sont ignorés, pas transformés. Une clé racine inconnue ou dupliquée est
refusée.

Les deux entrées JSON — `timeline_sync` et l'IR des cues — tolèrent un BOM
UTF-8 uniquement au début du fichier; il est retiré avant l'analyse. Un BOM
dans une valeur texte reste refusé.

Chaque entrée `words` contient uniquement `word`, `start`, `end` et les champs
optionnels `phonemes` et `speaker`. Les phonèmes, lorsqu'ils existent, doivent
être un tableau de 0 à 128 chaînes non vides, chacune de 64 octets UTF-8 au
plus et sans caractères de contrôle; le profil les valide puis les ignore,
car aucun temps phonémique n'est fourni. Le `speaker`, lorsqu'il existe, est
un identifiant ASCII correspondant à `[A-Za-z0-9][A-Za-z0-9_-]{0,63}`;
`null` explicite est refusé, une voix absente devient `null` dans l'IR. Toute
autre clé de mot, texte vide, multi-ligne, contenant des contrôles, BOM,
U+2028/U+2029, accolades, signes `<`/`>` ou antislash, ou supérieur à 1 Kio
UTF-8 est refusé; les espaces ordinaires sont permis.
Les valeurs de temps doivent être finies; chaque début précède sa fin et reste
dans la durée. Les
départs décroissants sont refusés; les égalités conservent l'ordre source.
L'opération ne fabrique pas de timing et ne reconstitue pas de phonèmes.

Le format intermédiaire porte l'identifiant de schéma
`owow.karaoke-cues/1.0.0` et le format d'artefact
`owow-karaoke-cues-v1`. Son champ `schema_version` vaut `1.0.0` :

```json
{
  "schema_version": "1.0.0",
  "duration_cs": 15024,
  "cues": [
    { "text": "Minuit", "start_cs": 1512, "end_cs": 1558, "speaker": "lead_vocal" }
  ]
}
```

Les objets IR n'acceptent que ces clés racine et, par cue, exactement `text`,
`start_cs`, `end_cs` et `speaker`. Les bornes de temps sont des entiers en
centisecondes; `duration_cs` est compris entre 1 et 35 999 999, et
`start_cs`/`end_cs` sont des entiers.
Chaque cue contient un texte non vide d'au plus 1 Kio UTF-8 sur une seule ligne,
un début, une fin et `speaker`, qui vaut un identifiant sûr ou `null`. Les
identifiants de voix suivent `[A-Za-z0-9][A-Za-z0-9_-]{0,63}`. Les accolades,
signes `<`/`>`, antislashs, BOM, U+2028/U+2029 et caractères de contrôle du
texte sont refusés pour empêcher les directives ASS ou le markup; les espaces
ordinaires sont admis. Les cues restent dans la durée,
dans l'ordre et le profil, sans intervalle nul après quantification.
Le JSON est borné à 1 Mio à l'entrée, la sortie à 8 Mio; durée strictement
inférieure à 100 heures, au plus 4096 mots/cues, texte UTF-8 d'au plus 1 Kio
par mot. Les clés inconnues ou dupliquées et les valeurs numériques non
finies font échouer le traitement.

## Conversion centiseconde et génération ASS

Les secondes JSON sont converties avec `Decimal` puis arrondies au centiseconde
par `ROUND_HALF_UP`. Chaque début et fin est ainsi quantifié à un maximum de
5 ms de son instant d'origine; la durée résultante peut différer d'au plus
10 ms. Si un intervalle devient nul après arrondi, sort de la durée ou viole
l'ordre du profil, il est refusé avant la génération de sortie.

Le contrat cues→ASS émet une ligne `Dialogue` par mot, avec un tag `\kf` dont
la durée entière porte le mot complet. Dans ASS, cette famille de tags utilise
les centisecondes; OWOW ne prétend donc pas à une synchronisation à la syllabe
ou au phonème. Le champ ASS `Name` conserve le speaker. Les Dialogue sont
émis dans l'ordre source (départs non décroissants, égalités conservées); la
disposition des lignes réutilise
une lane dès que `end_cs <= start_cs`. Le profil autorise au plus huit lanes
simultanément actives au total, sans limite séparée du nombre d'identifiants de
speaker. Un neuvième chevauchement est refusé. La position verticale des lanes
est indicative et dépend du lecteur/résolution; aucun rendu identique n'est
promis.

Le fichier conserve `duration_cs`, même si sa durée dépasse la fin du dernier
mot, au moyen de l'unique champ Script Info canonique
`OWOWDurationCS:<n>`. Cette extension OWOW est nécessaire à la restitution de
`duration_cs`; des outils ASS généraux peuvent l'ignorer. Le profil écrit en
UTF-8 sans BOM, avec fins de ligne LF et une dernière nouvelle ligne. Il
contient exactement `[Script Info]`, `ScriptType: v4.00+`, `PlayResX: 1280`,
`PlayResY: 720` et `OWOWDurationCS:<n>`, puis `[V4+ Styles]`, un en-tête de
styles exact
`Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding`
et exactement les huit styles fixes `OWOW_Lane01` à `OWOW_Lane08`, même pour
un track vide. Chaque ligne suit exactement
`Style: OWOW_LaneNN,Arial,48,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,2,0,2,40,40,<40+64*(N-1)>,1`
avec `NN` égal au numéro de lane sur deux chiffres. La marge verticale de la
lane `n` vaut `40 + 64*(n-1)`. Enfin `[Events]` et l'en-tête exact
`Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text`
précèdent un `Dialogue` par cue : `Layer` est un entier de 0 à 7 (lane moins
un), l'heure est `H:MM:SS.cc` (heure non rembourrée de 0 à 99; minutes,
secondes et centisecondes sur deux chiffres), `Name` est la voix ou vide si
elle est nulle,
les marges et l'effet sont nuls. Le champ texte commence par une accolade
ouvrante, le seul override `\kf` suivi de `end_cs - start_cs`, soit la durée
du cue en centisecondes, puis une accolade fermante et le mot sûr; il n'y a
pas d'antislash avant l'accolade ouvrante.
Un rendu par un lecteur ou un éditeur ASS n'est pas produit ni validé ici.

Le parseur ASS inverse n'accepte que le fichier canonique défini par le
générateur OWOW : en-tête, champs Script Info, les huit styles OWOW, le format
d'événements attendu, puis `Dialogue` au profil d'un mot. Seuls les styles
`OWOW_Lane01..08` et le tag `\kf` exact sont admis. Toute directive,
section, style, commentaire, override ou mise en forme hors profil canonique
est refusé.
Les valeurs de voix et de texte susceptibles de modifier la syntaxe ASS sont
également refusées. L'extracteur ne prétend pas lire les variantes SSA/ASS
courantes.

## Pertes et portée du retour

Le chemin `cues → ASS → cues` conserve les champs du format intermédiaire dans
ce profil canonique, mais normalise la syntaxe du conteneur : les octets source
ne sont pas restitués à l'identique. La conversion depuis `timeline_sync`
perd volontairement les phonèmes, `audio_source`, `bpm`, beats/downbeats,
sections, `shot_cut_grid` et toute donnée non portée par l'IR. La quantification
centiseconde limite la précision temporelle. Le plugin ne traite ni la forme
ASS générale, ni les couleurs, animations, styles libres, mise en page,
transcription, audio ou sémantique.

La documentation de [Aegisub sur les tags ASS](https://aegisub.org/docs/latest/ass_tags/)
sert de référence conceptuelle pour `\k`/`\kf` et leur durée en
centisecondes; OWOW applique volontairement `\kf` à un mot complet. La
bibliothèque [pysubs2](https://github.com/tkarabela/pysubs2) sous
[licence MIT](https://github.com/tkarabela/pysubs2/blob/master/LICENSE.txt)
est seulement une comparaison de portée et d'ergonomie. OWOW n'ajoute pas cette
dépendance et ne reprend aucun code, texte ou asset.

Le plugin est optionnel; le reste du graphe n'acquiert aucune nouvelle
capacité ASS sans ses contrats. Les validations de parsing, de bornes,
d'arrondis, de lanes, de génération et d'extraction restent
**`DEFERRED_USER`**. J14, J20 et J21 restent inchangés.
