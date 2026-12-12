# Revue d’acceptation — Jalon 6

## Portée et statut

Cette grille décrit le contenu intégré sur `main` au commit `2b07611` :
configuration de paquetage, schémas embarqués, documentation checkout/install
et revues statiques runtime/stockage. Elle rapporte seulement des observations
de fichiers et de diffs; elle ne valide pas le fonctionnement d’une
installation.

**Toutes les validations comportementales restent `DEFERRED_USER`.** Aucun
test n’a été écrit ou lancé. Aucun build, installation, import du package
OWOW ou de ses handlers/plugins, CLI, application, runtime, serveur, BrowserOS,
média ou modèle d’IA n’a été exécuté; aucune instance VastAI, téléchargement
ou démo n’a été utilisé. Les fusions Git ont utilisé le helper local
d’orchestration `tools.git_worktree.merge_worker_into_main` via `python3 -c`;
ce helper ne charge ni n’exécute OWOW. Les validations comportementales
attendront l’achèvement du projet et une demande ultérieure de l’utilisateur.

## Grille des preuves et des vérifications différées

| Domaine | Preuve statique observée | Validation comportementale |
| --- | --- | --- |
| Métadonnées de distribution | `pyproject.toml` déclare `owow-content-framework` version `0.1.0`, Python `>=3.10`, source sous `src/`, aucune dépendance runtime, backend de build `setuptools==75.8.0`, et script `owow = owow.operator.cli:main`. Les imports runtime observés sont issus de la bibliothèque standard; la configuration ne déclare aucun codec, modèle ou framework multimédia/IA. | `DEFERRED_USER` — confirmer la construction du paquet, la résolution de setuptools, la compatibilité des versions Python prises en charge et l’entrée `owow` dans un environnement local ultérieur. Le build backend est épinglé, mais aucun verrouillage/interpréteur exact ni build bit-à-bit n’a été vérifié. |
| Ressources JSON Schema | Les six schémas canoniques résident uniquement dans `src/owow/schemas/` : manifeste adaptateur, artefact, pause, manifeste projet, contrat de transformation et run. `pyproject.toml` les déclare comme package-data sous `owow/schemas/*.schema.json`; aucun dossier racine `schemas/` parallèle n’est conservé. | `DEFERRED_USER` — vérifier la présence des six ressources dans une distribution construite/installée et leur résolution par un outil de validation ultérieur. Aucun validateur n’est ajouté au runtime J6. |
| Checkout et installation documentés | `README.md` et `docs/usage/installation.md` distinguent l’usage du checkout (`PYTHONPATH=src`) de l’installation visée par `pip install .`. Les guides indiquent que les commandes, la création de premier manifeste et l’installation ne sont pas vérifiées; ils distinguent le noyau natif des plugins média optionnels et donnent des parcours conditionnels. | `DEFERRED_USER` — suivre le guide seulement après autorisation, sur un environnement de test local, puis confirmer qu’il correspond aux commandes réellement installées. |
| Composants natifs et extensions | Les opérations natives documentées sont structurelles/déterministes pour texte, JSON, CSV et SVG; les sondages média bornés donnent signatures et métadonnées sans décoder ou rendre. Le rendu vidéo, l’analyse sémantique, l’OCR, la transcription et l’analyse 3D lourde exigent des plugins appropriés. Les formats inconnus restent opaques. | `DEFERRED_USER` — vérifier les parcours avec les adaptateurs présents et constater les blocages explicites en l’absence de plugin ou de dépendance. |
| Exemples bidirectionnels et pertes | Les parcours texte→spécification→3D→vidéo et 3D→vidéo→métadonnées/images→texte sont conditionnels aux contrats et plugins. Les guides disent qu’une vidéo aplatie ne restaure pas la géométrie 3D et qu’un texte extrait pour guider une nouvelle création n’est pas un inverse exact. | `DEFERRED_USER` — confirmer qu’un plan réel montre les pertes, estimations, opérations optionnelles et inverses effectivement déclarés, sans promesse universelle. |
| Frontières d’import et consentement | `docs/architecture/runtime_security_audit.md` examine les imports standard-library, la découverte lazy, le fingerprint d’entrypoint/package/dépendances et l’activation explicite liée à un digest; l’activation n’est pas persistée entre invocations. La revue ne relève aucun import module-level de moteur média/IA requis. | `DEFERRED_USER` — vérifier qu’aucun entrypoint tiers n’est importé avant consentement et qu’un changement de fingerprint invalide le consentement courant. |
| Isolation et limites de ressources | Les audits disent que les limites bytes/chunks, budgets, politiques réseau/GPU, fingerprints et approvals sont des contrôles déclaratifs ou applicatifs. Un plugin Python et ses dépendances s’exécutent in-process; aucune isolation RSS/CPU, sandbox, timeout strict universel ou maîtrise des effets d’un code tiers n’est revendiquée. Le coût externe réel doit être contrôlé par l’opérateur. | `DEFERRED_USER` — évaluer une exécution réelle uniquement avec des plugins de confiance; toute borne dure nécessitera ultérieurement un superviseur/isolation adapté. |
| Fichiers, chemins et export | La revue runtime relève des lectures de plan/manifeste bornées, vérification fichier régulier et identité device/inode, `O_NOFOLLOW` lorsqu’il existe, écritures de destination en création exclusive/no-clobber et export par blocs avec vérification de hash. La revue stockage relève aussi le refus de liens symboliques/spéciaux du registre SQLite, manifeste et composants de chemins de cache. | `DEFERRED_USER` — examiner les permissions et erreurs sous les systèmes cibles, les chemins parents non fiables, l’échec en cours d’export et les courses de fichiers. Ces contrôles ponctuels ne sont pas un confinement contre un processus concurrent. |
| SQL, persistance et provenance | `docs/architecture/storage_security_audit.md` décrit SQLite WAL, mutations transactionnelles, paramètres SQL séparés, sauvegarde/réparation du manifeste, verrou humain, lineage, hashes, invalidation, checkpoints vérifiés et réutilisation cache v2 locale. Il relève aussi que fichiers et SQLite ne partagent pas de transaction; plusieurs sorties peuvent rester partielles/non finales après panne. | `DEFERRED_USER` — vérifier les migrations, crashs/concurrence, restauration, sorties multi-artefacts partielles, invalidation de descendants et cohérence des hashes/provenance. |
| Cache et URI distantes | Le cache exige des entrées locales régulières, IDs et hashes exacts, paramètres, versions et environnement complet; les URI distantes sont exclues sans contrat CAS vérifié. Il ne fait pas de déduplication par contenu entre deux IDs différents. | `DEFERRED_USER` — tester plus tard les hits/misses, modifications, symlinks, sorties altérées et refus des sources distantes. |
| Secrets et messages CLI | La revue runtime indique une projection CLI à liste blanche, des messages d’erreur fixes et l’absence de transmission automatique de credentials. Elle note que les champs bruts du registre peuvent néanmoins contenir des métadonnées/messages libres et que les plugins activés partagent l’environnement du processus. | `DEFERRED_USER` — vérifier les sorties CLI et journaux sans données sensibles; ne jamais placer de secrets dans URI, manifestes, paramètres ou messages. |
| Licences | L’inventaire Git local de `projets inspiration initial/musicamical` ne trouve pas de `LICENSE`, `COPYING` ou `NOTICE` global suivi à la racine; la licence du code global reste inconnue et n’est pas inférée. Des fichiers LICENSE distincts s’appliquent à certains soundbanks (notamment CC BY 4.0 pour headroom-piano, CC BY 4.0 pour les échantillons jRhodes3c avec fichiers de contrôle/exemples CC0, et CC0 pour merry-orks); ces licences d’assets ne déterminent pas la licence du dépôt. Le checkout OWOW ne déclare pas non plus de licence globale et `pyproject.toml` ne revendique aucune licence. Aucun code ni asset de cette inspiration n’est repris dans OWOW. | `DEFERRED_USER` — toute réutilisation future exige une vérification de licence par fichier/source et attribution si applicable; l’absence de licence globale n’est pas une autorisation de copier. |

## Statut de validation

La revue de J6 est documentaire et statique. `git diff --check` est le seul
contrôle exécuté sur les changements. La structure TOML, la découverte de
paquets, les JSON Schemas installés, les commandes, l’installation et les
comportements demeurent non vérifiés sans exécution. Le code et les assets de
Musicamical n’ont pas été copiés. Aucun coût ou téléchargement n’a été engagé.
