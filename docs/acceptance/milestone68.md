# Grille d’acceptation statique — provenance des composants distants J68

Cette grille couvre les contrats et la revue statique intégrée. Elle n’ajoute
ni ne lance de tests logiciels. Les critères restent décochés jusqu’à la revue
de la mini-orchestration; ils ne constituent pas une preuve d’exécution.

Le futur test média de l’artiste reste bloqué pendant le développement. Son
budget total, modèles, licences, téléchargements, transferts, revue et
corrections inclus, reste limité à **5,00 USD tout compris**. J68 n’effectue
aucune résolution distante ni inspection de fichiers ou d’assets.

## Sélection et champs de provenance

- [ ] L’ensemble contrôlé est l’union des `component_id` référencés par au
  moins un stage dont `execution.mode` est `remote`; un composant est compté
  une fois même s’il est référencé par plusieurs stages.
- [ ] Les composants seulement référencés par des stages locaux et les
  composants non référencés ne génèrent pas de blocker de provenance.
- [ ] Chaque composant distant référencé doit déclarer des valeurs non vides
  pour `version`, `license`, `source_uri` et `sha256`, y compris quand son
  `cache_status` vaut `verified`.
- [ ] Une propriété absente, `null`, vide ou composée seulement d’espaces sur
  un composant distant produit le blocker actionnable
  `component_provenance_incomplete`.
- [ ] Des références de composant manquantes ou ambiguës restent bloquées par
  les contrôles d’identifiants/références et ne font jamais passer le contrôle
  `component_provenance`.
- [ ] Des valeurs déclarées non vides et valides selon le schéma permettent le
  contrôle `component_provenance`; `NOASSERTION` est une déclaration explicite
  d’incertitude de licence, pas une validation ni un avis juridique.
- [ ] Le statut `cache_status=verified` reste une attestation de présence et
  n’exempte pas le composant de ses champs de provenance.
- [ ] Les chaînes de provenance sont déclaratives : aucun DNS/réseau, API,
  inspection du système de fichiers, revue juridique, calcul de hash ou
  comparaison du digest à un asset n’est exécuté par J68.

## Schéma, CLI et documentation

- [ ] Les brouillons et le template peuvent conserver les métadonnées nulles,
  absentes ou vides nécessaires à la préparation; le prévol distant impose
  ensuite leur déclaration non vide uniquement aux composants référencés.
- [ ] Le schéma conserve la forme SHA-256 pour une valeur non vide, tandis que
  le prévol ne calcule pas le digest et ne prouve pas qu’il correspond au
  composant.
- [ ] Le check `component_provenance` est distinct de `component_downloads` et
  n’est passé que si toutes les références distantes sont résolues sans
  provenance manquante ou ambiguë.
- [ ] `component_provenance_incomplete` est dans l’allowlist globale et dans
  l’ensemble actionnable uniquement; les ensembles erreur/action du CLI restent
  disjoints et leur union égale l’ensemble exhaustif des blockers.
- [ ] Les contrôles et blockers J67, dont `component_downloads`,
  `component_download_size_missing` et
  `component_download_volume_underreported`, restent préservés.
- [ ] Schéma, template, prévol/CLI, README et runbook sont cohérents sur les
  champs, le périmètre remote-only et les limites déclaratives.
- [ ] La documentation explique que `NOASSERTION` note une incertitude sur la
  licence sans la valider, et ne promet ni résolution réseau ni preuve de
  provenance.
- [ ] Le benchmark est conceptuel : Vast.ai documente la tarification de
  bande passante fixée par l’hôte; OCI décrit des métadonnées de descripteur,
  dont digest et taille. Licence Apache-2.0 OCI vérifiée; aucun code ni
  dépendance n’est repris.
- [ ] La revue J68 utilise uniquement lecture statique, `git diff --check`,
  AST et parsing JSON; aucune validation comportementale n’est revendiquée.

## Vérifications comportementales différées

- [ ] **Différé :** chaque propriété de provenance absente, nulle, vide ou
  blanche d’un composant distant retourne `component_provenance_incomplete`;
  des valeurs non vides et valides selon le schéma font passer ce contrôle seul.
- [ ] **Différé :** un composant seulement local/non référencé n’est pas bloqué;
  un composant remote `verified` incomplet est bloqué; les IDs manquants ou
  dupliqués ne marquent pas la provenance comme passée.
- [ ] **Différé :** un plan complet fournit le check `component_provenance`;
  le code CLI reste celui d’une action requise pour un blocker sémantique.
- [ ] **Différé :** le statut et les valeurs restent purement déclaratifs :
  aucun contrôle réseau/FS/juridique ni calcul de hash n’est effectué.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/Vast,
  SSH, modèle, téléchargement, média, conversion ou instance; ces actions
  restent hors du développement de J68.

Sources conceptuelles : [tarification officielle Vast.ai](https://github.com/vast-ai/docs/blob/main/guides/instances/pricing.mdx),
[descripteur OCI](https://github.com/opencontainers/image-spec/blob/main/descriptor.md)
et [licence Apache-2.0 OCI](https://github.com/opencontainers/image-spec/blob/main/LICENSE).
