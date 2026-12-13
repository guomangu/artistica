# Contrat d'architecture du graphe de contenu

**Statut :** contrat d'architecture et guide de lecture; aucun exemple de ce
document n'a été exécuté. Les formats et opérations nommés ici sont des
capacités à fournir par des plugins, pas des dépendances installées.

Les noms de champs et les types décrits ci-dessous correspondent aux schémas
versionnés canoniques de `src/owow/schemas/` dans le checkout et de
`owow/schemas/` dans une installation : `artifact.schema.json`,
`adapter-manifest.schema.json`, `plan-pause-request.schema.json`,
`project-manifest.schema.json`, `transform-contract.schema.json` et
`transform-run.schema.json`.

## 1. Modèle du graphe

OWOW représente un projet par un graphe biparti orienté : les `Artifact` sont
des nœuds de données et les opérations déclarées par les plugins sont des
nœuds de transformation (`TransformContract`). Une opération prend un ou
plusieurs artefacts et peut produire plusieurs artefacts. Elle forme une
hyperarête, avec un ensemble de prérequis, plutôt qu'une simple conversion
fichier-à-fichier.

Le catalogue des transformations peut contenir des cycles : une analyse vidéo
peut extraire des images, tandis qu'un assembleur transforme des images en
vidéo. Un plan choisi reste acyclique : il satisfait les ports requis, ordonne
les opérations nécessaires et explique les cibles inatteignables.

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

Le graphe est parcourable de `brief.md` vers `video.mp4`, puis de la vidéo vers
un rapport texte dès lors que chaque contrat est déclaré et ses prérequis
satisfaits. La présence d'un chemin dans chaque sens ne garantit pas la
récupération des mêmes informations.

## 2. Contrats et noms de champs

### `Artifact`

Le schéma `artifact.schema.json` définit un objet avec ces champs principaux :

- `schema_version`, `artifact_id`, `kind`, `media_type`, `format`, `uri`;
- `size_bytes` et `sha256` lorsque calculés;
- `owner` (`human`, `framework`, `plugin`, `external`), `locked` et
  `overwrite_policy` (`never`, `new_artifact`, `new_version`);
- `created_at`, `metadata`, `extensions` et `provenance`.

`kind` est le type sémantique; `media_type` décrit le média et `format` son
encodage ou conteneur. Deux images peuvent partager le même média tout en
différant par le format, la profondeur couleur, les calques ou l'animation.
Une extension seule ne suffit pas à prouver la compatibilité.

`provenance` contient `origin` (`imported`, `generated`, `derived`, `unknown`),
`source_artifact_ids` et, si disponibles, `transform_run_id`, `source_uri`,
`imported_at` et `content_hash_algorithm` (`sha256`). Ce lien de provenance
permet de retrouver les sources d'un dérivé; à lui seul, il ne rend pas la
transformation réversible.

Les octets d'un artefact humain (`owner=human`) sont immuables : le schéma
impose `locked=true` et `overwrite_policy=never`. Chaque transformation crée
donc un nouvel `Artifact` ou une version distincte et conserve l'entrée. La
politique du manifeste fixe `default_locked=true` et `overwrite_mode=never`.
`unlock_requires_explicit_action=true` décrit un garde-fou pour toute évolution
de politique qui proposerait un remplacement; ce champ ne déverrouille pas
l'artefact. Dans le contrat actuel, aucune écriture en place sur une source
humaine n'est permise. Une sortie dérivée est un nouvel objet lié à sa source
par `provenance.source_artifact_ids`.

`Artifact.owner` accepte exactement `human`, `framework`, `plugin` ou
`external`; `overwrite_policy` accepte exactement `never`, `new_artifact` ou
`new_version`. `Artifact.__post_init__` et `Artifact.from_dict` partagent ces
validations et la règle croisée : `owner=human` exige `locked=true` et
`overwrite_policy=never`. Une valeur invalide lève `ValueError`; aucune
coercition ou normalisation de ces champs n'est appliquée.

La construction directe d'`Artifact` et `Artifact.from_dict` partagent aussi
la validation de `schema_version`, `artifact_id`, `kind`, `media_type`,
`format` et `uri`. `schema_version` doit être égal à `SCHEMA_VERSION`
(`1.0.0`); les autres champs doivent être des chaînes Python exactes :
`artifact_id` de 1 à 200 caractères, `kind` de 1 à 160, `media_type` de 1 à
200, `format` de 1 à 80, et `uri` non vide. Une valeur invalide lève
`ValueError`; aucune coercition ni normalisation n'est appliquée.

J127 étend l'alignement à `created_at` : construction directe et `from_dict`
partagent `_require_string`; le parseur transmet la valeur brute depuis la clé
requise. Les chaînes exactes, y compris la chaîne vide, sont acceptées; tout
autre type lève `ValueError`, tandis qu'une clé absente conserve l'erreur
d'indexation existante. Il n'y a pas de validation de longueur ni d'assertion
du format `date-time`. En JSON Schema 2020-12, `format` reste une annotation
par défaut, sauf configuration explicite du vocabulaire d'assertion. Cette
revue est statique; le schéma et le stockage restent inchangés.

