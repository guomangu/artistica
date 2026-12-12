# Exécuter un plan OWOW

La planification décrit un chemin; l'exécution est une action séparée et
explicite. `format_execution(report, artifacts=..., plan=...)` ne démarre pas le runtime,
n'accède pas au stockage et ne charge pas de plugin. Il affiche les états des
étapes, la progression, les gates humains, les blocages, les erreurs, les
artefacts et leur provenance, la correspondance des sorties planifiées, les
checkpoints, les limites et la reprise.

`artifacts` est facultatif. Si l'appelant fournit des enregistrements déjà
chargés, le formateur peut afficher les champs connus; il ne les lit pas dans
`ProjectStore`. `plan` est facultatif et sert uniquement à afficher les
estimations de ressources déclarées par les étapes correspondantes.

## Consentement plugin, gate humain et exécution

Ces décisions restent séparées :

1. **Consentement plugin :** un plugin tiers n'est importé qu'après une action
   explicite de la personne via
   `AdapterRegistry.load_plugin_explicitly(adapter_id, version)`. Cette action
   est séparée de l'exécution. Importer son entrypoint ne lie pas son code à un
   handler. En J4, `RuntimeEngine` choisit seulement les handlers natifs déjà
   enregistrés; les adaptateurs média/vidéo externes ne sont donc pas
   exécutables. J5 doit fournir leur cycle d'activation et d'enregistrement,
   avec une frontière de confiance/sandbox explicite.
2. **Gate humain du contrat :** si un contrat demande une approbation métier,
   le runtime crée une demande avec `approval_id`, `approval_digest`,
   `plan_sha256`, séquence, contrat/version, capacités et profil de coût. Le
   `plan_sha256` lie la représentation du plan aux hashes des sources, aux
   paramètres et aux versions des contrats, plugins et adaptateurs. Le
   `approval_digest` ajoute la séquence, le contrat/version, les capacités et
   le coût/devise. La décision est liée à ce digest exact. Un accord d'un ancien
   plan, d'un autre contrat ou d'une autre étape ne vaut pas pour le plan
   courant. Sans décision, le run reste planifié et le rapport marque
   `awaiting_approval`; un refus laisse l'étape bloquée. Aucun handler n'est
   appelé avant l'accord requis.
3. **Exécution :** après la revue du plan et, le cas échéant, les décisions
   explicites, l'appelant peut soumettre un `ExecutionRequest` au runtime.

Exemple conceptuel seulement, aucune commande n'est lancée :

```python
request = ExecutionRequest(
    plan=plan_reviewe,
    parameters_by_step={},
    approvals={approval_digest_exact: True},
    resume=False,
)
report = runtime.execute(request)
print(format_execution(report))
```

La demande d'approbation décrit une décision à prendre; elle ne constitue pas
l'accord. Le formateur ne crée, ne valide et ne soumet jamais une approbation.
L'appelant transmet dans `approvals` la décision associée au digest exact.

Le runtime crée aussi une demande quand une opération annonce un coût externe
positif, demande le réseau, requiert le GPU ou déclare `side_effects=true`; un
contrat peut demander explicitement un gate humain. Les raisons sont portées
dans `approval_reasons` et incluses dans le digest exact. Les codes natifs
sont `human_approval_required`, `external_cost`, `network_access`,
`gpu_access` et `side_effects`.

La politique du projet décide si les prérequis réseau/GPU sont autorisés, pas
si la personne a consenti à une opération. Les besoins déclarés réseau/GPU
(`optional` ou `required`) sont refusés si la politique correspondante
l'interdit; l'autoriser dans la politique ne remplace pas un gate humain
requis. En J4, un plugin Python in-process n'est ni isolé ni confiné par ces
permissions.

`side_effects=true` génère un motif d'approbation. Après l'accord explicite et
la validation de la politique, le contrat doit aussi déclarer
`supports_idempotency_key=true`; sinon l'étape reste bloquée avant le handler.
Le handler reçoit alors un `ExecutionContext` qui contient exactement
`run_id`, `idempotency_key`, `plan_sha256`, `sequence`, `contract_id` et
`contract_version`. Il doit utiliser cette clé stable pour rendre les appels
externes idempotents. Si le résultat d'un effet reste incertain, il faut le
résoudre à l'aide de cette identité au lieu de rejouer aveuglément. Ce contexte
ne confine ni n'isole le plugin in-process.

## Rapport, artefacts et reprise

Le rapport expose l'état global (`succeeded`, `blocked`, `failed` ou
`awaiting_approval`), le digest du plan, le nombre d'étapes terminées, les
étapes exécutées ou `not_started`, les blocages et les échecs. Chaque étape
peut afficher son identifiant de run, son gate, ses sorties et son checkpoint.
Les objets `Artifact` fournis dans le rapport affichent leur propriétaire, URI,
hash et provenance connue. Aucun chemin source n'est effacé ou modifié.

Un plan prêt sans étape, parce que la source satisfait déjà la cible, est un
no-op vérifié : le résultat est `succeeded`, `completed_steps=0`, sans run ni
appel de handler. `outputs` ne contient que les sources dont le type, et les
formats/médias éventuellement demandés, correspondent réellement à la cible.

Les sorties provisoires du plan ont des identifiants `planned:*`. Le rapport
`planned_to_artifact_ids` les relie aux vrais identifiants créés dans le
registre; les IDs provisoires ne sont pas des artefacts persistés. Une sortie
est un nouvel artefact dérivé. Les entrées humaines conservent leurs octets,
leur ID, leur hash et leur verrou; aucune étape n'écrit dessus.

