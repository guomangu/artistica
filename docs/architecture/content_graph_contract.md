# Contrat d'architecture du graphe de contenu

**Statut :** spécification d'architecture du jalon 1; ni moteur implémenté ni
exemple exécuté. Les formats et opérations nommés ci-dessous décrivent des
capacités à fournir par les adaptateurs, pas des dépendances installées.

## 1. Modèle mental

OWOW représente un projet par un graphe biparti orienté : les artefacts sont
des nœuds de données et les opérations déclarées par les plugins sont des
nœuds de transformation. Un artefact peut alimenter une opération; celle-ci
peut produire un ou plusieurs artefacts. Les opérations multimodales sont donc
des hyperarêtes avec un ensemble de prérequis, et non une conversion
nécessairement limitée à un fichier entrant et un fichier sortant.

Le catalogue des transformations peut contenir des cycles : par exemple une
analyse vidéo produit des images, tandis qu'un assembleur transforme des images
en vidéo. Un **plan d'exécution** donné reste acyclique : il choisit un chemin
ou sous-graphe fini, satisfait ses prérequis, puis ordonne les opérations
sélectionnées.

```mermaid
flowchart LR
  A[brief.md] --> X[extraire le brief]
  X --> B[brief.json]
  B --> Y[composer le storyboard]
  Y --> C[storyboard.json]
  C --> Z[rendre les plans]
  Z --> D[video.mp4]
  D --> R[analyser la vidéo]
  R --> E[frames + timeline + rapport]
  E --> F[rapport.md]
```

Le graphe est parcourable de `brief.md` vers `video.mp4`, et de `video.mp4` vers
un rapport texte, dès lors que chaque opération du chemin est publiée et que
ses prérequis sont disponibles. La présence d'un chemin inverse ne signifie pas
que l'information originale est récupérable.

## 2. Contrats communs

Les objets de projet emploient des identifiants stables, une version de schéma
et des références d'artefacts plutôt que d'embarquer leurs octets.

### `Artifact`

Décrit un contenu existant ou dérivé :

- `id`, `schema_version`, `kind`, `media_type`, `format`;
- `uri`, `sha256`, `size_bytes` et `created_at`;
- `owner` (`human`, `framework`, `plugin`, `external`) et `human_locked`;
- `derived_from[]`, métadonnées typées et référence au rapport de qualité s'il
  existe.

Le format est plus précis que le média : deux fichiers peuvent être `image`
mais différer par leur conteneur, profil colorimétrique, calques ou animation.
Le couple `media_type`/`format`, les métadonnées et les capacités du plugin
déterminent l'interopérabilité; une extension seule ne suffit pas.

Les octets d'un artefact humain (`owner=human`) ne sont jamais une destination
implicite d'écriture. Une transformation crée un nouvel artefact dérivé.
L'écrasement demande une action explicite qui cible l'identifiant et le hash
attendus; si le hash a changé depuis la confirmation, l'action échoue.

### `TransformContract`

Déclare une opération disponible, sans l'exécuter :

| Champ | Sens |
| --- | --- |
| `id`, `version` | Identité immuable du contrat et version de son comportement |
| `plugin_id`, `plugin_version` | Fournisseur qui implémente l'opération |
| `direction` | `analyze`, `synthesize`, `convert` ou `package` |
| `inputs[]`, `outputs[]` | Types, formats acceptés/produits, cardinalité et caractère requis |
| `required_capabilities[]` | Capacités explicites à satisfaire avant planification |
| `dependencies[]` | Dépendances optionnelles et plages compatibles; non chargées par le noyau |
| `cost` | Estimation CPU, mémoire, stockage, temps, réseau ou coût monétaire si connu |
| `deterministic` | Indique si les mêmes entrées, paramètres et versions produisent les mêmes octets |
| `reversible`, `inverse_contract_id` | Vrais seulement si une opération inverse est publiée; pas d'inversion implicite |
| `loss_profile` | Champs/qualités préservés, approchés, rejetés ou inconnus |
| `parameters_schema` | Paramètres versionnés et validables de l'opération |

