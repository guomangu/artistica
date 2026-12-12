# Grille d’acceptation — Jalon 22

## Portée et statut

Ce jalon ajoute le plugin facultatif `karaoke_reference`, fondé sur la
bibliothèque standard Python, pour relier `timeline_sync.json` v2 à un format
intermédiaire OWOW de cues karaoké puis à un sous-ensemble canonique ASS. Le
chemin inverse ASS → cues ne prétend lire que le profil émis par OWOW. Il ne
produit ni audio, ni rendu ASS, ni vidéo, et n’invente aucun minutage
phonémique.

**Toutes les validations comportementales restent `DEFERRED_USER`.** Cette
grille est documentaire; aucun test automatisé n’est ajouté ou lancé. Aucun
build, installation, import du package OWOW, CLI, runtime, handler, plugin,
rendu ou conversion média, téléchargement, modèle IA ou instance VastAI n’est
utilisé pendant le jalon. Seule la revue statique et `git diff --check` sont
autorisés.

## Contrats et types

| Opération | Entrée → sortie | Attendu statique | Validation comportementale |
| --- | --- | --- | --- |
| `text.karaoke.timeline-sync-to-cues` | Un artefact `data.timeline`, `application/json`, format `json` → un artefact `text.karaoke_cues`, `application/json`, format `owow-karaoke-cues-v1` | Projection de mots et de temps depuis `timeline_sync` v2 vers l’IR, sans paramètre, effet de bord, cache ni dépendance externe. | `DEFERRED_USER` — découverte, consentement plugin et résultat de conversion. |
| `text.karaoke.cues-to-ass` | Un artefact `text.karaoke_cues`, `application/json`, format `owow-karaoke-cues-v1` → un artefact `text.subtitle_track`, `text/plain`, format `ass` | Émission d’un événement ASS canonique par mot/cue; `\kf` porte la durée entière du mot en centisecondes. | `DEFERRED_USER` — émission et interopérabilité du profil ASS. |
| `text.karaoke.ass-to-cues` | Un artefact `text.subtitle_track`, `text/plain`, format `ass` → un artefact `text.karaoke_cues`, `application/json`, format `owow-karaoke-cues-v1` | Extraction du seul profil ASS canonique OWOW vers l’IR; l’ASS général est refusé. | `DEFERRED_USER` — refus des variantes et résultat de l’extraction. |

Chaque port a une cardinalité d’un artefact. Les sorties sont de nouveaux
artefacts; les sources humaines ne sont ni modifiées ni écrasées. Le plugin
est facultatif, ses formats/kinds sont déclarés dans son manifeste et aucun
handler n’est chargé implicitement. Toutes les opérations sont locales et
sans effet de bord; cache désactivé.

L’IR porte l’identifiant logique de schéma `owow.karaoke-cues/1.0.0`, le
champ de payload `schema_version: "1.0.0"` et l’identifiant de format
d’artefact `owow-karaoke-cues-v1`. L’objet racine contient exactement
`schema_version`, `duration_cs` et `cues`; chaque cue contient exactement
`text`, `start_cs`, `end_cs` et `speaker`.

## Source timeline et cues canoniques

