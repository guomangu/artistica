# Revue d'acceptation — Jalon 2

## Portée et statut

Le noyau du graphe, du registre de projets et de présentation est maintenant
intégré dans `src/owow/`. Cette revue a inspecté son code, ses exports et leur
alignement avec les schémas canoniques de `src/owow/schemas/` dans le checkout
(`owow/schemas/` dans le paquet installé). Elle est **statique** : aucune ligne
ne vaut validation d'un comportement en exécution.

Conformément à la demande utilisateur, aucun test, build, projet, CLI, serveur,
rendu multimédia, modèle d'IA ou service VastAI n'a été lancé. Les validations
exécutables restent à faire après l'achèvement du framework.

## Éléments inspectés statiquement

| Sujet | Éléments présents et inspectés | Limite de cette revue |
| --- | --- | --- |
| Contrats et types | `src/owow/graph/types.py` définit `Artifact`, `TransformContract`, ports multi-artifacts, `PluginDescriptor`, politiques, `PlanStep`, `PlanResult`; les `to_dict()` emploient les noms de champs du manifeste et contrats versionnés. | La conformité de chaque objet avec JSON Schema n'a pas été validée par un validateur Draft 2020-12 ni par des exemples exécutés. |
| Orientations et inverse | `TransformRegistry.inverse_for()` ne renvoie que le contrat explicitement cité par `inverse_contract_id` si `reversible` est vrai. Le planner parcourt les contrats déclarés dans leur orientation; aucune permutation automatique des ports n'est implémentée. | Il reste à vérifier par exécution que les graphes de contrats aller/retour produisent les chemins attendus pour de vrais artefacts. |
| Hyperarêtes | `TransformationPlanner._match_inputs()` associe des artefacts distincts aux ports, vérifie les minima/maxima et laisse les ports optionnels vides; la recherche applique une opération seulement quand les entrées requises sont satisfaites. Les sorties planifiées peuvent alimenter des étapes suivantes. | Les combinaisons complexes, les cycles, les ambiguïtés et les limites de recherche n'ont pas été exercés sur des graphes de référence. |
| Recherche de chemin et blocages | `TransformationPlanner.plan()` explore les contrats, construit les sorties typées et retourne `PlanResult` avec `status`, `target`, `steps`, `blockers`, `warnings` et les sources. Des diagnostics nomment les contrats, plugins, capacités ou prérequis manquants; des bornes `max_states` et `max_steps` limitent la recherche. | La complétude, l'ordre de préférence, les diagnostics pour tous les cas impossibles et la performance ne sont pas prouvés sans exécution. |
| Plugins et chargement paresseux | `PluginRegistry` catalogue les descriptors et capacités; la découverte et le planner n'appellent pas le loader. Le seul chemin d'import est `load_explicitly()`, invoqué sur demande explicite. | L'absence réelle d'import indirect et le comportement de loaders tiers n'ont pas été mesurés. Aucun plugin externe n'a été chargé. |
| Ressources, coûts et pertes | `ResourcePolicy` fixe les valeurs locales par défaut à 8192 Mo, réseau/GPU désactivés et budget externe à 0. Le planner vérifie plugin/capacités, packages obligatoires, ressources, coût/devise, déterminisme et profil de pertes; un coût absent produit un blocage « non estimé », pas un coût nul. | Les conversions de devise, estimations, plafonds et combinaisons de contraintes n'ont pas été exécutés. Les valeurs estimées dépendent des contrats des plugins. |
| Stockage du projet | `src/owow/storage/store.py` expose `ProjectStore.initialize()`, `load_manifest()`, `save_manifest()`, ainsi que les opérations de registre d'artefacts, runs et checkpoints. Les écritures SQLite sont transactionnelles; le manifeste JSON est remplacé atomiquement. | Reprise après crash, verrous concurrents, migration SQLite et cohérence base/manifeste lors d'une panne ne sont pas validés en exécution. La validation métier est locale au store, pas une preuve de conformité complète à JSON Schema. |
| Hash et artefacts humains | `storage/hashing.py` calcule SHA-256 en blocs bornés. L'inscription vérifie l'empreinte d'un fichier local lorsqu'il existe; `owner=human` est forcé à `locked=true`/`overwrite_policy=never`. Un ID ou URI existant avec contenu différent est refusé; l'inscription ne copie ni ne modifie les octets. | L'absence d'écrasement face aux liens symboliques, courses d'écriture ou processus externes doit être vérifiée par des essais dédiés ultérieurs. Le temps et la mémoire consommés sur de gros médias restent inconnus. |
| Provenance et invalidation | Les dérivés conservent leurs sources et `transform_run_id`; le store maintient les liens de lignée, vérifie les artefacts et marque les descendants périmés lorsqu'une source change. | L'invalidation transitive après changements de vrais fichiers et la cohérence de tous les états de run doivent être confirmées sur un jeu de scénarios exécutés. |
| Runs, checkpoints et cache | `prepare_transform_run()` prépare un enregistrement sans transformer les données; le store journalise les transitions de run. Les checkpoints sont liés à un run/contrat/version et empreinte. `find_cached_run()` exige un run réussi, cacheable/déterministe, des hashes d'entrées, versions, paramètres et environnement compatibles ainsi que des sorties encore vérifiables. | Persistance au redémarrage, éviction, invalidation complète, hits/misses et vérification des octets n'ont pas été exécutés. Aucun transformateur ni reprise réelle n'a été lancé. |
| Formats opaques | L'API du registre permet de conserver un artefact avec son type/MIME/format déclarés; aucun parseur média n'est appelé à l'inscription. Le planner ne peut choisir que des contrats déclarant des ports compatibles. | La préservation/export d'un format inconnu et les cas d'URI non locales sont à valider ultérieurement. |
| Présentation | `src/owow/presentation/plan.py` expose `format_plan()` et `format_blockers()`; le formateur lit la structure `PlanResult` ou un mapping et affiche ports, ressources, coûts, pertes et blocages sans importer `graph`/`storage` ni manipuler des fichiers. `docs/usage/graph-planning.md` précise que le plan n'exécute rien. | L'affichage réel d'objets issus du planner et l'accessibilité de futures interfaces ne sont pas vérifiés. |
| Dépendances du noyau | Les imports inspectés sous `src/owow/` sont la bibliothèque standard et les modules internes. L'import `importlib` n'est utilisé que pour le chargement explicite d'un plugin. | Aucun audit automatique de dépendances ni mesure de consommation mémoire/CPU n'a été exécuté. |

