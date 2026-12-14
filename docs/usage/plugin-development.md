# Développer un adaptateur OWOW

Un adaptateur déclare ce qu'il peut réellement analyser, synthétiser, convertir
ou empaqueter. Le registre de contrats est séparé du code d'exécution :
découvrir ou inspecter un manifeste ne charge jamais son entrypoint.

Le packaging J6 déclare la distribution `owow-content-framework` version
`0.1.0`, Python `>=3.10`, sans dépendance d'exécution, et le script `owow`.
Le build utilise le prérequis fixé `setuptools==75.8.0`. L'installation n'a
pas été exécutée pendant le développement. Les schémas JSON canoniques sont
embarqués comme ressources package sous `owow/schemas/`; il n'y a pas de copie
parallèle à la racine du checkout.

Depuis la racine du checkout, configure l'import dans un shell POSIX :

```sh
export PYTHONPATH=src${PYTHONPATH:+:$PYTHONPATH}
```

Le mode checkout utilise `PYTHONPATH=src`; le mode installé est décrit dans
[Installation et premier projet](installation.md). Ces instructions sont
documentaires et n'affirment pas qu'un package a été construit ou installé.

## Manifeste et contrat

Chaque adaptateur déclare un `adapter_id`, une version, un entrypoint
`module:attribute`, des formats, capacités, opérations et dépendances. Une
opération est un contrat autonome qui décrit notamment :

- sa direction (`analyze`, `synthesize`, `convert` ou `package`),
  `contract_id` et version;
- les ports, formats, types et cardinalités d'artefacts lus et produits;
- les capacités, prérequis, besoins réseau/GPU, estimation de ressources et
  coût externe;
- le déterminisme, les effets de bord, les pertes et une relation inverse
  explicitement déclarée, le cas échéant;
- les dépendances facultatives, les modes de lecture et les plafonds de bytes.

### Accès réseau et GPU optionnels

`Requirements.network` et `Requirements.gpu` acceptent `not_required`,
`optional` ou `required`. La valeur `optional` signifie que l'opération peut
utiliser cette ressource; elle ne contourne pas la `ResourcePolicy` du projet.
Le constructeur direct et `Requirements.from_dict` appliquent le même
validateur d'énumération : seules ces trois chaînes exactes sont valides.
L'omission conserve le défaut `not_required`; `null`, les autres types et les
valeurs inconnues sont rejetés. `TransformRegistry` réutilise cette règle.
Si `allow_network=false` ou `allow_gpu=false`, le planificateur bloque les
accès déclarés `optional` comme `required`, respectivement avec les blockers
`network_not_allowed` et `gpu_not_allowed`. Le runtime utilise les mêmes codes
et refuse l'accès interdit. `not_required` ne demande pas cet accès et reste
inchangé. Pour `gpu=required`, le planificateur exige aussi une capacité
explicitement déclarée `gpu` ou préfixée par `gpu.`; à défaut, le plan porte le
blocker `gpu_unavailable`, comme au runtime. Ce contrôle vérifie la déclaration
de capacité, pas la présence réelle d'un GPU. Il s'applique à `required` :
quand `gpu=optional` et que la policy autorise l'accès, ce champ n'ajoute pas
`gpu_unavailable` à lui seul parce que la capacité GPU manque; les capacités
explicitement requises restent contrôlées séparément. `gpu=optional` reste
bloqué si `allow_gpu=false`. L'opérateur voit
ainsi la raison du refus dans le plan; OWOW ne lève pas la policy et ne rabat
pas silencieusement `optional` sur `not_required`.

### Nombres de ressources et de coût

Le parsing applique des types et minima précis aux quatre estimations
numériques. `Requirements.minimum_memory_mb` accepte `type(value) is int` avec
une valeur d'au moins 128, ou `type(value) is float` si le flottant est fini,
intégral et au moins égal à 128. `CostProfile.estimated_seconds` accepte
`type(value) is int` ou `type(value) is float` fini, avec une valeur supérieure
ou égale à zéro. `CostProfile.peak_memory_mb` et
`external_cost_minor_units` acceptent `type(value) is int` non négatif ou
`type(value) is float` fini, intégral et non négatif. Dans ces trois champs de
type entier, les flottants intégraux sont normalisés en entiers après
validation; les booléens et les fractions sont refusés. Ainsi `128.0` convient
pour `minimum_memory_mb` et `0.0` pour les champs entiers non négatifs; `128.5`
et `true` sont refusés. Un champ omis conserve `None`; un `null` explicite, un
type incompatible ou une valeur sous le minimum est rejeté.

Une valeur négative de `external_cost_minor_units` réduirait le coût annoncé
d'un chemin et pourrait dissimuler un dépassement du plafond. Ces contrôles ne
changent ni les schémas ni la formule du planificateur. Le futur essai média
reste soumis au budget cumulatif strict de **5,00 USD** tout compris.

Les mêmes validations s'appliquent lorsque le code construit directement un
`Requirements` ou un `CostProfile`, y compris si un `TransformContract` déjà
construit est remis à `TransformRegistry.register`. Dans ces constructeurs
Python, `None` reste accepté pour les champs numériques optionnels et signifie
qu'ils sont absents. Pour un mapping, seule l'omission signifie absence; un
`null` explicite reste invalide. Les flottants finis à valeur entière gardent
la normalisation en `int` sur les trois champs integer.

### Champs textuels de `CostProfile`

`CostProfile.currency` et `estimate_basis` sont facultatifs. `currency` doit
être une chaîne Python exacte de trois lettres majuscules ASCII, conforme au
motif `[A-Z]{3}`. `estimate_basis` doit être une chaîne Python exacte d'au plus
1 000 caractères; la chaîne vide est permise. En construction directe,
`currency=None` et `estimate_basis=None` signifient absence. Dans un mapping,
l'omission de chaque champ signifie aussi absence, mais un `null` explicite
est rejeté. `CostProfile.to_dict` préserve `estimate_basis=""`; aucune des
validations numériques décrites plus haut n'est modifiée.

### Timeout déclaré du profil d'exécution

`ExecutionProfile.timeout_seconds` est facultatif : le mapping peut omettre le
champ pour conserver `None`, mais un `null` explicite est invalide. La
construction directe peut utiliser `None`; toute valeur renseignée doit être
un entier JSON mathématique d'au moins 1. Sont acceptés un `int` Python exact
ou un `float` exact fini à valeur intégrale, normalisé en `int`. Booléens,
chaînes, fractions, nombres non finis et valeurs inférieures à 1 sont rejetés.

Cette valeur est une déclaration reportée dans les diagnostics; elle ne
garantit pas un timeout dur du runtime in-process. J95 ne modifie ni le schéma,
ni le planner, ni la sémantique d'exécution.

### Politique de sortie du profil d'exécution

