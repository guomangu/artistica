# Revue statique du stockage et des schémas

## Portée

Revue de code et de schémas sur le stockage local OWOW, les chemins d’artefacts,
la provenance, les checkpoints et le cache. Aucun projet n’a été ouvert ni
exécuté pendant cette revue. Les schémas canoniques sont sous
`src/owow/schemas/` afin d’être distribués avec le paquet; il n’existe pas de
copie parallèle à la racine. Le `$ref` relatif du manifeste d’adaptateur reste
résolu dans ce même ensemble.

## Garanties observées

- SQLite est l’index transactionnel du projet, en mode WAL, avec un délai
  d’attente d’écriture de 30 secondes et `BEGIN IMMEDIATE` pour les migrations
  et mutations. La migration de version 1 vers 2 ajoute le marqueur de pause
  one-shot, identifié par le digest exact du plan. Les paramètres SQL sont
  transmis séparément; les requêtes ne construisent pas leur SQL à partir de
  valeurs d’artefacts.
- SQLite est la source de vérité du manifeste. Son instantané JSON est écrit
  dans un fichier temporaire du même dossier, synchronisé puis remplacé
  atomiquement. Une lecture répare l’instantané s’il diffère de l’enregistrement
  transactionnel. Si un instantané existe sans index, `initialize()` l’importe;
  un mapping fourni en parallèle doit correspondre sur ses champs explicites,
  sinon l’initialisation échoue au lieu d’écraser le fichier.
- Les enregistrements sont normalisés avec des champs fermés. Les artefacts
  humains sont forcés à `locked=true` et `overwrite_policy=never`; un identifiant
  existant ou une URI déjà attribuée ne peut pas être remplacé par un contenu
  différent.
- Les sorties runtime sont dérivées par le store, copiées en blocs de 1 Mio,
  bornées par `max_bytes` quand le runtime le fournit, hashées et publiées sans
  clobber par lien atomique. Le store contrôle l’owner, le verrou, les entrées
  encore hashées et la provenance liée au run. Les lignes de filiation
  permettent d’invalider les runs et descendants après changement d’une source.
- Les lecteurs de contenu n’ouvrent que les chemins locaux du projet et bornent
  la taille de chaque lecture. Les URI distantes ne sont jamais récupérées. Le
  cache v2 n’accepte que des fichiers locaux réguliers et des empreintes
  complètes; la source, les entrées, les paramètres, l’environnement et chaque
  sortie sont revalidés avant d’enregistrer un hit. Les URI distantes, les
  environnements incomplets et les chemins avec liens symboliques sont
  inéligibles au cache.
- Les checkpoints référencent des fichiers locaux avec SHA-256; leurs octets
  sont revérifiés avant reprise. Les schémas décrivent manifestes, artefacts,
  contrats, runs, pauses et manifestes d’adaptateur avec des champs stricts.

## Corrections de chemin dans J6

La résolution des fichiers de cache contrôlait auparavant uniquement le
dernier composant. Elle refuse maintenant les liens symboliques dans chacun des
composants entre la racine du projet et le fichier, ainsi que les répertoires,
chemins hors projet et fichiers spéciaux. L’ouverture du registre refuse aussi
un `.owow`, un `index.sqlite3` ou un fichier auxiliaire SQLite qui serait un
lien symbolique ou un objet non régulier. Le chemin géré
`project-manifest.json` est également refusé s’il s’agit d’un lien symbolique ou
d’un fichier spécial.

Ces contrôles sont des vérifications ponctuelles. Ils ne constituent pas une
protection contre un processus concurrent qui remplace un composant du chemin
entre le contrôle et l’ouverture; le store n’utilise pas un confinement par
descripteurs de répertoire. Les fichiers de registre héritent également des
permissions du système et de l’umask; OWOW ne fixe pas une politique de partage
multi-utilisateur.

## Import local d'une étape distante (J129)

`remote-plan archive-stage` traite un stage déjà reçu sur l'hôte local. Le
contrat sépare les sources des destinations : l'inventaire versionné ne donne
que les `source_path` relatifs et leurs IDs d'artefacts/checkpoints; le plan
fournit les destinations et le répertoire d'archive. `stage.archive_directory`
est déjà un chemin canonique complet comme `workspace/media/02_analysis`
depuis `<workspace-root>`, soit `../media/02_analysis` depuis le CWD checkout;
il ne faut pas le préfixer une seconde fois avec `workspace/media/`. La
validation de cet import contrôle la structure et les
références du plan sans refaire le prévol de fraîcheur du devis ni appeler le
fournisseur.

La copie est plafonnée par le total en octets explicitement fourni; les
entrées régulières des dossiers de checkpoints sont précomptées avant copie.
Les artefacts source sont des fichiers réguliers. Un checkpoint peut venir
d'un fichier, placé sous son `local_path` au nom déterministe
`checkpoint-<sha256(checkpoint_id)>.bin`, ou d'un dossier dont les fichiers
réguliers sont copiés récursivement en conservant leurs chemins relatifs.
Chaque fichier est vérifié par taille et SHA-256. La publication sans clobber
est atomique par fichier. Les collisions de destination artefact/checkpoint
ne sont admises que si le chemin relatif source exact est identique; les
références sont alors fusionnées.

