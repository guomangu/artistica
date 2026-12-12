# Installation et premier projet

## Cible de packaging

Le packaging J6 déclare la distribution `owow-content-framework` version
`0.1.0`, Python `>=3.10`, le module importable `owow` et la commande console
`owow`. Le seul prérequis de build prévu est `setuptools==75.8.0`; le noyau
n'a aucune dépendance Python d'exécution. Aucun extra audio, vidéo, image, 3D,
GPU ou IA n'est installé par le paquet central. Ces opérations relèvent des
plugins et de leurs dépendances déclarées séparément.

Les schémas JSON canoniques sont des ressources du paquet sous
`owow/schemas/`; ils sont installés avec le package sans copie séparée à la
racine. Le runtime et les outils d'intégration peuvent lire les mêmes contrats
depuis l'installation.

**L'installation, le build et les commandes restent non vérifiés.** La
configuration décrit le paquet; elle n'a pas été installée ou construite
pendant le développement. N'exécute pas ces étapes avant la demande ultérieure
de validation concrète du projet.

## Depuis un checkout

Le dépôt utilise `src/`. Depuis sa racine, configure le chemin d'import dans
le shell courant :

```sh
export PYTHONPATH=src${PYTHONPATH:+:$PYTHONPATH}
```

Les commandes du checkout s'écrivent ensuite sous cette forme :

```sh
python -m owow --project ./mon-projet init
python -m owow --project ./mon-projet discover
python -m owow --project ./mon-projet preview --sources ARTIFACT_ID --target-json '{"kind":"text_document","media_type":"text/plain","format":"utf-8"}'
```

`init` crée le répertoire s'il manque; un répertoire existant peut contenir
d'autres fichiers. Il refuse sans remplacement un registre `.owow` ou un
`project-manifest.json` déjà présent. Il ne crée ni artefact ni média. `discover`
peut ensuite confirmer les capacités déclarées sans charger de plugin. Le
dernier exemple ne trouve un chemin que si un artefact source et un contrat
compatible sont déjà enregistrés.

## Installer le paquet

Quand l'exécution sera autorisée, la procédure visée est une installation
isolée :

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
owow --project ./mon-projet init
owow --project ./mon-projet discover
```

Ces commandes sont des instructions, pas une preuve d'installation réussie.
Le backend de build épinglé est `setuptools==75.8.0`; l'installation peut
résoudre ce prérequis de build selon l'environnement pip. OWOW n'installe pas
automatiquement les dépendances des plugins. Pour un checkout sans installer
le paquet, utilise `PYTHONPATH=src` et `python -m owow`.

## Créer le registre d'un projet

La commande `init` est la procédure prévue pour préparer un projet, sans code
Python manuel :

```sh
# Depuis la racine du checkout, après avoir défini PYTHONPATH=src
python -m owow --project ./mon-projet init

