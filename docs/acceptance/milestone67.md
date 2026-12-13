# Grille d’acceptation statique — volumes des composants distants J67

Cette grille prépare la revue intégrée du comptage des composants téléchargés.
Elle n’ajoute ni ne lance de tests logiciels. Les cases cochées attestent
uniquement des contrats et de la revue statique intégrée; elles ne prouvent pas
le comportement à l’exécution. Les cas sous « Vérifications comportementales
différées » restent décochés.

Le futur test média de l’artiste reste bloqué pendant le développement. Son
budget total, modèles, téléchargements, transferts, revue et corrections inclus,
reste limité à **5,00 USD tout compris**. J67 ne contacte aucun fournisseur et
n’inspecte ni cache, ni fichiers locaux, ni instance.

## Sélection des composants et couverture des volumes

- [x] L’ensemble à compter est l’union des `component_id` référencés par au
  moins une étape dont `execution.mode` est `remote`; les étapes locales et les
  composants non référencés n’ajoutent aucun volume.
- [x] Un composant partagé par plusieurs étapes distantes est compté une seule
  fois pour la session, conformément à `download_once_per_session: true`.
- [x] Pour chaque composant distant référencé avec `cache_status` égal à
  `not_assumed` ou `unknown`, `download_size_bytes` doit être connu; une taille
  manquante produit le blocker actionnable `component_download_size_missing`.
- [x] La somme conservatrice des tailles de transfert connues est couverte par
  `cost_plan.volumes.model_download_bytes`; une valeur déclarée inférieure
  produit `component_download_volume_underreported`.
- [x] `model_download_bytes` reste un plancher couvrant les modèles, outils,
  runtimes et conteneurs acquis à distance; une valeur supérieure peut couvrir
  les retries et l’overhead.
- [x] Le contrôle d’ingress existant reste distinct et continue de couvrir les
  octets d’entrée et les octets de modèles déclarés; le contrôle J67 ne le
  remplace pas.
- [x] `cache_status: verified` exclut la taille du calcul de transfert seulement
  comme attestation opérateur que la version complète est déjà présente sur
  l’offre sélectionnée pour cette session. Aucun contrôle live ou de fichiers
  ne confirme cette attestation.
- [x] `download_size_bytes` désigne les octets de transfert attendus, pas la
  taille installée après décompression ou autre expansion.

## Contrat et classification

- [x] Le rapport ajoute le contrôle `component_downloads` uniquement lorsque
  les tailles requises sont connues et couvertes.
- [x] `component_download_size_missing` et
  `component_download_volume_underreported` appartiennent aux blockers
  actionnables, pas aux erreurs de JSON/schéma/infrastructure.
- [x] L’ensemble des blockers accepté par le prévol est exactement la réunion
  disjointe des ensembles d’erreurs et d’actions du CLI; les deux nouveaux codes
  ne laissent aucune valeur inconnue et ne chevauchent pas les erreurs.
- [x] Le schéma, le template, le prévol/CLI, README et runbook partagent les mêmes
  champs, unités, exclusions de cache et sémantique de transfert.
- [x] Le benchmark est conceptuel : la documentation Vast.ai rappelle que les
  tarifs de bande passante dépendent de l’hôte; le descripteur OCI fournit une
  idée de taille attendue en octets. Licence Apache-2.0 vérifiée; aucun code ni
  dépendance n’est repris.
- [x] La revue J67 utilise seulement `git diff --check`, parsing JSON, analyse
  AST et lecture statique; aucune validation comportementale n’est revendiquée.

## Vérifications comportementales différées

- [ ] **Différé :** un composant non référencé ou seulement référencé par une
  étape locale ne contribue pas au volume; un même composant partagé par
  plusieurs étapes distantes ne contribue qu’une fois.
- [ ] **Différé :** chaque composant distant `not_assumed` ou `unknown` sans
  taille connue donne `component_download_size_missing`; `verified` est exclu.
- [ ] **Différé :** une somme de tailles supérieure à
  `model_download_bytes` donne `component_download_volume_underreported`, tandis
  que l’égalité et un excédent passent ce contrôle.
- [ ] **Différé :** les blockers produisent le rapport CLI filtré et le code de
  sortie d’action requis sans modifier les plans ni effectuer de transfert.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/Vast, SSH,
  modèle, téléchargement, média ou instance; ces actions restent hors du
  développement de J67.

Sources conceptuelles : [tarification officielle Vast.ai](https://github.com/vast-ai/docs/blob/main/guides/instances/pricing.mdx),
[descripteur OCI](https://github.com/opencontainers/image-spec/blob/main/descriptor.md)
et [licence Apache-2.0 OCI](https://github.com/opencontainers/image-spec/blob/main/LICENSE).