`ExecutionProfile.output_policy` est requis et accepte exactement l'une des
deux chaînes `new_artifact` ou `new_version`. L'omission, `null` explicite,
toute autre chaîne ou toute valeur d'un autre type est refusée par
`ExecutionProfile.from_dict` et par la construction directe. Il n'y a pas de
valeur par défaut pour ce champ. `TransformRegistry` partage la même règle et
convertit son refus en `RegistryError`; les valeurs par défaut et la
sémantique existantes du profil ne changent pas.

### Tableaux de chaînes dans les mappings

Les désérialiseurs n'interprètent pas une valeur scalaire comme un tableau :
les champs de chaînes en liste acceptent uniquement une `list` ou un `tuple`
dont chaque élément est un `str` exact. Une chaîne seule, `null`, une autre
forme de séquence ou un élément non textuel (`false`, `0`, etc.) est rejeté;
aucun `str(item)` n'est appliqué. Les mappings ne peuvent donc pas transformer
une valeur booléenne ou numérique en capacité, type ou identifiant textuel.
L'API Python peut toujours fournir ces tableaux sous forme de listes ou tuples
de chaînes.

Les champs requis restent requis : `Provenance.source_artifact_ids`,
`ArtifactPort.kinds` et `TransformContract.capabilities` n'obtiennent pas de
défaut vide en cas d'omission. Pour les champs facultatifs, l'omission seule
conserve la liste vide existante : `ArtifactPort.media_types` et `formats`,
`Requirements.capabilities` et `notes`, `Reversibility.losses`, et
`PluginDescriptor.capabilities` (champ interne sans schéma propre). Un `null`
explicite est invalide pour ces champs aussi. Les exigences de cardinalité,
d'unicité et de contenu restent celles des schémas et validations métier déjà
en place; ce contrôle n'ajoute pas de nouvelles limites.

### Capacités de `Requirements`

`Requirements.capabilities` est un tableau facultatif de chaînes exactes de 1
à 160 caractères, sans doublon. Une liste ou un tuple Python est accepté en
construction directe et normalisé en tuple; l'ordre fourni est conservé. Le
défaut `()` de `Requirements()` et un tableau vide représentent l'absence de
capacité requise; passer `None` explicitement au constructeur est invalide.
Dans un mapping, l'omission est valide, mais `null` explicite reste invalide,
de même que les éléments qui ne sont pas des chaînes, les chaînes vides,
celles de plus de 160 caractères et les doublons. `Requirements.to_dict` émet
`capabilities` même lorsque le tableau est vide. Ces règles concernent
uniquement `Requirements.capabilities`; elles ne changent pas
`TransformContract.capabilities` ni les autres champs de `Requirements`.
`Requirements.packages` est décrit séparément ci-dessous.

### Notes de `Requirements`

`Requirements.notes` est facultatif. En construction directe comme dans
`Requirements.from_dict`, il accepte une liste ou un tuple de chaînes Python
exactes d'au plus 1 000 caractères. La chaîne vide, le tableau vide, les
doublons et l'ordre fourni sont permis; la valeur est normalisée en tuple.
L'omission conserve le tuple vide. `None`, un autre type de conteneur, un
membre non textuel ou une chaîne de plus de 1 000 caractères est rejeté.
`Requirements.to_dict` continue d'omettre `notes` quand le tuple est vide.
Cette règle ne modifie aucun autre champ de `Requirements`, ni
`PluginRequirement.purpose`.

### Paquets de `Requirements`

`Requirements.packages` est facultatif. En construction directe, seuls une
liste ou un tuple d'instances exactes de `PluginRequirement` sont acceptés; la
valeur est normalisée en tuple, sans modifier l'ordre ni supprimer les
doublons. L'omission ou une liste vide représente une valeur vide valide;
`None`, un autre type de conteneur ou un membre qui n'est pas un
`PluginRequirement` exact est rejeté.

Dans `Requirements.from_dict`, l'omission et une liste ou un tuple vide sont
également valides. Une liste ou un tuple est accepté; `null`, une chaîne, un
mapping/dict utilisé comme conteneur et tout autre type de conteneur sont
rejetés. Chaque élément doit être un mapping valide et passe par
`PluginRequirement.from_dict`. Le schéma n'impose ni nombre minimal, ni
unicité : les doublons et l'ordre du tableau sont permis. `Requirements.to_dict`
émet toujours `packages`, y compris quand il est vide. Ces règles de conteneur
et de membres ne modifient pas les contraintes propres à `PluginRequirement`.

### Capacités du contrat de transformation

`TransformContract.capabilities` est requis et doit contenir au moins une
chaîne Python exacte de 1 à 160 caractères; les chaînes doivent être uniques.
En construction directe, une liste ou un tuple est accepté, l'ordre fourni
est conservé et la valeur est normalisée en tuple. `from_dict` applique les
mêmes règles : l'omission, `null`, les autres types, une chaîne vide, une
chaîne trop longue ou un doublon sont rejetés. `TransformContract.to_dict`
émet ce champ comme liste non vide. Cette règle concerne le champ de premier
niveau `TransformContract.capabilities`; `Requirements.capabilities` reste le
champ facultatif distinct décrit ci-dessus et aligné en J114.

### Identifiant, listes et rôle d'`ArtifactPort`

Le parsing et la construction directe appliquent les contraintes suivantes
aux champs d'`ArtifactPort` :

| Champ | Contrainte | Omission dans un mapping | `null` explicite dans un mapping |
| --- | --- | --- | --- |
| `port_id` | Chaîne exacte requise de 1 à 120 caractères. | Invalide. | Invalide. |
| `kinds` | Liste/tuple requis, non vide; chaînes exactes de 1 à 160 caractères, sans doublon. | Invalide. | Invalide. |
| `media_types` | Liste/tuple facultatif; chaînes exactes de 1 à 200 caractères, sans doublon. Une liste vide est permise. | Valeur vide. | Invalide. |
| `formats` | Liste/tuple facultatif; chaînes exactes de 1 à 80 caractères, sans doublon. Une liste vide est permise. | Valeur vide. | Invalide. |
| `role` | Chaîne exacte facultative de 0 à 200 caractères; la chaîne vide est permise. | `None`. | Invalide. |

Les chaînes `port_id`, `kinds`, `media_types`, `formats` et `role` sont
validées directement sans conversion. `kinds` reste obligatoire aussi en
construction directe. Les trois champs de tableau n'acceptent que des listes
ou tuples contenant des chaînes exactes; leurs bornes et leur unicité sont
vérifiées dans les deux modes. `role=None` en construction directe représente
l'absence; une chaîne vide fournie est conservée. Dans `ArtifactPort.to_dict`,
`kinds` est toujours présent; les listes vides de `media_types` et `formats`
sont omises, tout en restant sémantiquement vides, et `role` est émis dès
qu'il n'est pas `None`, y compris lorsqu'il vaut `""`. Les règles distinctes
de cardinalité et de `optional` restent décrites ci-dessous.

### Cardinalités des ports

