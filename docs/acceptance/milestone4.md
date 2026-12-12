# Revue d'acceptation — Jalon 4

## Portée et statut provisoire

Cette grille porte sur l'API d'exécution, le registre d'événements et la reprise.
Le travail backend/DB n'est pas encore intégré dans ce worktree; ces parties
restent en attente de revue statique du code fusionné. Il ne s'agit pas d'une
validation du runtime.

La présentation frontend intégrée (`src/owow/presentation/execution.py`) a été
lue statiquement. `format_execution()` formate uniquement les données déjà
fournies et n'importe ni runtime ni stockage, ne charge pas de plugin, ne
demande pas d'approbation et ne démarre/reprend aucune étape. Elle peut
présenter états, correspondance `planned:*` → artefact, provenance, coûts,
approbations, limites, erreurs et checkpoints déclarés. Cela ne valide pas les
valeurs qu'un runtime produira.

Aucun test, script, import de projet, build, CLI, serveur, handler, plugin,
média, modèle d'IA, service VastAI ou téléchargement n'a été exécuté. Les
comportements listés ci-dessous restent reportés.

## Grille d'acceptation

| Critère | Preuve statique attendue dans les modules backend/DB intégrés | Statut de cette revue | Comportement à valider plus tard |
| --- | --- | --- | --- |
| Plan prêt à examiner, exécution explicite | API distincte entre `PlanResult` et `ExecutionRequest`/runtime; un état planifié ne lance aucun handler. La présentation est pure et ne déclenche pas l'exécution. | Présentation inspectée; code runtime en attente de fusion. | Un plan seul ne lit/écrit aucun artefact et n'appelle aucun handler. |
| Correspondance planifié → réel | Les sorties `planned:*` restent symboliques; le rapport conserve leur correspondance avec de nouveaux IDs d'artefacts uniquement après réussite. | Présentation inspectée; production et publication de la correspondance en attente. | Sorties publiées uniquement après succès, aucune correspondance vers une entrée humaine. |
| Handlers enregistrés, aucun import implicite | Le runtime ne charge pas/import pas de plugins; les appels ciblent seulement les handlers déjà enregistrés. Le chargement tiers explicite est séparé du run. | Contrat d'usage consulté; implémentation backend en attente de fusion. | Aucune importation indirecte, découverte ne déclenchant aucun plugin, et absence de handler bloquant avant son appel. |
| Quotas et publication progressive | À confirmer dans le backend : plafonds distincts par artefact/étape/plan et par chunk, flux complets en staging avant publication séquentielle; un échec du handler ne publie pas de sous-ensemble. La publication n'est pas transactionnelle en batch : une panne pendant plusieurs sorties peut laisser des artefacts partiels sur un run `running`; le rapport doit alors exposer `partial_output_artifact_ids`, `outputs_final=false`, `retryable` et `run_id`. `presentation/execution.py` reconnaît ces quatre champs et marque les sorties comme non finales. | Présentation/frontend inspectés : plafonds et état partiel sont formatés sans I/O. La production runtime de ces champs, le staging et la publication/récupération restent à vérifier après fusion backend. Aucune garantie all-or-none n'est revendiquée. | Dépassement avant publication ne publie aucune sortie; crash entre publications laisse un rapport récupérable et non final sans présenter le sous-ensemble comme résultat complet; une reprise ne duplique pas les artefacts déjà publiés. |
| Provenance, run events et checkpoints | Runs et événements persistés distinguent préparation, début, fin, blocage et échec; les checkpoints réfèrent au run, contrat/version, format/version et hash de l'état. | Schémas et contrat documentaire consultés; code final DB/runtime en attente. | Enchaînement cohérent des événements, persistance/relecture et checkpoint réellement vérifié avant reprise. |
| Idempotence, cache et reprise | Le digest doit engager plan, versions, paramètres et empreintes des entrées; le cache exige sa base complète. Une reprise contrôle digest, hashes et versions du run/checkpoint avant de reprendre. | Documentation d'usage consultée; clés et contrôles de l'implémentation fusionnée en attente. | Réutilisation seulement avec correspondance exacte; entrée/checkpoint/version modifié invalide ou bloque la reprise. |
| Reprise après interruption d'un run non déterministe | Un run déjà `running` avec `deterministic=false` n'est jamais rejoué automatiquement après interruption. Si tous les artefacts attendus existent, le runtime peut finaliser le run sans rappeler le handler; sinon, l'état reste bloqué/non final avec `run_id`, artefacts partiels et `retryable=false`. La confirmation d'une répétition incertaine, un nouvel ID de run et une attestation idempotente relèvent du cycle J5. | Limite de sûreté rapportée pour J4; logique runtime en attente de fusion. | Simuler plus tard une interruption sans sorties, avec sous-ensemble et avec toutes les sorties; confirmer aucun rappel de handler dans les cas indéterminés et finalisation sans handler quand le lot attendu est complet. |
| Coûts et budgets | Coût absent reste inconnu; politique projet borne coût externe et ressources. Le runtime bloque avant handler si un plafond obligatoire est inconnu ou dépassé. | Présentation expose les champs disponibles; décision backend/DB en attente. | Aucun coût inconnu présenté comme nul; dépassement/budget non vérifiable bloque avant opération. |
| Gates implicites d'approbation | Vérifier si coût externe positif, réseau/GPU selon la déclaration du contrat et `execution.side_effects` ajoutent un gate humain, et si ses raisons rejoignent le digest d'approbation et le rapport. | Le contrat d'usage intégré le déclare; création de la demande et inclusion effective par le runtime en attente de fusion backend. | Chaque cause de gate est affichée et liée à la décision signée par digest; aucun plugin payant, distant ou à effets de bord ne passe silencieusement. |
| Effets de bord et idempotence | Un contrat `execution.side_effects=true` est bloqué avant appel de handler, même après consentement, tant que l'API ne fournit pas de contexte d'exécution/idempotency key lié au run et au contrat. Le cycle J5 devra fournir un `ExecutionContext` (`run_id`, clé d'idempotence) et un contrat d'idempotence. Les handlers natifs J3 sans effets de bord ne sont pas concernés. | Limite bloquante rapportée pour J4; à confirmer statiquement dans le backend fusionné. | Aucun handler à effets de bord ne démarre avec un simple accord humain; la reprise et la répétition ne déclenchent pas deux fois l'effet externe avec un contexte idempotent validé. |
| Approbation liée à la décision exacte | `ProjectStore._normalize_approval_request()` valide et trie les codes `approval_reasons` autorisés (`human_approval_required`, `external_cost`, `network_access`, `gpu_access`, `side_effects`), puis les inclut dans le digest avec plan, séquence, contrat/version, capacités et coût. L'événement conserve ces codes. `presentation/execution.py` affiche les codes et leur libellé lorsqu'ils sont fournis au rapport. | Stockage/digest et formateur inspectés après fusion DB/frontend. La création runtime de la demande et la restitution effective dans le rapport restent à confirmer après fusion backend. | Un accord d'un autre plan, étape, contrat, capacité, coût ou motif est rejeté; les codes explicites sont présents dans le rapport et visibles pour la personne avant décision; sans accord requis le handler n'est pas appelé. |
| Verrou humain et nouvelles sorties | Les artefacts humains restent `locked`; un run crée des artefacts dérivés avec provenance et ne remplace jamais l'original. | Le formulaire affiche propriétaire/verrou/provenance; enforcement runtime/storage en attente. | Après succès ou échec, les octets, ID et hash de la source humaine demeurent identiques. |
| RSS, CPU et timeout in-process | Limites RSS/CPU sont présentées comme estimations/non-garanties pour du code dans le processus; timeout in-process est signalé comme non garanti. Une contrainte stricte non réalisable doit bloquer avant handler. | Le formateur distingue limites et garanties déclarées; décisions runtime en attente de fusion. | Plugin ne peut pas dépasser silencieusement une contrainte annoncée comme garantie; statistiques mesurées restent séparées des estimations. |
| Activation des plugins externes | Vérifier que le runner n'appelle que les handlers déjà liés via `native_handler`. Le chargement explicite d'un entrypoint n'établit pas à lui seul le lien vers le runtime; le cycle J5 devra fournir ce lifecycle avant d'activer des plugins image/média/vidéo. | Runtime backend en attente de fusion; limite d'architecture à confirmer statiquement après intégration. | Sans handler lié, aucun plugin déclaré n'est traité comme exécutable. Les conversions média/vidéo restent indisponibles jusqu'au lifecycle J5. |

## Contrôles reportés

Après intégration et achèvement du framework, vérifier les cas d'approbation
valide/périmée/refusée, handler absent, seuils d'entrée et de sortie,
échec de handler avant publication, panne au milieu d'une publication
multi-sortie, marqueurs non final/récupérable et idempotence de reprise,
échecs au milieu d'un plan, cohérence des événements, checkpoint altéré,
cache hit/miss après changements d'entrées, paramètres ou versions, budgets
connus/inconnus et artefact humain verrouillé. Vérifier également la
présentation du rapport sans la confondre avec une preuve de l'état runtime.

Toutes ces validations sont différées. Une revue de code et de schémas ne
prouve ni le comportement des handlers ni le confinement des ressources d'un
plugin Python dans le même processus.