Ces validations n'affirment pas les annotations de format JSON Schema
`uri-reference` pour `uri` ni `date-time` pour `created_at`. En JSON Schema
2020-12, `format` est une annotation par défaut, sauf configuration explicite
du vocabulaire d'assertion de format; aucune telle assertion n'est configurée
ni démontrée ici. Elles ne réévaluent pas non plus les champs imbriqués de
`Provenance` dans le périmètre de J123;
J124 ajoute ci-dessous des validations ciblées pour ces champs sans évaluer
`uri-reference` ou `date-time`. À l'issue de J124, le type de
`Artifact.provenance` n'était pas contrôlé. J125 ajoute la validation directe
décrite ci-dessous. Le schéma et le stockage restent inchangés.

`Provenance.__post_init__` et `Provenance.from_dict` partagent les mêmes
validations. Le schéma déclare `origin` et `source_artifact_ids` requis.
`origin` est limité à `imported`, `generated`, `derived` ou `unknown`; son
défaut direct et son omission dans `from_dict` gardent `unknown` par
compatibilité. Cette omission est donc tolérée par le parseur, même si le
schéma marque le champ requis. `source_artifact_ids` reste requis dans un
mapping et accepte directement une liste ou un tuple de chaînes Python exactes
de 1 à 200 caractères, sans doublon; une collection vide est valide et l'ordre
est conservé dans le tuple canonique.

Les champs facultatifs `transform_run_id`, `source_uri` et `imported_at`, s'ils
sont renseignés, sont des chaînes exactes : le premier a de 1 à 200 caractères,
les deux autres sont non vides. Aucun format `uri-reference` ou `date-time`
n'est vérifié. `content_hash_algorithm` accepte l'absence ou `None` dans la
construction directe; toute valeur fournie doit être exactement `sha256`.
Dans un mapping, l'omission garde `None`, tandis qu'un `null` explicite est
refusé pour `content_hash_algorithm`, `transform_run_id`, `source_uri` et
`imported_at`. Les valeurs invalides lèvent `ValueError`, sans coercition.
J125 exige, dans `Artifact.__post_init__`, que `provenance` soit une instance
de `Provenance` (`isinstance` : les sous-classes sont admises). Un mapping,
`None` ou une valeur d'un autre type est rejeté tôt par `ValueError`, sans
coercition ni conversion implicite. `Artifact.from_dict` continue d'appeler
`Provenance.from_dict`; ce parseur et `Artifact.to_dict` restent inchangés.
Le schéma, le stockage, la DB, les migrations et les dépendances restent
inchangés.

J126 aligne `Artifact.__post_init__` avec `Artifact.from_dict` pour
`metadata` et `extensions` en réutilisant exactement `_mapping` et
`_namespaced_extensions`. Le constructeur direct rejette `None`, un conteneur
qui n'est pas un `Mapping`, ou des clés qui ne sont pas des chaînes Python
exactes; les valeurs vides par défaut restent valides. `metadata` est
copié/canonicalisé comme mapping à clés texte, sans inspecter ni restreindre
ses valeurs internes (`additionalProperties: true`). `extensions` est
copié/canonicalisé après vérification des noms de namespace selon le motif
existant, des valeurs qui doivent être des mappings et de leurs clés internes
qui doivent être des chaînes exactes. Les structures invalides lèvent
`ValueError`. Les chemins valides de `from_dict` et la sérialisation par
`to_dict` restent inchangés; aucun schéma, stockage ou dépendance n'a changé.

Les champs `sha256` et `size_bytes` sont facultatifs dans le schéma, mais
recommandés pour l'intégrité, la comparaison et la reprise. Un hash correspond
aux octets du contenu désigné par `uri`; il ne représente pas une similarité
sémantique.

Lors du parsing d'un mapping `Artifact`, l'absence de `size_bytes` ou de
`sha256` conserve `None`; un `null` explicite est refusé. `size_bytes` est un
entier JSON mathématique supérieur ou égal à zéro : un `int` exact ou un
`float` exact, fini et intégral est accepté, et le flottant intégral est
normalisé en `int`. Booléens, chaînes, fractions, valeurs non finies et valeurs
négatives sont invalides. Le constructeur direct d'`Artifact` accepte
`size_bytes=None`; toute valeur renseignée applique les mêmes règles.

`sha256` doit être une chaîne Python exacte qui respecte
`^[a-fA-F0-9]{64}$`. La casse d'un hash valide est conservée. Le mapping omis
et le constructeur direct avec `None` gardent tous deux `None`; un `null`
explicite dans un mapping est invalide. Ces contrôles s'appliquent au modèle
graphique sans changement du schéma ou du stockage.

### `TransformContract`

`transform-contract.schema.json` est le contrat déclaré par un plugin. Ses
champs sont :

- `schema_version`, `contract_id`, `version`, `plugin` (`plugin_id`, `version`,
  `entrypoint`);
- `direction` (`analyze`, `synthesize`, `convert`, `package`);
- `inputs[]` et `outputs[]`, chacun étant un port avec `port_id`, `kinds`,
  `media_types`, `formats`, `min_artifacts`, `max_artifacts`, `optional` et
  éventuellement `role`;
