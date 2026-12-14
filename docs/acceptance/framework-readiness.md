# Grille de maturité avant l’essai média

Cette grille fixe les conditions permettant de passer du développement à la
phase de validation concrète prévue par le `CAHIER_DES_CHARGES.md`. Elle relie
chaque condition de fin à des preuves locales à examiner. La présence d’un
chemin de fichier indique une cible de revue, pas une preuve que la condition
est déjà satisfaite.

## États de validation

- **Revue statique** : lire les contrats, schémas, code et documentation
  correspondants, sans lancer le framework ni ses exemples.
- **PASS statique** : résultat limité aux éléments lus dans une revue datée et
  référencée. Il peut consigner une preuve documentaire partielle sans
  satisfaire une condition de maturité ni ouvrir le gate.
- **Non évalué** : aucune conclusion complète de maturité n’est enregistrée.
  Ce statut continue à qualifier les sept conditions ci-dessous tant que les
  preuves requises n’établissent pas leur satisfaction; une revue statique
  partielle peut être référencée séparément sans remplacer ce statut.
- **`DEFERRED_USER`** : tests, exécution de bout en bout, parcours UI et
  comportement réel restent réservés à la phase d’essai post-développement déjà
  prévue; installation, build et commandes OWOW non exécutés restent également
  différés. Ils ne sont pas évalués par cette grille.

Les jalons J131–J133 ajoutent des repères documentaires; J158 relie le
validateur local au parcours d'archive. Ces jalons ne démontrent ni la maturité
du framework ni le passage du gate. La culture et les benchmarks orientent les
décisions sans remplacer le `CAHIER_DES_CHARGES.md`; la documentation du
validateur local décrit sa portée sans constituer une preuve d’exécution.
La revue documentaire statique J163 des consignes d’installation est **PASS**
au 2026-12-14; elle confirme uniquement l’alignement des métadonnées et
instructions, et ne complète pas l’évaluation de maturité. Les sept conditions
de fin restent **Non évalué**, y compris les consignes d’installation. Le gate
demeure fermé; l’installation, le build et les commandes OWOW restent
**`DEFERRED_USER`**. Les états du développement doivent être relus dans la
`ROADMAP.md` actuelle au moment de décider du passage.

## Conditions de fin du cahier des charges

| Condition de fin | Preuves locales attendues pour la revue statique | État actuel | Validation comportementale |
| --- | --- | --- | --- |
| Noyau du framework | `src/owow/__init__.py`, `src/owow/operator/service.py`, `src/owow/storage/store.py`, `src/owow/runtime/engine.py`; vérifier les contrats centraux de projet, artefact et exécution bornée. | Non évalué | `DEFERRED_USER` |
| Contrats de plugins | `src/owow/adapters/base.py`, `src/owow/adapters/media/contracts.py`, `src/owow/schemas/adapter-manifest.schema.json`, `docs/usage/plugin-development.md`; vérifier capacités, formats, limites et dépendances optionnelles documentées. | Non évalué | `DEFERRED_USER` |
| Graphe de transformations bidirectionnel | `src/owow/graph/types.py`, `src/owow/graph/planner.py`, `src/owow/graph/registry.py`, `docs/architecture/content_graph_contract.md`, `docs/architecture/workflows_bidirectionnels.md`; vérifier les directions, prérequis, coûts, pertes et possibilités de composition. | Non évalué | `DEFERRED_USER` |
| Reprise et provenance | `src/owow/runtime/engine.py`, `src/owow/storage/store.py`, `src/owow/storage/hashing.py`, les schémas `project-manifest`, `artifact`, `transform-run` et `plan-pause-request`; vérifier historique, empreintes, checkpoints, cache déterministe lorsqu’il est possible et immutabilité des sources humaines. | Non évalué | `DEFERRED_USER` |
| Adaptateurs déterministes documentés | `src/owow/adapters/`, `examples/plugins/`, `docs/usage/adapters.md` et guides des adaptateurs; vérifier les formats pris en charge, les résultats déterministes annoncés, les pertes, limites et prérequis. | Non évalué | `DEFERRED_USER` |
| Interface utilisateur finale | Revue statique J165 : `docs/acceptance/milestone165.md` trace le parser/CLI, dispatch/service, formatteurs, guides et README; vérifie les parcours locaux et distants, arguments, sorties, erreurs, codes et séparation entre prévol et import local d’archive. | Maturité **Non évalué** | `DEFERRED_USER` |
| Consignes d’installation | Revue statique J163 datée du 2026-12-14 : comparer dans `pyproject.toml` le nom/version, Python, build backend/prérequis, dépendances noyau/extra, entrypoint et package data aux instructions de `docs/usage/installation.md`, aux renvois du `README.md` et aux références `remote-preflight` de `docs/usage/operator.md`/`README.md`. | Maturité **Non évalué**; revue documentaire statique **PASS** (2026-12-14; J163). | `DEFERRED_USER` |

### Revue statique J105 — contrats de plugins