Le manifeste est partagé à `workspace/media/<archive.manifest_file>` et porte
une entrée par stage. Il est publié après la vérification de toutes les sorties
et checkpoints, puis mis à jour atomiquement pour un stage idempotent. Un
manifeste existant doit être valide pour l'importateur et le même plan, sinon
l'import bloque. Une cible existante n'est réutilisée que si ses octets sont
identiques; les copies déjà vérifiées restent disponibles après un échec
partiel pour permettre une nouvelle invocation. Les liens symboliques,
fichiers spéciaux, traversées, collisions entre chemin source local et
destination et chemins non confinés sont refusés. Cette organisation n'est
pas une transaction tout-ou-rien couvrant toutes les sorties : elle préserve
une reprise idempotente et ne publie pas un manifeste de succès incomplet.

L'entrée d'archive matérialise les champs requis par `archive.manifest_fields`,
notamment les paramètres/prompts, les artefacts avec types/formats, les
checkpoints, les versions/licences des composants, le snapshot de devis,
`created_at` (heure d'écriture du manifeste local) et `copy_verification`. Le
champ `logs` ne liste que les sorties déclarées dont `kind` vaut exactement
`log` ou `log_file`; les autres journaux doivent être déclarés comme artefacts
ou inclus dans un checkpoint. Les dossiers de checkpoint vides ou contenant un
sous-dossier vide sont refusés. Le verrou interne persistant
`workspace/media/.owow-archive.lock` reste caché et privé.

Le fingerprint d'un stage exclut le devis et le plan de coûts
(`provider_offer`/`cost_plan`), mais inclut les données du stage, notamment
`execution.provider_id`, et les artefacts/composants référencés. Une simple
revalidation du devis conserve donc le `plan_id`, le manifeste et les étapes
archivées, avec leur snapshot de devis initial. Toute modification des données
du stage ou des artefacts/composants référencés (par exemple paramètres,
prompts ou sorties) demande un nouveau `plan_id`, un `manifest_file` distinct
et des chemins d'archive versionnés; une étape de correction ajoutée reçoit un
`stage_id` distinct. Le statut CLI `indeterminate` (code `2`) indique qu'une
publication atomique du manifeste n'a pas pu être confirmée et ne fournit pas
de SHA-256 confirmé.

Ces garanties sont examinées en lecture statique pour J129. Elles ne démontrent
pas le comportement contre des courses filesystem en exécution; la commande,
les copies et la reprise restent à valider ultérieurement.

## Schéma du manifeste d'archive (J130)

`src/owow/schemas/remote-media-archive-manifest.schema.json` publie la forme
Draft 2020-12 du format d'archive J129; sa version `_MANIFEST_VERSION` est
`1.0.0`, séparée de la version du plan. L'objet racine du manifeste, validé par
un schéma strict, contient exactement
`schema_version`, `plan_id`, `plan_schema_version`, `manifest_file` et `stages`.
Chaque stage record expose exactement `plan_id`, `schema_version`, `stage_id`,
`archive_directory`, `plan_snapshot_sha256`, `stage_fingerprint_sha256`,
`artifact_ids`, `artifacts`, `relative_paths`, `sizes`, `sha256`, `media_types`,
`formats`, `parameters`, `prompts`, `component_versions`, `licenses`, `logs`,
`checkpoints`, `created_at`, `offer_id`, `quote_id`, `quoted_at`, `valid_until`,
`revalidated_at`, `copy_verification` et `files`.

Les objets d'artefact ont `artifact_id`, `relative_path`, `size_bytes`,
`sha256`, `media_type`, `format`; les objets checkpoint ont `checkpoint_id`,
`local_path`, `reason`, `source_path`; les logs ont `artifact_id`,
`relative_path`, `size_bytes`, `sha256`. Chaque élément de `files` et de
`copy_verification` a `target_path`, `artifact_ids`, `checkpoint_ids`,
`size_bytes`, `sha256`, `copy_verified`. `component_versions` contient
`component_id`/`version`, `licenses` contient `component_id`/`license`; les
prompts suivent la forme déclarée par le plan (`prompt_id`, `text`, `sha256`
facultatif ou nul). Les champs de quote `offer_id`, `quote_id`, `quoted_at`,
`valid_until`, `revalidated_at` sont copiés comme strings/null; `created_at`
est une date-heure UTC d'écriture du stage record. Les objets `parameters`
restent ouverts comme les données de paramètres du plan.

Les `maxItems: 10000` du JSON Schema s'appliquent séparément à chaque tableau
et stage; ils ne plafonnent pas la somme des entrées dans le manifeste entier.
Le lecteur J129 applique en plus `_MAX_ENTRIES = 10_000` au total des entrées
`files` de toutes les étapes. Cette limite globale cumulative est une règle
runtime qu'un `maxItems` local ne peut exprimer.

Le JSON Schema ne peut pas exprimer seul les relations que le lecteur local
contrôle : égalité de `files` et `copy_verification`; appartenance des IDs au
plan/stage et couverture exacte des sorties/checkpoints; relation entre chaque
artefact, sa cible, taille, hash, média et format; liens entre checkpoint,
`local_path` et fichiers copiés; recalcul du fingerprint; ni hash des octets
présents sur le disque. Les quote fields consignent les valeurs de plan lors de
l'archive, sans validation de fraîcheur de devis. Un schéma valide est donc une
validation de structure seulement. J132 a ajouté le schéma versionné à
l'allowlist de `schema_validation.py`; J158 branche maintenant le validateur
local dans `archive-stage` pour le manifeste lu et celui fusionné : le manifeste
existant est validé avant un retour idempotent, et le candidat fusionné avant sa
publication atomique. Dans les deux chemins, cette vérification reste un
complément de `_validate_manifest_and_files` et des contrôles filesystem de
`archive.py`.

Le validateur utilise l'extra déjà optionnel `.[remote-preflight]`. Si
l'instance ne respecte pas le schéma, si le schéma local est invalide ou si le
validateur/la dépendance est indisponible, l'import échoue fermé avec une
erreur d'archive générique; aucun diagnostic interne n'est divulgué et aucun
manifeste de succès n'est publié. Cette intégration ne crée pas de dépendance
obligatoire ni de nouvelle version du schéma.

Le manifeste local n'est pas signé et ne démontre pas l'authenticité ou
l'origine des fichiers : les hashes prouvent uniquement l'égalité d'octets
constatée par l'importeur local au moment du contrôle. La comparaison avec
[in-toto Statement](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md)
(sujet/digest/prédicat versionné) et [SLSA Build Provenance v1.2](https://slsa.dev/spec/v1.2/build-provenance)
(entrées, exécution, sorties) est conceptuelle. Les licences ont été vérifiées
dans les sources primaires : [Apache-2.0 in-toto](https://github.com/in-toto/attestation/blob/main/LICENSE)
et [Community Specification License 1.0 SLSA](https://github.com/slsa-framework/slsa/blob/main/LICENSE.md).
Aucun code ni dépendance de ces projets n'est repris.

J130 est revu statiquement seulement : aucune assertion comportementale ne
remplace les scénarios différés. Readiness **NON ÉVALUÉE**, gate fermé,
validation et tests **`DEFERRED_USER`**.

## Limites à garder visibles

- Les écritures SQLite et les fichiers ne forment pas une transaction commune.
  Un arrêt peut survenir entre la publication d’un fichier, son inscription
  comme artefact, son rattachement au run et l’instantané du manifeste. La
  reprise idempotente réconcilie les identifiants connus, mais une publication
  de plusieurs sorties n’est pas tout-ou-rien. Les sorties partielles doivent
  rester marquées non finales jusqu’à vérification et reprise.
- `PRAGMA foreign_keys=ON` est activé, mais les tables actuelles s’appuient
  principalement sur des validations applicatives et ne déclarent pas de
  contraintes de clé étrangère pour toute la filiation. Les appels normaux
  vérifient les références avant écriture; une corruption SQLite manuelle reste
  hors de cette garantie.
- Le hash de fichiers est fait par blocs, mais le store n’impose pas de plafond
  total universel de taille, de durée CPU ou de RSS. La limite d’un lecteur borne
  chaque lecture, pas le volume cumulé ni le travail d’un plugin. Le code tiers
  s’exécute dans le processus; SQLite, les budgets déclarés et les approvals ne
  sont pas une sandbox ni une garantie de confinement réseau/GPU.
- Les métadonnées, extensions et messages de panne sont des données locales
  libres dans leurs champs respectifs; le store ne supprime pas les secrets.
  Ne pas placer de credentials dans les URI, manifestes, paramètres ou messages.
  La projection CLI en liste blanche réduit l’exposition de ses rapports, mais
  les données brutes du registre ne sont pas un format d’export public sûr.
- Le cache ne fait pas de déduplication par contenu entre deux IDs d’artefact
  distincts. Il reste local au projet, exclut les URI distantes sans contrat CAS
  vérifié et ne s’applique qu’aux runs déterministes, cacheables et sans effets
  de bord.

## Inspirations et licence

Le dépôt local `projets inspiration initial/musicamical` ne contient pas de
fichier global `LICENSE`, `COPYING` ou `NOTICE` suivi à sa racine; certains
soundbanks ont des licences propres à ces assets. Aucune licence globale du
code source n’est donc présumée. Ce travail ne reprend aucun code, modèle ou
asset de cette inspiration.

## Statut de validation

Revue statique seulement. `git diff --check` est le seul contrôle autorisé pour
ce jalon. Les migrations, les chemins et les comportements transactionnels
restent à valider après achèvement et demande ultérieure de l’utilisateur.