`ArtifactPort.min_artifacts` est un entier mathématique d'au moins 1. Dans un
mapping, son omission conserve le défaut `1`, mais un `null` explicite est
refusé. `max_artifacts` est facultatif : une clé absente ou `null` donne
`None`; une valeur fournie doit être un entier mathématique d'au moins 1 et
être supérieure ou égale à `min_artifacts`.

Les parseurs acceptent pour les deux champs un `int` Python exact ou un `float`
exact fini dont la valeur est entière; booléens et fractions sont refusés, et
les flottants intégraux sont normalisés en `int`. Les constructions directes
d'`ArtifactPort` appliquent les mêmes bornes : `min_artifacts=None` est
invalide, `max_artifacts=None` est permis. Aucun changement de schéma ni de
calcul du planificateur n'est introduit.

### Listes de ports du contrat

`TransformContract.inputs` et `outputs` sont tous deux requis et non vides.
En construction directe, chacun accepte une liste ou un tuple d'instances
exactes d'`ArtifactPort`; l'ordre fourni est conservé et la valeur est
normalisée en tuple. Pour `from_dict`, chacun accepte une liste ou un tuple
non vide de mappings, chaque élément étant décodé par
`ArtifactPort.from_dict`. L'omission ou `null`, une collection vide, un autre
type de conteneur ou un membre qui n'est pas une `ArtifactPort` exacte (ou un
mapping en parsing) est rejeté. Les mêmes règles valent pour `inputs` et
`outputs`. Aucun contrôle d'unicité des ports n'est ajouté; les contraintes
propres aux champs d'`ArtifactPort` restent inchangées. Le registre conserve
son refus existant des contrats sans entrée ou sortie.

### Chaînes scalaires dans les mappings

Les champs scalaires convertis auparavant en texte exigent maintenant une
chaîne Python exacte. Un booléen (`false`/`true`), un nombre ou `null` est
refusé au lieu d'être converti par `str(value)`. Une chaîne acceptée reste
inchangée : elle n'est ni tronquée, ni nettoyée, ni normalisée. La règle
couvre les champs de `Artifact`, `Provenance.origin`, `PluginRef`,
`ArtifactPort.port_id`, `PluginRequirement.name`,
`PluginRequirement.version_constraint` et `PluginRequirement.purpose`,
`Requirements.network` et `gpu`, `Reversibility.loss_profile`,
`ExecutionProfile.output_policy`, les identifiants, versions et direction de
`TransformContract`, ainsi que les identifiants et versions de
`PluginDescriptor`.

La présence requise et les défauts existants restent inchangés; les défauts
ne s'appliquent qu'en cas d'absence : `Provenance.origin` garde `unknown`, et
`Requirements.network`/`gpu` gardent `not_required`. Les champs de
`PluginRequirement` ont en plus leurs bornes propres décrites ci-dessous.
Cette validation n'effectue aucune normalisation des valeurs.

### Référence de plugin `PluginRef`

`PluginRef` représente la référence fermée du schéma `plugin` d'un
`TransformContract`. Le constructeur direct et `PluginRef.from_dict` exigent
des chaînes Python exactes et appliquent ces bornes :

| Champ | Contrainte | Omission | `null` explicite dans un mapping |
| --- | --- | --- | --- |
| `plugin_id` | Chaîne exacte requise de 1 à 160 caractères. | Invalide. | Invalide. |
| `version` | Chaîne exacte requise de 1 à 80 caractères, sans motif de version. | Invalide. | Invalide. |
| `entrypoint` | Chaîne exacte facultative de 1 à 300 caractères. | `None`. | Invalide. |

En construction directe, `entrypoint=None` représente son omission. Dans un
mapping, une clé `entrypoint` omise donne aussi `None`, mais une clé présente
avec `null` est rejetée. Les chaînes vides sont invalides pour ces trois
champs. `PluginRef.to_dict` sérialise toujours `plugin_id` et `version`, et
n'émet `entrypoint` que si sa valeur n'est pas `None`. Aucun motif SemVer
n'existe pour `PluginRef.version` et aucune validation SemVer ne doit lui être
attribuée.

### Champs de dépendance `PluginRequirement`

Les définitions de dépendance sont identiques dans
`adapter-manifest.schema.json` (`dependency`) et
`transform-contract.schema.json` (`packageRequirement`). Le parseur et le
constructeur `PluginRequirement` appliquent les règles suivantes :

| Champ | Contrainte | Omission | `null` explicite dans un mapping |
| --- | --- | --- | --- |
| `name` | Chaîne exacte non vide, de 1 à 160 caractères; champ requis. | Invalide. | Invalide. |
| `version_constraint` | Chaîne exacte, au plus 200 caractères; la chaîne vide est permise. | Valeur absente (`None`). | Invalide. |
| `purpose` | Chaîne exacte, au plus 1 000 caractères; la chaîne vide est permise. | Valeur absente (`None`). | Invalide. |
| `optional` | Booléen exact; défaut `false`. | Prend `false`. | Invalide. |

`PluginRequirement.from_dict` et la construction directe appliquent le type et
les bornes indiqués. En construction directe, `version_constraint=None` et
`purpose=None` représentent l'absence; dans un mapping, une clé présente avec
`null` est invalide pour ces champs. `to_dict` omet les champs optionnels
absents, mais conserve les chaînes vides explicitement présentes. Le champ
`optional` accepte seulement un booléen exact et vaut `false` lorsqu'il est
omis.

`version_constraint` reste déclaratif : OWOW ne l'interprète pas et ne vérifie
pas la compatibilité avec une version de paquet installée. Sa présence ne
résout ni n'installe une dépendance.

### Champs et cohérence de `Reversibility`

Le parsing de `Reversibility`, sa construction directe et la validation du
registre appliquent les types, bornes et relations entre champs du schéma :

| Champ | Contrainte | Omission dans un mapping | `null` explicite dans un mapping |
| --- | --- | --- | --- |
| `reversible` | Booléen exact requis. | Invalide. | Invalide. |
| `loss_profile` | Chaîne exacte requise parmi `none`, `known_loss`, `lossy`, `unknown`. | Invalide. | Invalide. |
| `inverse_contract_id` | Chaîne exacte facultative de 1 à 200 caractères. | `None`. | Invalide. |
| `losses` | Tableau facultatif de chaînes exactes de 1 à 300 caractères; les répétitions sont permises. | Tableau vide. | Invalide. |
| `notes` | Chaîne exacte facultative de 0 à 2 000 caractères; la chaîne vide est permise. | `None`. | Invalide. |

En construction directe, `inverse_contract_id=None` et `notes=None`
représentent l'absence; `losses` accepte une liste ou un tuple et est
normalisé en tuple. Dans un mapping, les champs omis gardent les valeurs
absentes ou vides indiquées ci-dessus, tandis que leurs `null` explicites sont
refusés. Quatre règles relient les champs :

1. Si `reversible=true`, `inverse_contract_id` doit être présent et
   `loss_profile` doit valoir `none`.
2. Si `reversible=false`, `loss_profile` doit être `known_loss`, `lossy` ou
   `unknown`. Un `inverse_contract_id` peut aussi être fourni dans ce cas.