La lecture de `docs/usage/plugin-development.md`, `docs/usage/adapters.md` et
`docs/architecture/content_graph_contract.md` confirme une documentation
substantielle des manifestes/contrats fermés, champs, opérations, ports,
capacités, directions, formats, limites et pertes. Elle décrit aussi la
découverte sans import, le consentement explicite et lié à une empreinte, puis
la revalidation au chargement. Aucun plugin n’a été chargé : un manifeste ou
contrat conforme ne prouve pas que l’implémentation chargée respecte le contrat
ni que son comportement est correct.

J106 a aligné le parsing et la construction de `PluginRequirement` sur ses
champs de schéma : `name` est une chaîne non vide de 1 à 160 caractères;
`version_constraint` est une chaîne optionnelle de 200 caractères au plus et
`purpose` une chaîne optionnelle de 1 000 caractères au plus; les deux peuvent
être vides. `optional` est un booléen strict par défaut `false`.
L’omission de `version_constraint` ou de `purpose` dans un mapping signifie que
le champ est absent (`None`); un `null` explicite dans un mapping est refusé.
L’omission de `optional` donne `false`, et `to_dict` sérialise toujours
`optional: false` dans ce cas. `to_dict` conserve également les chaînes vides
de `version_constraint` et `purpose` explicitement renseignées.
`version_constraint` reste déclaratif et n’est pas appliqué au
résultat de planification ni à la version des paquets installés.

Cette correction ne suffit pas à satisfaire la condition. La revue statique
du patch J107 confirme que le planificateur bloque les accès `network`/`gpu` à
la fois `optional` et `required` lorsque la policy les interdit; il expose les
blockers `network_not_allowed`/`gpu_not_allowed`, comme le runtime. Pour
`gpu=required`, il vérifie aussi la capacité déclarée `gpu` ou `gpu.*` et émet
`gpu_unavailable` si elle manque. Ce dernier contrôle s’applique uniquement à
`required`; quand la policy autorise `gpu=optional`, ce champ n’ajoute pas à lui
seul `gpu_unavailable` en l’absence de capacité GPU déclarée. Les capacités
explicitement requises restent contrôlées séparément. Ces contrôles statiques
ne sondent pas le matériel et aucun plan/run n’a été exécuté pour vérifier le
comportement.

J108 aligne statiquement le parsing, la construction directe et le
registre sur les contraintes de l’en-tête `TransformContract` :
`schema_version=1.0.0`, `contract_id` chaîne de 1 à 200 caractères, `version`
conforme au motif JSON Schema, `direction` dans l’enum prévu, et `description`
facultative de 10 000 caractères au plus. Les chaînes vides de `description`
et `parameter_schema_uri` restent acceptées; omission de ces champs dans un
mapping signifie `None`, tandis qu’un `null` explicite est rejeté. Le parseur
exige une chaîne pour `parameter_schema_uri` mais n’évalue pas son annotation
JSON Schema `format: uri-reference`. Le motif de version autorise les zéros
initiaux et un seul suffixe `-` ou `+` suivi de `[0-9A-Za-z.-]+`; la même regex
sert au tri du registre, sans revendiquer une validation SemVer complète.

Les écarts imbriqués restent ouverts : le parseur ne réapplique pas encore
l’ensemble des contraintes sur les ports, les tableaux, l’unicité, les
longueurs et les types/null à tous les niveaux. Le chargement des manifestes
n’effectue pas une validation complète par JSON Schema; les formats et
capacités racine d’un manifeste ne sont pas rattachés aux opérations. Les
contraintes de version de `PluginRequirement` restent déclaratives et non
appliquées. Ces limites empêchent toujours de satisfaire la condition.

J109 aligne statiquement la construction directe et le parsing de
`PluginRef` sur ses bornes : `plugin_id` est une chaîne exacte de 1 à 160
caractères, `version` une chaîne exacte de 1 à 80 caractères, et
`entrypoint` une chaîne exacte facultative de 1 à 300 caractères. À la
différence de `TransformContract.version`, `PluginRef.version` n'a aucun
motif de version ni validation SemVer. Pour `entrypoint`, l'omission dans un
mapping donne `None` et `null` explicite est rejeté; le constructeur direct
accepte `None` comme absence. `PluginRef.to_dict` émet les deux champs requis
et omet `entrypoint` seulement lorsque sa valeur est `None`. Les chaînes vides
sont invalides. Les écarts de validation imbriquée décrits ci-dessus restent
ouverts; cette correction ne satisfait donc pas la condition.

J110 aligne statiquement le parsing et la construction directe d'`ArtifactPort`
sur les bornes du schéma : `port_id` est une chaîne exacte de 1 à 120
caractères; `kinds` est requis, non vide, composé de chaînes de 1 à 160
caractères sans doublon; `media_types` accepte des chaînes de 1 à 200
caractères et `formats` de 1 à 80, avec unicité dans chaque tableau. Les deux
derniers tableaux peuvent être vides. `role` accepte une chaîne exacte de 0 à
200 caractères, donc la chaîne vide est permise. Les mappings rejettent les
`null` explicites pour ces champs; l'omission de `role` donne `None` et les
tableaux optionnels vides. `to_dict` conserve `role: ""`, omet les tableaux
optionnels vides tout en préservant leur sens vide, et émet toujours `kinds`.
Les sémantiques de cardinalité `min_artifacts`/`max_artifacts` et du booléen
`optional` restent distinctes et inchangées. Les autres écarts imbriqués
demeurent ouverts; la condition n'est pas satisfaite.