- `capabilities[]`, `requirements`, `cost_profile`, `reversibility`,
  `execution`, `parameter_schema_uri` et `extensions`.

Les objets du contrat sont fermés par `additionalProperties: false` dans le
schéma. Leurs mappings n'acceptent que les propriétés déclarées ci-dessous :

| Objet | Clés admises |
| --- | --- |
| `TransformContract` | `schema_version`, `contract_id`, `version`, `plugin`, `direction`, `description`, `inputs`, `outputs`, `capabilities`, `requirements`, `cost_profile`, `reversibility`, `execution`, `parameter_schema_uri`, `extensions` |
| `plugin` | `plugin_id`, `version`, `entrypoint` |
| Chaque élément de `inputs` et `outputs` | `port_id`, `role`, `kinds`, `media_types`, `formats`, `min_artifacts`, `max_artifacts`, `optional` |
| `requirements` | `capabilities`, `packages`, `network`, `gpu`, `minimum_memory_mb`, `notes` |
| Chaque élément de `requirements.packages` | `name`, `version_constraint`, `optional`, `purpose` |
| `cost_profile` | `estimated_seconds`, `peak_memory_mb`, `external_cost_minor_units`, `currency`, `estimate_basis` |
| `reversibility` | `reversible`, `inverse_contract_id`, `loss_profile`, `losses`, `notes` |
| `execution` | `deterministic`, `output_policy`, `side_effects`, `cacheable`, `timeout_seconds` |

Le parseur conserve cette frontière à chaque niveau imbriqué : une faute de
frappe ou une propriété inconnue fait échouer le mapping au lieu d'être
silencieusement ignorée. Les allowlists du parseur doivent rester synchronisées
avec les `properties` de ce schéma quand le contrat évolue. Les schémas
`artifact.schema.json` et `transform-contract.schema.json` déclarent la même
règle pour leurs maps `extensions` : les clés suivent le motif
`^[a-z][a-z0-9_-]*(\.[a-z][a-z0-9_-]*)+$` et chaque valeur est un objet.
`Artifact.from_dict` et `TransformContract.from_dict` contrôlent ces deux
contraintes; les clés et valeurs à l'intérieur de chaque objet d'extension
restent libres, hormis l'exigence que ces clés internes soient des chaînes.
`TransformContract.__post_init__` partage maintenant les règles du parseur :
le constructeur direct rejette `None`, les clés de namespace mal formées, les
valeurs qui ne sont pas des mappings et les clés internes non textuelles. Il
copie et canonicalise le mapping sans inspecter le contenu des objets
d'extension. Le parseur reste inchangé et `TransformContract.to_dict` omet la
map lorsqu'elle est vide. À l'issue de J119, la construction directe
d'`Artifact` et ses mappings `metadata`/`extensions` restaient hors périmètre;
J126 aligne maintenant ces deux mappings sur leurs helpers de parsing, comme
décrit ci-dessous. `PluginDescriptor.metadata` garde son contrat propre.

Les ports forment l'hyperarête. Tous les ports d'entrée non optionnels doivent
être satisfaits; leurs bornes `min_artifacts`/`max_artifacts` fixent les
cardinalités. Un port optionnel peut améliorer la sortie sans bloquer le plan.
Les ports de sortie déclarent ce que l'opération peut produire; une sortie ne
peut être omise que si le contrat permet de demander séparément ce sous-ensemble.

`min_artifacts` est un entier mathématique d'au moins 1. Son omission dans un
mapping garde la valeur par défaut `1`, tandis qu'un `null` explicite est
refusé. `max_artifacts` est facultatif : son omission ou `null` donne `None`;
une valeur fournie doit être un entier mathématique d'au moins 1 et ne peut pas
être inférieure à `min_artifacts`. Comme pour les autres champs `integer`, les
parseurs Python acceptent un `int` exact ou un `float` exact, fini et intégral,
normalisent ce dernier en `int` et refusent les booléens et fractions. Les
constructions directes d'`ArtifactPort` appliquent les mêmes règles; `None`
est invalide pour `min_artifacts` et permis pour `max_artifacts`. Le schéma et
le calcul du planificateur ne changent pas.

Les directions ont des rôles distincts : `analyze` extrait des faits ou des
artefacts d'un contenu; `synthesize` compose un contenu depuis des entrées
structurées ou des médias; `convert` change une représentation ou un encodage;
`package` regroupe des sorties avec leurs métadonnées. Une opération ne change
pas de direction à l'exécution.

Les champs tableaux de chaînes sont désérialisés strictement depuis les
mappings : seule une `list` ou un `tuple` dont chaque élément est une chaîne
`str` est accepté. Une chaîne scalaire, `null`, une autre forme de séquence ou
un élément non texte sont refusés; aucun élément n'est converti avec `str()`.
Cette frontière conserve les listes et tuples fournis par l'API Python sans
faire passer un booléen, un nombre ou une clé de mapping pour un nom textuel.

