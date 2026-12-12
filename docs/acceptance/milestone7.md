# Revue d’acceptation — Jalon 7

## Portée et statut

Cette grille couvre l’initialisation locale d’un projet par le CLI. La revue
J7 est documentaire et statique : elle vérifie les contrats, chemins de code et
diffs intégrés, sans invoquer de commande OWOW.

**Toutes les validations fonctionnelles restent `DEFERRED_USER`.** Aucun test
n’est ajouté ou lancé. Aucun build, installation, import du package OWOW, CLI,
application, runtime, handler, plugin, serveur, BrowserOS, média, modèle d’IA,
instance VastAI, téléchargement ou démo n’est exécuté. BrowserOS est sans
objet pour cette commande CLI. Les validations comportementales attendront
l’achèvement du projet et une demande ultérieure de l’utilisateur.

## Contrat statique attendu

Depuis un checkout, la commande documentée est :

```sh
PYTHONPATH=src python -m owow --project ./mon-projet init
```

Depuis une installation, elle est :

```sh
owow --project ./mon-projet init
```

La configuration de paquetage J6 déclare déjà le script console `owow` et le
module `owow.__main__`. La présence statique des points d’entrée n’est pas une
preuve de lancement ou d’installation réussis.

Les valeurs par défaut attendues dans le manifeste `schema_version` `1.0.0`
sont :

- `project_id`: slug stable du basename résolu, jamais du chemin complet :
  NFKD, translittération ASCII (les caractères non ASCII non translittérables
  sont ignorés), minuscules, remplacement de chaque suite hors `[a-z0-9]` par
  `-`, retrait des tirets de bordure, limite de 64 caractères puis nouveau
  retrait des tirets de bordure. Si le résultat est vide ou invalide, le
  fallback fixe est `owow-project`;
- `title`: basename en NFC, avec caractères Unicode de catégorie `C` ou
  whitespace convertis en espaces, runs whitespace collapsés, espaces de
  bordure retirés puis limite de 240 caractères. Si le résultat est vide, le
  fallback fixe est `Nouveau projet OWOW`;
- overrides facultatifs avec `init --project-id ID --title TITLE` : l'ID
  remplace le slug et est validé strictement selon le schéma (sans
  sanitization); le titre remplace la valeur dérivée, est normalisé en NFC,
  rogné et validé sur 1–240 caractères sans caractères de contrôle. Les
  erreurs n'incluent pas les valeurs refusées;
- `created_at`: instant de création UTC au format ISO 8601, avec suffixe `Z`;
- `artifact_ids` et `desired_outputs`: listes vides;
- `human_input_policy`: `default_locked=true`, `overwrite_mode="never"` et
  `unlock_requires_explicit_action=true`;
- `resource_policy`: réseau et GPU désactivés et coût externe maximal nul.

Après une initialisation réussie du dossier `mon-projet`, sans overrides, le
rapport JSON exact attendu est :

```json
{"manifest_name":"project-manifest.json","project_id":"mon-projet","status":"initialized"}
```

Le champ `project_id` contient le slug effectif ou l'override validé. Le
rapport ne contient jamais le chemin complet, le titre libre, une métadonnée
de fichier ou un secret.
Une erreur d’état préexistant est envoyée sur stderr sous la forme JSON
suivante, sans le chemin fourni :

```json
{"code":"ProjectAlreadyInitializedError","message":"Le projet contient déjà un registre ou un manifeste; aucun fichier n'a été modifié.","status":"error"}
```

La commande doit échouer sans modifier un manifeste, registre SQLite, fichier
ou donnée préexistants, y compris si l’état est incompatible. Un dossier de
projet inexistant peut être créé; les fichiers sans rapport présents dans un
dossier existant doivent être préservés. Le manifeste vide conserve les
protections humaines et les politiques de ressources prudentes.

Le manifeste JSON et le registre SQLite ne partagent pas de transaction. Une
interruption après la création du registre peut donc laisser un état partiel.
L'init ne doit pas supprimer cet état ni rejouer automatiquement par-dessus;
il doit le signaler comme préexistant. La sauvegarde, l'inspection et toute
récupération manuelle de cet état restent prudentes et différées.

## Grille des preuves et vérifications différées

| Domaine | Contrôle statique J7 | Validation fonctionnelle |
| --- | --- | --- |
| Découvrabilité CLI | Vérifier le sous-parseur `init`, le dispatch vers le service et la présence des deux formes de commande dans le guide checkout/installation. | `DEFERRED_USER` — invoquer l’aide et `init` seulement après autorisation; vérifier la distribution installée et `python -m owow`. |
| Defaults du manifeste | Comparer le slug/titre dérivés, leurs règles de fallback, la validation des overrides et le manifeste construit au contrat ci-dessus et au schéma `project-manifest.schema.json`; vérifier l’horodatage UTC généré et les champs réseau/GPU/coût sûrs. | `DEFERRED_USER` — examiner le manifeste écrit et le registre initialisé pour des basename ASCII, Unicode, vide, racine et overrides valides/invalides. |
| No-clobber et état existant | Vérifier que le service utilise un chemin strict de création et refuse manifeste/registre préexistants avant de les migrer, réparer, remplacer ou modifier. Confirmer que l’erreur est fixe et sans chemin. | `DEFERRED_USER` — préserver octet pour octet les fichiers préexistants lors des cas nominal, incompatible, partiel et concurrent; confirmer qu’un crash entre SQLite et snapshot n’est ni supprimé ni rejoué automatiquement et qu’une récupération demande inspection/sauvegarde. |
| Rapport et erreurs | Vérifier l’allowlist JSON et l’absence du chemin, des valeurs brutes ou du message d’exception dans le résultat; comparer les sorties au contrat exact ci-dessus. | `DEFERRED_USER` — vérifier stdout/stderr, codes de sortie et absence de fuite avec des chemins privés et des erreurs d’E/S représentatifs. |
| Dépendances et effets | Vérifier statiquement que la commande ne déclare aucune nouvelle dépendance runtime et n’active ni plugin, handler, transformateur ou média. | `DEFERRED_USER` — confirmer dans un environnement local sobre qu’aucun paquet optionnel ni effet de transformation n’est déclenché. |
| Documentation | Vérifier que README et guide d’installation donnent les procédures premier projet en checkout et installé sans script Python manuel, et précisent les refus en cas d’état existant. | `DEFERRED_USER` — suivre les deux procédures après autorisation, sans supposer la réussite des exemples avant cela. |

## Statut de validation

La revue de ce jalon est statique. `git diff --check` est le seul contrôle
exécutable autorisé sur les changements. Aucun comportement, message réellement
émis, non-écrasement, initialisation SQLite, compatibilité du manifeste,
installation ou point d’entrée n’est déclaré vérifié. Tous ces critères restent
`DEFERRED_USER` jusqu’à une demande ultérieure de validation concrète.