3. Si `loss_profile` vaut `known_loss` ou `lossy`, `losses` doit contenir au
   moins un élément.
4. Si `loss_profile=none`, `losses` doit être vide.

Le schéma ne déclare pas `uniqueItems` pour `losses`, et les doublons restent
donc permis. `Reversibility.to_dict` omet `losses` lorsqu'il est vide sans
changer son sens vide, mais conserve `notes=""` lorsqu'une chaîne vide a été
fournie.

### Objets dans les mappings

Quand un parseur lit une propriété objet, il exige un `Mapping` dont toutes les
clés ont le type `str` exact. Une valeur non objet, une clé non textuelle et
`null` explicite sont rejetés; ils ne sont pas remplacés par `{}`. Pour les
propriétés objet facultatives, seule l'absence garde le défaut vide ou
l'instance par défaut existante. Ainsi `Artifact.metadata` et
`Artifact.extensions`, `TransformContract.requirements`, `cost_profile` et
`extensions`, et `PluginDescriptor.metadata` conservent leurs défauts si la
clé manque. Une valeur fournie pour `requirements` ou `cost_profile` doit être
un mapping valide; `null` ne signifie pas « utiliser le défaut ». Les champs
requis, les objets valides, le stockage et les schémas restent inchangés.

En construction directe d'un `TransformContract`, les champs imbriqués
`plugin`, `reversibility`, `execution`, `requirements` et `cost_profile`
doivent déjà être des instances de `PluginRef`, `Reversibility`,
`ExecutionProfile`, `Requirements` et `CostProfile`, respectivement; leurs
sous-classes sont acceptées. `None`, un mapping ou une valeur qui n'est pas
une instance de type attendu est rejeté par `ValueError`;
aucune conversion automatique n'est appliquée au constructeur direct. Pour
partir de mappings, `TransformContract.from_dict` conserve ses parseurs
imbriqués (`PluginRef.from_dict`, `Reversibility.from_dict`,
`ExecutionProfile.from_dict`, `Requirements.from_dict` et
`CostProfile.from_dict`). Les fabriques par défaut `Requirements()` et
`CostProfile()` restent inchangées lorsque ces objets facultatifs sont omis.
Ces contrôles de types imbriqués ne modifient pas les règles des ports,
capacités ou extensions.

Les clés des mappings `Artifact` et `Provenance` sont fermées aux propriétés
déclarées par leur schéma : racine `Artifact` (`schema_version`, `artifact_id`,
`kind`, `media_type`, `format`, `uri`, `size_bytes`, `sha256`, `owner`,
`locked`, `overwrite_policy`, `created_at`, `metadata`, `provenance`,
`extensions`) et `Artifact.provenance` (`origin`, `source_artifact_ids`,
`transform_run_id`, `source_uri`, `imported_at`,
`content_hash_algorithm`). Toute clé supplémentaire à ces niveaux est rejetée.
Le contenu interne de `Artifact.metadata` demeure libre et peut contenir des
clés spécifiques au format. La fermeture des noms de clés reste une règle de
parsing; elle n'ajoute pas d'allowlist au constructeur direct.

`Artifact.owner` accepte exactement `human`, `framework`, `plugin` ou
`external`; `overwrite_policy` accepte exactement `never`, `new_artifact` ou
`new_version`. `Artifact.__post_init__` et `Artifact.from_dict` partagent ces
validations ainsi que la contrainte croisée : `owner=human` exige le booléen
`locked=true` et `overwrite_policy=never`. Les valeurs invalides lèvent
`ValueError`; ces champs ne sont ni convertis ni normalisés. Les garde-fous
propres au stockage restent inchangés.

### Champs textuels principaux d'`Artifact`

`Artifact.__post_init__` et `Artifact.from_dict` partagent la validation de
`schema_version`, `artifact_id`, `kind`, `media_type`, `format` et `uri`.
`schema_version` doit être égal à `SCHEMA_VERSION` (`1.0.0`); les cinq autres
valeurs doivent être des chaînes Python exactes : `artifact_id` de 1 à 200
caractères, `kind` de 1 à 160, `media_type` de 1 à 200, `format` de 1 à 80,
et `uri` non vide. Les valeurs invalides lèvent `ValueError`; aucune
coercition ou normalisation n'est effectuée.

J127 aligne aussi le type de `created_at` entre construction directe et
`from_dict` : les deux chemins partagent `_require_string`, et le parseur
transmet la valeur brute depuis la clé requise. Toute chaîne, y compris
`""`, est acceptée; un type différent lève `ValueError`, et une clé absente
conserve l'erreur d'indexation existante. Cela n'affirme pas le format
`date-time`. En JSON Schema 2020-12, `format` est par défaut une annotation,
sauf configuration explicite du vocabulaire d'assertion de format. Le format
`uri-reference` de `uri` n'est pas non plus affirmé. J123 ne validait pas les
champs imbriqués de `Provenance`; J124 les aligne maintenant selon les règles
ciblées ci-dessous, sans ajouter ces contrôles de format. À l'issue de J124,
le type de `Artifact.provenance` n'était pas encore vérifié; J125 ajoute la
règle directe décrite ci-dessous. Le schéma et le stockage restent inchangés.

### Champs de `Provenance`

`Provenance.__post_init__` et `Provenance.from_dict` partagent les mêmes
validations. Le schéma déclare `origin` et `source_artifact_ids` requis.
`origin` accepte exactement `imported`, `generated`, `derived` ou `unknown`;
son défaut direct et son omission dans `from_dict` gardent `unknown` par
compatibilité, même si le schéma le marque requis. `source_artifact_ids` reste
requis dans le mapping et accepte une liste ou un tuple de chaînes Python
exactes de 1 à 200 caractères, sans doublon. Une liste vide reste valide,
l'ordre fourni est conservé et la valeur est normalisée en tuple.

Les champs `transform_run_id`, `source_uri` et `imported_at` sont facultatifs.
Lorsqu'ils sont fournis, ils doivent être des chaînes exactes; le premier a de
1 à 200 caractères et les deux autres sont non vides. Aucun format
`uri-reference` ou `date-time` n'est évalué. `content_hash_algorithm` peut être
absent ou `None` dans la construction directe; toute valeur fournie doit être
exactement `sha256`. Dans un mapping, son omission donne `None`; un `null`
explicite est rejeté pour les quatre champs facultatifs de `Provenance`.
Les valeurs invalides lèvent `ValueError` sans coercition. En construction
directe, `Artifact.__post_init__` exige que `provenance` soit une instance de
`Provenance` (`isinstance`, donc sous-classes admises). Un mapping, `None` ou
un autre type déclenche `ValueError` avant l'utilisation de l'artefact; aucune
conversion implicite n'est effectuée. `Artifact.from_dict` continue d'appeler
`Provenance.from_dict` sans modification et `Artifact.to_dict` garde son
comportement existant. Le schéma et le stockage restent inchangés.

