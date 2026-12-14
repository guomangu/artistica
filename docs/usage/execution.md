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

1. **Consentement plugin :** le cycle J5 permet l'activation d'un manifeste et
   le binding de ses handlers uniquement après consentement explicite lié au
   fingerprint du code et des dépendances. Les commandes `run` et `resume`
   doivent fournir les paires manifeste/digest à chaque invocation; un
   processus CLI ne conserve pas le binding de la commande précédente. Sans
   handler actif, l'étape reste bloquée. L'activation est une action distincte
   de l'exécution et n'est pas une sandbox : le plugin Python s'exécute dans le
   même processus.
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

## Entrées de requête bornées

La construction de `ExecutionRequest` valide et détache les paramètres,
approbations et politique. `OperatorService.execute` effectue aussi le
préflight avant l'accès au registre ou l'activation de plugin. Le chemin direct
de `RuntimeEngine` refait son propre snapshot avant toute lecture d'artefact ou
appel de handler; son registre est déjà injecté à ce stade. Une mutation
ultérieure par l'appelant ne modifie donc pas les valeurs utilisées par le hash,
le stockage et le handler. Les paramètres ordinaires sont un `dict` builtin
exact indexé par des entiers
positifs ou nuls (les booléens ne sont pas des indexes); chaque valeur est un
objet `dict` builtin exact à clés chaîne. Les valeurs sont des données JSON
strictes dans des `dict`, `list` et `tuple` builtin exacts; les tuples sont
canonisés comme des tableaux. Les clés des paramètres ne sont pas converties
implicitement en chaînes.

La politique de ressource peut être fournie comme instance `ResourcePolicy` ou
comme mapping JSON borné. Si la clé `route_priorities` est présente, elle doit
contenir une `list` builtin exacte; une instance `ResourcePolicy` exacte est
clonée et revalidée. Les approbations du chemin service sont un itérable de
digests SHA-256; chaque item doit être une chaîne builtin exacte de 64 caractères
hexadécimaux minuscules, et sa présence signifie l'accord. L'itérable est
consommé une seule fois et détaché avant l'accès au registre ou l'activation
d'un plugin. Un appel direct au runtime fournit un mapping builtin `dict`
exact digest → booléen exact pour ces décisions.

Paramètres, politique et mapping d'approbations partagent le budget hérité de
J169 : 100 000 nœuds, profondeur 32, texte UTF-8 cumulé de 8 Mio et somme des
octets canoniques des paramètres par étape, des approbations et de la politique
de 8 Mio au plus. Le nombre d'approbations est plafonné à 49 999, borne dérivée
du budget de nœuds avec deux racines réservées et deux nœuds par décision
(clé et booléen; `(100000 - 2) // 2`); les paramètres et la politique peuvent
réduire la marge restante. Le service consomme au plus un 50 000e élément de
lookahead pour détecter le dépassement.
Chaque digest est un SHA-256 de 64 caractères hexadécimaux minuscules; les
doublons sont consommés/comptés puis dédupliqués comme dans la construction
historique du mapping (dernière valeur conservée). Les conteneurs
personnalisés imbriqués dans les paramètres ou la politique, cycles, objets non
JSON, clés de paramètre non chaîne, indexes invalides, dépassements, items
d'approbation incorrects ou erreurs d'itération sont refusés avant tout effet.
Une entrée invalide à la construction de `ExecutionRequest` ou au préflight de
`OperatorService.execute` lève une `ValueError` générique; le préflight service
précède la découverte d'adaptateurs et de plugins. Si l'enveloppe est altérée
après sa construction, la revalidation du snapshot par `RuntimeEngine` renvoie
un `ExecutionResult` au statut `blocked`.
Pour un parcours avec étapes, `ResourcePolicy` est validée avant la lecture des
artefacts source; le no-op historique n'utilise pas cette politique. Les
erreurs d'approbation inconnue/séquence n'exposent que le compte, jamais les
digests. Aucune valeur d'entrée ni exception libre n'est divulguée.

La canonisation et le digest des paramètres existants restent inchangés pour
les entrées JSON ordinaires. Ces contrôles ne transforment pas les permissions
en sandbox et n'ajoutent pas de persistance ni de migration.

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
requis. Un plugin Python in-process n'est ni isolé ni confiné par ces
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
automatique n'a lieu. J5 ne fournit pas de commande d'attestation pour des
sorties ambiguës : l'opérateur doit laisser le run bloqué et résoudre
explicitement l'état avant de lancer un nouveau travail.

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