## Interfaces actuellement présentes

- **Graphe :** `PluginRegistry`, `TransformRegistry`, `TransformationPlanner`,
  `plan_transformations`, `Artifact`, `TransformContract`, `PlanResult` et
  `PlanStep`, exportés par `src/owow/graph/__init__.py`.
- **Stockage :** `ProjectStore` expose notamment `register_artifact()`,
  `get_artifact()`, `list_artifacts()`, `verify_artifact()`,
  `invalidate_descendants()`, `prepare_transform_run()`, `record_run()`,
  `transition_run()`, `record_checkpoint()`, `latest_checkpoint()` et
  `find_cached_run()`.
- **Présentation :** `format_plan()` et `format_blockers()` sont des fonctions
  pures d'affichage; elles ne démarrent pas le plan.

Ces signatures ont été lues dans le code intégré; leur interopérabilité et
leurs effets à l'exécution restent à valider.

## Contrôles reportés

À la fin du développement, vérifier les cas nominaux et d'erreur pour :

1. chemin création et chemin déconstruction avec contrats explicitement
   orientés, plus un inverse absent;
2. hyperarête à plusieurs entrées, cardinalités limites et sorties multiples;
3. blocages successifs plugin, capacité, dépendance, RAM, réseau, GPU, coût
   inconnu et devise;
4. manifeste persistant, inscription humaine verrouillée, collision d'ID/URI,
   hash modifié et invalidation des dérivés;
5. checkpoints valides/modifiés, cache hit/miss après changement d'entrée,
   paramètres, versions ou environnement;
6. planification/presentation répétées sans chargement de plugin ni lancement
   de transformation.

Les comportements précédents sont des objectifs de vérification, pas des
résultats constatés dans cette revue statique.