Un handler associe ses flux au port de sortie avec le mapping
`port_id → AdapterOutput | AdapterOutputBatch`. Le type public du lot est
`owow.adapters.base.AdapterOutputBatch`; il contient
`streams: tuple[Iterable[bytes], ...]`, un flux indépendant par artefact.
Pour chaque port, le plan courant crée exactement `min_artifacts`
`PlannedArtifact`, même si `max_artifacts` est supérieur ou non borné. Le
handler doit donc rendre exactement un flux par artefact planifié et dans le
même ordre : un flux direct pour un artefact, `AdapterOutputBatch` pour
plusieurs. Un compte différent bloque l'étape avec
`output_stream_count_mismatch`; le runtime ne publie pas un sous-ensemble. Si
le plan est fourni au formateur, il affiche le nombre de flux prévus par port.

`resumable=true` n'est annoncé que si le runtime et le stockage ont validé le
checkpoint, le plan, les versions de contrat/plugin et les hashes d'entrées,
paramètres et sorties. Cela autorise l'appelant à proposer une reprise
explicite avec `resume=True`; ce n'est pas une reprise automatique. Si une
entrée change, si un hash ne concorde plus ou si le checkpoint n'est pas
compatible, le run est obsolète ou bloqué et le plan doit être recalculé.
L'idempotence ne se déduit pas de deux plans visuellement semblables : elle
dépend du contrat déterministe, du digest exact, des versions et des hashes.
Un warning `checkpoint_unavailable` peut accompagner une étape `succeeded`
dont les sorties ont été publiées. Il indique que cette étape n'offre aucun
checkpoint de reprise; la reprise globale dépend des autres checkpoints
valides du rapport.

Lorsqu'une reprise retrouve un run `running` pour un contrat marqué
`execution.deterministic=false`, elle ne rappelle pas le handler. Si les
artefacts de toutes les sorties prévues sont déjà persistés et vérifiés, le
runtime peut finaliser le run `succeeded` sans recalcul. Sinon, il bloque
l'étape avec `nondeterministic_replay_blocked`; les IDs déjà présents restent
des sorties partielles non finales (`outputs_final=false`) et
`retryable=false`. Le formateur les énumère et signale qu'aucun rejeu
automatique n'a lieu. Une nouvelle tentative de calcul ou une attestation des
sorties nécessitera un mécanisme de confirmation explicite prévu pour un
jalon ultérieur (J5); la reprise J4 ne l'infère pas.

## Limites d'exécution et échec sûr

Le runtime lit et écrit les artefacts en flux de chunks. Le rapport expose les
plafonds `max_input_bytes_per_artifact`,
`max_total_input_bytes_per_step`, `max_output_bytes_per_artifact`,
`max_total_output_bytes_per_step`, `max_total_output_bytes_per_plan`,
`max_output_chunk_bytes`, `max_output_streams_per_step`,
`max_output_chunks_per_step` et `chunk_size_bytes`. Ces budgets d'octets,
chunks et flux sont appliqués : les plafonds en octets s'appliquent par flux,
par étape et par plan; `max_output_chunk_bytes` limite chaque chunk,
`max_output_streams_per_step` borne le nombre de flux de toutes les sorties
d'une étape et `max_output_chunks_per_step` borne leurs chunks cumulés. Le
formateur affiche les valeurs déclarées de ces plafonds.

Une erreur du handler, une cardinalité
incorrecte ou un dépassement détecté pendant la validation des flux survient
avant publication et ne publie aucun artefact de sortie. La publication en
base enregistre ensuite les artefacts de façon séquentielle, sans transaction
atomique pour tout le lot : une panne pendant cette phase peut laisser certains
artefacts liés au run `running`. Le rapport marque alors
`outputs_final=false` et expose `partial_output_artifact_ids`; le blocage
`output_publish_failed` précise aussi `run_id` et `retryable=true`. Ces sorties
partielles ne sont pas finales, même si leurs métadonnées sont visibles; le run
reste récupérable et doit être repris/réconcilié avant de considérer le lot
complet. Le formateur les signale explicitement.

Les valeurs RSS/mémoire et CPU déclarées par les contrats sont des estimations,
pas des frontières de confinement pour un plugin Python dans le même
processus. `memory_enforcement` et `cpu_enforcement` le signalent (par exemple
`estimate_only`). Un timeout in-process peut avoir l'état
`timeout_enforcement=not_guaranteed`; cela ne bloque pas automatiquement tous
les plugins. Si la politique exige une borne stricte que le runtime ne sait
pas appliquer, le rapport marque `required_but_unavailable` et l'étape est
bloquée avant l'appel du handler.

Les erreurs, refus, limites dépassées, prérequis absents et checkpoints
invalides restent visibles dans le rapport. Les artefacts humains demeurent
verrouillés; les sorties ne deviennent visibles qu'après une transformation
aboutie et enregistrée avec sa provenance. Une étape qui nécessite un gate,
un plugin ou une capacité absente ne doit pas être présentée comme terminée.

## Aller-retour avec les contrats natifs présents

Un parcours aller-retour possible utilise les contrats CSV natifs déclarés :

```text
source humaine rfc4180-utf8
  └─ csv.convert.to-json-records (convert)
       └─ nouvel artefact JSON records
            └─ csv.synthesize.from-json-records (synthesize)
                 └─ nouvel artefact rfc4180-utf8
```

Le graphe ne suppose pas que ces opérations sont inverses exactes. La conversion
vers des enregistrements perd les choix de quoting et de fins de ligne; la
synthèse crée une nouvelle représentation CSV selon son contrat. Le résultat
retour peut contenir les mêmes valeurs, mais ne restaure pas les octets ni le
hash du fichier original. L'original humain reste disponible et verrouillé
dans le graphe. Ce parcours n'est exécutable que si ces contrats sont
enregistrés et que leurs ports/prérequis concordent; cet exemple documentaire
n'est pas un lancement.