| Domaine | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Encodage et taille | Entrée JSON UTF-8 stricte, bornée à 1 MiB. Un unique BOM UTF-8 initial est toléré et retiré; aucun encodage n’est deviné. Les sorties JSON sont sans BOM. Clés dupliquées et constantes `NaN`/`Infinity` sont refusées. | `DEFERRED_USER` — encodage, BOM, doublons, constantes non finies et limite exacte. |
| Racine timeline v2 | Exiger `schema_version: "2.0.0"`, `duration_sec` et `words`. Seuls les autres champs racine connus `audio_source`, `bpm`, `beats`, `downbeats`, `sections` et `shot_cut_grid` sont tolérés; ils sont ignorés et perdus. Les clés inconnues sont refusées. | `DEFERRED_USER` — champs requis, champs auxiliaires, clés inconnues et valeurs hors profil. |
| Mots | Chaque objet `words` exige `word`, `start`, `end` et accepte seulement les champs optionnels `phonemes` et `speaker`. Toute clé inconnue est refusée. Le texte est non vide, UTF-8 ≤1 KiB et tient sur une ligne; les espaces ordinaires sont permis. U+2028/U+2029, CR/LF, contrôles, BOM, accolades, chevrons et antislashs sont refusés afin de ne pas altérer le profil ASS. | `DEFERRED_USER` — champs, texte, Unicode et refus fail-closed. |
| Temps source | Les nombres sont finis et convertis par `Decimal` puis `ROUND_HALF_UP` au centième de seconde. La durée source est strictement positive et inférieure à 100 heures; elle donne une durée IR entière de 1 à 35 999 999 cs. Chaque mot respecte `0 <= start < end <= duration_sec`, et son intervalle doit rester positif après arrondi. | `DEFERRED_USER` — demi-centièmes, valeurs non finies, intervalle nul après arrondi et bornes de durée. |
| Ordre | Les débuts source doivent être non décroissants. Un début inférieur au précédent est refusé; les débuts égaux gardent l’ordre source. Aucun tri ni réordonnancement silencieux n’est permis. Les intervalles peuvent se chevaucher dans la limite des lanes. | `DEFERRED_USER` — ordre décroissant, égalités et chevauchements. |
| Phonèmes | Le champ optionnel `phonemes` est une liste de 0 à 128 chaînes non vides, chacune ≤64 octets UTF-8 et sans contrôle; il est validé puis perdu, sans créer de timing phonémique. | `DEFERRED_USER` — formes invalides, dépassements et perte explicite. |
| Speaker | `speaker` source absent devient `null` dans l’IR. S’il est présent, il doit être un identifiant ASCII `[A-Za-z0-9][A-Za-z0-9_-]{0,63}`; un `null` source explicite et toute autre forme sont refusés. | `DEFERRED_USER` — absent, identifiant valide et valeurs invalides/nulles. |
| Bornes IR | Au plus 4 096 cues; chaque texte ≤1 KiB UTF-8. `duration_cs` appartient à `[1, 35 999 999]` et chaque cue respecte `0 <= start_cs < end_cs <= duration_cs`. La sortie JSON complète, bornée à 8 MiB, est validée avant exposition. | `DEFERRED_USER` — compte, tailles, intervalles, durée et refus avant publication. |
| Piste vide | Une liste `words` vide est admise avec une durée valide et donne une piste IR vide. Une liste `cues` vide reste un état valide et doit être représentable par ASS canonique. | `DEFERRED_USER` — comportement exact des pistes sans événements. |

L’écart temporel maximal déclaré est de 5 ms par bord et de 10 ms pour la
durée après quantification centiseconde. Un intervalle qui devient nul,
sort de la durée ou violerait l’ordre est refusé; aucune correction silencieuse
n’est appliquée.

## Profil ASS canonique et retour