`Provenance.source_artifact_ids`, `ArtifactPort.kinds` et
`TransformContract.capabilities` restent des champs requis; leur absence ne
devient pas une liste vide. Les tableaux facultatifs gardent leur défaut vide
seulement lorsqu'ils sont omis : `ArtifactPort.media_types` et `formats`,
`Requirements.capabilities` et `notes`, `Reversibility.losses` et
`PluginDescriptor.capabilities`. Pour tous ces champs, un `null` explicite est
refusé. Les contraintes existantes de schéma et de contrat sur cardinalité,
unicité et contenu continuent de s'appliquer; le contrôle du type des tableaux
n'ajoute pas de nouvelle limite.

Les champs scalaires désérialisés comme chaînes exigent eux aussi une chaîne
Python exacte dans un mapping. Les valeurs booléennes, numériques et `null`
ne sont plus converties en texte; aucune chaîne valide n'est nettoyée,
normalisée ou réécrite. Cela couvre les champs de `Artifact`,
`Provenance.origin`, `PluginRef`, `ArtifactPort.port_id`,
`PluginRequirement.name`, `Requirements.network`/`gpu`,
`Reversibility.loss_profile`, `ExecutionProfile.output_policy`, les champs
d'identité/version/direction de `TransformContract` et les identifiants/
versions de `PluginDescriptor`. Les indexations requises et les défauts
existants restent inchangés : `Provenance.origin` vaut `unknown`, et
`Requirements.network`/`gpu` valent `not_required` seulement si ces champs sont
absents. Les schémas et leurs types string ne changent pas.

Les objets lus par les modèles doivent être des `Mapping` dont chaque clé est
une chaîne Python exacte. Une valeur qui n'est pas un mapping, ou une clé qui
n'est pas de type `str`, fait échouer le parsing au lieu de devenir un objet
vide. Pour une propriété objet facultative, son absence conserve le défaut
vide ou l'instance par défaut existante; `null` explicite et tout autre type
sont invalides. Cela s'applique notamment à `Artifact.metadata` et
`Artifact.extensions`, à `TransformContract.requirements`, `cost_profile` et
`extensions`, ainsi qu'à `PluginDescriptor.metadata`. L'omission de
`requirements` ou `cost_profile` conserve respectivement le défaut de
`Requirements` ou `CostProfile`; leur présence avec `null` échoue. Le contenu
valide des objets, les schémas et le stockage ne changent pas.

`Artifact.from_dict` limite les clés de l'objet racine à celles du schéma :
`schema_version`, `artifact_id`, `kind`, `media_type`, `format`, `uri`,
`size_bytes`, `sha256`, `owner`, `locked`, `overwrite_policy`, `created_at`,
`metadata`, `provenance` et `extensions`. `Provenance.from_dict` limite de
même ses clés à `origin`, `source_artifact_ids`, `transform_run_id`,
`source_uri`, `imported_at` et `content_hash_algorithm`. Un champ inconnu à
l'un de ces deux niveaux fait échouer le parsing. Le contenu de
`Artifact.metadata` reste libre selon son contrat `additionalProperties`;
cette allowlist ne s'applique pas à ses clés internes. L'allowlist de champs
reste propre au parsing; J122 aligne séparément les enums `owner` et
`overwrite_policy` et leur règle croisée sur la construction directe comme sur
`from_dict`, sans étendre cette allowlist au constructeur. J126 aligne aussi
les mappings directs `Artifact.metadata` et `Artifact.extensions` sur les
validateurs communs décrits plus bas; les valeurs internes de `metadata`
restent libres.

`PluginDescriptor.from_dict` ferme aussi son mapping de premier niveau aux
champs sérialisés par `to_dict` : `plugin_id`, `version`, `capabilities`,
`entrypoint`, `enabled` et `metadata`. Une propriété inconnue fait échouer le
parsing; `metadata` reste un mapping extensible à clés texte, dont le contenu
n'est pas validé par cette règle. Cette frontière est définie par le modèle, qui
n'a pas de schéma JSON dédié, et l'allowlist ne change pas.

J128 aligne les validations de type de `PluginDescriptor` en construction
directe et via `from_dict`, sans ajouter de limites au modèle : `plugin_id` et
`version` doivent être des chaînes Python exactes, mais peuvent rester vides.
`capabilities` accepte une liste ou un tuple de chaînes exactes et est
canonicalisé en tuple en conservant l'ordre, les doublons et une collection
vide; le défaut existant en cas d'omission reste inchangé. `entrypoint` peut
être absent ou `None`, ou une chaîne exacte, y compris vide; `enabled` doit
être un booléen exact et garde son défaut actuel à l'omission. `metadata` doit
être un `Mapping` avec des clés de type `str` exact; le helper `_mapping` en
copie et canonicalise le mapping superficiellement, sans inspecter ni
restreindre ses valeurs internes. Son omission
garde le défaut existant, mais `null` est refusé. `from_dict` transmet les
valeurs brutes au modèle afin que les deux chemins partagent ces règles.
`to_dict` garde son comportement actuel et omet un `entrypoint` vide. Aucun
schéma dédié n'est ajouté.