`analyze` extrait des faits ou des artefacts depuis un contenu; `synthesize`
compose un contenu à partir d'entrées structurées ou de médias; `convert`
change un encodage/représentation; `package` regroupe des sorties et leurs
métadonnées. Une opération peut publier plusieurs contrats, mais ne change pas
de direction en cours d'appel.

Les tableaux `inputs` et `outputs` forment l'hyperarête. Tous les inputs
`required=true` doivent être présents ou calculables dans le plan; des inputs
optionnels ne bloquent pas le plan mais peuvent en améliorer le résultat. Les
outputs sont identifiés avant l'exécution; le moteur peut demander un sous-ensemble
à une opération uniquement si son contrat permet de produire des sorties
indépendantes.

### `TransformRun`

Relie une invocation à son contrat : identifiants et hashes de toutes les
entrées, version du contrat et du plugin, hash des paramètres normalisés,
contexte d'exécution, sorties et leurs hashes, statuts, dates, durée, checkpoint
et rapport de qualité. Un hash de cache ne comprend que les entrées, paramètres,
versions de contrat/plugin et environnement déclarés comme pertinents. Le
résultat est réutilisable uniquement si ces valeurs concordent et si le gate
associé est encore valide.

Les checkpoints référencent des runs et artefacts achevés; ils n'enregistrent
pas une fausse progression d'une opération partielle non reprenable. Une
opération qui sait se reprendre publie son format de checkpoint et sa version.
Après un changement d'entrée, les sorties dépendantes sont marquées périmées;
les fichiers humains ne sont pas modifiés.

### `ProjectManifest`

Pointe vers les artefacts, les contrats utilisés, l'historique des runs, les
objectifs source/cible et les réglages de planification d'un projet. Le
manifest est versionné et peut référencer plusieurs pistes ou livrables sans
imposer l'ordre T0-T9. Les fichiers inconnus peuvent y figurer comme artefacts
opaques avec `kind=unknown`, leur MIME déclaré ou `application/octet-stream`,
leur extension observée et leur hash.

## 3. Bidirectionnalité et limites de réversibilité

Les opérations de création et de déconstruction sont enregistrées séparément.
Un rendu peut compléter une analyse, et plusieurs opérations de formats
différents peuvent former un chemin de retour. Le moteur ne fabrique jamais un
inverse par permutation des entrées/sorties.

Pour chaque contrat, `loss_profile` expose au minimum ces dimensions lorsque
pertinentes : structure, texte, géométrie, matériaux/couleurs, temporalité,
audio, résolution, provenance et précision. Valeurs conseillées par dimension :
`preserved`, `approximated`, `discarded`, `unknown`. `reversible=true` exige
que l'opération inverse identifiée puisse reconstituer les données couvertes
par le contrat; pour une génération non déterministe ou une analyse sémantique,
le statut par défaut est non réversible. L'historique et les sidecars peuvent
préserver la source exacte même quand le fichier rendu ne le peut pas.

Le planificateur indique séparément :

1. le coût et les capacités déjà disponibles;
2. les plugins/dépendances manquants;
3. les transformations avec perte et les champs concernés;
4. les actions qui écriraient ou remplaceraient un artefact verrouillé;
5. les cibles inatteignables avec le motif explicite.

Il peut classer plusieurs plans selon une politique choisie (qualité de
préservation, coût, temps, mémoire, dépendances déjà installées). Les poids de
cette politique sont visibles. Il n'exécute pas silencieusement une étape
distante ou payante.

## 4. Plugins et formats inconnus

Un plugin déclare ses formats lus/écrits, opérations, versions, capacités,
dépendances et besoins de ressources. La découverte d'un plugin ne doit pas
importer automatiquement ses dépendances lourdes; le noyau peut inspecter les
métadonnées et n'importer l'implémentation qu'après sélection explicite.

Si aucun plugin ne sait lire un fichier, OWOW le conserve comme artefact
opaque, calcule ou stocke son empreinte et le permet comme entrée/sortie de
projet. Il n'invente ni description, ni conversion, ni validation. Une
opération inconnue ne figure pas comme exécutable dans le plan.

