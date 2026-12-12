# Revue d’acceptation — Jalon 5

## Portée et statut

Cette grille décrit la version intégrée sur `main` au checkpoint `659d6ab` :
noyau opérateur, lifecycle de plugins, cache inter-runs, pause/reprise et
présentation des rapports. Elle consigne une revue de code et de documentation
uniquement; elle ne certifie pas le comportement à l’exécution.

**Toutes les validations comportementales portent le statut `DEFERRED_USER`.**
Aucun test n’a été ajouté ou lancé. Aucun build, import du projet, CLI, serveur,
runtime, handler, plugin, média, modèle d’IA, instance VastAI, téléchargement,
parcours E2E ou revue BrowserOS n’a été exécuté. Ces validations restent
différées jusqu’à la demande ultérieure d’utilisation concrète du projet.

## Grille des contrats J5

| Domaine | Preuve statique observée | Validation comportementale |
| --- | --- | --- |
| Commandes opérateur | `src/owow/__main__.py` fournit l’entrypoint `python -m owow`; `src/owow/operator/cli.py` et `service.py` définissent la découverte, l’aperçu, la planification, l’inspection/activation explicite d’adaptateur, le consentement, le run, la pause, la reprise et l’export. Le projet utilise `src/` sans packaging ni `console_scripts`; depuis un checkout, la commande suppose donc `PYTHONPATH=src`. La syntaxe et les parcours n’ont pas été invoqués. | `DEFERRED_USER` — confirmer la syntaxe, les statuts, les erreurs, les limites et la reprise sur un projet local de test. |
| Consentement plugin et fingerprint | L’inspection lit les manifestes sans importer leur entrypoint. L’activation exige le digest de consentement calculé à partir du fingerprint du manifeste, de l’entrypoint, du paquet local et des dépendances résolues; le code est refingerprinté avant son binding. Chaque invocation `run`/`resume` doit fournir les paires manifeste/digest explicitement; les processus CLI ne persistent pas de binding. Le consentement d’activation reste distinct de l’approbation métier. | `DEFERRED_USER` — confirmer l’absence d’import avant consentement et le refus après modification du code, du manifeste ou d’une dépendance. |
| Confinement des plugins | Le code plugin et ses dépendances s’exécutent dans le processus Python courant. Le fingerprint et les permissions déclarées ne forment pas une sandbox; ils ne garantissent pas le confinement RSS/CPU ni l’isolation des dépendances natives ou système. | `DEFERRED_USER` — valider uniquement après décision explicite sur un environnement et des plugins de confiance; aucune isolation n’est revendiquée. |
| Contrat des handlers | `src/owow/adapters/base.py` définit le handler comme `handler(inputs, parameters, context)`. `ExecutionContext` porte `run_id`, `idempotency_key`, `plan_sha256`, `sequence`, `contract_id` et `contract_version`. Les entrées sont des lecteurs bornés; les sorties sont des flux par port ou des `AdapterOutputBatch` ordonnés dont la cardinalité doit correspondre au plan. | `DEFERRED_USER` — vérifier les ports, flux, cardinalités, plafonds et provenance avec des handlers adaptés. |
| Effets de bord et idempotence | Un handler à effets de bord doit déclarer `supports_idempotency_key=true`; le runtime lui transmet une clé stable liée au run et à l’étape. La déclaration ne prouve pas qu’un service externe honore la clé. OWOW ne revendique pas une garantie exactly-once; l’opérateur et le plugin doivent traiter les résultats externes incertains. | `DEFERRED_USER` — confirmer le comportement de retry et de réponse perdue avec un système externe de test qui honore réellement l’idempotence. |
| Manifeste d’adaptateur | Le schéma canonique `src/owow/schemas/adapter-manifest.schema.json` du checkout (ressource `owow/schemas/adapter-manifest.schema.json` après installation) décrit le manifeste versionné avec champs stricts et référence `TransformContract`. `supports_idempotency_key` est booléen et vaut `false` par défaut; ce champ ne déclare pas une nouvelle signature de handler. | `DEFERRED_USER` — valider la conformité des manifestes avec un validateur et la lecture paresseuse dans un environnement de test. |
| Pause coopérative | `ProjectStore.request_plan_pause(plan_sha256)` inscrit une demande liée au digest exact du plan; `consume_plan_pause_request()` la consomme atomiquement une fois. Le runtime vérifie la demande après une étape terminée et checkpointée. Une pause n’interrompt pas un handler Python bloqué ni un flux en cours. | `DEFERRED_USER` — vérifier la pause avant/après une étape, la consommation unique, le checkpoint, une demande tardive et la reprise après interruption. |
| Reprise et checkpoints | Le runtime réutilise les runs/checkpoints persistés et contrôle l’identité du plan, les entrées, paramètres, contrats/adaptateurs et hashes avant de reprendre. Les sorties partielles restent non finales; un handler non déterministe n’est pas rejoué automatiquement après une publication ambiguë. | `DEFERRED_USER` — couvrir reprise idempotente, interruption à chaque frontière, checkpoint manquant/modifié, et sorties partielles ou non déterministes. |
| Cache inter-runs v2 | Le stockage exige un environnement strict comprenant versions et fingerprints du runtime, de Python/ABI/plateforme, de l’adaptateur, du plugin et de ses dépendances. La clé inclut aussi définitions/versions du contrat et plugin, paramètres, ainsi que les mêmes IDs d’entrées et leurs hashes vérifiés. Les sources/distants, chemins non locaux ou hors projet, liens symboliques, dossiers et environnements incomplets ne sont pas éligibles. Un ABI absent ou `unknown` rend le cache inéligible. | `DEFERRED_USER` — vérifier hits/misses, invalidation, modifications d’entrées/sorties, versions et environnement. |
| Limites du cache | Le cache s’applique seulement aux opérations déterministes, déclarées cacheables, sans effets de bord et avec empreinte d’environnement complète. Il ne rapproche pas deux IDs d’artefacts différents sur la seule égalité de contenu. Un accord requis doit être approuvé pour le digest exact avant la réutilisation; le cache ne saute pas l’activation plugin ni les politiques d’exécution. | `DEFERRED_USER` — confirmer qu’un cache hit ne contourne aucun consentement, coût, prérequis, capacité ou gate. |
| Candidat cache invalide | Sur un run `planned`, une divergence limitée au candidat inter-runs (basis, mapping, provenance ou hash de sortie) devient un miss sûr et l’opération peut poursuivre le chemin normal. Un run déjà `skipped_cache` dont la source ne se vérifie plus reste bloqué/stale et n’appelle aucun handler. La base key-v2 et l’environnement sont revalidés lors du replay. | `DEFERRED_USER` — vérifier les deux branches sans exposer de sortie périmée ou partielle comme résultat final. |
| Approbation métier | `OperatorService.approve()` n’accepte que l’unique demande correspondant au digest sur un run `planned` sans décision antérieure; le stockage revalide aussi le statut et le digest à l’écriture. Une approbation ne charge pas de plugin et ne neutralise pas une politique réseau/GPU ou les plafonds. | `DEFERRED_USER` — essayer approbation/refus, digest d’un autre plan, demande dupliquée, décision déjà prise et run non planifié. |
| Résultat cache et provenance | Un hit est enregistré sous `status=skipped_cache`, conserve `cached_from_run_id` et relie les artefacts vérifiés. Le runtime compare cardinalité, ordre, ports, métadonnées, propriétaire/verrou, lineage et hash avant d’exposer les sorties. Le run source demeure réussi. | `DEFERRED_USER` — confirmer la provenance exacte, l’absence d’appel handler lors d’un hit et l’invalidation après altération. |
| Formats, exemples et réversibilité | Les exemples `texte → vidéo` et `3D → vidéo → texte` restent conditionnels aux adaptateurs/plugins déclarés. Le noyau ne fournit pas de rendu vidéo, de décodage multimédia, de transcription ou d’analyse 3D lourde. Une extraction/synthèse inverse n’est exacte que si un contrat inverse réel le garantit; une vidéo aplatie ne restaure pas la géométrie 3D. | `DEFERRED_USER` — vérifier que les rapports distinguent les capacités disponibles, les plugins requis, les pertes, les estimations et les formats opaques. |

## Validations différées

Les parcours suivants restent tous `DEFERRED_USER` : commandes opérateur;
consentement, activation et fingerprint de plugin; pause/reprise et
checkpoints; cache hit/miss, environnement et invalidation; états
`skipped_cache`/stale et provenance; cardinalités des handlers; opérations à
effets de bord; et présentation des pertes/inverses. Les tests automatisés,
builds, imports, CLI, handlers, plugins, médias, E2E et BrowserOS sont également
différés.

La revue statique ne prouve ni le comportement transactionnel sous panne, ni
l’idempotence d’un service externe, ni le confinement d’un plugin. Le cache
reste local aux mêmes IDs d’artefacts et n’est pas une déduplication globale par
contenu.

## Backlog après J5

- **J6 — Packaging reproductible :** ajouter une configuration de paquetage
  (`pyproject.toml`) et un entrypoint/install path documenté afin que les
  commandes opérateur puissent être lancées depuis un checkout ou une
  installation sans dépendre implicitement de `PYTHONPATH=src`. Aucun
  packaging ou parcours CLI n’a été exécuté pendant cette revue.