Le futur essai média est limité à un plafond cumulatif strict de **5,00 USD**
tout compris, y compris les dépenses déjà confirmées, le nouveau devis et la
réserve.

`requirements` décrit les capacités, `packages` optionnels ou obligatoires,
besoins réseau et GPU (`not_required`, `optional`, `required`),
`minimum_memory_mb` et des notes. `cost_profile` peut estimer
`estimated_seconds`, `peak_memory_mb`, `external_cost_minor_units`, `currency`
et `estimate_basis`. `execution` fixe `deterministic`, `output_policy`
(`new_artifact` ou `new_version`), `side_effects`, `cacheable` et, si utile,
`timeout_seconds`. Le noyau peut cataloguer ces champs sans importer le plugin
ou ses dépendances.

Les quatre estimations numériques vérifient leur type et leur minimum au
parsing. `Requirements.minimum_memory_mb` accepte `type(value) is int` avec
une valeur d'au moins 128, ou `type(value) is float` si le flottant est fini,
intégral et au moins égal à 128. `CostProfile.estimated_seconds` accepte
`type(value) is int` ou `type(value) is float` fini, avec une valeur supérieure
ou égale à zéro. `peak_memory_mb` et `external_cost_minor_units` acceptent
`type(value) is int` non négatif ou `type(value) is float` fini, intégral et
non négatif. Dans ces trois champs de type entier, les flottants intégraux
sont normalisés en entiers après validation; les booléens et les fractions
sont refusés. Un champ omis conserve `None`; un `null` explicite, un type
incompatible ou une valeur sous le minimum échoue.
Ainsi `128.0` convient pour `minimum_memory_mb` et `0.0` pour les champs
entiers non négatifs; `128.5` et `true` sont refusés. En particulier, un coût
externe négatif pourrait diminuer le coût cumulé d'un
chemin et masquer un dépassement du plafond. Le schéma et la formule du
planificateur ne changent pas.

Les mêmes validations s'appliquent aux constructions directes de
`Requirements` et `CostProfile`, y compris quand un `TransformContract` déjà
construit est remis à `TransformRegistry.register`. Pour ces arguments Python,
`None` reste permis sur les champs numériques optionnels et représente
l'absence. Dans un mapping, seul le champ omis représente cette absence : un
`null` explicite reste invalide.

`ExecutionProfile.timeout_seconds` est facultatif. Dans un mapping, son
omission conserve `None`, tandis qu'un `null` explicite est rejeté; en
construction directe, `None` reste permis. Une valeur fournie doit être un
entier JSON mathématique d'au moins 1 : le parsing Python accepte un `int`
exact ou un `float` exact, fini et intégral, qu'il normalise alors en `int`.
Booléens, chaînes, fractions, valeurs non finies et valeurs inférieures à 1
sont refusés. Cette durée déclarée peut apparaître dans les diagnostics, mais
le runtime in-process ne garantit pas une échéance dure. Cette validation ne
modifie ni le schéma, ni le planner, ni la sémantique d'exécution.

### Booléens exacts et défauts

Les propriétés de type `boolean` sont des booléens JSON exacts : seules les
valeurs `true` et `false` conviennent. Les chemins de désérialisation n'acceptent
pas une chaîne (`"false"` ou `"true"`), un nombre (`0` ou `1`) ou `null` à leur
place. La construction directe des objets typés applique la même règle; aucune
conversion ou normalisation n'est effectuée. Les valeurs par défaut ne sont
utilisées que si une propriété facultative est absente.

Dans les modèles concernés, `Artifact.locked`, `Reversibility.reversible`,
`ExecutionProfile.deterministic` et `ExecutionProfile.side_effects` sont
obligatoires. L'omission de `ArtifactPort.optional`,
`PluginRequirement.optional` ou `ExecutionProfile.cacheable` garde leur défaut
`false`; celle de `PluginDescriptor.enabled` garde son défaut `true`. La
propriété obligatoire absente n'est pas remplacée par un défaut. Les booléens
valides conservent leurs effets existants sur les ports, la réversibilité,
l'exécution, le cache et l'activation d'un plugin.

Les trois registres `PluginRegistry`, `TransformRegistry` et `AdapterRegistry`
résolvent un `version` omis selon la précédence SemVer-like numérique du cœur,
les règles SemVer de préversion, puis un départage lexical croissant sur la
chaîne complète (la plus grande est retenue). La métadonnée `+build` n'affecte
pas la précédence, mais participe au départage. La précédence vient des
composants SemVer-like reconnus; la chaîne originale exacte, sans normalisation,
sert au départage. Les motifs des schémas admettent les zéros en tête et un seul
suffixe optionnel `-...` ou `+...`; ils ne valident donc pas tout le SemVer
strict. Le registre conserve cette permissivité. Une version explicitement
fournie reste une recherche exacte dans les trois registres, et `inverse_for`
utilise la résolution par défaut de `TransformRegistry` pour l'ID inverse.

### `TransformRun`