J111 aligne statiquement le parsing et la construction directe de
`Reversibility`, ainsi que sa validation par le registre, sur les types,
bornes et quatre règles croisées du schéma. `reversible` est un booléen exact
requis; `loss_profile` est requis et appartient à l'enum déclaré;
`inverse_contract_id` est une chaîne facultative de 1 à 200 caractères;
`losses` est un tableau facultatif de chaînes de 1 à 300 caractères, et
`notes` une chaîne facultative d'au plus 2 000 caractères. La chaîne vide de
`notes` est permise et conservée par `to_dict`; `losses` vide est omis à la
sérialisation tout en restant vide sémantiquement. Les doublons de `losses`
restent permis, car le schéma n'impose pas `uniqueItems`. Les mappings
rejettent les `null` explicites des champs optionnels; les constructeurs
directs appliquent aussi leurs contraintes. Ces corrections ciblées ne
ferment pas les autres écarts imbriqués et ne satisfont pas la condition.

J112 aligne statiquement `ExecutionProfile.from_dict`, la construction directe
et `TransformRegistry` sur le schéma pour `output_policy`, dont les seules
valeurs admises sont les chaînes exactes `new_artifact` et `new_version`.
Le champ reste requis : son omission ou un `null` explicite est rejeté, sans
nouvelle valeur par défaut. Le registre partage le contrôle et expose son
refus comme `RegistryError`; les valeurs par défaut existantes restent
inchangées. Les autres écarts imbriqués restent ouverts.

J113 aligne statiquement la construction directe et le parsing de
`CostProfile` pour ses champs textuels facultatifs. `currency` est une chaîne
exacte correspondant à trois majuscules ASCII (`[A-Z]{3}`); `estimate_basis`
est une chaîne exacte d'au plus 1 000 caractères, vide comprise. Les
constructeurs directs utilisent `None` pour l'absence; dans les mappings,
l'omission signifie aussi absence et `null` explicite est rejeté. `to_dict`
préserve `estimate_basis=""`. Les champs numériques et leurs règles restent
inchangés; les autres écarts imbriqués restent ouverts.

J114 aligne statiquement uniquement `Requirements.capabilities` sur la
contrainte du schéma : le tableau facultatif peut être vide; ses chaînes
exactes ont de 1 à 160 caractères et sont uniques. En construction directe,
une liste ou un tuple est normalisé en tuple sans changer l'ordre; passer
`None` explicitement est invalide, et seul le défaut `()` de `Requirements()`
représente une absence valide. L'omission est valide dans un mapping; un
`null` explicite, un élément non textuel, une chaîne vide, une chaîne trop
longue ou un doublon est rejeté. `to_dict` émet le tableau même lorsqu'il est
vide. `TransformContract.capabilities` et les autres champs de `Requirements`
(`notes`, `network`, `gpu`, `packages` et `minimum_memory_mb`) sont hors de ce
jalon et restent inchangés. Cette revue statique ne lève aucun autre écart
imbriqué.

J115 aligne statiquement `Requirements.network` et `Requirements.gpu` dans le
constructeur direct, `from_dict` et `TransformRegistry` sur le même enum exact :
`not_required`, `optional` ou `required`. L'omission garde le défaut
`not_required`; `null`, les types incorrects et les valeurs inconnues sont
rejetés. Les sémantiques planner/runtime de J107 (blockers de policy et
disponibilité GPU) restent inchangées; aucun comportement n'a été exécuté.

J116 aligne statiquement le champ de premier niveau requis
`TransformContract.capabilities` sur son schéma : une liste non vide de
chaînes exactes de 1 à 160 caractères, sans doublons. Construction directe et
`from_dict` conservent l'ordre et normalisent en tuple; l'omission, `null`, un
type incorrect, une chaîne vide ou trop longue, et un doublon sont rejetés.
`to_dict` émet une liste non vide. Ce champ reste distinct de
`Requirements.capabilities`, facultatif et inchangé depuis J114; aucun schéma
ou stockage n'a été modifié.

J117 aligne statiquement le conteneur `Requirements.packages` sans modifier
`PluginRequirement` : en construction directe, une liste ou un tuple ne
contenant que des instances exactes de `PluginRequirement` est normalisé en
tuple; omission, conteneur vide, doublons et ordre sont conservés comme
valides. `None`, un mauvais conteneur et un membre d'un autre type sont
rejetés. Dans `from_dict`, l'omission et une liste ou un tuple vide sont
valides; les listes et tuples sont acceptés, mais `null`, les chaînes,
mapping/dict et tout autre type de conteneur sont rejetés. Chaque élément doit
être un mapping et est parsé par `PluginRequirement.from_dict`. Le schéma
n'impose ni `minItems` ni
`uniqueItems`, et `to_dict` émet toujours `packages`, même vide. Cette revue
ne modifie ni les contraintes des éléments `PluginRequirement`, ni le schéma,
le stockage ou les dépendances.