### Mappings `metadata` et `extensions` d'`Artifact`

`Artifact.__post_init__` et `Artifact.from_dict` partagent les helpers
`_mapping` et `_namespaced_extensions` pour ces deux champs. En construction
directe, comme au parsing, `metadata` doit être un `Mapping` avec des clés de
type `str` exact; son contenu interne reste libre avec
`additionalProperties: true` et n'est pas inspecté. `extensions` doit être un
`Mapping` dont les noms de namespace suivent le motif défini par le schéma;
chaque valeur doit être un `Mapping` à clés `str` exactes. Les helpers copient
et canonicalisent les mappings, puis `Artifact.__post_init__` les affecte avec
`object.__setattr__`. Les défauts vides restent valides; `None`, les mauvais
conteneurs, namespaces ou objets d'extension provoquent `ValueError`. Les
chemins valides de `from_dict` et la sérialisation de `to_dict` restent
inchangés. Aucun schéma, stockage ou dépendance n'a changé. Cette revue est
statique; readiness reste **NON ÉVALUÉE**, gate fermé, validation
comportementale **`DEFERRED_USER`**.

Les objets du contrat de transformation suivent la même frontière fermée,
conformément à `src/owow/schemas/transform-contract.schema.json`. La racine
accepte `schema_version`, `contract_id`, `version`, `plugin`, `direction`,
`description`, `inputs`, `outputs`, `capabilities`, `requirements`,
`cost_profile`, `reversibility`, `execution`, `parameter_schema_uri` et
`extensions`. Les sous-objets acceptent uniquement leurs propriétés déclarées :
`plugin` (`plugin_id`, `version`, `entrypoint`), chaque port (`port_id`, `role`,
`kinds`, `media_types`, `formats`, `min_artifacts`, `max_artifacts`,
`optional`), les prérequis (`capabilities`, `packages`, `network`, `gpu`,
`minimum_memory_mb`, `notes`), chaque dépendance (`name`,
`version_constraint`, `optional`, `purpose`), le coût (`estimated_seconds`,
`peak_memory_mb`, `external_cost_minor_units`, `currency`, `estimate_basis`),
la réversibilité (`reversible`, `inverse_contract_id`, `loss_profile`,
`losses`, `notes`) et l'exécution (`deterministic`, `output_policy`,
`side_effects`, `cacheable`, `timeout_seconds`). Une propriété inconnue à
l'un de ces niveaux est une erreur de parsing; l'omettre ne la transforme pas
en extension.

