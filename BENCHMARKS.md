# Registre des benchmarks conceptuels

Date de consultation et de revue documentaire : **2026-12-14**. Ce registre
compare des concepts utiles à OWOW; il ne prescrit ni compatibilité ni
comportement que le code n’implémente pas. Le cahier des charges reste
autoritaire.

## DVC — graphe d’étapes, sorties et reprise

### Concepts retenus

DVC décrit les pipelines comme des étapes reliées par leurs dépendances et
sorties. Ses commandes de pipeline permettent d’exécuter les étapes et de
récupérer des sorties mises en cache. Ces idées éclairent la représentation
explicite des étapes, de leurs entrées/sorties et des possibilités de reprise
dans OWOW.

### Limites et non-applicabilité

Cette comparaison ne propose pas d’adopter DVC, son cache, son format de
pipeline, ses commandes ou son modèle de stockage. OWOW conserve ses contrats,
son registre et ses règles de provenance propres. Une sortie présente dans une
archive OWOW n’est pas, de ce seul fait, une sortie DVC ou un résultat dont DVC
a vérifié la reproductibilité.

Sources primaires : [exécution des pipelines DVC](https://doc.dvc.org/user-guide/pipelines/running-pipelines), [structure de projet DVC](https://doc.dvc.org/user-guide/project-structure) et [licence DVC](https://github.com/treeverse/dvc/blob/main/LICENSE) (**Apache-2.0**).

### DVC fichiers de métriques et `metrics diff` — comparaison conceptuelle (J179/J181)

La commande `dvc metrics diff` fournit un repère conceptuel pour comparer des
métriques entre révisions. J179 applique uniquement l'idée générale d'une
différence signée aux totaux `wire_bytes_observed` et
`wire_bytes_estimated` déclarés par direction. OWOW ne reprend ni le modèle,
ni le format, ni le code de DVC, et n'ajoute pas de dépendance DVC.

Cette comparaison ne transforme pas les déclarations OWOW en télémétrie :
DVC ne fournit aucune preuve de trafic réseau OWOW ni de sa facturation, et
`wire_bytes_observed` reste une déclaration locale de l'utilisateur. La
licence du projet DVC est **Apache-2.0**. Sources primaires : [DVC
`metrics diff`](https://s.dvc.org/command-reference/metrics/diff) et [licence
upstream](https://github.com/treeverse/dvc/blob/main/LICENSE).

J181 réutilise ces références uniquement comme repères conceptuels : consulter
des métriques exposées par une commande de type [DVC `metrics show`](https://dvc.org/doc/command-reference/metrics/show),
puis les comparer avec `metrics diff`. Sa copie locale d'inventaire v1.1 suit
le contrat JSON OWOW et ne reprend aucun format de fichier, modèle, code,
schéma ou dépendance DVC. Les valeurs d'estimation restent dérivées des
déclarations locales; cette copie n'atteste ni transfert, ni débit, ni résultat
réel. La licence DVC demeure **Apache-2.0**; les sources primaires et la
licence citées pour J179 sont celles réutilisées ici.

## in-toto — sujet, empreinte et prédicat

### Concepts retenus

Le format de Statement in-toto lie un sujet, des digests et un prédicat
versionné. Cette séparation est un repère conceptuel pour structurer une
provenance qui relie des sorties et leurs empreintes aux détails d’une
transformation.

### Limites et non-applicabilité

OWOW ne produit pas de Statement in-toto, n’en revendique pas la conformité et
ne signe pas ses manifestes locaux. Le manifeste d’archive OWOW reste un
enregistrement local non signé et ne prouve ni l’identité de son auteur ni
l’authenticité des données. Il ne faut pas confondre une empreinte calculée
localement avec une attestation signée.

Sources primaires : [spécification in-toto Statement](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md) et [licence du projet in-toto attestation](https://github.com/in-toto/attestation/blob/main/LICENSE) (**Apache-2.0**).

## SLSA — provenance de builds logiciels

### Concepts retenus

La spécification SLSA Build Provenance fournit un modèle de provenance pour la
construction de logiciels, notamment les entrées, l’exécution et les sorties
d’un build. Elle sert de référence conceptuelle pour distinguer ces aspects
lorsqu’on décrit la provenance.

### Limites et non-applicabilité

SLSA Build Provenance concerne les builds logiciels. Elle ne constitue pas un
format de manifeste média OWOW et n’est pas une certification de la provenance
des médias traités par le framework. OWOW ne déclare aucune conformité SLSA et
ne reprend ni outil, ni schéma, ni code SLSA.

Sources primaires : [spécification SLSA Build Provenance v1.2](https://slsa.dev/spec/v1.2/build-provenance), [licence du contenu de spécification](https://github.com/slsa-framework/slsa/blob/main/LICENSE.md) et [README du projet SLSA](https://github.com/slsa-framework/slsa/blob/main/README.md). La **Community Specification License 1.0** couvre le contenu de spécification qu’elle gouverne, et non le code source; le README précise que certaines parties préexistantes restent sous Apache-2.0.

## FFmpeg `astats` et librosa RMS — statistiques techniques par trame

### Concepts retenus

Le filtre `astats` de FFmpeg expose des métriques telles que le niveau RMS,
les crêtes d'échantillon et le décalage DC, pour chaque canal et sur des
fenêtres configurées. `librosa.feature.rms` calcule le niveau RMS par trame à
partir des échantillons ou d'un spectrogramme. Ces interfaces confirment
l'utilité de mesures localisées et séparées par canal pour comparer des
signaux.

J136 garde une portée plus étroite : un rapport déterministe par WAV PCM16
J12, avec mesures globales par canal et fenêtres fixes d'une seconde. Les
rapports restent des statistiques d'échantillons; ils ne mesurent pas la
sonie perçue LUFS, le true peak, la qualité artistique ou la présence de
clipping audible. Les métriques ne concluent pas qu'un segment est silencieux.

### Limites, licences et non-applicabilité

La licence FFmpeg est LGPL 2.1 ou ultérieure, avec des parties optionnelles
sous GPL 2 ou ultérieure selon la configuration de la compilation. OWOW ne
fournit pas de binaire FFmpeg pour ce rapport et n'appelle pas le filtre
`astats`; le plugin PCM reste en bibliothèque standard.

La licence upstream de librosa est ISC, mais sa configuration upstream
courante déclare Python >=3.12. Cette dépendance et sa pile scientifique ne
sont pas ajoutées au projet, qui cible Python 3.10+ avec le noyau léger. OWOW
ne reprend ni code, ni dépendance, ni format de rapport de FFmpeg ou librosa.

Sources primaires : [documentation FFmpeg `astats`](https://ffmpeg.org/ffmpeg-filters.html), [licence et configuration FFmpeg](https://ffmpeg.org/legal.html), [documentation librosa RMS](https://librosa.org/doc/0.10.2/feature.html), [licence librosa](https://github.com/librosa/librosa/blob/main/LICENSE.md) et [configuration upstream librosa](https://github.com/librosa/librosa/blob/main/setup.cfg). Consultées le **2026-12-14**.

## FFmpeg `volume` — gain scalaire et dépassement

### Concepts retenus

Le filtre `volume` applique un facteur d'amplitude à un flux. C'est un repère
conceptuel pour une opération de gain linéaire explicite; un facteur qui pousse
des samples au-delà de la plage de sortie peut les écrêter. J140 adopte le
contrat du facteur fourni par l'utilisateur, mais effectue le calcul entier
PCM16 et refuse l'opération entière dès qu'un résultat dépasse la plage. Ce
n'est pas une équivalence avec FFmpeg et le plugin n'appelle pas le filtre.

### Limites et non-applicabilité

Cette comparaison n'ajoute pas FFmpeg, de sous-processus ou de dépendance.
Le gain PCM16 J140 arrondit les valeurs fournies et peut perdre de
l'information par quantification; il ne normalise pas le signal, ne le limite
pas et ne promet ni EQ ni mastering. Aucun code ni format de FFmpeg n'est
repris.

Source primaire : [documentation officielle des filtres FFmpeg,
`volume`](https://ffmpeg.org/ffmpeg-filters.html). Consultée le **2026-12-14**
par l'orchestrateur avant ce jalon.

## OpenAI Whisper — forme des segments et minutage de mots

### Concepts retenus

L'implémentation upstream de Whisper représente les résultats de transcription
avec des segments dotés de `start`, `end` et `text`; l'option
`word_timestamps` ajoute des minutages au niveau des mots. Cette forme fournit
un repère pour le transcript structuré `owow-audio-transcript-v1`, qui sépare
les segments, leurs mots optionnels et les métadonnées éditables. La
configuration Python upstream consultée énumère notamment NumPy, Numba et
PyTorch : cette pile constitue seulement un repère de forme et de coût
d'intégration, pas une dépendance prévue pour le plugin subtitle.

### Limites, licences et non-applicabilité

Le plugin subtitle de OWOW ne charge pas Whisper et n'analyse pas de son. Il
convertit uniquement les textes et horodatages déjà présents dans le JSON
source vers un WebVTT dérivé; aucune parole ni aucun timing n'est généré ou
corrigé. Aucun code, paquet, modèle ou poids n'est intégré. La licence MIT du
dépôt upstream couvre le code soumis à cette licence; elle ne permet pas de
présumer la licence ou les conditions des poids de modèle associés.

Sources primaires : [fonction de transcription Whisper](https://github.com/openai/whisper/blob/main/whisper/transcribe.py), [licence upstream](https://github.com/openai/whisper/blob/main/LICENSE) et [dépendances Python déclarées](https://github.com/openai/whisper/blob/main/pyproject.toml). Consultées le **2026-12-14**.

## JSON Schema `maxItems` — portée d'une limite de tableau

La référence officielle JSON Schema décrit `maxItems` comme une contrainte
sur la longueur d'un tableau donné. C'est un repère utile pour distinguer dans
le transcript OWOW la limite locale d'un tableau `words` de la limite
cumulative qui compte les mots annotés dans plusieurs segments : le schéma
pose la première, tandis que le handler applique la seconde. OWOW n'étend pas
la portée du mot-clé et ne reprend aucun code du site de référence.

Source primaire : [référence JSON Schema sur les tableaux et `maxItems`](https://json-schema.org/understanding-json-schema/reference/array). Consultée le **2026-12-14**.

## `jsonschema` Python — valider le schéma et l'instance (J158)

La documentation de `Draft202012Validator.check_schema` distingue la validité
du schéma contre son méta-schéma de la validation de données :
`Validator.iter_errors(instance)` parcourt ensuite les violations de
l'instance. J158 applique cette séparation au manifeste local : le contrôle
Draft 2020-12 confirme sa forme fermée, puis `archive.py` conserve ses propres
invariants de plan, de stage, de hash et de filesystem. Les erreurs internes
restent masquées derrière une erreur générique et une indisponibilité bloque
l'archive.

`jsonschema` est déjà fourni par l'extra optionnel `remote-preflight`; J158
n'ajoute ni dépendance ni code de bibliothèque. Le package upstream déclare la
licence MIT. Cette comparaison est conceptuelle : OWOW ne copie pas de code,
de dépendance ni de schéma de `jsonschema`.

Sources primaires : [protocole Validator, `check_schema` et `iter_errors`](https://python-jsonschema.readthedocs.io/en/stable/validate/), [métadonnées de licence upstream](https://github.com/python-jsonschema/jsonschema/blob/main/pyproject.toml) et [texte MIT du projet](https://github.com/python-jsonschema/jsonschema/blob/main/COPYING). Consultées le **2026-12-14**.

## RFC 6902 — précondition `test` et remplacement `replace`

### Concepts retenus

RFC 6902 distingue une opération `test`, qui exige qu'une valeur existe à un
JSON Pointer donné, et `replace`, qui substitue la valeur de cette cible.
Cette distinction éclaire le patch de correction OWOW : chaque cible autorisée
porte sa valeur précédente `expected` et sa nouvelle `value`, puis la source
est revalidée après application complète. J142 l'étend au remplacement d'une
liste complète de mots à `/segments/i/words`, avec `expected` égal à l'array
entier ou `null` si absent. Cette cible parent entre en conflit avec tout
chemin enfant vers un mot et le patch OWOW les refuse ensemble.

### Limites et non-applicabilité

Le format `owow-audio-transcript-correction-v1` est un contrat spécifique et
fermé. Il n'est pas un document RFC 6902 et ne revendique pas sa conformité :
il n'accepte ni opérations JSON Patch arbitraires, ni chemins libres. Son
allowlist, sa migration de schema_version 1.0.0 vers 1.1.0, son hash source,
les conflits parent/enfant, ses limites et sa validation sont propres à OWOW.
Aucun code de bibliothèque ni dépendance RFC 6902 n'est intégré.

Source primaire : [RFC 6902, JavaScript Object Notation (JSON) Patch](https://www.rfc-editor.org/info/rfc6902/). Référence conceptuelle consultée avant J141; aucune recherche réseau n'a été faite pour ce jalon.

## FFmpeg `loudnorm` — mesures et normalisation linéaire (J143–J145)

### Concepts retenus

Le filtre `loudnorm` expose notamment des mesures d'entrée (`input_i`,
`input_lra`, `input_tp`, `input_thresh`) et un format de rapport JSON. J143
ajoute un rapport d'analyse borné pour AAC ADTS mono; J144 étend cette même
opération aux sources mono ou stéréo. Elle conserve seulement ces champs
d'entrée, pas les valeurs calculées pour la sortie du filtre. La commande
fixe explicitement `dual_mono=false`; les sources mono ne reçoivent donc pas
de compensation dual-mono. En mode dynamique, le filtre peut suréchantillonner
l'audio à 192 kHz afin de mesurer le true peak. Le handler dirige le signal
vers un muxer `null` et n'écrit pas de nouvel audio.

Les valeurs décimales du processus sont converties exactement en entiers de
centi-unités (`metric_scale: "centi"`) sans passage par float ni arrondi.
Chaque champ garde son unité native : LUFS pour `input_i` et `input_thresh`,
LU pour `input_lra`, et dBTP pour `input_tp`.
Les chaînes `-inf` et `N/A` indiquent des valeurs non mesurables et deviennent
`null` dans le JSON; les autres valeurs non finies sont refusées. Ce choix est
une représentation du rapport OWOW et ne modifie pas les mesures FFmpeg.

Le producteur émet depuis J144 `schema_version: "1.1.0"` et ajoute
`source_sha256` (SHA-256 des octets source exacts, calculé au fil de l'unique
staging) et `channels`. Le schéma fermé conserve la lecture des rapports
historiques v1.0.0, où ces deux champs sont absents; en v1.1.0 ils sont requis.

J145 consomme les mesures exactes liées à cette empreinte et les paramètres de
cible explicites pour `loudnorm` en mode linéaire (`linear=true`) avec
`dual_mono=false`. La mesure de sortie doit confirmer
`normalization_type=linear`; un fallback dynamique ou `output_tp` supérieur à
la cible est refusé. L'opération produit un WAV PCM16 au taux/canaux source et
un rapport de provenance fermé qui empreinte le rapport d'analyse et le WAV,
enregistre les cibles et les métriques de sortie. Il ne réencode pas en AAC.
L'exécution linéaire n'ajoute pas de compression dynamique ni de contenu.

### Limites et non-applicabilité

Un résultat R128 décrit les métriques calculées sur le signal traité; il ne
représente pas un jugement subjectif de qualité musicale, ne certifie pas un
mastering et ne corrige ni ne normalise l'audio. L'opération est facultative,
locale et dépend des capacités du binaire FFmpeg déjà installé par l'opérateur.
OWOW ne fournit, n'installe ni ne télécharge FFmpeg; aucun code ou dépendance
n'est repris de la documentation ou du code source de référence.

Sources primaires : [documentation du filtre `loudnorm`](https://ffmpeg.org/ffmpeg-filters.html#loudnorm) et [code source de `af_loudnorm.c`](https://www.ffmpeg.org/doxygen/trunk/af__loudnorm_8c_source.html).
Références fournies et consultées avant J143; aucune recherche réseau
additionnelle n'a été effectuée pour J144–J145.

## FFmpeg `scdet` et `showinfo` — repères de scène (J146–J147)

Le filtre documenté `scdet` fournit des scores basés sur les différences
visuelles entre frames et peut attacher des informations temporelles. J146
retient ce principe pour proposer des candidats que l'utilisateur peut
inspecter, corriger ou écarter, puis relier à l'extraction d'une fenêtre de
frames. J147 utilise `scdet=sc_pass=1` pour ne transmettre que les frames
détectées, puis `showinfo` pour lire leur PTS entier signé sur 64 bits dans le
time base du pad d'entrée. `-copyts` sans `-start_at_zero` conserve les
offsets temporels source. L'opération apparie les événements `scdet` et les
lignes `showinfo` par leur ordre et cardinalité, et vérifie que le time base
de la chaîne reste égal à celui du flux sélectionné. Le PTS peut être négatif
si la source l'est; il reste exact en unités du time base source, tandis que
les secondes sont un champ d'affichage. Les deux filtres produisent des
repères, pas une classification des scènes ni une compréhension sémantique.
Les flashs, changements lumineux et mouvements rapides peuvent générer de
faux positifs.

Les sources Doxygen montrent que `scdet` expose `lavfi.scd.time` et que
`showinfo` expose `pts_time` en les formatant depuis le PTS et le time base
avec `av_ts2timestr`. Après vérification que le time base du pad est celui du
flux source, l'opération peut comparer exactement les deux représentations
décimales pour confirmer l'appariement; `pts` entier reste la valeur de
référence du rapport. Cette description compare le comportement documenté,
sans reprendre de code FFmpeg.

OWOW ne copie pas le code FFmpeg et n'ajoute pas de dépendance. Le filtre et
les codecs disponibles varient selon le build local; la licence applicable
dépend de sa configuration et des composants compilés. Aucun exécutable
FFmpeg n'est livré ou installé par l'opération.

Sources primaires consultées le 2026-12-14 : [documentation FFmpeg du filtre `scdet`](https://ffmpeg.org/ffmpeg-filters.html#scdet), [source Doxygen de `scdet` et `lavfi.scd.time`](https://ffmpeg.org/doxygen/trunk/vf_scdet_8c_source.html), [documentation du filtre `showinfo`](https://ffmpeg.org/ffmpeg-filters.html#showinfo), [options globales FFmpeg `-copyts` et `-start_at_zero`](https://ffmpeg.org/ffmpeg.html#Advanced-options), et [source Doxygen de `showinfo` sur `AVFilterLink.time_base` et les PTS](https://ffmpeg.org/doxygen/trunk/vf_showinfo_8c_source.html).

## FFmpeg `select` — aperçus depuis des coupes choisies (J148)

Le filtre `select` permet de transmettre les frames qui correspondent à une
expression, mais les expressions FFmpeg sont évaluées en nombres à virgule
flottante de type `double`. Une sélection `eq(pts, n)` ne garantit donc pas
l'égalité pour tout PTS int64. J148 refuse les PTS en dehors de ±2^53, plage
entière conservatrice exactement représentable par un `double`, plutôt que de
les arrondir et prétendre à une extraction exacte. L'utilisateur fournit les
indexes de candidats; l'opération prend leurs PTS dans le rapport J147 v1.1.
Pour borner le travail de décodage, elle calcule le départ par division
rationnelle entière `seek_us = floor(PTS × time_base_num × 1 000 000 /
time_base_den)`, puis refuse les résultats hors int64 `AV_TIME_BASE` ou non
représentables par le parseur borné. Il formate les microsecondes en secondes
décimales à précision 1 µs et passe `-ss <secondes>` avant `-i`, avec
`-seek_timestamp 1`, `-copyts`, `-accurate_seek` et `-t 3` avant l'entrée. Le
seek borne la fenêtre de démultiplexage à trois secondes; l'expression
`select` sur le PTS reste l'autorité du choix, et `showinfo` vérifie le PTS
exact et le `time_base`, avec un unique PTS attendu par lancement. Un processus
FFmpeg est lancé par candidat, avec une deadline globale de 600 s pour au plus
32 lancements; une erreur annule tout le batch. Cela évite de scanner
séquentiellement tout un MP4 seekable, mais peut redécoder un GOP par seek.
Le comportement documenté sert de repère; aucun code FFmpeg n'est repris.

Références primaires consultées le 2026-12-14 : [filtre FFmpeg `select`](https://ffmpeg.org/ffmpeg-filters.html#select), [évaluation des expressions FFmpeg](https://ffmpeg.org/ffmpeg-utils.html#Expression-Evaluation), [API AVExpr Doxygen](https://ffmpeg.org/doxygen/trunk/eval_8h.html), [options CLI FFmpeg `-ss`, `-seek_timestamp`, `-copyts` et accurate seek](https://ffmpeg.org/ffmpeg.html). Le filtre et les codecs disponibles ainsi que la licence applicable dépendent du build FFmpeg local.

## OpenTimelineIO — références et timelines éditoriales (J149/J151/J152)

OpenTimelineIO sert de comparaison aux jalons J149/J151 : son API et son
format d’interchange décrivent l’ordre des éléments, les plages source des
clips et les références vers des médias externes; le conteneur ne transporte
pas les médias. Cette séparation illustre l’intérêt d’un plan éditorial
révisable distinct du rendu. Le modèle `RationalTime` sérialise toutefois
`value` et `rate` comme nombres `double`; il ne doit donc pas remplacer les PTS
entiers signés et le `time_base` qui attestent les frames OWOW. J149 garde le
catalogue en PTS entier et time_base, tandis que J151 relie par hashes un
intervalle choisi à une ancre de transcript explicite et un placement manuel
en millisecondes entières. Le montage suit les lignes du plan, conserve chaque
intervalle complet à vitesse d'origine, permet les gaps et refuse les
overlaps. Les bornes sont comparées en arithmétique entière après
cross-multiplication avec `time_base`; aucun flottant ne convertit les PTS en
millisecondes. Le plan reste un document OWOW autonome et
éditable, sans dépendance OpenTimelineIO ni reprise de code. Un
`time_base` unique au niveau supérieur du catalogue s'applique à tous les
intervalles OWOW semi-ouverts en PTS : les scènes choisies s'arrêtent
au candidat suivant de la liste complète J147, et la dernière borne reprend
le champ ffprobe `start_pts` du flux plus `duration_ts` dans le même
`time_base`. Le rapport
lie les trois sources et chaque aperçu par hash, mais ne transporte aucun
média et ne réalise ni découpe ni rendu. J151 ajoute les hashes exacts du
transcript et du plan éditable, plus les indexes d'ancrage et les offsets
explicitement fournis; l'association vidéo/transcript n'est pas une preuve de
synchro labiale ou de correspondance aux paroles. Les SHA-256 sont des
empreintes d'octets, pas des signatures d'authenticité. Aucune piste audio
n'est jointe à ce plan; une étape future devra y lier explicitement sa
provenance.

L'audit J152 constate que les vidéos utilisateur sont multiples alors que le
plan J151 accepte un seul MP4 et son catalogue J149. La documentation
OpenTimelineIO présente un cut list comme plusieurs clips ordonnés sur un
track, chacun lié à sa media reference et à son `source_range`; elle distingue
gaps et transitions comme éléments de timeline séparés. J152 reprend seulement
ce modèle conceptuel pour lier plusieurs couples source/catalogue à un même
ordre éditorial. Chaque source OWOW conserve son hash et son `time_base` entier
propres; les placements restent sur la timeline du transcript. J152 reste
indépendant d'OpenTimelineIO : ni sa dépendance, ni son schéma, ni son code ne
sont repris. Les transitions et overlays ne sont pas inclus dans la première
version multi-source.

La cardinalité multi-valuée du runtime est par port, non par couple : la
planification associe indépendamment les artefacts correspondants et ne lie
pas le n-ième MP4 au n-ième catalogue. Le profil J152 utilise donc les hashes
exacts du MP4 et du rapport J149 pour former chaque paire, puis un
`source_index` explicite dans le plan pour relier chaque scène à sa source.
Les scènes peuvent être réordonnées ou réutilisées; leurs PTS restent dans le
`time_base` propre à chaque fichier. L'ordre du montage et les placements en
millisecondes du transcript sont validés contre chaque durée rationnelle de
source sans convertir les PTS entre time_base. Le futur rendu devra encore
normaliser dimensions, cadence et couleurs entre sources. Cette association
et ces hashes ne prouvent ni l'authenticité des fichiers ni l'origine audio du
transcript.

Sources primaires consultées le 2026-12-14 : [dépôt et aperçu du modèle
OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO),
[plages temporelles et `source_range`](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/main/docs/tutorials/time-ranges.md),
[structure de timeline et cut list](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/main/docs/tutorials/otio-timeline-structure.md),
[références média et source ranges dans un adapter](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/main/docs/tutorials/write-an-adapter.md),
[schéma sérialisé `RationalTime`](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/main/docs/tutorials/otio-serialized-schema.md),
[licence Apache-2.0](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/main/LICENSE.txt),
[source Doxygen ffprobe pour `start_pts` et `duration_ts`](https://ffmpeg.org/doxygen/trunk/ffprobe_8c_source.html).
Références consultées le 2026-12-14; aucune recherche réseau additionnelle n'a été effectuée dans J149.

## FFmpeg `trim` — matérialiser les intervalles vidéo (J150)

J149 fournit les PTS exacts des frames de début et la fin exclusive dans le
`time_base` source, mais aucun fichier de clip réutilisable n'est encore créé.
Le filtre vidéo `trim` accepte `start_pts` et `end_pts` en unités de la base de
temps du lien d'entrée; `end_pts` désigne la première frame écartée. Il
préserve les horodatages source. J150 applique `setpts=PTS-STARTPTS` seulement
après cette sélection afin que chaque fichier autonome commence à zéro; le
rapport conserve les bornes PTS sources et le `time_base` d'origine. Le
muxeur `segment` peut couper à des frontières imprécises sans keyframes
appropriées; une copie de paquets ne doit donc pas être présentée comme une
coupe exacte.

J149 accepte des PTS int64, mais le profil J150 ne garantit l'exactitude que
pour `start_pts` et `end_pts_exclusive` dans `[-2^53, 2^53]` et
`duration_pts ≤ 2^53`; les bornes sont prévalidées et l'opération échoue fermé
au-delà avant tout encodage. Chaque encodage inclut une
branche `showinfo` bornée qui vérifie le `time_base` du filtre et son premier
PTS; cette capture fait partie des logs de cet encodage.
Chaque sortie est ensuite sondée par ffprobe pour vérifier qu'elle est
lisible, ne contient que la vidéo attendue, et mesurer codec, format pixel,
dimensions, `output_time_base` et `output_start_pts=0`. Ce contrôle ne prouve
ni le nombre complet de frames ni la couverture de la borne de fin : le
rapport associe l'intervalle source demandé à un proxy avec perte, sans
attester sa couverture complète. Pour un rendu final, reprendre l'original
MP4 et les PTS de J149, pas le proxy.

Le profil logiciel local est l'encodeur natif FFmpeg `mpeg4`, avec le
quantizer `-q:v 5`, `yuv420p`, un seul thread et le muxeur MP4 fragmenté
(fMP4). Les octets sortent par stdout borné avant le staging; la compatibilité
des fMP4 dépend du lecteur ou logiciel de montage. Le handler vérifie à
l'invocation explicite que l'encodeur et le muxeur sont annoncés par le binaire
local; s'ils manquent, il échoue sans basculer vers un autre encodeur. Ce
profil ne dépend ni d'une carte 3090, ni de NVENC, ni de `libx264`. Le
quantizer n'est pas un débit cible, un plafond de taille ou une garantie de
qualité; la conversion MPEG-4 est avec perte et fournit des proxies de revue,
pas des masters. J150 calcule le seek d'entrée par plancher à la microseconde
depuis le PTS et son `time_base`; `trim` reste l'autorité des bornes exactes.
Un `ffprobe` par clip mesure l'origine temporelle zéro, le `time_base`, les
dimensions, le codec et le format pixel de sortie. Aucun
benchmark de qualité ou de temps n'a été exécuté. La
licence FFmpeg applicable dépend du build local : FFmpeg est sous LGPL 2.1+
par défaut, avec des composants optionnels GPL. OWOW n'ajoute aucune
bibliothèque, dépendance ni portion de code.

Le batch publie un clip par intervalle explicitement demandé, tous ensemble
après validation; une erreur annule la sortie entière. Un ffprobe source, au
plus 32 probes de sortie, deux listings de capacités et jusqu'à 32 encodages
sont inclus dans la deadline globale (34 processus FFmpeg au plus). Les
listings capturés sont plafonnés à 1 Mio chacun, 2 Mio cumulés. La capture de
chaque encodage, showinfo compris, est plafonnée à 64 Kio et 2 Mio cumulés;
les diagnostics capturés totalisent au plus 4 Mio. Les plafonds déclarés sont 32 clips,
256 Mio par clip, 512 Mio de MP4 cumulés, 128 Mio de MP4 source stagé,
640 Mio de staging total, 256 Kio pour le rapport et une deadline globale de
3 600 s à un thread. Ce sont des bornes de rejet, pas des mesures de
performance ni des garanties de ressources. Les clips peuvent être
recalculés avec une nouvelle liste d'indexes après correction du catalogue;
aucune instance Vast n'est démarrée par cette opération. L'encodage futur
devra être regroupé dans un seul job distant préparé séparément, sans contact
Vast depuis le plugin local.

Références primaires consultées le 2026-12-14 : [filtre FFmpeg `trim`](https://ffmpeg.org/ffmpeg-filters.html#trim),
[filtre FFmpeg `setpts`](https://ffmpeg.org/ffmpeg-filters.html#setpts_002c-asetpts),
[filtre FFmpeg `showinfo`](https://ffmpeg.org/ffmpeg-filters.html#showinfo),
[muxeur FFmpeg `segment`](https://ffmpeg.org/ffmpeg-formats.html#segment),
[options CLI de timestamp et `-copyts`](https://ffmpeg.org/ffmpeg.html#Advanced-options),
[licences FFmpeg](https://ffmpeg.org/legal.html).

## FFmpeg `concat` et `fps` — aperçu audiovisuel multi-source (J153)

J152 décrit un ordre de scènes en PTS propres à plusieurs sources, avec gaps
et des time_base qui peuvent différer; il ne produit pas encore de fichier
continu. J153 traite ce plan comme une entrée hashée et fabrique seulement un
proxy de revue. Les filtres `concat` exigent une construction temporelle et
des propriétés de flux compatibles; `fps` peut déposer ou dupliquer des
images lorsqu'il projette des sources vers une cadence fixe. La conversion
vers un profil explicite et l'arrondi des frontières sont donc des choix
visibles du rapport, pas une préservation à l'octet des sources. Un gap reste
un intervalle de timeline distinct, représenté par une couleur explicitement
choisie, pas par une scène générée.

Le WAV PCM16 normalisé de J145 est lié à son rapport de provenance par le hash
des octets exacts. Sa durée exacte doit être calculée depuis le nombre de
frames et le sample rate du WAV; `source_duration_seconds` du rapport est une
valeur d'affichage arrondie. La différence entre la durée vidéo quantifiée à
la cadence du proxy et la durée du WAV doit être mesurée et rapportée, sans
affirmer une synchronisation labiale ou une qualité perceptuelle. Le MP4
produit est une copie de revue avec perte, jamais un master; toute correction
se reporte au plan J152 et aux sources originales.

La configuration FFmpeg détermine quels codecs et filtres existent ainsi que
les obligations de licence applicables : le projet FFmpeg est sous LGPL par
défaut et certains composants optionnels relèvent de GPL. OWOW ne fournit ni
binaire ni codec, ne télécharge rien et ne bascule pas silencieusement vers un
encodeur de remplacement. Les profils couleurs/HDR qui ne sont pas explicitement
pris en charge doivent échouer plutôt que d'être convertis implicitement.

Références primaires consultées le 2026-12-14 : [filtre FFmpeg `concat`](https://ffmpeg.org/ffmpeg-filters.html#concat),
[filtre FFmpeg `fps`](https://ffmpeg.org/ffmpeg-filters.html#fps),
[licences et composants FFmpeg](https://ffmpeg.org/legal.html).

## VocaLiST, MuseTalk, LatentSync et Wav2Lip — synchronisation lèvres/audio (J155)

### Concepts retenus

Ces projets servent à comparer les catégories de contraintes d'une future
correction audio/vidéo : génération de mouvements de bouche, préservation de
l'identité, rendu segmenté et mesures automatiques. VocaLiST inclut le chant
dans son périmètre publié; cela ne constitue pas une validation du rap
français. MuseTalk est un autre repère pour les sorties faciales; les limites
signalées autour du niveau de détail à environ 256×256, de l'identité et du
jitter illustrent les compromis de résolution et de cohérence temporelle.
LatentSync et Wav2Lip sont comparés comme références de modèles vidéo/voix,
pas comme moteurs choisis pour OWOW.

### Limites, licences et non-applicabilité

J155 ne fournit qu'un contrat de plan/rapport indépendant d'un fournisseur.
`implementation_available: false` signifie qu'aucun moteur n'est disponible
ou activé par ce contrat. OWOW ne choisit pas de modèle, n'a pas de valeurs
par défaut, n'installe ni ne télécharge de poids et ne lance pas un moteur en
arrière-plan. L'existence d'un plan ou de scores automatiques ne prouve ni la
qualité visuelle, ni une synchronisation validée par une personne, ni la
qualité musicale ou vocale.

Le contrat J155 associe l'opération/capability
`video.synthesize.segmented-lipsync-correction` aux formats
`owow-segmented-lipsync-correction-plan-v1` et
`owow-segmented-lipsync-correction-report-v1`. Le plan lie vidéo/audio et
décrit cibles, segments, portée choisie et gaps. Il utilise un axe vidéo
unique et un `audio_offset_ms` signé obligatoire pour mapper les plages vidéo
vers l'audio par addition exacte en millisecondes; les durées des fichiers
peuvent différer et aucun auto-sync n'est inféré. Segments candidats et gaps
pass-through explicites partitionnent tout l'axe vidéo; la sélection peut
rester un sous-ensemble des candidats. `declared_use` est obligatoire
(`commercial` ou `noncommercial`), ainsi que `declared_use_description` de
1–512 caractères (≤512 octets UTF-8); les deux figurent dans le plan et le
rapport.
`prior_plan`, `prior_video` et
`prior_report` sont hash-bound et fournis ensemble ou absents ensemble.
`prior_plan_sha256` figure dans le plan courant et le hash du plan précédent
dans le rapport courant. `processed_segment_ids` est la sélection;
`reused_segment_ids` provient d'un triplet antérieur hash-bound uniquement si
le segment conserve le même ID, les bornes, cible/boîte et réglages, et si le
rapport antérieur confirme les mêmes hashes sources, index de flux, durées et
offset; le contexte d'usage doit être identique ou réapprouvé dans le rapport
courant.
Seuls les IDs précédemment `processed` ou `reused` sont admissibles au reuse;
les autres non sélectionnés forment `preserved_segment_ids`, copiés sans
changement depuis la vidéo de travail. Ces trois ensembles sont disjoints et
leur union couvre tous les IDs candidats. Chaque rapport contient une
`license_review` fermée et requise, avec `manual_approval: true`,
`approved_by`, `reviewed_at_utc`, `rationale`, `approval_reference` et
`prior_context_action` (`not_applicable`, `matched_prior` ou
`reapproved_prior_context`). Le gate de licence est réévalué humainement à
chaque run; inconnue, incompatible ou non
commerciale sans autorisation bloque.
Les gaps ne sont jamais interpolés;
les overlaps et les plages audio hors limites sont refusés. La sortie prévue
est une vidéo seule de revue (`output_audio_policy=video_only_no_audio`), pas
un clip audiovisuel final : audio/offset ne font que borner les fenêtres de
correction; le muxage final est séparé et hors J155. Le rapport lie par hash
le plan, les sources et la sortie, consigne la provenance du moteur, et sépare
les scores, la revue visuelle et le jugement de chant. Les caps J155 sont
646 MiB (677 380 096 octets) d'entrées avec reprise, 385 MiB (403 701 760
octets) sans, 260 MiB de sorties, 896 MiB de staging média et 10 MiB de
buffers JSON. Ce sont des plafonds du contrat, pas un benchmark de performance
ni une estimation de mémoire d'un moteur. Voir le
[guide des formats et limites J155](docs/usage/lipsync-correction.md).

Les licences doivent être évaluées séparément pour le code, les poids, les
dépendances et les ressources tierces. VocaLiST est associé à une licence
CC BY-NC et à des composants tiers aux licences mixtes. Le code MuseTalk est
MIT, mais cette licence ne couvre pas automatiquement les poids ni ses
dépendances tierces. Le code LatentSync est Apache-2.0; les conditions de ses
poids OpenRAIL++ restent à clarifier. Les issues publiques #369 et #371,
datées d'octobre/novembre 2026, demandent une clarification du texte des
poids; elles ne permettent pas d'affirmer qu'aucune réponse postérieure
n'existe. Wav2Lip comporte une restriction d'usage non commercial. Aucun code,
actif, paquet, modèle ni poids de ces projets n'est copié ou intégré. Pour
tout futur moteur, une licence inconnue ou incompatible, ou une restriction
non commerciale non explicitement autorisée pour l'usage prévu, bloque
l'exécution jusqu'à clarification; aucun droit n'est présumé.

Sources primaires consultées le **2026-12-14** : [VocaLiST — dépôt](https://github.com/vskadandale/vocalist) et [article](https://arxiv.org/abs/2204.02090), [MuseTalk — dépôt](https://github.com/TMElyralab/MuseTalk), [LatentSync — dépôt](https://github.com/bytedance/LatentSync), [issues de clarification #369](https://github.com/bytedance/LatentSync/issues/369) et [#371](https://github.com/bytedance/LatentSync/issues/371), [poids LatentSync](https://huggingface.co/ByteDance/LatentSync), [Wav2Lip — dépôt](https://github.com/Rudrabha/Wav2Lip).

## Muxer l'audio J155 sans réencoder la vidéo (J156)

J156 est une étape locale de muxage après la génération silencieuse décrite par
J155. Le flux vidéo MP4 est explicitement copié; un seul flux audio AAC est
encodé depuis le WAV PCM16 hash-lié. Les entrées et les responsabilités de
chaque flux restent distinctes avec `-map`; les sous-titres, données et
métadonnées non demandées ne sont pas repris implicitement. Le profil AAC
natif est LC, cible 320 000 bit/s; le rapport distingue le débit mesuré
(≤512 000 bit/s) du débit configuré. Le prévol borne et consulte `-filters`,
`-encoders` et `-muxers`; il confirme les filtres `atrim`, `adelay`, `apad`,
`asetpts`, l'encodeur AAC et le muxeur MP4. Il ne valide pas avant encodage
l'option `aac_low` et le débit exact selon la fréquence/canaux. Un codec vidéo
incompatible ou une option de profil rejetée échoue à l'unique encodage, avant
publication, sans retry ni fallback. Ce profil réduit la génération vidéo mais introduit une perte de
compression AAC; il ne
produit ni mastering ni correction de lip-sync.

La règle de temps garde l'axe du MP4 comme référence : l'échantillon audio à
l'instant vidéo `t` correspond à `t + audio_offset_ms`. L'offset est converti
en échantillons par arithmétique rationnelle entière et arrondi au plus proche,
avec les égalités éloignées de zéro. Le résidu d'arrondi est exact et rapporté. Un offset
positif retire le début du WAV; un offset négatif insère du silence avant son
premier échantillon; le contenu est ensuite complété ou tronqué à la durée
vidéo mesurée. Les pertes de bord et compteurs d'échantillons sont consignés.
Le priming/bourrage peut laisser un delta de durée AAC/vidéo ≤1 024
échantillons/fréquence audio; la valeur signée
`output.audio_minus_video_duration` est un ratio exact. Ce sont des valeurs à vérifier, pas des
hypothèses tirées d'une durée décimale arrondie.

Le contrat limite les sources à un MP4 silencieux ≤256 MiB et un WAV PCM16
mono/stéréo 8–48 kHz ≤128 MiB, plus plan J155 ≤1 MiB et rapport J155 ≤4 MiB;
les entrées agrégées plafonnent à 389 MiB. La vidéo J155 suit le profil maximal
1920×1080 et ≤9 000 frames. Le MP4 de sortie est fragmenté avec
`frag_keyframe+empty_moov+default_base_moof` et `container_profile` vaut
`fragmented_mp4_review`; il est destiné à la revue. Les lecteurs ne sont pas
vérifiés et aucun master final n'est promis. Le MP4 est ≤272 MiB et le
rapport ≤4 MiB (sorties ≤276 MiB), avec 656 MiB de staging média et 9 MiB de
buffers JSON. Le rapport est inclus dans le budget JSON, pas dans le staging
média. La durée maximale est 300 s, un thread et une deadline coopérative de
600 s. Le plafond est de 6 processus (2 ffprobe, 3 listings, 1 encodage), les
captures cumulées ≤4 MiB, sorties de listings ≤512 KiB chacune, sorties
ffprobe ≤256 KiB chacune et stderr d'encodage ≤1 MiB. La deadline ne préempte
pas nécessairement un read système bloqué. Ces limites
ne prédisent ni débit ni coût. Le rapport fermé lie les hashes et les stats,
mais un hash ne prouve ni authenticité ni qualité d'image/son.

FFmpeg sert ici de repère de conception pour le choix explicite des flux, la
copie du flux vidéo et le muxage MP4. Ses filtres audio offrent des opérations
de sélection et de délai; le profil OWOW doit les exprimer selon ses propres
invariants d'échantillons, sans reprendre de code. Les codecs et encodeurs
présents dépendent de la configuration du binaire : FFmpeg est sous LGPL par
défaut et peut inclure des composants optionnels GPL. L'opération ne fournit
pas le binaire, n'installe pas de codec, n'accède pas à Vast.ai et n'utilise
pas de GPU.

Sources primaires conceptuelles consultées le **2026-12-14** : [options CLI FFmpeg](https://ffmpeg.org/ffmpeg.html) (`-map`, copie de flux et décalage d'entrée), [filtres `atrim` et `adelay`](https://ffmpeg.org/ffmpeg-filters.html#atrim), [muxeur MP4](https://ffmpeg.org/ffmpeg-formats.html#mov_002fmp4_002fismv), [licences FFmpeg](https://ffmpeg.org/legal.html).

## Empaqueter l'aperçu J156 en MP4 `faststart` après approbation (J157)

J157 compare deux propriétés du muxeur MP4 : un fMP4 de revue n'est pas
automatiquement un MP4 conventionnel adapté à tous les lecteurs, et le mode
`faststart` déplace l'atome d'index `moov` vers le début du fichier lors d'une
seconde passe. La documentation FFmpeg précise que `faststart` ne fonctionne
pas avec les sorties fragmentées. Le flux source doit donc être remuxé vers un
fichier temporaire neuf et seekable, puis contrôlé avant publication; `pipe:1`
ne convient pas à cette seconde passe. Le handler J157 exige une approbation
explicite portant les SHA-256 exacts du MP4 J156 et de son rapport (le hash
du MP4 doit correspondre à `output.sha256` du rapport, pas au
`video_sha256` amont), puis mappe explicitement les flux vidéo et AAC et les
copie sans filtre ni réencodage. `ffprobe -count_frames` peut néanmoins lire
les flux pour vérifier les compteurs d'images; l'absence de décodage concerne
le remux stream-copy, pas ces vérifications.

Le rapport hash-bound documente l'approbation, les identités de flux, les
compteurs/temps comparés, l'ordre `moov` avant `mdat`, l'absence de `moof` et
les pertes de métadonnées éventuelles. Un échec de compatibilité codec/conteneur
ou de validation n'entraîne aucun fallback ni artefact partiel. Un MP4 non
fragmenté avec `moov` au début améliore le mode d'accès, sans certifier la
lecture par tous les appareils; c'est un remux de revue, pas une garantie de
master final. Les limites de taille, de durée, de captures et de délai sont
définies dans le manifeste et le guide J157. Aucun code ni dépendance FFmpeg
n'est repris.

Sources primaires conceptuelles consultées le **2026-12-14** : [options CLI FFmpeg](https://ffmpeg.org/ffmpeg.html) (`-map`, `-c copy`), [muxeur MP4 : `faststart` et fragmentation](https://ffmpeg.org/ffmpeg-formats.html#mov_002fmp4_002fismv). FFmpeg est sous LGPL par défaut; des composants optionnels peuvent être GPL selon le build.

## Vast.ai — portée de `Loading` et coûts de rush (J174)

### Repères retenus

La documentation de facturation Vast.ai sépare le compute des instances
actives/connectées (à la seconde), le stockage selon l'allocation et sa durée,
et l'ingress/egress selon le volume d'octets et les tarifs de l'offre. Le
stockage doit être budgété de la création de l'allocation jusqu'à la
confirmation de `Destroy`, y compris si l'instance est arrêtée. Un modèle ou
outil téléchargé dans le conteneur après `Running` constitue un transfert du
job : ses octets sont comptés en ingress et son temps fait partie du compute
`instance_active`. Son temps peut chevaucher d'autres activités et ne doit pas
être ajouté deux fois.
Le contrat OWOW compte aussi les composants distants référencés avec
`kind=container` comme acquisitions explicites du job après `Running`; ils
entrent dans le plancher `model_download_bytes`/`ingress_tb`. Ce champ ne désigne
pas le pull de l'image Docker de base gérée par l'hôte pendant `Loading`.

`Loading` est une autre catégorie. La documentation *Managing Instances*
décrit le téléchargement d'image Docker gérée par le fournisseur pendant cet
état et y rattache une déclaration de non-facturation; la FAQ répond aussi
« not charged » sans nommer la ligne. Ces sources ne déterminent ni la source
et le payeur du pull Docker ni la ligne de facturation précise. Ne l'attribuer
automatiquement ni à l'ingress de l'utilisateur ni à un coût nul. Elles ne
prouvent pas que l'ensemble de `Loading` exonère compute, stockage et bandwidth.

Le runbook conserve donc tout le budget cumulatif de **5,00 USD**, ne déduit
aucune économie présumée de `Loading`, et bloque le gate ou couvre l'incertitude
par une réserve conservative jusqu'à clarification ou quote applicable. Le
rush prévu reste continu, sans Pause/Stop; le CLI local ne détecte pas
automatiquement l'état `Loading` ni sa ligne. Ces repères documentaires ne
prouvent pas les montants réellement facturés pour une offre.

### Limites et non-applicabilité

Ces sources décrivent la politique produit générale et ne permettent pas
d'attribuer le trafic d'un pull d'image géré par l'hôte au compte de l'opérateur.
Les frais de modèle, d'outil, de runtime et de résultats transférés par
l'utilisateur doivent néanmoins être comptés selon les octets et les taux de
l'offre; le stockage et le compute suivent leur propre fenêtre facturable.
OWOW ne fait ni appel API Vast.ai ni lancement d'instance, ne mesure aucun
transfert réel et ne conclut jamais que `Loading` est globalement gratuit.

Sources officielles consultées le **2026-12-14** : [Vast.ai Pricing](https://github.com/vast-ai/docs/blob/main/guides/instances/pricing.mdx), [Vast.ai Billing](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx), [Vast.ai Managing Instances — états `Loading` et FAQ Docker](https://github.com/vast-ai/docs/blob/main/guides/instances/manage-instances.mdx) et [Vast.ai Data Movement — transferts et tarifs](https://github.com/vast-ai/docs/blob/main/guides/instances/storage/data-movement.mdx).

## Vast.ai — choisir et journaliser les transferts (J175)

### Concepts retenus

La méthode de transfert se décide par artefact et par direction, après lecture
de la taille, du type d'instance VM/Docker, des capacités de l'offre, des
vitesses directionnelles observées et des lignes de facturation applicables.
Le runbook fournit un inventaire éditable par étape avec bytes, SHA-256 local
et distant, devis/rates, méthode choisie, estimation avec marge, retries,
reprises et chemin de checkpoint local. Les méthodes ne sont pas
interchangeables par défaut : Vast.ai `copy` utilise rsync en interne et est
single-link; sur Docker il permet les transferts local↔instance/chemin pris en
charge, tandis que Cloud Sync est présenté dans la section Docker et dépend
des emplacements source/destination et des capacités de l'offre. Le template
ne propose donc `cloud_sync_docker_supported_endpoints` que pour Docker; sur
VM, les schémas v1.0 et v1.1 n'acceptent aucun candidat Cloud Sync et le
runbook n'en propose pas; une future prise en charge nécessiterait une nouvelle
version après preuve officielle des endpoints et de l'offre. Sur VM, `copy` ne
fait qu'une migration de disque entier VM↔VM : ni sous-chemin ni transfert PC↔VM,
donc pas de staging local.
SSH via proxy peut être lent; `scp` via proxy convient aux petits transferts
sous 1 GB; SSH direct est recommandé pour gros ingress uniquement, pas pour
l'egress. Le template a donc des candidats distincts par sens; il n'inclut
SSH direct que pour l'ingress et étiquette `vastai copy` et Cloud Sync comme
Docker-only pour les transferts locaux/chemins compatibles. Pré-stage seulement si
l'offre et la méthode choisies le permettent.

Les transferts utilisateur vers/depuis l'instance sont estimés par direction
et volume d'octets; l'allocation de stockage est estimée séparément de sa
création à `Destroy`. Les modèles/outils acquis dans le conteneur pendant le
rush sont aussi inclus selon l'offre. Chaque sortie d'étape requise revient
sur l'hôte et est vérifiée par taille et hash avant destruction. La session
reste continue sans Pause/Stop et le budget cumulatif reste limité à 5,00 USD.

### Limites et non-applicabilité

Les vitesses et durées estimées ne garantissent pas le débit réel. Les prix et
la prise en charge doivent provenir du devis/offre retenu; aucune méthode,
transfert, stockage ou période n'est présumé gratuit. L'inventaire local ne
transfère aucun fichier, ne vérifie pas les hashes distants et ne consulte pas
une offre. Aucune API/provider n'est appelé et aucune méthode n'est exécutée
dans ce jalon. Les références sont comparatives, sans code, dépendance ou
outil Vast.ai copié.

Sources primaires consultées le **2026-12-14** : [Vast.ai Data Movement](https://github.com/vast-ai/docs/blob/main/guides/instances/storage/data-movement.mdx) pour copy/rsync, Cloud Sync, Docker et SSH; [Vast.ai Billing](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx) pour les lignes compute, stockage et bandwidth.

## Inventaire de transferts avec tentatives regroupées (J177)

J176 avait défini une ligne d'inventaire unique pour le triplet
`(stage_id, artifact_id, direction)`, mais son exemple demandait aussi une
ligne par retry/reprise. J177 conserve l'unicité du triplet et clarifie que la
ligne décrit l'ensemble des essais; les tentatives partielles ne créent pas
une deuxième ligne.

Le format 1.1.0 distingue `payload_bytes` (taille logique de l'artefact),
`wire_bytes_estimated` et `wire_bytes_observed` (totaux réseau pour tous les
essais, incluant bytes partiels, retries et reprises). Les compteurs de
retries/reprises restent des explications; ils ne s'ajoutent pas aux totaux
wire. Le `byte_count` de 1.0.0 reste accepté selon son schéma historique, sans
interprétation rétroactive comme payload ou wire et sans somme calculée depuis
ce champ.

Le rapport étiquette la provenance avec `byte_totals_basis` : `declared_v1_1`
ou `legacy_unqualified_v1_0`. Il nomme les sommes `ingress_payload_bytes`,
`ingress_wire_bytes_estimated`, `ingress_wire_bytes_observed` et leurs
équivalents `egress_*`. Elles sont calculées indépendamment pour les trois
mesures, par entiers exacts et sous une borne signée 64 bits. Elles sont nulles
si la direction ne contient aucune ligne ou si une valeur de cette mesure est
inconnue; un total connu hors borne échoue fermé. Ce sont des agrégats de
déclarations structurées : ni mesure de trafic, ni confirmation de
l'exhaustivité, ni facture, ni calcul de prix ou de readiness. Lors du
rapprochement avec `remote-media-job-plan`, `model_download_bytes` est un
sous-total de `ingress_bytes`, jamais une quantité additionnelle à sommer une
deuxième fois. Aucune dépendance ou code externe n'est introduit par ce
contrat.

## Rapprochement déclaratif des transferts avec les volumes du plan (J178)

J178 ajoute une comparaison locale entre les lignes soumises d'un inventaire
J177 et le plan de job lié. Le handler conserve le volume décimal du plan et
effectue la comparaison par produits entiers exacts, sans flottant binaire,
contexte d'arrondi ou calcul de prix. Les champs décimaux du plan gardent les
bornes de `costing` : coefficient d'au plus 256 chiffres,
`abs(exponent) <= 1000` et `abs(adjusted) <= 1000`. Ce mécanisme ne consulte
aucune offre et ne mesure pas de transfert.
Le plan est limité à 8 MiB, profondeur 32, 100 000 nœuds et 8 MiB de texte
UTF-8 cumulé; l'inventaire conserve les caps J176 de 1 MiB et ses limites
existantes.

En v1.1, le contrôle ingress compare
`ingress_wire_bytes_estimated + model_download_bytes` à
`ingress_tb × 10^12`; le sous-total modèle est inclus une fois, car les lignes
de transfert soumises ne sont pas une preuve de l'acquisition des modèles. Il
ne faut pas ajouter ce sous-total une seconde fois au volume ingress du plan.
Le contrôle egress compare `egress_wire_bytes_estimated` à
`egress_tb × 10^12`. Les contrôles sont `not_evaluated` si une valeur requise
manque ou si le plan et ses deux quotes ne sont pas tous `matched`; un
un mismatch reste un statut de liaison et ne peut pas produire `covered`. Les
valeurs sont issues uniquement des lignes déclarées; elles ne prouvent ni
l'exhaustivité,
ni les octets transmis/facturés. Le handler ne peut pas démontrer qu'une ligne
soumise ne contient pas déjà ces mêmes octets de modèle; le résultat ne
garantit donc pas l'absence de recouvrement. Aucun benchmark externe ou
code/dépendance n'est introduit par ce rapprochement.

## rclone — affichage de progression et ETA (J180)

La documentation de rclone décrit une ETA de transfert comme une estimation
dynamique liée à la progression et au débit observés pendant une exécution; son
interface de contrôle peut aussi retourner une ETA `null` lorsqu'elle n'est
pas disponible. C'est un repère conceptuel pour distinguer l'estimation locale
J180 — calculée avant transfert à partir d'octets et d'un débit directionnel
déclarés — d'une observation runtime. OWOW ne prétend donc pas prédire les
ralentissements, files d'attente, limites du chemin réseau, retries ou autres
goulots d'étranglement réels et ne garantit aucun débit.

J180 ne copie aucun code, ne reprend aucun format rclone et n'ajoute ni rclone
ni dépendance. Le projet rclone upstream est sous licence **MIT**. Sources
upstream fournies pour cette comparaison : [documentation rclone](https://rclone.org/docs/),
[Remote Control et ETA nullable](https://rclone.org/rc/) et [licence rclone](https://github.com/rclone/rclone/blob/master/docs/content/licence.md).

## Réutilisation

Ces benchmarks ont été examinés pour comparer des idées uniquement. **Aucun
code source, fichier de spécification, schéma ou dépendance de DVC, in-toto,
SLSA, Whisper, JSON Schema, FFmpeg `volume`/`loudnorm`/`scdet`/`concat`/`fps`/
`stream-copy`/`faststart`, OpenTimelineIO ou RFC 6902 n’a été
repris dans OWOW. Aucun code, actif, dépendance, modèle ou poids de VocaLiST,
MuseTalk, LatentSync ou Wav2Lip n'est repris. Les
liens et licences ci-dessus servent à identifier les sources consultées; ils
ne changent pas la licence du projet OWOW ni ses exigences.