J118 aligne statiquement `TransformContract.inputs` et `outputs`, tous deux
requis et non vides : construction directe accepte une liste ou un tuple
d'instances exactes d'`ArtifactPort`; `from_dict` accepte une liste ou un
tuple non vide de mappings, chaque élément passant par
`ArtifactPort.from_dict`. Omission, `null`, liste vide, mauvais conteneur ou
membre invalide sont rejetés; l'ordre est conservé et les champs sont
normalisés en tuples. Aucune unicité n'est ajoutée, les règles de port ne
changent pas et le refus non-vide existant du registre reste cohérent. Aucun
schéma ou stockage n'a été modifié.

J119 aligne statiquement le constructeur direct de `TransformContract` sur le
helper de mapping partagé par celui-ci et `from_dict`. Il rejette `None`, une
clé de namespace mal formée, une valeur non mapping ou une clé interne
non-string, puis copie/canonicalise le mapping. Le contenu des objets
d'extension reste libre et n'est pas inspecté; `from_dict` ne change pas et
`to_dict` omet les extensions vides. La construction directe d'`Artifact` et
ses mappings `metadata`/`extensions` étaient hors périmètre à l'issue de J119;
J126 les aligne maintenant sur les helpers du parseur. `PluginDescriptor.metadata`
reste hors de ce changement. Aucun schéma ou stockage n'a changé.

J120 aligne statiquement les cinq objets imbriqués du constructeur direct de
`TransformContract`: `plugin`, `reversibility`, `execution`, `requirements` et
`cost_profile` exigent respectivement des instances de `PluginRef`,
`Reversibility`, `ExecutionProfile`, `Requirements` et `CostProfile` (sous-classes
comprises). Un `None`, un mapping ou une valeur qui n'est pas une instance
d'un type attendu lève `ValueError`. Le constructeur direct n'effectue
aucune conversion. `from_dict` conserve les
parseurs imbriqués existants, et les fabriques par défaut `Requirements()` et
`CostProfile()` restent inchangées. Les ports, capacités et extensions sont
hors périmètre; aucun schéma ou stockage n'a changé.

J121 aligne statiquement `Requirements.notes` à la construction directe et
dans `from_dict` : une liste ou un tuple de chaînes exactes d'au plus 1 000
caractères est accepté. Les chaînes vides, la liste vide, les doublons et
l'ordre sont permis; la valeur est canonisée en tuple. L'omission garde le
tuple vide; `null`, les autres conteneurs, les éléments non textuels et les
chaînes trop longues sont rejetés. `to_dict` continue d'omettre `notes` quand
il est vide. Aucun autre champ de `Requirements`, `PluginRequirement.purpose`
ou schéma n'est modifié.

J122 aligne statiquement la construction directe d'`Artifact` et son parsing
pour `owner` (`human`, `framework`, `plugin`, `external`) et
`overwrite_policy` (`never`, `new_artifact`, `new_version`). Ces enums exacts
et la contrainte croisée `owner=human` => `locked=true` et
`overwrite_policy=never` sont vérifiés par un validateur partagé; les valeurs
invalides lèvent `ValueError` sans coercition ni normalisation. Les garde-fous
du stockage restent inchangés; aucun schéma, stockage ou dépendance n'a changé.

J123 aligne statiquement la construction directe d'`Artifact` et `from_dict`
pour les champs `schema_version`, `artifact_id`, `kind`, `media_type`, `format`
et `uri`. La version doit égaler `SCHEMA_VERSION=1.0.0`; les chaînes exactes
respectent les limites 1–200, 1–160, 1–200 et 1–80 caractères pour les quatre
identifiants/labels, tandis que `uri` doit être non vide. Les invalides lèvent
`ValueError`, sans coercition ni normalisation. Le contrôle de format
`uri-reference`, celui de `date-time` pour `created_at` et les champs imbriqués
de `Provenance` étaient hors périmètre de J123. J124 couvre les validations
ciblées de `Provenance` décrites ci-dessous, mais n'ajoute pas ces assertions
de format ni de contrôle du type `Artifact.provenance`. J127 aligne aussi le
type de `created_at` : constructeur et parseur partagent `_require_string`,
le parseur conserve l'indexation requise et transmet la valeur brute; les
chaînes exactes, y compris la chaîne vide, sont acceptées et les autres types
lèvent `ValueError`. Le format `date-time` n'est pas asserté : en JSON Schema
2020-12, `format` est une annotation par défaut, sauf configuration explicite
du vocabulaire d'assertion. Schéma, stockage, DB, migration et dépendances
restent inchangés.

