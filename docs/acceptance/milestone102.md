# Grille d’acceptation statique — base des chemins média J102

Cette grille documente une convention de chemin sans changer les plans, les
schémas, le validateur ni le service. `<workspace-root>` désigne le dossier
contenant le répertoire `workspace/`; `<workspace-root>/workspace/<projet>` est
la racine du checkout du projet. Aucun chemin ni fichier de média n’a été créé
pendant J102.

## Revue statique

- [x] Le workflow et la fiche nomment les deux bases :
  `<workspace-root>/workspace/media/...` (forme canonique depuis
  `<workspace-root>`) et `../media/...` depuis le CWD de la racine projet
  `<workspace-root>/workspace/<projet>`.
- [x] La fiche `../media/00_preparation/account_preflight.md` depuis la racine
  du projet est explicitement équivalente à
  `<workspace-root>/workspace/media/00_preparation/account_preflight.md` depuis
  `<workspace-root>` :
  `<workspace-root>/workspace/<projet>/../media/00_preparation/account_preflight.md`
  = `<workspace-root>/workspace/media/00_preparation/account_preflight.md`.
- [x] Les exemples `export-run --output-dir ../media/...` de README et du guide
  opérateur sont cohérents sous l’hypothèse d’une commande lancée depuis la
  racine du dépôt projet `<workspace-root>/workspace/<projet>`; la destination
  physique est sous `<workspace-root>/workspace/media/...`.
- [x] La revue statique de la CLI et de `OperatorService.export_run` confirme
  qu’un `--output-dir` relatif est résolu depuis le CWD du processus; il n’est
  pas réancré depuis `--project`.
- [x] Le plan et son schéma gardent `archive.local_root_path: "workspace/media"`
  comme chemin canonique relatif à `<workspace-root>`, ainsi que le motif
  d’archive existant. Aucun chemin déclaré ou validateur n’a été modifié; aucune
  migration n’est requise.
- [x] Aucune commande `export-run`, exécution OWOW, test, build, installation,
  accès Vast, écriture d’archive ou création de dossier média n’a été faite.
- [x] `git diff --check` passe sur le changement d’acceptance.

## Vérifications d’exécution différées

- [ ] **DEFERRED_USER :** vérifier lors d’un futur usage que le CWD est bien la
  racine du dépôt projet avant d’utiliser `--output-dir ../media/...`.
- [ ] **DEFERRED_USER :** confirmer sur un projet concret le contenu et
  l’emplacement host après une commande explicitement autorisée.