# Après installation du paquet
owow --project ./mon-projet init
```

Si le chemin du projet n'existe pas, il est créé. Un dossier existant peut
contenir des fichiers sans rapport avec OWOW. L'initialisation refuse de
modifier un projet qui contient déjà le registre `.owow` ou le manifeste
`project-manifest.json`; elle ne réinitialise pas, ne migre pas et ne remplace
pas cet état. La commande retourne un rapport JSON minimal, sans chemin ni titre :

```json
{"manifest_name":"project-manifest.json","project_id":"mon-projet","status":"initialized"}
```

Le `project_id` par défaut est dérivé du basename du chemin de projet résolu :
NFKD puis conversion ASCII en ignorant les caractères non ASCII, minuscules,
chaque suite hors `[a-z0-9]` remplacée par `-`, suppression des tirets de bord,
troncature à 64 caractères puis nouvelle suppression des tirets de bord. Si
le résultat est vide ou invalide, il devient `owow-project`.

Le titre par défaut vient du basename en NFC. Les caractères Unicode de
catégorie C et les caractères d'espacement sont remplacés par des espaces; les
suites d'espaces sont réduites, puis le texte est rogné et limité à 240
caractères. Un titre vide devient `Nouveau projet OWOW`. Par exemple, pour le
chemin `./mon-projet`, l'ID et le titre par défaut sont tous deux
`mon-projet`.

Les options après `init` remplacent ces valeurs :

```sh
python -m owow --project ./mon-projet init --project-id campagne-2027 --title "Campagne 2027"
owow --project ./mon-projet init --project-id campagne-2027 --title "Campagne 2027"
```

Un `--project-id` fourni est validé sans sanitization contre
`[A-Za-z0-9][A-Za-z0-9._-]{0,63}`. Un `--title` fourni est normalisé NFC,
rogné et doit contenir 1 à 240 caractères sans caractère de catégorie C. Les
erreurs d'option n'affichent ni l'ID ni le titre fourni.

Le manifeste versionné utilise `schema_version: "1.0.0"` et une date de
création UTC ISO-8601 à la seconde avec `Z`, générée à l'appel. Les listes
d'artefacts et de sorties souhaitées sont vides. La politique humaine verrouille
les entrées par défaut (`default_locked: true`), interdit leur écrasement
(`overwrite_mode: "never"`) et exige une action explicite pour les déverrouiller.
La politique initiale refuse aussi réseau et GPU et fixe le budget externe à
zéro. Le registre SQLite local ne contient alors aucun artefact. Le schéma
canonique est
[`project-manifest.schema.json`](../../src/owow/schemas/project-manifest.schema.json).

La commande et ce rapport sont documentés à partir du code, mais n'ont pas été
invoqués ou vérifiés. Toutes les validations fonctionnelles restent
**`DEFERRED_USER`** jusqu'à une demande ultérieure.

Si le registre ou le manifeste existe déjà, la commande s'arrête avec un
rapport fixe, sans divulguer le chemin et sans modifier les fichiers :

```json
{"code":"ProjectAlreadyInitializedError","message":"Le projet contient déjà un registre ou un manifeste; aucun fichier n'a été modifié.","status":"error"}
```

Si une panne survient après la création du registre SQLite, mais avant la
publication du manifeste, aucun nettoyage automatique ne supprime le registre
ou d'autres fichiers. Préserve l'arborescence et fais examiner/récupérer cet
état prudemment avant toute nouvelle tentative; le comportement de reprise
reste **`DEFERRED_USER`**.

## Enregistrer un fichier source

Après `init`, place d'abord un fichier régulier dans le dossier du projet,
puis enregistre-le avec son chemin relatif et un `artifact-id` explicite :

```sh
# Depuis un checkout, après avoir défini PYTHONPATH=src
python -m owow --project ./mon-projet artifact add --path assets/source.dat --artifact-id source-1