J124 aligne statiquement `Provenance.__post_init__` et `from_dict`. Le schéma
déclare `origin` et `source_artifact_ids` requis. `origin` est limité à
`imported`, `generated`, `derived`, `unknown`; son défaut direct et l'omission
dans `from_dict` gardent `unknown` par compatibilité, même si le schéma le
marque requis. `source_artifact_ids` reste requis dans un mapping et accepte
une liste ou un tuple de chaînes exactes de 1 à 200 caractères, uniques;
vide reste valide, ordre conservé et tuple canonique. Si fourni,
`transform_run_id` est une chaîne exacte de 1 à 200 caractères, tandis que
`source_uri` et `imported_at` sont des chaînes exactes non vides. Aucun format
`uri-reference`/`date-time` n'est vérifié. `content_hash_algorithm` absent ou
`None` reste permis en construction directe; toute valeur fournie doit être
exactement `sha256`. Dans un mapping, omission donne `None` et `null` explicite
est rejeté pour `content_hash_algorithm`, `transform_run_id`, `source_uri` et
`imported_at`. Les valeurs invalides lèvent `ValueError` sans coercition.
À l'issue de J124, aucun contrôle du type `Artifact.provenance` n'était
encore ajouté. J125 ajoute une vérification à la construction directe :
`Artifact.__post_init__` exige `isinstance(provenance, Provenance)`, donc les
sous-classes sont admises. Un mapping, `None` ou toute autre valeur provoque
`ValueError` tôt, sans coercition. `Artifact.from_dict` continue d'appeler
`Provenance.from_dict` inchangé; aucune conversion implicite n'est ajoutée et
`Artifact.to_dict` reste inchangé. Aucun schéma, stockage, DB, migration ou
dépendance n'a changé. Readiness demeure **NON ÉVALUÉE**, gate fermé et
validation comportementale **`DEFERRED_USER`**.

J126 aligne statiquement `Artifact.__post_init__` et `Artifact.from_dict` pour
`metadata` et `extensions`, en partageant exactement `_mapping` et
`_namespaced_extensions`. La construction directe copie/canonicalise les
mappings avec `object.__setattr__`; `metadata` exige un `Mapping` à clés
`str` exactes sans inspection des valeurs internes (`additionalProperties: true`).
`extensions` exige un mapping, les namespaces conformes au motif du schéma et
des valeurs qui sont des mappings à clés `str` exactes. Les défauts vides
restent valides; `None` et les structures invalides lèvent `ValueError`. Les
chemins valides de parsing et de sérialisation restent inchangés. Aucun
schéma, stockage, DB, migration ou dépendance n'a changé. La revue est
statique; readiness reste **NON ÉVALUÉE**, gate fermé et validation
comportementale **`DEFERRED_USER`**.