Les zones dynamiques gardent leur contrat propre, sans rendre les objets qui
les contiennent extensibles. `Artifact.extensions` et
`TransformContract.extensions` suivent les mêmes règles dans leurs schémas :
chaque clé de namespace doit correspondre au motif
`^[a-z][a-z0-9_-]*(\.[a-z][a-z0-9_-]*)+$`, et chaque valeur doit être un objet
à clés texte. Les parseurs `Artifact.from_dict` et
`TransformContract.from_dict` appliquent ces deux règles. Le contenu de ces
objets d'extension reste libre et n'est pas validé par un schéma propre à
l'extension. `Artifact.metadata` et `PluginDescriptor.metadata` demeurent
ouverts selon leur contrat propre : leurs parseurs exigent un mapping à clés
texte, sans filtrer les noms ni valider le contenu interne. Les constructeurs
directs de `PluginDescriptor` suivent désormais ces règles de type communes au
parseur; J128 précise ce contrat plus bas. Pour `Artifact`, J126 applique
maintenant les mêmes règles de conteneur et de clés au
constructeur direct. Pour `TransformContract`, le
constructeur direct partage désormais les règles de `_namespaced_extensions`
avec `from_dict` : il rejette `None`, les clés de namespace mal formées, les
valeurs non mapping et les clés internes non-string. Il copie et
canonicalise le mapping sans inspecter le contenu des objets d'extension; le
parseur reste inchangé. `TransformContract.to_dict` omet les extensions si le
mapping est vide. À l'issue de J119, la validation directe d'`Artifact` et de
ses mappings `metadata`/`extensions` était hors périmètre; J126 est décrit
ci-dessous.
La règle JSON Schema de référence est
[`additionalProperties`](https://json-schema.org/understanding-json-schema/reference/object)
; les parseurs OWOW doivent rester alignés avec les propriétés fermées, en
documentant les contraintes de schéma qui ne sont pas revérifiées par le
modèle.

Le mapping remis à `PluginDescriptor.from_dict` n'accepte que les clés de
premier niveau `plugin_id`, `version`, `capabilities`, `entrypoint`, `enabled`
et `metadata`. Toute autre clé est rejetée; les six noms proviennent de la
forme sérialisée par `PluginDescriptor.to_dict`, qui n'a pas de schéma JSON
dédié. `metadata` doit toujours être un mapping à clés texte lorsqu'il est
fourni, mais son contenu interne n'est pas filtré. J128 aligne la validation de
types des deux chemins : `plugin_id` et `version` exigent une chaîne Python
exacte, sans nouvelle borne de longueur; la chaîne vide reste permise. Les
`capabilities` acceptent uniquement une liste ou un tuple dont chaque élément
est une chaîne exacte. Elles sont canonicalisées en tuple, avec ordre et
doublons conservés; une collection vide reste valide et l'omission garde le
défaut existant. `entrypoint` peut être omis ou valoir `None`; sinon il exige
une chaîne exacte, y compris vide. `enabled` exige un booléen exact et garde
son défaut à l'omission. `metadata`, s'il est fourni, exige un `Mapping` aux
clés de type `str` exact; le helper `_mapping` copie/canonicalise le mapping
superficiellement, sans inspecter ses valeurs internes. L'omission conserve le défaut existant, tandis qu'un
`null` explicite est rejeté. `from_dict` transmet les valeurs brutes afin que
les contrôles du modèle soient partagés avec la construction directe; son
allowlist de champs reste inchangée. La sérialisation actuelle omet un
`entrypoint` vide. Aucun schéma dédié n'est créé.

### En-tête de `TransformContract`

Le parseur, le constructeur direct et `TransformRegistry` partagent les mêmes
contrôles pour l'en-tête défini par `transform-contract.schema.json` :

| Champ | Règle appliquée |
| --- | --- |
| `schema_version` | Chaîne exacte requise, égale à `1.0.0`. |
| `contract_id` | Chaîne exacte requise de 1 à 200 caractères. |
| `version` | Chaîne exacte requise conforme au motif JSON Schema. Le cœur contient trois groupes de chiffres séparés par des points; les zéros initiaux sont permis. Un seul suffixe facultatif `-` ou `+`, suivi d'au moins un caractère de `[0-9A-Za-z.-]`, est permis; les deux suffixes combinés ne le sont pas. |
| `direction` | Chaîne exacte requise, parmi `analyze`, `synthesize`, `convert` et `package`. |
| `description` | Chaîne exacte facultative de 10 000 caractères au plus; la chaîne vide est permise. |
| `parameter_schema_uri` | Chaîne exacte facultative; la chaîne vide est permise. Le schéma déclare `format: uri-reference`, mais ce format n'est pas évalué par le parseur. |

`from_dict` refuse l'omission ou `null` des champs requis. Pour
`description` et `parameter_schema_uri`, une clé omise donne `None` tandis
qu'une clé présente à `null` est rejetée; les constructeurs directs acceptent
`None` pour ces deux champs facultatifs. `to_dict` omet les valeurs absentes et
conserve les chaînes vides explicitement renseignées.

Le motif de `version` est également celui qu'utilise le registre pour trier les
versions. Il ne valide pas toute la sémantique de SemVer. Les contraintes
imbriquées du schéma (notamment ports, tableaux, unicité et types/null des
éléments) ne sont pas toutes réappliquées par le parseur; voir la revue J108
ci-dessous.

Le prochain essai média garde un plafond cumulatif strict de **5,00 USD** tout
compris, avec les dépenses antérieures, un devis de session et la réserve.

### Taille et hash d'un `Artifact`

`size_bytes` absent dans un mapping devient `None`; un `null` explicite est
refusé. La valeur doit être un entier JSON mathématique non négatif : un `int`
Python exact ou un `float` exact fini et intégral est accepté, puis un float
intégral est normalisé en `int`. Les booléens, chaînes, fractions, nombres non
finis et valeurs négatives sont refusés. La construction directe d'un
`Artifact` peut utiliser `None`; toute valeur renseignée passe par la même
validation.

`sha256` absent devient aussi `None` et `null` explicite est rejeté dans un
mapping. Toute valeur renseignée doit être un `str` Python exact conforme à
`^[a-fA-F0-9]{64}$`. Les hash hexadécimaux majuscules sont valides et restent
inchangés. Le constructeur direct d'`Artifact` accepte `None` et applique la
même règle aux hashes présents. Le schéma et le stockage ne changent pas.

### Booléens stricts

Les champs booléens des schémas acceptent uniquement les booléens JSON `true` et
`false`. Les désérialiseurs ne les convertissent pas depuis des chaînes ou des
nombres : `"false"`, `"true"`, `0`, `1` et `null` sont des valeurs invalides,
pas des raccourcis. Les booléens Python fournis directement doivent eux aussi
être de type `bool`; aucune normalisation n'est appliquée.

Les valeurs par défaut existantes ne s'appliquent qu'en cas d'omission :
`ArtifactPort.optional`, `PluginRequirement.optional` et
`ExecutionProfile.cacheable` valent alors `false`, tandis que
`PluginDescriptor.enabled` vaut `true`. `Artifact.locked`,
`Reversibility.reversible`, `ExecutionProfile.deterministic` et
`ExecutionProfile.side_effects` sont requis; leur absence reste une erreur.
Fournir un booléen valide conserve le comportement de la valeur déclarée.

### Résolution des versions par défaut

Lorsque l'appelant omet `version`, `PluginRegistry`, `TransformRegistry` et
`AdapterRegistry` choisissent la version ayant la plus haute précédence
SemVer-like; l'ordre d'enregistrement n'influence pas le résultat. Cette règle
s'applique aussi à la résolution implicite d'un adaptateur. Le cœur
`major.minor.patch` est comparé numériquement (`1.10.0` est après `1.9.0`).
Une release est après ses préversions. Pour les préversions, les identifiants
séparés par des points suivent l'ordre SemVer : numérique avant non numérique,
comparaison numérique entre identifiants numériques, comparaison lexicale
entre textes, puis préversion la plus courte en cas de préfixe égal. Une
métadonnée de build commençant par `+` ne change pas la précédence. Si deux
versions ont la même précédence, les chaînes complètes sont comparées
lexicalement et la plus grande est retenue, y compris si elles diffèrent par
des métadonnées de build. La précédence utilise les composants SemVer-like
reconnus; le départage s'applique à la chaîne source exacte, sans normalisation.

Les schémas `transform-contract` et `adapter-manifest` acceptent les zéros en
tête dans le cœur et dans les identifiants numériques de préversion. Ces
composants sont comparés comme des nombres; si leur précédence est égale, le
départage lexical ci-dessus s'applique. Leur motif accepte un seul suffixe
optionnel commençant par `-` (préversion) ou `+` (build), pas la combinaison
`-préversion+build`. Il accepte aussi des formes permissives comme
`1.2.3-.`, `1.2.3-a..b` et `1.2.3+.`. Elles restent admises et sont classées
de manière déterministe, sans être déclarées conformes au SemVer strict; le
registre ne rejette pas une chaîne admise par le schéma.

Dans les trois registres, un appel avec `version` explicite reste une recherche
exacte de cette chaîne; il ne sélectionne pas une version voisine. `inverse_for`
résout de la même façon le contrat d'inversion nommé lorsque plusieurs versions
de ce contrat sont enregistrées.

N'annonce pas une capacité parce que l'extension d'un fichier est connue. Un
format sans opération active reste opaque. Un sondage de signature ou de
structure n'est pas un décodeur; il ne doit pas revendiquer des pixels, du son,
une géométrie calculée ou un rendu s'il ne les produit pas réellement.

## Adaptateur vidéo FFmpeg de référence

Le plugin facultatif de référence se trouve sous
`examples/plugins/ffmpeg_reference/`. Son manifeste est `adapter.json` et
l'entrypoint est `ffmpeg_reference.plugin:handlers`. Les deux contrats sont
`video.synthesize.png-sequence-to-mp4` (séquence d'images PNG vers une vidéo
MP4) et `video.analyze.metadata-and-frame` (vidéo MP4 vers métadonnées JSON et
image PNG échantillonnée). L'assemblage n'engendre aucune image; l'analyse
n'effectue ni OCR, ni transcription, ni compréhension sémantique. Les pertes
et limites déclarées dans le manifeste sont la source de vérité.

Le plugin dépend des exécutables système `ffmpeg` et `ffprobe`, pas de paquets
Python. OWOW ne les installe ni ne les télécharge. Leurs chemins sont résolus
par chaque handler au début de `run`, après le consentement plugin : la
synthèse requiert `ffmpeg`; l'analyse requiert `ffprobe` et `ffmpeg`. La
découverte, la planification, l'inspection et l'activation n'exécutent aucun
binaire. Si un exécutable requis manque, le handler échoue fermé avant tout
sous-processus; `RuntimeEngine` marque l'étape et le run en échec
(`handler_failed`). Un encodeur ou codec non pris en charge peut faire échouer
FFmpeg, sans présenter une sortie incomplète comme réussie.

Le contrat de synthèse prend 1–120 images sur le port `frames` et produit une
vidéo sur le port `video`, à 24 fps en MPEG-4 Part 2. Il borne chaque PNG à
32 Mio, les images cumulées à 128 Mio, les dimensions à 1920 × 1080, la vidéo
à 256 Mio et la durée à 5 secondes. Le contrat d'analyse lit le port `video`
(MP4) et produit le JSON `metadata` puis la frame PNG `sampled_frame`; il borne
l'entrée à 128 Mio, 300 secondes, 1920 × 1080 et 8 flux, le JSON à 1 Mio et la
frame à 16 Mio. Une deadline de 60 secondes est contrôlée entre les opérations
de lecture/écriture et les chunks, ainsi qu'autour des sous-processus; un
`ArtifactReader.read()` ou une écriture disque locale qui bloque ne peut pas
être interrompu par ce contrôle. Ce n'est pas une borne dure sur la durée
totale du handler. Le plugin utilise un thread.
Les estimations déclarées de mémoire sont 512 Mio minimum et 1024 Mio en
pointe; ce ne sont pas des plafonds RSS imposés. Le code doit passer les
arguments de sous-processus comme liste sans shell, lire/écrire par flux ou
fichiers bornés plutôt que tamponner un média complet en mémoire, et contrôler
la deadline entre ces opérations. Les limites de temps et de threads ne constituent
pas une isolation CPU/RSS ou une sandbox du décodeur. Aucun GPU, réseau ou
coût externe n'est requis. Le cache est désactivé, car l'environnement ne
fingerprint pas les exécutables système.

### Pont audiovisuel J13

Le même manifeste déclare deux opérations supplémentaires, sans changer les
contrats J9 : `video.synthesize.png-sequence-wav-to-mp4` muxe le port `frames`
avec un WAV PCM16 strict fourni sur `audio`; `audio.analyze.mp4-stream-to-pcm16-wav`
extrait un flux audio MP4 et produit un WAV PCM16. Le premier exige une égalité
exacte des durées entre `N` images à 24 fps et les frames audio (`pcm_frames *
24 == N * sample_rate`) avant tout sous-processus. Le second exige les
paramètres `audio_stream_index`, `sample_rate` et `channels`, sélectionne
l'index global explicitement et refuse une piste complète supérieure à 30 s.
Il n'y a pas de sélection implicite ni d'extraction partielle.

Le muxage vidéo MPEG-4 Part 2 et audio AAC est avec perte; l'extraction
rééchantillonne vers la cadence demandée et convertit en mono ou stéréo PCM16.
Elle ne restaure pas les octets compressés de la piste source. Les deux
opérations requièrent un consentement plugin et une approbation distincte par
opération; elles restent non cacheables parce que la version/configuration des
exécutables et codecs système n'est pas fingerprintée. Les plafonds détaillés,
la politique de refus, la licence FFmpeg et les validations différées sont
dans [le guide du pont audiovisuel](audiovisual-bridge.md).

### Fenêtres AAC ADTS vers WAV J135

`audio.analyze.aac-adts-window-to-pcm16-wav` prolonge le plugin FFmpeg
facultatif sans modifier J9, J12 ou l'extraction MP4 complète J13. Son port
`audio` accepte exactement un artefact `audio.recording` déclaré
`audio/aac` / `aac` au format AAC ADTS brut et produit exactement un WAV
PCM16 J12. Le handler confirme par ffprobe `format_name=aac`, le codec AAC et
l'unique flux audio d'index 0; M4A/MP4 n'est pas pris en charge, et
l'extension ou le MIME annoncé ne prouve pas le format.

Les paramètres requis sont `start_ms` (entier 0–300 000), `duration_ms`
(entier 1–30 000), `sample_rate` (8 000–48 000) et `channels` (1 ou 2).
Le flux source est borné à 128 Mio et 300 s; la fenêtre complète doit rester
dans la durée mesurée. Chaque sortie est limitée à 8 Mio et 5 760 000 octets
PCM. `start_ms * sample_rate` et `duration_ms * sample_rate` doivent être
divisibles par 1 000 : les bornes non alignées sont refusées sans arrondi ni
troncature. Une fenêtre hors durée ou une sortie incomplète échoue. Un appel
déclare une seule fenêtre; plusieurs étapes peuvent couvrir une piste longue
avec une sortie et une provenance séparées pour chaque fenêtre.

Comme les autres opérations FFmpeg, l'exécutable local n'est résolu qu'au
handler après consentement et approbation par opération; file/pipe seulement,
un thread, délai de 60 s et stockage temporaire ≤160 Mio. Aucun réseau, GPU,
modèle, installation automatique ni coût externe n'est requis. Le cache est
désactivé tant que les binaires système ne sont pas fingerprintés. Le
décodage, le rééchantillonnage, le changement de canaux et la quantification
PCM16 sont avec perte; aucun résultat d'analyse sémantique ou d'amélioration
audio n'est déclaré. Les détails et validations différées figurent dans
[le guide du pont audiovisuel](audiovisual-bridge.md).

### Pont de sous-titres WebVTT J14

Le manifeste du même plugin ajoute `video.synthesize.webvtt-to-mp4` (MP4 +
artefact WebVTT → MP4 avec piste texte `mov_text`) et
`video.analyze.mp4-subtitles-to-webvtt` (MP4 → `text.subtitle_track`,
`text/vtt`, format `webvtt`). Ces contrats déclarent `webvtt`, `text/vtt` et
le type d'artefact `text.subtitle_track` comme formats connus, non opaques; leur
traitement reste facultatif et dépend de l'activation du plugin et des codecs
installés. Le mux copie l'unique flux vidéo et tous les flux audio mappés
explicitement, rejette les sources avec plusieurs vidéos et
encode les cues dans une piste `mov_text`. L'extraction requiert
`subtitle_stream_index` global explicite (0–7) et un codec source `mov_text`.
Les flux non mappés ne sont pas préservés. MP4 est vérifié à partir des
métadonnées FFmpeg : `format_name` doit contenir le token `mp4`, un
`major_brand` doit être présent et reconnu par l'allowlist de marques MP4/ISO
BMFF; la marque QuickTime `qt` est refusée; le nom ou l'extension du fichier ne
suffit pas. Pour les deux
opérations, ffprobe doit fournir la durée finie, positive et ≤300 s du
conteneur et de son unique flux vidéo; les cues doivent tenir dans la plus
courte des deux durées et être triés, non chevauchants.

Le profil refuse les cues invalides, les pistes textuelles hors profil et les
flux bitmap/non pris en charge. Ces opérations ne font ni OCR, transcription,
résumé ou interprétation de prose. Elles nécessitent le consentement au plugin
et une approbation par opération; le cache demeure désactivé puisque les
exécutables et codecs système ne sont pas fingerprintés. Les plafonds, pertes,
références FFmpeg et validations `DEFERRED_USER` sont détaillés dans le
[guide du pont WebVTT/MP4](audiovisual-bridge.md).

## Entry point et consentement

L'entrypoint explicite `module:attribute` retourne le mapping exact
`{operation_id: callable}`. Chaque clé doit correspondre à une opération
déclarée; l'absence de handler interdit de présenter cette opération comme
exécutable. Le chargement est paresseux : `discover`, `preview`, `plan` et
`plugin inspect` lisent les métadonnées sans importer le plugin.

Avant `plugin activate` ou l'invocation par `run`, l'opérateur inspecte le
manifeste et donne un consentement explicite lié à son identité, sa version,
son entrypoint et ses dépendances. `AdapterRegistry.activation_fingerprint`
relève le SHA-256 du manifeste, le chemin et hash de l'entrypoint, les chemins
relatifs triés et hashes des fichiers source du package, son hash global, son
nombre de fichiers, sa taille totale et les versions résolues des dépendances.
Le digest de consentement est
`sha256_json({action: "activate_plugin", fingerprint_sha256})`.

Le fingerprint refuse les liens symboliques, les packages namespace, les
racines ambiguës ou échappées de répertoire, plus de 2048 fichiers réguliers
du package (`__pycache__` exclu), un fichier supérieur à 16 Mio ou une taille
source totale supérieure à 64 Mio. Si l'arbre ou une dépendance ne peut être
résolu, l'activation échoue fermé. Après l'import explicite,
OWOW vérifie à nouveau le fingerprint avant de lier le mapping du plugin. Un
changement de manifeste, code ou dépendance invalide le consentement et bloque
l'action jusqu'à une nouvelle décision. À chaque `run` qui invoque un plugin,
l'opérateur doit demander explicitement son activation avec le manifeste et le
digest associé. Chaque commande `python -m owow` est un processus neuf :
l'import/binding de `plugin activate` ne survit pas à cette commande et aucun
consentement plugin n'est persisté pour les appels suivants. Le gate
de consentement du plugin reste distinct du gate métier du plan
(`approval_digest`). Un accord métier ne charge pas de code.

Le plugin et ses dépendances Python, natives ou système s'exécutent dans le
processus courant. Une permission réseau ou un GPU n'est pas un confinement;
le fingerprint ne constitue pas une sandbox. Déclare les dépendances externes
comme facultatives quand elles le sont, charge-les uniquement après activation
explicite; l'inspection et l'activation n'installent ni ne téléchargent de
dépendances automatiquement. Ne mets aucun secret dans le manifeste, les
paramètres ou les rapports. La machine locale peut n'avoir que 8 Go de RAM :
les exigences mémoire/CPU doivent être prudentes et les budgets d'entrée,
sortie et nombre de flux doivent être finis. Une estimation de mémoire n'est
pas une limite d'exécution.

## Streaming et sorties

Un handler respecte la signature suivante :

```python
handler(
    inputs: Mapping[str, Sequence[ArtifactReader]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, AdapterOutput]
```

`inputs` associe chaque `port_id` aux lecteurs des artefacts planifiés, dans
l'ordre du plan. Les lecteurs exposent le contenu en flux; le handler ne doit
pas ouvrir lui-même les chemins du stockage. `context` contient exactement
`run_id`, `idempotency_key`, `plan_sha256`, `sequence`, `contract_id` et
`contract_version`. La clé d'idempotence est stable lors des reprises du même
travail; ne suppose pas de champs cachés ou supplémentaires. Une sortie est un
mapping `port_id → AdapterOutput | AdapterOutputBatch`. Chaque port doit renvoyer
exactement autant de flux que le plan prévoit d'artefacts; le planner courant
produit `min_artifacts` éléments par port, même si `max_artifacts` est supérieur.
`AdapterOutputBatch` est défini dans `owow.adapters.base` et contient un tuple
de flux indépendants, ordonnés comme les `PlannedArtifact`.

Une opération avec `side_effects=true` doit déclarer
`supports_idempotency_key=true`. Le handler transmet `context.idempotency_key`
aux services externes qui réalisent l'effet, et ne considère l'appel rejouable
que si le service respecte réellement cette clé. Si le résultat d'un effet est
incertain, le handler doit le résoudre avec cette clé ou exposer l'échec pour
une résolution opérateur; il ne doit ni répéter aveuglément l'effet, ni
affirmer qu'il n'a pas eu lieu. La clé fournit une identité de rejeu, pas une
sandbox ni une isolation du plugin.

Respecte `max_input_bytes_per_artifact`, `max_total_input_bytes_per_step`,
`max_output_bytes_per_artifact`, `max_total_output_bytes_per_step`,
`max_total_output_bytes_per_plan`, `max_output_chunk_bytes`,
`max_output_streams_per_step` et `max_output_chunks_per_step`. Le runtime
refuse les chunks, cardinalités ou budgets qui dépassent les limites. Il crée
des artefacts nouveaux et n'écrase pas une source humaine. Une panne de
publication peut toutefois laisser des résultats partiels non finaux liés à
un run récupérable; le rapport fournit les IDs et doit rester la source de
vérité.

## Réversibilité honnête

Ne déclare `reversible=true` que si un contrat inverse nommé restaure réellement
l'information prévue, avec une relation exacte et sans perte. Deux contrats de
directions opposées ne suffisent pas. Une transformation lossy doit nommer ses
pertes et ne pas annoncer un inverse exact. Aucune opération textuelle native
actuellement déclarée ne constitue un exemple vérifié de paire inverse exacte :
elles sont toutes marquées `known_loss` avec pertes. Les opérations
`csv.convert.to-json-records` et `csv.synthesize.from-json-records`, par
exemple, peuvent préserver certaines valeurs, mais les guillemets, fins de
ligne et graphies originales ne sont pas restitués.

## Reprise, cache et effets de bord

Une pause est une demande coopérative honorée à un point sûr entre étapes ou
checkpoints. Ne prétends pas interrompre un handler bloqué ou reprendre au
milieu d'un chunk, sauf si le contrat fournit un checkpoint partiel explicite.
Le runtime valide les hashes et versions d'un checkpoint avant reprise.

Un résultat de cache local n'est réutilisable que si les IDs et hashes des
entrées, provenance, paramètres, versions de contrat/plugin/adaptateur,
fingerprint du package et des dépendances et fingerprint complet de
l'environnement d'exécution requis concordent. Si une de ces données manque,
le résultat n'est pas éligible. Des IDs source différents ne partagent pas le
cache même si leurs hashes de contenu sont identiques. Les URI distantes sont
inéligibles par défaut, même avec une déclaration content-addressed; seule une future
intégration à un CAS vérifié pourrait faire exception. Le cache ne s'applique
pas aux contrats non déterministes, à effets de bord ou non purs et ne passe jamais outre un gate
humain, coût externe, réseau ou GPU. Un hit est retourné seulement si les
sorties persistées correspondent exactement au plan : ports, cardinalité,
ordre, type, média, format et provenance. Le rapport indique
`status=skipped_cache` et `cached_from_run_id`, distinctement d'une exécution.
Si un fingerprint de code/dépendance manque, le cache fait un miss. Si un
handler peut avoir un effet externe ou si son résultat est non déterministe,
fournis une identité d'exécution/idempotence stable et une façon de résoudre
un appel dont le résultat est incertain. Sans cette garantie, une reprise doit
bloquer au lieu de rejouer automatiquement.