Les backends CPU, distants ou éventuellement assistés par IA peuvent respecter
le même contrat. Aucun moteur d'IA, runtime GPU, VastAI ou téléchargement de
poids n'est requis par le noyau ni activé par ce document. Le profil de
ressources permet de refuser un plugin qui dépasse la mémoire disponible de la
machine.

## 5. Exemples de parcours

Les séquences suivantes sont des exemples de graphe; aucune commande, rendu,
plugin ou modèle n'est installé ou lancé par cette spécification.

### 5.1 Brief texte vers vidéo, puis déconstruction

**Sens création** : `brief.md` (`text/markdown`) → `brief.json` (analyse du
texte) → `storyboard.json` (synthèse) → `shot_plan.json` + assets disponibles
(synthèse/assemblage) → `video.mp4` (rendu/packaging). Le dernier contrat
requiert un adaptateur vidéo et ses assets d'entrée. Un renderer déterministe
peut produire des cartons, titres et transitions à partir de SVG/images; il ne
peut pas inventer seul des images photoréalistes ou une narration si aucun
adaptateur ne fournit ces médias.

**Sens déconstruction** : `video.mp4` → `timeline.json` + images clé + piste
audio (analyse et extraction) → `video_report.md` (packaging). La durée, les
horodatages, les images échantillonnées et la piste extraite sont vérifiables;
un résumé des scènes ou une transcription n'est disponible que si un plugin
capable est déclaré. L'extraction du flux compressé ne restitue pas les pixels
originaux.

**Retour** : `video_report.md` ne peut pas retrouver le brief original. Un
sidecar de provenance lié au `TransformRun` permet toutefois de reprendre
exactement à `brief.md`; reconstruire une vidéo équivalente à partir du
storyboard est possible si les mêmes assets et versions de renderer sont
conservés. Elle n'est identique octet pour octet que si l'opération est
déterministe et les paramètres sont épinglés.

### 5.2 Scène 3D vers vidéo vers texte, et chemin retour

**Sens création** : `scene.glb` → `scene_ir.json` (analyse du graphe, meshes,
caméras et matériaux) → `shot_plan.json` (synthèse d'une caméra/temporalité) →
`preview.mp4` (synthèse par un renderer 3D déclaré). Le renderer peut être un
adaptateur local optionnel; la planification reste bloquée si la capacité
nécessaire n'est pas présente.

**Sens déconstruction** : `preview.mp4` → timestamps et images échantillonnées
(`analyze`) → `scene_report.md` (`package`). Le rapport peut inclure les
métadonnées de rendu enregistrées au moment de la création. Une vidéo seule ne
permet pas de récupérer exactement la topologie, les matériaux cachés ou la
caméra 3D d'origine.

**Retour** : `scene_report.md` → paramètres de rendu structurés n'est possible
que si le rapport les expose comme champs structurés; ce chemin recrée un plan
de rendu, pas l'identique du `scene.glb`. Le retour fidèle vers le fichier 3D
source passe par son artefact et son hash conservés dans le manifeste. Une
reconstruction approximative depuis des frames exigerait un plugin dédié et
déclarerait explicitement cette perte.

## 6. Ressources et sécurité de planification

Le cœur se limite à la découverte de contrats, à la validation de manifestes,
au calcul des dépendances, au hachage de fichiers en flux et au choix de plan.
Il n'importe pas de pile GPU ni de bibliothèque média par défaut. Les plugins
déclarent leur pic mémoire, espace disque temporaire, accès réseau et éventuel
coût; l'opérateur choisit les opérations distantes. Les entrées binaires sont
des données, jamais des instructions à suivre.

Une opération qui n'a pas assez de capacités, qui n'est pas compatible avec la
politique mémoire ou qui écrirait sur un artefact humain verrouillé est refusée
au planificateur ou marquée comme nécessitant une décision humaine. Le moteur
doit expliquer le blocage avant toute exécution future.
