# OWOW — framework universel de contenu

OWOW est un framework local et extensible pour cataloguer, analyser,
synthétiser et transformer des artefacts par un graphe de contrats. Son cadre
est universel; les formats et opérations réellement pris en charge dépendent
des adaptateurs déclarés et activés.

## État des capacités

Le noyau déclare des opérations déterministes de texte, JSON, CSV et SVG, ainsi
que des sondages structurels bornés pour PNG, JPEG, WAV, glTF, GLB et STL. Un
sondage de signature ou de métadonnées n'est pas un décodeur : il ne lit pas
les pixels, ne décode pas l'audio, ne rend pas la vidéo ou la 3D et ne déduit
pas le sens d'un texte.

Les codecs, rendus vidéo, conversions 3D/CAO, OCR, transcription et analyse
sémantique nécessitent des plugins optionnels qui déclarent leurs formats,
pertes, dépendances, ressources, réseau/GPU et coût. Un format sans contrat
compatible reste opaque. Le noyau n'installe ni ne télécharge ces dépendances
et ne requiert aucun modèle d'IA, GPU ou service VastAI.

Le jalon J9 prévoit un plugin vidéo FFmpeg facultatif sous
`examples/plugins/ffmpeg_reference/` pour assembler des PNG en MP4 et extraire
des métadonnées et une image d'une vidéo, lorsque `ffmpeg` et `ffprobe` sont
installés séparément et que le plugin reçoit un consentement explicite. Il ne
rend pas une scène 3D et ne promet aucun aller-retour exact. Aucun outil
système ne sera installé automatiquement. Ses plafonds, pertes et limites
d'isolation sont décrits dans le
[guide des adaptateurs](docs/usage/adapters.md).

Le jalon J10 prévoit le plugin `examples/plugins/gltf_reference/` : création
d'un mesh glTF autonome à partir d'une spécification JSON structurée bornée et
analyse d'un sous-ensemble strict de glTF 2.0. Il ne transforme pas du texte
libre en géométrie et ne rend aucune scène. Les limites, refus et pertes sont
décrits dans le [guide glTF](docs/usage/gltf-adapter.md); son exécution reste
**`DEFERRED_USER`**.

## Démarrer

Les commandes de checkout, d'installation prévue, d'initialisation d'un
projet et leurs limites sont décrites dans
[Installation et premier projet](docs/usage/installation.md). Le parcours
opérateur est détaillé dans [Utiliser OWOW](docs/usage/operator.md); les
capacités natives et plugins sont inventoriés dans
[Inspecter les adaptateurs](docs/usage/adapters.md).

Pour créer un premier projet, utilise `python -m owow --project ./mon-projet init`
depuis le checkout, ou `owow --project ./mon-projet init` après installation.
Cette commande prépare uniquement un registre local vide et son manifeste; elle
ne crée ni artefact ni contenu média. Par défaut, l'identifiant et le titre
sont dérivés du nom du dossier; `--project-id` et `--title` permettent de les
remplacer explicitement.

Après l'initialisation, place les fichiers source dans le dossier du projet et
enregistre-les avec `artifact add`, en donnant un chemin relatif et un
`artifact-id`. Sans métadonnées de format explicites, le fichier reste opaque
(`opaque_file`, `application/octet-stream`, `binary`). Cette commande ne
décode, ne copie, ne déplace ni ne modifie les octets source. Le guide
[Installation et premier projet](docs/usage/installation.md) décrit les limites
de chemin et les métadonnées enregistrées. Les sources doivent se trouver dans
un sous-dossier ordinaire du projet; les chemins `.owow/**` et
`project-manifest.json` sont réservés. Les alias hardlink contrôlés sont ceux
du manifeste et des fichiers SQLite gérés `index.sqlite3`, `index.sqlite3-wal`,
`index.sqlite3-shm` et `index.sqlite3-journal`.

## Graphe bidirectionnel

Un brief texte peut alimenter des contrats optionnels d'analyse, de
spécification, de création 3D puis de rendu vidéo. Une vidéo peut être
déconstruite en métadonnées, images échantillonnées et texte estimatif si les
adaptateurs requis sont disponibles. La vidéo seule ne permet pas de retrouver
exactement la scène 3D cachée ou originale. Les exemples et pertes sont
documentés dans [Exemples opérateur bidirectionnels](docs/architecture/operator_examples.md)
et [Parcours UX](docs/architecture/workflows_bidirectionnels.md).

Chaque sortie devient un nouvel artefact avec empreinte et provenance; les
sources humaines restent verrouillées. Une opération inverse n'existe que si
un contrat inverse explicite restaure les informations promises. Les pertes,
estimations, coûts inconnus et prérequis manquants doivent rester visibles.

## Sécurité et ressources

La découverte et la planification ne chargent pas de plugin. L'activation
exige un consentement lié au fingerprint du code et des dépendances; elle
reste en processus et ne constitue pas une sandbox. Les budgets d'octets et
les politiques réseau/GPU sont contrôlés par le noyau, mais les estimations
CPU/RSS ne confinent pas un plugin Python tiers. Pour une machine de 8 Go,
commence par les contrats locaux bornés et évite les médias lourds. Les
commandes et limites de consentement sont décrites dans le guide opérateur.

## Validations

La revue de code et de documentation est distincte de l'exécution réelle.
Tous les tests, builds, imports, commandes, plugins et parcours médias restent
**`DEFERRED_USER`** jusqu'à une demande ultérieure d'utilisation concrète.
Consulte [la grille d'acceptation](docs/acceptance/milestone8.md) pour le
statut précis.