`transform-run.schema.json` est l'enregistrement immuable d'une planification
ou exécution : `run_id`, `project_id`, `contract_id`, `contract_version`,
`plugin_id`, `plugin_version`, `status`, `input_artifact_ids`,
`output_artifact_ids`, `parameter_sha256`, `input_sha256`, `created_at`,
`started_at`, `finished_at`, `checkpoint_id`, `cache`, `loss_report`,
`resource_usage`, `failure` et `extensions`.

Les états admis sont `planned`, `running`, `succeeded`, `failed`, `cancelled`,
`blocked`, `stale` et `skipped_cache`. `output_artifact_ids` ne contient que
les nouveaux artefacts ou versions; aucune entrée humaine n'est réécrite.
`loss_report` consigne les catégories affectées et les impacts (`none`,
`estimated`, `lost`, `unknown`).

Le cache décrit `eligible`, `state`, `key_sha256` et sa `basis` parmi
`contract_version`, `input_hashes`, `parameters`, `plugin_version` et
`environment`. Un résultat n'est réutilisable que si les éléments de cette
basis sont identiques et que les contrôles de qualité associés restent
valides. Un changement de hash d'entrée invalide les runs descendants concernés.
Un `checkpoint_id` ne permet une reprise interne que si le plugin documente le
format et la version de checkpoint; sinon, la reprise repart du dernier run
achevé.

### `ProjectManifest`

`project-manifest.schema.json` définit `schema_version`, `project_id`, `title`,
`created_at`, `artifact_ids`, `desired_outputs` et `human_input_policy`, plus
`description`, `updated_at`, `required_capabilities`, `excluded_plugins`,
`checkpoint_ids`, `transform_run_ids`, `resource_policy` et `extensions`.

Chaque cible de `desired_outputs` demande un `kind` et peut préciser
`media_type`, `format`, `role` et `required_capabilities`; sa déclaration ne
prouve pas qu'un plugin compatible est disponible. La politique de ressources
peut borner `max_memory_mb`, `max_cpu_threads`, `allow_network`, `allow_gpu`,
`max_external_cost_minor_units` et `currency`, et définir la liste facultative
`route_priorities` pour l'ordre lexicographique de sélection. Le plafond
`max_external_cost_minor_units` du `resource_policy` vaut `0` par défaut, ce
qui ferme l'accès aux coûts externes tant qu'un plafond n'est pas explicitement
configuré. Les flags `allow_network` et `allow_gpu` sont désactivés par défaut.
Le parseur de manifeste, la construction directe de `ResourcePolicy` et
`--policy-json` appliquent les mêmes types et bornes que `resourcePolicy` :
clés inconnues, coercions de types et `null` explicite sont rejetés. Un champ
omis prend sa valeur par défaut; notamment, les anciens manifestes sans
`route_priorities` conservent le classement historique. Une policy invalide
est rejetée avant planification et ne peut pas activer réseau ou GPU par
conversion implicite.
Le parseur de cible du manifeste, `--target-json` et la construction directe
d'`ArtifactTarget` suivent strictement le sous-schéma `artifactTarget` : aucune
clé supplémentaire, coercition ou valeur `null` explicite n'est admise.
`kind` est une chaîne de 1–160 caractères, `media_type` de 1–200, `format` de
1–80, `role` de 0–160; formats et rôles ne sont pas limités à une enum.
`required_capabilities` est omis ou une liste de chaînes distinctes de 1–160
caractères; l'omission signifie une liste vide. Le parseur JSON de
`--target-json` et `--policy-json` rejette également les clés dupliquées et
`NaN`/`Infinity` non standard, avec une erreur d'entrée sans repli permissif.
Le normaliseur du manifeste borne également la longueur de chaque chaîne : les
valeurs de `artifact_ids`, `checkpoint_ids` et `transform_run_ids` font au plus
200 caractères; celles de `required_capabilities`, `excluded_plugins` et de
chaque `desired_outputs.required_capabilities` font au plus 160 caractères.
Ces limites portent sur les chaînes, pas sur le nombre d'éléments. Les chaînes
vides ou les doublons restent refusés. Une valeur trop longue est rejetée sans
troncature, conformément aux plafonds `maxLength` du schéma de manifeste.
Dans le `cost_profile` d'un contrat, `external_cost_minor_units` peut être
absent quand le coût n'est pas estimé; une valeur `0` explicite signifie que
l'opération est évaluée comme gratuite.

Un fichier non reconnu peut être enregistré comme artefact opaque, par exemple
avec `kind=unknown`, `media_type=application/octet-stream`, son extension
observée, son `uri` et éventuellement son `sha256`. OWOW peut le préserver,
l'indexer comme opaque et le réexporter, mais ne prétend pas l'analyser ou le
convertir sans plugin capable.

## 3. Bidirectionnalité et inverse exact

Création et déconstruction sont des contrats distincts. Un ensemble d'opérations
peut rendre le graphe parcourable dans les deux sens, mais le moteur ne déduit
jamais un inverse en échangeant simplement entrées et sorties.

