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

N'annonce pas une capacité parce que l'extension d'un fichier est connue. Un
format sans opération active reste opaque. Un sondage de signature ou de
structure n'est pas un décodeur; il ne doit pas revendiquer des pixels, du son,
une géométrie calculée ou un rendu s'il ne les produit pas réellement.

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
