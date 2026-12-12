# Grille d'acceptation statique — Jalon 2

**Statut de la grille :** les critères restent tous `À VÉRIFIER`. Le noyau est
en cours de développement; cette grille ne constitue ni une preuve
d'exécution, ni un rapport de tests.

## Portée de cette revue

Conformément au cahier des charges, cette étape n'ajoute ni n'exécute de test.
Le projet, ses commandes, son stockage, ses plugins et son planificateur ne
seront pas lancés avant l'achèvement du framework. Aucun build, CLI, serveur,
rendu média, modèle d'IA ou service VastAI ne fait partie de cette revue.

Les API `PlanResult` et `ProjectStore` sont les interfaces proposées pour
relier les modules `graph`, `storage` et `presentation`; la présence de leurs
noms dans cette grille ne signifie pas que leur implémentation est terminée.

## Critères

| Critère | Preuve statique attendue | Décision future |
| --- | --- | --- |
| Contrats orientés séparés | Un `TransformContract` déclare une seule direction parmi `analyze`, `synthesize`, `convert`, `package`, avec entrées et sorties selon le schéma. L'analyse et la synthèse sont des contrats distincts. | `À VÉRIFIER`. Rejeter toute inversion implicite par simple permutation des ports. Un retour n'est planifiable que si un contrat correspondant existe. |
| Planification source → cible dans le graphe | Le planificateur utilise les formats/types des `Artifact`, les ports et les sorties des contrats; il n'impose pas l'ordre historique T0–T9. Le résultat liste les contrats retenus. | `À VÉRIFIER`. Chaque maillon doit être relié par des formats compatibles. |
| Hyperarêtes et cardinalités | La préparation d'un contrat multi-entrées vérifie que chaque port requis atteint `min_artifacts`, ne dépasse pas `max_artifacts` et que les ports optionnels n'empêchent pas à tort le plan. Les sorties multiples peuvent alimenter des étapes différentes. | `À VÉRIFIER`. Un seul input présent ne doit pas satisfaire une hyperarête qui en exige plusieurs. Les artefacts produits par une même opération doivent apparaître dans la dépendance de plan correspondante. |
| Registre de plugins et chargement paresseux | Les métadonnées indiquent plugin, version, opérations, capacités, formats et dépendances sans importer l'implémentation. Le chargement n'est déclenché que par une demande explicite hors de la phase de planification. | `À VÉRIFIER`. Planifier ou lister les plugins ne doit déclencher ni import lourd, ni téléchargement, ni exécution. |
| Capacités et plugins disponibles | Le plan tient compte des plugins enregistrés/activés, des capacités fournies/requises et des plugins exclus dans le manifeste. | `À VÉRIFIER`. Une capacité absente rend le chemin bloqué avec un motif lisible. |
| Ressources, réseau, GPU et budget | Le plan examine `requirements`, `cost_profile` et `resource_policy`; mémoire au-dessus de la limite, réseau/GPU interdits ou coût externe supérieur au plafond bloquent l'étape. Si le coût est absent, il s'affiche « non estimé », jamais gratuit. | `À VÉRIFIER`. Les limites par défaut restent sobres et fail-closed pour réseau/GPU/coût externe. Un coût estimé à `0` doit être distinct d'un coût inconnu. |
| Blocages explicatifs | Un `PlanResult` distingue état prêt/bloqué, étapes, avertissements et diagnostics (`blockers`). La présentation décrit format non supporté, plugin/capacité/dépendance absent, port requis non satisfait ou limite de ressource dépassée. | `À VÉRIFIER`. Ne pas renvoyer un plan prêt s'il manque un prérequis obligatoire. |
| Format opaque | `ProjectStore` peut enregistrer un artefact inconnu avec `kind=unknown`, format/MIME/URI connus, et l'exporter sans prétendre le décoder. Aucun contrat non compatible n'est inventé. | `À VÉRIFIER`. L'extension d'un nom de fichier seule ne doit pas établir la compatibilité. |
| Hash, owner, lock et provenance | `Artifact` stocke owner, `locked`, `overwrite_policy`, hash de contenu lorsqu'il est disponible et provenance (`origin`, sources, `TransformRun`). Le hash local est calculé par flux plutôt qu'en chargeant tout le fichier en mémoire. | `À VÉRIFIER`. Un artefact humain est verrouillé; l'ajout d'un dérivé crée un nouvel artefact/version et ne remplace jamais l'entrée. |
| Registre et manifeste persistants | L'API `ProjectStore` lit/écrit un manifeste versionné conforme à `project-manifest.schema.json` et référence `artifact_ids`, cibles, politiques de ressources, runs et checkpoints. Les mises à jour sont atomiques/transactionnelles. | `À VÉRIFIER`. Les identifiants référencés doivent correspondre à des enregistrements persistés; les champs suivent les noms des schémas. |
| Runs, checkpoints et reprise | Chaque `TransformRun` consigne références et versions de contrat/plugin, paramètres, hashes d'entrée et statut. Les checkpoints indiquent le run, la version de format et la référence/hash de leur état. Une entrée modifiée rend les descendants obsolètes. | `À VÉRIFIER`. La reprise repart du dernier run achevé si aucun checkpoint compatible n'existe. |
| Cache déterministe | Une clé de cache inclut les versions contract/plugin, les hashes d'entrées, les paramètres normalisés et l'environnement déclaré pertinent. Les résultats non déterministes/non cacheables ou invalidés ne sont pas réutilisés. | `À VÉRIFIER`. Un cache hit exige correspondance exacte de la clé et un run réussi; un hash différent doit provoquer un miss/invalidation. |
| Planificateur sans exécution | Les modules calculent et présentent un plan; l'appel ne lance ni renderer ni code de plugin et ne modifie aucun artefact. | `À VÉRIFIER`. La création d'un plan ne doit pas créer un `TransformRun` exécuté ni écrire dans un chemin de sortie. |
| Dépendances du noyau | Les modules `graph`, `storage` et `presentation` peuvent être inspectés avec la bibliothèque standard; aucune dépendance GPU, média, modèle, réseau ou service tiers n'est obligatoire à l'import du noyau. | `À VÉRIFIER`. Toute extension lourde reste optionnelle et chargée à la demande. |

## Revue des interfaces proposées

- `PlanResult` devrait être un résultat de planification pur avec, au minimum,
  `status`, `target`, `steps`, `blockers` et `warnings`. Chaque étape doit
  exposer le contrat et le plugin/version choisis, les ports et artefacts
  correspondants, ressources/coût estimés, exigences et pertes. Le formateur
  de `presentation` doit accepter ce résultat sans exécuter d'opération.
- `ProjectStore` devrait exposer des opérations séparées de chargement/sauvegarde
  du manifeste, inscription/lecture/listage d'artefacts, journalisation de runs,
  gestion de checkpoints, calcul de clé et recherche de cache. L'inscription
  ne doit pas lancer de transformateur.
- Ces noms décrivent l'interface attendue; leur cohérence entre modules doit
  encore être inspectée lorsque les branches d'implémentation seront intégrées.

## Limites

La lecture de code, la comparaison avec les schémas et la vérification des diffs
peuvent repérer des incohérences, mais elles ne prouvent pas le bon déroulement
des transactions, le comportement du graphe, la reprise, l'invalidation ni la
protection des fichiers sur disque. Ces preuves sont différées jusqu'à la fin
du développement, conformément à la demande utilisateur.
