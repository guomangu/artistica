# Revue d’acceptation — Jalon 8

## Portée et statut

Cette grille fixe l’acceptation de l’enregistrement d’un fichier local déjà
placé dans le projet. Le contrôle autorisé est documentaire et statique : il
porte sur les diffs, contrats et chemins de code. Il ne valide pas le
comportement d’une commande OWOW.

**Toutes les validations fonctionnelles restent `DEFERRED_USER`.** Aucun test
n’est ajouté ou lancé. Aucun build, installation, import du package OWOW, CLI,
application, runtime, handler, plugin, serveur, BrowserOS, média, modèle d’IA,
instance VastAI, téléchargement ou démo n’est exécuté. BrowserOS est sans
objet pour cette commande CLI. Les validations comportementales attendront
l’achèvement du projet et une demande ultérieure de l’utilisateur.

## Contrat CLI attendu

Depuis un checkout configuré avec `PYTHONPATH=src` :

```sh
python -m owow --project ./mon-projet artifact add \
  --path fichiers/document.bin --artifact-id document-original
```

Depuis une installation :

```sh
owow --project ./mon-projet artifact add \
  --path fichiers/document.bin --artifact-id document-original
```

`--path` et `--artifact-id` sont requis. Les métadonnées `--kind`,
`--media-type` et `--format` sont facultatives, avec les valeurs opaques par
défaut `opaque_file`, `application/octet-stream` et `binary`. Des valeurs
fournies remplacent ces valeurs par défaut; elles ne déclenchent aucune
déduction à partir du nom ou de l’extension.

Le fichier doit déjà exister sous le dossier du projet. Le chemin doit être
relatif et canonique. Sont refusés : URI ou source distante, chemin absolu,
traversée `..`, séparateur ou encodage ambigu, composant symbolique, lien ou
fichier spécial, dossier, fichier absent ou chemin qui sort du projet. Les
chemins gérés OWOW sont réservés et refusés, notamment `project-manifest.json`
et tout chemin sous `.owow/`.

Un fichier régulier situé ailleurs dans le projet reste refusé s’il est un
alias hardlink de `project-manifest.json`, de `.owow/index.sqlite3` ou de ses
sidecars `-wal`, `-shm` et `-journal`. La comparaison de `(st_dev, st_ino)` du
fichier protégé et du candidat doit précéder tout appel susceptible de réparer
ou réécrire le snapshot manifeste. Une collision hardlink ne doit donc pas
déclencher la réparation du manifeste avant d’être rejetée.

## Contrat de stockage attendu

La revue statique doit confirmer que le service appelle une API de stockage
spécifique à l’enregistrement humain plutôt que de contourner ses garanties
avec un chemin générique. Cette API doit :

- vérifier tous les composants du chemin sous le projet, refuser les zones
  d’état gérées et comparer `(st_dev, st_ino)` aux fichiers protégés avant
  toute lecture qui pourrait réparer le manifeste; ouvrir ensuite le candidat
  sans suivre de lien symbolique, avec des contrôles fd-relative/no-follow là
  où le système les fournit;
- n’accepter qu’un fichier régulier et hacher le même descripteur ouvert par
  blocs de taille bornée, en calculant SHA-256 et la taille;
- comparer les informations de fichier avant et après lecture et revérifier
  identité, type, taille et stabilité du chemin; refuser un changement observé;
- ne jamais copier, déplacer, écrire, remplacer ou supprimer les octets source;
- enregistrer `owner="human"`, `locked=true`, `overwrite_policy="never"`,
  `provenance.origin="imported"`, le chemin relatif comme provenance, la date
  d’import et `content_hash_algorithm="sha256"`;
- refuser transactionnellement les conflits d’identifiant ou d’URI et
  préserver registre, manifeste, fichier source et autres données existantes;
- ne pas ouvrir de plugin, décoder, analyser sémantiquement ou convertir le
  fichier. Les formats inconnus restent opaques.