La comparaison conceptuelle avec [Pluggy](https://pluggy.readthedocs.io/en/stable/)
porte uniquement sur la distinction entre spécification et implémentation :
Pluggy valide la correspondance des implémentations de hooks avec les
spécifications lors de l’enregistrement. Ce modèle de hooks n’est pas équivalent
aux contrats de transformation OWOW, plus larges (ports, formats, ressources,
pertes et coûts). La [licence MIT](https://github.com/pytest-dev/pluggy/blob/main/LICENSE)
a été vérifiée; aucun code ni dépendance n’est repris.

J106 corrige les champs `PluginRequirement`; J107 aligne statiquement les
blockers network/GPU; J108 aligne les champs d’en-tête; J109 aligne les
bornes de `PluginRef`; J110 aligne les champs de port; J111 aligne les champs
de réversibilité; J112 aligne `ExecutionProfile.output_policy`; J113 aligne
les champs textuels de coût; J114 aligne `Requirements.capabilities`; J115
aligne `Requirements.network` et `Requirements.gpu`; J116 aligne les
capacités racine du contrat; J117 aligne le conteneur de paquets; J118 aligne
les collections d'entrées et sorties; J119 aligne la validation directe des
extensions de `TransformContract`. Les autres écarts
requièrent un travail correctif distinct. Aucune validation de handler ou de
comportement de plugin n’a été effectuée; aucun plugin n’a été chargé.
J105–J128 sont des revues statiques seulement : la ligne
« Contrats de plugins » reste **Non évalué**, le gate n’est pas coché et toute
validation comportementale reste **`DEFERRED_USER`**.

J128 aligne statiquement `PluginDescriptor.__post_init__` et
`PluginDescriptor.from_dict` sur les validations de type. `plugin_id` et
`version` exigent une chaîne exacte, sans borne nouvelle (la chaîne vide reste
permise); `capabilities` accepte une liste ou un tuple de chaînes exactes et
est canonicalisé en tuple en conservant ordre, doublons et collection vide.
`entrypoint` absent ou `None` reste accepté; sinon une chaîne exacte, même
vide, est valide. `enabled` exige un booléen exact. `metadata` exige un
`Mapping` à clés `str` exactes, copié/canonicalisé superficiellement par
`_mapping` sans inspection des valeurs internes; l'omission garde le défaut,
mais `null` est rejeté. Le parseur
transmet les valeurs brutes et garde la même allowlist. `to_dict` conserve son
comportement actuel, notamment l'omission d'un `entrypoint` vide. Aucun schéma
dédié, changement DB, stockage ou dépendance n'est ajouté. Cette revue ne
prouve aucun comportement à l'exécution : readiness reste **NON ÉVALUÉE**, le
gate fermé et la validation comportementale **`DEFERRED_USER`**.

J129 ajoute la commande locale `remote-plan archive-stage` pour copier les
artefacts de sortie et checkpoints d'un stage reçu localement. Un inventaire
strict fournit exactement les IDs déclarés et leurs `source_path` relatifs; le
plan fixe les cibles sous `stage.archive_directory`, déjà chemin canonique
complet tel que `workspace/media/02_analysis` depuis `<workspace-root>`, soit
`../media/02_analysis` depuis le CWD checkout (ne pas préfixer `workspace/media/`
une seconde fois). Les artefacts sont des
fichiers réguliers; un checkpoint peut être un fichier, copié sous
`checkpoint-<sha256(checkpoint_id)>.bin`, ou un dossier copié récursivement en
conservant les chemins relatifs. L'import précompte les entrées régulières et
octets avant copie. Il exige un workspace root explicite et un plafond positif
d'octets, vérifie taille et SHA-256, et publie chaque fichier atomiquement sans
écrasement. Une collision artefact/checkpoint n'est admise que si le chemin
relatif source exact coïncide; les références sont alors fusionnées.

Le manifeste partagé se trouve à
`workspace/media/<archive.manifest_file>` et porte une entrée par stage. Il
n'est créé ou mis à jour atomiquement qu'après vérification complète. Un
manifeste existant doit être valide pour l'importateur et le même plan; sinon
l'import bloque. Une relance à octets identiques est idempotente. La commande
ne refait pas le prévol du devis et n'appelle aucun fournisseur; elle sert
uniquement à ranger une copie locale déjà reçue. Le contrat refuse les liens
symboliques, fichiers spéciaux, traversées, toute collision entre source locale
et destination, et les changements de chemin pendant l'opération. La lecture
et revue du diff sont
statiques : aucune commande n'a été exécutée et aucun parcours de copie n'a été
validé. La readiness globale reste **NON ÉVALUÉE**, le gate fermé et les
tests/runtime **`DEFERRED_USER`**.

L'entrée de stage inclut les 22 champs déclarés dans `archive.manifest_fields`,
dont les chemins, tailles, hashes, types/formats, paramètres/prompts,
checkpoints, versions/licences des composants, logs explicitement représentés,
snapshot du devis et vérification de copie. `created_at` est l'heure d'écriture
de cette entrée locale. Les logs listés sont uniquement les sorties dont
`kind` vaut exactement `log` ou `log_file`; les dossiers de checkpoint vides ou
avec sous-dossiers vides sont refusés. `workspace/media/.owow-archive.lock` est
un fichier interne persistant caché, conservé en mode privé.

Le fingerprint de stage exclut le devis et le plan de coûts
(`provider_offer`/`cost_plan`), mais inclut les données du stage, notamment
`execution.provider_id`, et les artefacts/composants référencés. Revalider
seulement le devis conserve les sorties et le snapshot de devis déjà archivé.
Toute modification des données du stage ou des artefacts/composants référencés
(par exemple paramètres, prompts ou sorties) demande un nouveau `plan_id`, un
`archive.manifest_file` unique et des chemins d'archive versionnés afin de ne
pas écraser les résultats antérieurs; une étape de correction ajoutée utilise
un `stage_id` distinct. `status=indeterminate` retourne le code CLI `2` sans
hash de manifeste confirmé; l'opérateur doit vérifier le manifeste et ne pas
traiter ce résultat comme un succès.

J130 publie `src/owow/schemas/remote-media-archive-manifest.schema.json` en
JSON Schema Draft 2020-12 pour le format local de version `1.0.0`, distincte de
`plan_schema_version`. Il décrit l'objet racine, les stages et les objets de
fichiers, artefacts, checkpoints, logs, composants, prompts/paramètres, quote
snapshots et copies. Le schéma valide la forme et les champs imbriqués; le code
reste responsable des invariants inter-champs : `files` égale
`copy_verification`, IDs liés au stage du plan et couverts exactement, chemins,
tailles et hashes liés aux sorties/checkpoints, et fingerprint recalculé. Le
hash des fichiers réels est vérifié lors de l'import local. J132 ajoute le
schéma à l'allowlist de `schema_validation.py` pour qu'un appel explicite à
`owow.remote_media.schema_validation.validate_local_schema_instance(...)`
puisse vérifier la forme du manifeste. À l'état historique de J132, cet appel
était explicite et ne faisait pas encore partie du parcours de `archive-stage`.

J133 précise que `jsonschema` est fourni par l'extra optionnel
`.[remote-preflight]`; le noyau ne déclare aucune dépendance obligatoire.
L'API explicite lève `SchemaValidationUnavailable` si `jsonschema` n'est pas
importable. À l'état historique de J133, cet extra était utilisé par
`archive-stage` pour valider le plan et l'inventaire d'entrée, pas le manifeste
d'archive. J158 a depuis relié la validation au manifeste : l'état historique
J132/J133 ci-dessus ne décrit donc plus le comportement actuel de ce parcours.

État actuel documenté par J158 : `archive-stage` appelle
`validate_local_schema_instance('remote-media-archive-manifest.schema.json',
manifest)` sur le manifeste existant avant un retour idempotent, sur le
manifeste fusionné avant sa publication, et sur le manifeste concurrent relu
après une collision avant de décider s'il peut retourner idempotemment. La
validation JSON Schema complète `_validate_manifest_and_files` et les contrôles
filesystem; elle ne les remplace pas. Une violation ou une indisponibilité du
validateur échoue fermé via une erreur d'archive générique. La forme et les
champs imbriqués du schéma ne prouvent ni l'authenticité ni l'origine des
fichiers. Les `maxItems: 10000` du schéma s'appliquent par tableau; la limite
cumulative de 10 000 `files` sur tous les stages est contrôlée par
`_MAX_ENTRIES` dans `archive.py`, car une borne locale seule ne peut exprimer
ce total.

Ce manifeste n'est ni signé ni une preuve d'authenticité ou d'origine : il ne
fait qu'enregistrer des métadonnées et les vérifications locales de J129. La
comparaison à in-toto Statement (sujet/digest/prédicat) et SLSA Build Provenance
(entrées, exécution, sorties) reste conceptuelle; aucune dépendance ou code
n'est repris. J131 ajoute `CULTURE.md` et `BENCHMARKS.md` comme repères
documentaires : le cahier des charges reste autoritaire et ces comparaisons
conceptuelles ne démontrent aucune capacité livrée ni maturité. Les faits
historiques J130–J133 et l'état courant J158 sont distingués ci-dessus; ces
revues restent statiques. Les sept états de readiness demeurent **Non évalué**,
le gate fermé et la validation comportementale **`DEFERRED_USER`**.

Le contrôle statique ne démontre ni l’exécution correcte des conversions, ni la
qualité des livrables, ni la compatibilité effective avec une machine donnée.
Le socle doit aussi rester conforme aux exigences transversales du cahier des
charges : sources humaines protégées, chargement de plugins explicite, formats
opaques conservables, absence de téléchargement automatique de modèles et
absence de dépendances GPU dans le noyau.

### Revue statique J165 — parcours opérateur

La revue datée du 2026-12-14 suit les interfaces terminales du parser au
dispatch/service, aux formatteurs et aux documents, avec la matrice de commandes
et les limites consignées dans [`milestone165.md`](milestone165.md). La CLI
émet des rapports JSON filtrés; les formatteurs texte sont des fonctions de
présentation séparées. La correction de l'allowlist fermée conserve les états
de rapports framework connus; le code de sortie de `run`/`resume` distingue
maintenant réussite/cache, blocage ou attente, et échec. La revue ne vérifie pas
leur comportement en exécution, ni une offre distante ou l'exécution d'un plan.
La maturité Interface reste **Non évalué**, le gate demeure fermé et toute
validation comportementale reste **`DEFERRED_USER`**.

## Gate objectif de transition

La phase d’essai concret ne peut être ouverte que si chaque condition suivante
est vérifiée et consignée dans une révision ultérieure de cette grille :

- [ ] Aucun jalon de **développement** n’a le statut `PENDING`, `IN_PROGRESS` ou
  `FAILED` dans la `ROADMAP.md` actuelle. Le jalon d’essai du clip, s’il est
  toujours `BLOCKED` parce que l’essai est réservé à la phase suivante, ne
  compte pas comme un jalon de développement; tout autre blocage doit être
  résolu ou explicitement reclassé avant le passage.
- [ ] Les sept conditions de fin du cahier des charges ci-dessus ont chacune
  des preuves locales précises, une revue statique datée et aucune incohérence
  connue entre contrats, code et documentation.
- [ ] La revue statique confirme que le plan et les garde-fous du test concret
  sont prêts à être utilisés; cette confirmation n’est pas une validation du
  comportement réel.
- [ ] Pour chaque lancement, une fiche de prévol du compte datée est conservée
  avec le job. Elle relève le solde de crédits et les charges observées, la
  carte et l’auto-rechargement, toutes les instances/volumes actifs ou arrêtés,
  les frais partagés et la portée du plafond fournisseur réellement imposé.
- [ ] Le cumul des dépenses déjà engagées, de la prévision du job et de sa
  réserve tient sous le plafond fournisseur vérifié et le montant absolu
  approuvé par l’utilisateur. Tant que 5,00 USD reste le plafond approuvé,
  l’absence d’un plafond fournisseur applicable et vérifiable ou de bornes sur
  les ressources/charges partagées maintient le gate fermé. Accepter le risque
  ou qualifier la prévision d’« estimation à risque » ne modifie pas le plafond
  et n’autorise aucun dépassement. Seule une instruction budgétaire ultérieure
  explicite de l’utilisateur, avec nouveau montant, date et contexte consignés,
  peut modifier le montant approuvé; le plan doit alors être mis à jour et les
  plafonds, dépenses antérieures et charges partagées recalculés avant tout
  lancement.
- [ ] Après le rush, les charges fournisseur sont rapprochées du journal local,
  la destruction de l’instance via `Destroy` est confirmée dans le compte et
  l’absence de stockage/volume facturable associé est vérifiée et consignée.
  Une demande de `Destroy` seule n’est pas une preuve de fin de facturation.
- [ ] Les validations comportementales restent identifiées comme
  `DEFERRED_USER` jusqu’à l’ouverture de la phase d’essai post-développement
  déjà prévue. Elles ne sont ni présumées réussies ni nécessaires pour déclarer
  le développement terminé.

Un seul statut de développement actif ou en échec, une condition de fin sans
preuve statique référencée, ou une incohérence non résolue maintient le gate
fermé. Cette grille ne marque actuellement aucune condition de maturité comme
satisfaite.

## Plan de l’essai concret après le gate

Ce qui suit décrit une préparation future; aucune offre, média, instance ou
connexion n’est examinée ou utilisée pendant cette revue statique.

1. Avant toute création Vast, figer un plan complet, ses dépendances et ses
   livrables; préparer localement scripts, environnement, étapes CPU, tailles
   d’entrées/modèles/sorties, durées et créneaux de revue/corrections. Établir
   l’inventaire des frais fixes et variables, sans supposer qu’un frais omis
   vaut zéro.
2. Avant le rush, remplir et dater `docs/templates/remote-media-account-preflight.md`
   dans le dossier du job. Vérifier le solde et les charges visibles, l’état de
   la carte/auto-rechargement, chaque instance et volume actifs ou arrêtés, et
   les dépenses partagées. L’estimation du job ≤ 5,00 USD ne garantit pas la
   dépense totale du compte.
3. À l’instant du lancement seulement, obtenir un devis frais et vérifier sa
   validité, les tarifs compute, stockage, ingress/egress, les coûts externes,
   le téléchargement et la durée totale. Vérifier un plafond fournisseur
   applicable et réellement imposé, ainsi que les charges partagées, puis
   comparer dépenses antérieures **plus** prévision complète **plus réserve**
   au montant absolu approuvé : tant qu’il reste à 5,00 USD, le cumul doit être
   ≤ **5,00 USD tout compris**. Sans plafond fournisseur vérifiable ou sans
   exposition partagée bornée, ne pas créer d’instance. L’acceptation du risque
   ne relève pas le plafond. Seule une instruction budgétaire ultérieure
   explicite de l’utilisateur, avec le nouveau montant et sa date/contexte,
   peut l’actualiser; mettre à jour le plan en gardant les dépenses antérieures
   dans le calcul et refaire ces vérifications. Si un tarif manque, si le devis
   est périmé ou si le cumul dépasse le montant approuvé, ne rien lancer.
4. Si le gate et le devis autorisent l’essai, réaliser un seul rush continu
   on-demand : pas de pause ou d’arrêt entre étapes; installer le setup et
   télécharger les modèles une seule fois, puis les garder chauds pour les
   prévisualisations et corrections. Prévoir à l’avance un nombre borné de
   rondes de correction et une fenêtre de revue utilisateur, sans attente
   indéfinie.
5. Dès chaque étape, copier les sorties et intermédiaires nécessaires sur le
   PC sous le chemin canonique `workspace/media/NN_<stage>` relatif à
   `<workspace-root>`, défini comme le dossier portable contenant `workspace/`.
   La racine/CWD du dépôt projet est `<workspace-root>/workspace/<projet>`;
   depuis ce répertoire, la forme shell `../media/NN_<stage>` désigne le même
   emplacement physique. Les chemins relatifs, dont `--output-dir`, suivent le
   CWD : lancer ces commandes depuis la racine du dépôt projet. Conserver pour
   chaque étape les paramètres, prompts, versions, licences, hashes, tailles,
   logs utiles, checkpoints et manifeste. Vérifier localement octets et hashes
   avant la destruction. `Stop` ou `Pause` ne remplace pas `Destroy`.
6. Après le rush, rapprocher la facturation affichée du journal du job,
   confirmer dans le compte que l’instance a été détruite et qu’aucun volume
   facturable associé ne subsiste; archiver cette vérification datée. Les
   charges/solde peuvent être retardés et une demande de `Destroy` seule ne
   prouve pas la suppression.
7. Si une étape doit être corrigée après destruction, repartir des fichiers
   locaux et reprendre au nœud concerné avec seuls ses descendants dépendants;
   tout nouvel usage distant exige un nouveau devis et le respect du plafond
   absolu alors approuvé, dépenses antérieures incluses.

Le plafond local et une estimation de job ne constituent pas un cap de
facturation atomique et ne bornent pas à eux seuls les charges de tout le
compte. Sans plafond fournisseur applicable vérifié et sans exposition partagée
bornée, le gate strict reste fermé. Cette grille ne prétend pas qu’une
destruction est garantie en cas de panne. Readiness et maturité restent non
évaluées jusqu’à une revue ultérieure datée qui référence les preuves; tests et
runtime demeurent `DEFERRED_USER` jusqu’à l’autorisation d’ouvrir la phase
post-développement.