Le schéma place les champs sous `reversibility` : `reversible`,
`inverse_contract_id`, `loss_profile` (`none`, `known_loss`, `lossy`, `unknown`),
`losses[]` et `notes`. Si `reversible=true`, le contrat doit nommer son
`inverse_contract_id` et déclarer `loss_profile=none`. Cela signifie que
l'opération inverse identifiée accepte les sorties produites et restitue,
pour toutes les entrées valides du contrat, l'intégralité des données,
structures, valeurs et précisions annoncées comme couvertes, sans approximation,
champ omis ni perte inconnue. Les deux contrats doivent documenter cette
précondition de domaine et leur correspondance d'entrées/sorties.

Quand la revendication porte sur la restauration **octet pour octet** d'un
`Artifact` source, l'inverse doit aussi restituer le même `sha256`. Une
équivalence sémantique, une image visuellement semblable ou un rapport qui
renvoie au fichier source dans `provenance` ne suffisent pas à cette revendication.
Si l'inverse ne peut pas garantir les octets et le hash d'origine, il faut
déclarer `reversible=false` et choisir un `loss_profile` adapté; les pertes
connues sont listées dans `losses[]`. `unknown` s'emploie quand elles ne peuvent
pas être caractérisées. Le run peut détailler les pertes constatées dans
`loss_report`.

Cette règle est plus stricte que la simple possibilité de produire un artefact
approchant dans le sens retour. La provenance et les sidecars aident à reprendre
un projet, mais ils ne changent pas le statut de réversibilité du média dérivé.

## 4. Planification et plugins

Le planificateur part de `ProjectManifest.artifact_ids` et des artefacts
disponibles, puis tente d'atteindre les `desired_outputs` en respectant les
ports, `required_capabilities`, `excluded_plugins`, `requirements`, le
`resource_policy` et `cost_profile`. Pour chaque cible, il indique les
contrats choisis, leurs prérequis, le coût estimé, les pertes annoncées et les
capacités/plugins/dépendances manquants. Il ne lance pas silencieusement une
étape réseau, GPU ou payante.

`resource_policy.route_priorities` permet à l'appelant de définir une liste
ordonnée de métriques parmi `blockers`, `preservation`, `external_cost`,
`duration`, `peak_memory` et `steps`. Le classement est lexicographique : une
métrique suivante ne départage que les routes égales sur toutes les métriques
précédentes; aucune somme pondérée ou valeur monétaire synthétique n'est
calculée. Les valeurs sont minimisées dans l'ordre donné. La liste contient de
1 à 6 noms uniques et peut n'inclure qu'un sous-ensemble des métriques. Les
critères omis ne sont pas ajoutés implicitement. Seul le champ omis conserve
l'ordre de compatibilité `blockers`, `external_cost`, `duration`; une valeur
explicite `[]` ou `null` est invalide. La réponse de
planification expose
l'ordre effectivement utilisé sous `selection_priorities`; la politique
n'écrit `route_priorities` que lorsqu'elle remplace l'ordre par défaut.

Les métriques ont les définitions suivantes :

- `blockers` compte les blocages déclarés sur la route.
- `preservation` compare un tuple ordonné : nombre d'étapes non réversibles,
  rang de perte le plus grave, somme des rangs de perte, puis nombre de pertes
  déclarées. Les rangs sont `none=0`, `known_loss=1`, `lossy=2` et `unknown=3`.
  Cela trie les déclarations existantes sans changer le contrat de pertes ni
  garantir une réversibilité réelle.
- `external_cost` compare les montants externes déclarés quand ils sont
  comparables dans la devise de la politique. Les montants connus et
  comparables précèdent les absents ou incomparables; aucune estimation n'est
  inventée pour les départager.
- `duration` minimise d'abord le nombre d'étapes sans `estimated_seconds`, puis
  la somme des seules durées connues. Une route entièrement estimée précède une
  route incomplète; les inconnues ne sont jamais remplacées par zéro. À nombre
  égal d'étapes inconnues, les estimations connues départagent les routes. Un
  `None` du `CostProfile` est omis lors de la sérialisation JSON; un champ
  `estimated_seconds` absent signifie donc « inconnu », jamais zéro.
- `peak_memory` prend le maximum, sur les étapes, de
  `max(requirements.minimum_memory_mb, cost_profile.peak_memory_mb)`; la
  mémoire des étapes n'est pas additionnée. Une étape sans
  `cost_profile.peak_memory_mb` est inconnue même si
  `requirements.minimum_memory_mb` est renseigné. La métrique minimise d'abord
  le nombre d'étapes inconnues, puis compare le maximum des valeurs calculables
  pour les étapes qui ont une mémoire de pointe déclarée. Une route pleinement
  documentée précède une route incomplète. Un `None` du `CostProfile` est omis
  lors de la sérialisation JSON; un champ `peak_memory_mb` absent signifie
  « inconnu », jamais zéro. Si toutes les routes ont des estimations
  inconnues, leur ordre ne donne pas une estimation fiable de durée ou de
  mémoire.

Ces règles de valeurs inconnues s'appliquent seulement lorsqu'une priorité
`duration` ou `peak_memory` est sélectionnée. Elles sont utilisées pour classer
les routes normales comme les candidats bloqués, sans transformer ni masquer
leurs estimations inconnues ni leurs champs absents.
- `steps` compare le nombre d'étapes.