Le rapport JSON de succès peut contenir l’identifiant d’artefact, le kind, le
media type, le format, la taille, le SHA-256, l’owner, le lock, la politique
d’écrasement et la provenance réduite. Il ne doit contenir ni chemin local,
URI source, titre/champ libre, octets du fichier, message d’exception brut ou
secret. Les erreurs doivent être fixes et ne pas recopier le chemin ni une
valeur libre refusée.

## Parcours documentaire

Les guides doivent expliquer comment placer un fichier dans le projet, lancer
`artifact add` avec ses defaults opaques ou des métadonnées explicites, puis
consulter l’artefact avec `discover` et le sélectionner pour `preview`/`plan`.
Ils doivent rappeler que l’enregistrement ne modifie pas les bytes et ne
prouve aucune sémantique ou lisibilité du format. Une conversion ultérieure
demande un contrat et un adaptateur explicitement disponibles et autorisés.

Le benchmark conceptuel DVC est référencé sous licence Apache-2.0 pour l’idée
de suivi d’empreintes/provenance uniquement. Aucun code, asset, cache ou
dépendance de DVC n’est repris ou téléchargé.

## Grille des preuves et vérifications différées

| Domaine | Contrôle statique à l’intégration | Validation fonctionnelle |
| --- | --- | --- |
| CLI et documentation | Vérifier le sous-parseur `artifact add`, le dispatch, les valeurs par défaut, les options exactes et les deux procédures checkout/installation. | `DEFERRED_USER` — invoquer les formes de commande seulement après autorisation. |
| Chemin local | Vérifier le refus des URI, absolus, escapes, `..`, symlinks, spéciaux, dossiers, fichiers absents, `project-manifest.json` et `.owow/**`; s’assurer que les hardlinks vers manifeste/index/WAL/SHM/journal sont rejetés avant toute réparation du manifeste et qu’aucun chemin absolu ne rejoint le rapport. | `DEFERRED_USER` — vérifier ces cas sur plusieurs systèmes de fichiers et encodages, notamment les alias hardlink. |
| Hash et stabilité | Vérifier que le hash lit par blocs sur le FD validé, que SHA-256/taille sont persistés et que les stat/identités sont comparées avant/après. | `DEFERRED_USER` — comparer le hash à une référence connue et tenter des modifications/remplacements concurrents. |
| Protection et provenance | Vérifier `owner=human`, `locked=true`, `overwrite_policy=never`, provenance `imported` et le refus des conflits ID/URI sans mutation de données. | `DEFERRED_USER` — confirmer l’octet-pour-octet du fichier avant/après et les conflits répétés; vérifier le lock en planification. |
| Rapport et confidentialité | Vérifier l’allowlist de sortie et l’absence de URI/chemin, données brutes, métadonnées libres et texte d’exception. | `DEFERRED_USER` — examiner stdout/stderr avec des chemins privés, valeurs non valides et erreurs d’E/S représentatives. |
| Ressources et sémantique | Vérifier qu’aucune dépendance ou activation de plugin n’est ajoutée et que les defaults sont opaques, sans décodage ni inférence d’extension. | `DEFERRED_USER` — confirmer que l’ajout ne charge ni plugin ni codec et reste borné en mémoire sur gros fichiers. |

## Limites à conserver

L’ouverture et les vérifications avant/après réduisent les courses de fichiers,
mais ne verrouillent pas contre un autre processus du même utilisateur ou un
système de fichiers non POSIX qui ne fournit pas les mêmes garanties. Une
édition ultérieure du fichier source ne change pas ses octets automatiquement
dans le registre; les opérations futures doivent vérifier l’empreinte persistée
et signaler une divergence. Le hachage est streaming et borné en mémoire, sans
garantie de plafond CPU ou durée. Ces limites ne doivent pas être présentées
comme une sandbox.

## Statut de validation

Aucune propriété comportementale, stabilité face à une course, absence de
mutation des octets, compatibilité SQLite, rendu JSON réel ou planification
n’est déclarée vérifiée. Le seul contrôle exécutable autorisé sur les
changements est `git diff --check`; tous les critères fonctionnels restent
`DEFERRED_USER` jusqu’à une demande ultérieure de validation concrète.