# Après installation du paquet
owow --project ./mon-projet artifact add --path assets/source.dat --artifact-id source-1
```

Par défaut, le fichier est catalogué comme opaque avec
`kind=opaque_file`, `media_type=application/octet-stream` et `format=binary`.
Si ses métadonnées sont connues, fournis-les explicitement :

```sh
owow --project ./mon-projet artifact add --path assets/brief.txt --artifact-id brief-1 --kind text_document --media-type text/plain --format utf-8
```

La commande accepte uniquement un chemin relatif POSIX à l'intérieur du projet.
Elle refuse les URI distantes, chemins absolus, composants `.` ou `..`,
séparateurs backslash, encodages ambigus, échappées, liens symboliques dans le
chemin et fichiers spéciaux. Elle calcule taille et
SHA-256 par lecture bornée, vérifie que le fichier reste stable pendant cette
lecture et inscrit `owner=human`, `locked=true`, `overwrite_policy=never` et
une provenance `imported`. Elle n'infère pas le format, ne décode rien,
n'active pas de plugin et ne copie, déplace, modifie ni supprime les octets
source. Les conflits d'identifiant ou d'URI et les erreurs de chemin donnent
un rapport fixe sans chemin local.

Place le fichier dans un sous-dossier de données ordinaire tel que `assets/`.
`.owow/**` et le `project-manifest.json` géré sont réservés; les alias
hardlink vers le manifeste, la base SQLite ou ses fichiers WAL/SHM/journal
sont refusés, car leur contenu peut changer pendant l'enregistrement. Les
vérifications de stabilité sont ponctuelles : elles ne verrouillent pas le
fichier contre un processus du même compte, et les garanties no-follow varient
selon les systèmes de fichiers. Ne modifie pas la source pendant l'opération.

L'`artifact-id` commence par un caractère ASCII alphanumérique et contient
1–200 caractères parmi lettres, chiffres, `.`, `_`, `:` et `-`. Les valeurs
`kind`, `media-type` et `format` commencent aussi par un caractère ASCII
alphanumérique; elles acceptent les lettres, chiffres, `.`, `_`, `+`, `-` et
au plus une barre `/` séparant deux composants de 1 à 100 caractères; leurs
longueurs maximales totales sont respectivement 160, 200 et 80 caractères.
Les espaces, Unicode et valeurs libres sont refusés; les messages d'erreur ne
révèlent ni chemin ni valeur fournie.

Après l'enregistrement, `discover` permet de vérifier la présence de l'ID;
`preview` ou `plan` peut ensuite chercher un contrat compatible. Sans contrat
et adaptateur correspondants, le fichier reste opaque. La commande et son
rapport restent **`DEFERRED_USER`** tant qu'ils n'ont pas été vérifiés après
une demande ultérieure.

## Capacités et parcours

Les contrats natifs présents couvrent les transformations structurelles de
texte/JSON/CSV/SVG. Les adaptateurs média natifs ne sondent que des signatures
et métadonnées structurelles bornées : ils ne décodent pas les images ou
l'audio et ne rendent ni vidéo ni scène 3D. Les formats inconnus restent des
artefacts opaques et exportables.

Exemple conditionnel de création :

```text
brief texte verrouillé
  → plugin d'analyse vers une spécification (interprétation estimative)
  → plugin de synthèse vers une scène 3D
  → plugin renderer/codec vers une vidéo
```

Exemple conditionnel de déconstruction :

```text
scène 3D verrouillée → plugin renderer/codec → vidéo
  → plugin d'extraction → métadonnées et images échantillonnées
  → plugin OCR/vision éventuel → texte estimatif
```

Ces chaînes ne sont pas livrées comme convertisseurs universels. Chaque
flèche exige un contrat déclaré et un handler compatible, ses prérequis, un
consentement explicite et une politique de ressources qui l'autorise. Une
vidéo plate ne reconstitue pas la géométrie 3D d'origine. Le texte extrait
peut guider une nouvelle création vidéo ou 3D, mais ce n'est pas un inverse
exact. Pour les formats et pertes, voir
[les parcours bidirectionnels détaillés](../architecture/operator_examples.md).

## Plugin vidéo FFmpeg facultatif

Le plugin de référence se trouve sous `examples/plugins/ffmpeg_reference/`.
Il propose l'assemblage local de 1 à 120 PNG compatibles en MP4 à 24 fps
(MPEG-4 Part 2) et l'analyse d'un MP4 en métadonnées JSON et image PNG extraite
au milieu. Il ne crée pas les images, ne transcrit pas le son et ne lit pas le
sens des images. La vidéo et ses images extraites ne permettent pas de
reconstituer la scène ou les fichiers sources d'origine. Une frame
échantillonnée peut alimenter une nouvelle synthèse vidéo; elle ne restaure
ni le mouvement, ni l'audio, ni les frames omises et ne constitue pas un
aller-retour inverse.

Ce plugin requiert les exécutables système `ffmpeg` et `ffprobe`, ainsi que les
codecs pris en charge par le binaire installé. Si ces outils sont déjà
disponibles dans le `PATH`, aucun ajout n'est requis. Sinon, l'utilisateur les
installe séparément avec un mécanisme système de confiance. OWOW n'inclut
aucun binaire, n'installe aucun outil, paquet, codec ou modèle, et ne
télécharge rien. L'activation explicite du plugin ne lance pas ces binaires.
Leurs chemins sont résolus par le handler à l'invocation `run`, après le
consentement. Si un exécutable manque, le handler échoue fermé avant tout
sous-processus et `RuntimeEngine` marque le run en échec (`handler_failed`).
Un codec non pris en charge peut faire échouer FFmpeg; un résultat incomplet
n'est pas présenté comme réussi.

L'assemblage borne chaque PNG à 32 Mio, les images cumulées à 128 Mio, les
dimensions à 1920 × 1080, la vidéo à 256 Mio et la durée à 5 secondes. L'analyse
borne l'entrée MP4 à 128 Mio, 300 secondes, 1920 × 1080 et 8 flux; le JSON à
1 Mio et la frame PNG à 16 Mio. Une deadline de 60 secondes est contrôlée
entre les opérations et les chunks, ainsi qu'autour des sous-processus; un
`ArtifactReader.read()` ou une écriture disque locale qui bloque n'est pas
interrompu par ce contrôle. Ce n'est pas une borne dure sur la durée totale
du handler. Le plugin utilise un thread.
Les estimations de mémoire sont de 512 Mio minimum et 1024 Mio en pointe,
sans limite RSS imposée. L'adaptateur n'exige ni GPU, ni réseau, ni coût
externe et désactive le cache, faute de fingerprint des exécutables FFmpeg.
Les limites de temps, taille et threads ne garantissent pas une borne ferme de
CPU/RSS et ne sandboxent pas le décodeur multimédia.

Le même plugin fournit aussi les ponts J13 PNG + WAV PCM16 → MP4 avec audio,
et MP4 → WAV PCM16 depuis un index de piste audio choisi explicitement. Les
deux exigent l'approbation par opération, en plus du consentement au
fingerprint du plugin; leur cache est désactivé. Les outils et codecs doivent
être disponibles localement au moment de l'usage; OWOW ne les installe ni ne
les télécharge. Le muxage refuse si la durée du WAV ne correspond pas
exactement à celle de la séquence à 24 fps. L'extraction refuse une piste
complète supérieure à 30 secondes. Les limites, conversions avec pertes et
validations différées figurent dans le
[guide du pont audiovisuel](audiovisual-bridge.md).

Quand l'utilisation concrète aura été demandée, inspecte le manifeste et le
fingerprint, donne le consentement plugin explicite, puis active le plugin
dans l'invocation `run` qui en a besoin. L'inspection, la planification et
l'activation n'exécutent pas les binaires. Le handler résout leurs chemins au
début de l'invocation, après consentement; si un binaire manque, il échoue
avant le sous-processus et le run est marqué `failed` (`handler_failed`). Pour
le détail du cycle et des pertes, voir
[le guide adaptateur](plugin-development.md#adaptateur-vidéo-ffmpeg-de-référence)
et [les capacités](adapters.md#plugin-vidéo-ffmpeg-de-référence-facultatif).

## Limites d'installation et d'exécution

- Les plugins Python tiers s'exécutent dans le processus OWOW. Le fingerprint,
  le consentement, les budgets déclarés et les permissions réseau/GPU ne sont
  pas une sandbox ni une garantie de limite RSS/CPU.
- Les besoins réseau, GPU et les coûts externes doivent être déclarés; ils
  restent refusés si la politique les interdit et soumis à l'approbation
  correspondante. Une activation de plugin ne vaut pas approbation métier.
- Une pause agit aux frontières d'étape/checkpoint et n'interrompt pas un
  handler bloqué. Les sorties partielles restent non finales.
- Le cache inter-runs n'est disponible qu'avec les IDs et hashes d'entrée,
  provenance, paramètres, versions et fingerprint d'environnement exacts. Il
  ne rapproche pas deux IDs d'artefacts différents par leur seul contenu.
- Les plugins ou outils média doivent être installés et examinés séparément;
  aucune dépendance ni aucun modèle n'est téléchargé automatiquement.

Tous les tests, builds, imports, commandes, plugins, médias et validations
BrowserOS restent **`DEFERRED_USER`** jusqu'à la demande ultérieure. La grille
de statut est dans
[`docs/acceptance/milestone8.md`](../acceptance/milestone8.md).