Après les priorités demandées, une clé stable basée sur l'ordre des étapes, les
identités et versions des contrats/plugins et les IDs d'entrées appariées
départage les égalités, sans dépendre de l'ordre d'enregistrement des contrats.
Une politique peut donc choisir explicitement `preservation` avant le coût ou
la durée en listant ces critères dans l'ordre souhaité. Les blockers restent
présents dans le résultat; une préférence ne lève jamais un contrôle de
ressource, de capacité ou de permission.

Le besoin de rendre le choix du poids explicite s'inspire conceptuellement de
NetworkX, dont les algorithmes de chemin acceptent une fonction ou un attribut
de poids fourni par l'appelant ([documentation des plus courts chemins](https://networkx.org/documentation/stable/reference/algorithms/shortest_paths.html)).
OWOW utilise ici des priorités lexicographiques déterministes; il ne reprend
ni code, ni dépendance de NetworkX, distribué sous licence BSD 3 clauses
([documentation NetworkX](https://networkx.org/documentation/stable/)).

Les contrats du catalogue peuvent contenir des cycles; un plan sélectionné est
un sous-graphe acyclique. Le moteur ne sélectionne que les opérations pour
lesquelles tous les ports requis sont satisfaisables. Si aucune chaîne ne
rejoint une cible, il la marque `blocked` avec un motif explicite au lieu de
simuler une capacité absente.

Un plugin déclare ses formats lus/écrits dans `inputs`/`outputs`, ses
`capabilities`, son `plugin` et ses `requirements`. La découverte peut lire ses
métadonnées sans charger ses dépendances optionnelles; l'implémentation ne se
charge qu'après sélection explicite. Les backends CPU, distants ou assistés par
IA peuvent respecter le même contrat, mais aucun modèle, runtime GPU, VastAI,
réseau ou poids n'est requis par le noyau ni activé par ce projet pendant son
développement.

## 5. Parcours illustratifs

Ces parcours décrivent des contrats possibles, pas des plugins installés ni des
exécutions réalisées.

### 5.1 Brief texte vers vidéo puis texte

**Création :** `brief.md` (`kind=text.document`,
`media_type=text/markdown`, `format=md`) → contrat `analyze` → `brief.json` →
contrat `synthesize` → `storyboard.json` → contrat `synthesize` avec plan de
plans et assets disponibles → contrat `package`/rendu → `video.mp4`.
L'assemblage déterministe peut animer des SVG, images, titres et transitions
si un renderer CPU est fourni. Le brief seul ne suffit pas à inventer des
images photoréalistes, des voix ou une musique; les ports requis signalent ces
assets ou capacités manquants.

**Déconstruction :** `video.mp4` → contrat `analyze` → timeline, images clés,
piste audio et métadonnées → contrat `package` → `video_report.md`. Durée,
timestamps, frames extraites et format audio sont mesurables. Résumé de scènes
et transcription exigent un contrat adapté; aucun résumé n'est inféré par le
noyau.

Le chemin retour vers le brief original passe par son `artifact_id` et son
`sha256` dans la provenance du projet. `video_report.md` seul ne permet pas de
retrouver ce texte. Refaire une vidéo à partir du storyboard est une nouvelle
synthèse; elle n'est identique que si le contrat garantit son déterminisme,
que les mêmes assets et paramètres subsistent, et que son hash correspond.

### 5.2 Scène 3D vers vidéo vers texte puis retour

**Création :** `scene.glb` → contrat `analyze` → `scene_ir.json` (géométrie,
caméras, matériaux et métadonnées accessibles) → contrat `synthesize` →
`shot_plan.json` → renderer 3D déclaré → `preview.mp4`. Ce renderer peut être
un plugin local optionnel; la cible est `blocked` si le plugin ou une caméra
requise manque.

**Déconstruction :** `preview.mp4` → contrat `analyze` → timestamps et frames
échantillonnées → contrat `package` → `scene_report.md`. Le rapport peut
référencer les métadonnées connues via les runs de rendu. Une vidéo seule ne
révèle pas la topologie cachée, les matériaux non visibles ou la caméra
originale.

**Retour :** des champs structurés du rapport peuvent guider un nouveau
`shot_plan.json`, mais ne reconstruisent pas automatiquement le `scene.glb`.
Le retour exact vers la source utilise l'artefact original référencé par
`provenance.source_artifact_ids`; une reconstruction depuis les frames est une
transformation distincte, approximative et déclarée non réversible. L'analyse
du projet peut ensuite suivre les runs et hashes pour produire un rapport
texte plutôt qu'inférer des propriétés invisibles.

## 6. Sobriété et garde-fous

Le noyau se limite à lire les schémas, cataloguer les contrats, valider les
manifestes, hacher les fichiers en flux et planifier. Il ne charge pas de
bibliothèque média ou pile GPU par défaut. Les entrées binaires sont des
données, pas des instructions. Une opération qui dépasse `max_memory_mb`,
requiert un accès refusé ou demanderait l'écriture sur un artefact humain
verrouillé doit être déclarée `blocked` avant toute future exécution.