| Domaine | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Encodage | ASS UTF-8 sans BOM, fins de ligne LF, une nouvelle ligne finale; entrée ≤1 MiB et sortie complète ≤8 MiB. | `DEFERRED_USER` — encodage, fins de ligne et plafonds. |
| Durée explicite | Le champ Script Info unique `OWOWDurationCS:<n>` conserve la durée même si le dernier cue finit plus tôt ou si la piste est vide. `n` est compris entre 1 et 35 999 999. Cette extension OWOW n’est pas standard et les lecteurs ASS généraux peuvent l’ignorer. | `DEFERRED_USER` — champ requis, valeur, duplicata et piste vide. |
| En-tête et styles | Sections, champs et lignes `Format` sont exacts et canoniques. Les huit styles fixes `OWOW_Lane01` à `OWOW_Lane08` sont toujours présents dans l’ordre, même pour zéro cue; aucun autre style n’est admis. Le formatage des styles et marges suit le guide du pont. | `DEFERRED_USER` — structure, valeurs, ordre, styles manquants/extra et cas vide. |
| Événements | Un `Dialogue` par mot/cue. L’heure est `H:MM:SS.cc`, avec heure non rembourrée de 0 à 99 et minutes/secondes/centisecondes à deux chiffres. `Layer` vaut 0..7 et correspond à `OWOW_Lane01..08`; `Name` préserve le speaker ou est vide pour `null`. Les marges sont zéro et `Effect` vide. | `DEFERRED_USER` — cardinalité, champs, timestamps, lanes et voix. |
| Tag karaoké | Le seul override admis est l’unique `\kf` canonique au début du texte, dont la durée égale `end_cs - start_cs` pour le mot entier. Aucune précision phonémique ou syllabique n’est inférée. Les styles fixes et ce tag émis sont canoniques; tous styles, overrides, commentaires, directives, sections ou champs non canoniques sont refusés par l’extracteur. | `DEFERRED_USER` — génération, parsing, refus des directives et égalité exacte de durée. |
| Voix et texte | Speaker ASS vide redevient `null`, sinon il suit l’identifiant sûr ASCII. Texte et speaker ne doivent pas pouvoir injecter une directive ni changer la syntaxe des champs. | `DEFERRED_USER` — valeurs Unicode et neutralisation du profil ASS. |
| Ordre et lanes | Les cues restent ordonnés par départ non décroissant et les égalités gardent l’ordre d’entrée. L’algorithme parcourt cet ordre, assigne la première lane libre de 0 à 7 et libère une lane lorsque `end_cs <= start_cs` du cue suivant. Il y a au plus huit lanes actives simultanément au total; plus de huit chevauchements est refusé. Le nombre total de speaker IDs n’a pas de limite séparée. | `DEFERRED_USER` — ordre, allocation déterministe, réutilisation aux frontières et chevauchement excessif. |
| Aller-retour IR | `cues → ASS → cues` restaure exactement les champs IR et `duration_cs` sur le profil canonique. Le parser refuse les variantes ASS générales et l’ASS modifié hors de la sérialisation canonique. | `DEFERRED_USER` — égalité structurée, pistes vides et refus des variantes. |

La sérialisation ASS canonique est une représentation structurée réversible
avec l’IR dans ce sous-ensemble, pas une réversibilité octet par octet pour un
fichier ASS arbitraire. Le placement vertical dépend du lecteur et de sa
résolution; aucun rendu identique n’est garanti.

## Pertes et limites

La projection timeline perd les phonèmes, `audio_source`, `bpm`, `beats`,
`downbeats`, `sections`, `shot_cut_grid` et toute donnée absente de l’IR. Elle
quantifie les bords à la centiseconde selon les limites indiquées. Le retour
ASS ne restitue que le profil OWOW canonique; les autres styles ou mises en
forme ASS sont refusés, pas aplatis. Aucun audio, lecteur, renderer, libass,
FFmpeg, processus, réseau, GPU, cache, fichier temporaire ou dépendance
externe n’est requis par le plugin décrit.

Les références de conception, notamment Aegisub pour les tags karaoke et
`pysubs2` (licence MIT) comme comparaison conceptuelle, sont consignées dans
`ROADMAP.md`; aucun code, texte, asset ou dépendance n’est repris.

## Revue et validations différées

| Élément à recouper statiquement | Validation comportementale |
| --- | --- |
| Manifeste, package, IDs/directions, kinds/formats/MIME, cardinalités, paramètres, limites et sorties concordent. | `DEFERRED_USER` |
| Rejet des clés inconnues/dupliquées, `NaN`/`Infinity`, champs mot hors profil, texte/voice dangereux et nombres hors limites. | `DEFERRED_USER` |
| Conversion Decimal/`ROUND_HALF_UP`, ordre non décroissant sans tri, conservation des égalités, intervalles non nuls, durée et erreurs maximales. | `DEFERRED_USER` |
| Validité de l’IR exact, contrôle des phonèmes puis perte, speaker absent/null/ID et caps d’octets/cues. | `DEFERRED_USER` |
| Huit styles fixes et `OWOWDurationCS`, heures ASS canoniques, `\kf`, mapping Layer/style, limites de lanes et parser strict. | `DEFERRED_USER` |
| Aller-retour IR exact, pertes timeline explicites, artefacts source intacts et absence de dépendances/effets externes. | `DEFERRED_USER` |

Aucune validation comportementale ou automatisée n’est marquée réussie. La
revue de cette grille et le contrôle Git statique ne vérifient ni les
conversions ni l’intégration réelle dans le runtime.
