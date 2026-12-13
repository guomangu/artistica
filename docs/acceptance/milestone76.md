# Grille d’acceptation statique — critères reliés aux livrables J76

Cette grille consigne la revue statique du contrat, du prévol, du CLI et des
supports opérateur. Elle n’ajoute ni ne lance de tests logiciels; les scénarios
comportementaux restent différés.

Le futur test média de l’artiste reste bloqué pendant le développement. Le
budget total, instance, téléchargements, traitement, revue et corrections
inclus, reste limité à **5,00 USD tout compris**. Aucun média, fournisseur ou
instance n’est utilisé par J76.

## Contrat et versionnement

- [x] Le schéma et le template courants sont en version `1.3.0`, qui ajoute des
  IDs stables pour relier chaque critère textuel aux artefacts qui le couvrent.
- [x] En `1.3.0`, chaque entrée de `deliverable_acceptance_criteria` est un
  objet strict `{criterion_id, description}`; les clés supplémentaires sont
  refusées.
- [x] `satisfies_criterion_ids` (liste d'IDs de critères portée par un artefact)
  est facultatif et unique. Cette liste peut être absente ou vide dans un draft :
  cela reste schema-valide et déclenche un blocker actionnable code `1` si le
  livrable n'est pas mappé. Une ID répétée dans cette liste est refusée par
  JSON Schema (`uniqueItems`, erreur d'entrée code `2`).
- [x] Une liste `deliverable_acceptance_criteria` vide en `1.3.0` reste
  schema-valide et déclenche le blocker actionnable
  `deliverable_criteria_missing`.
- [x] Les critères des versions `1.1.0` et `1.2.0` restent lisibles comme
  chaînes selon leur schéma historique. Le prévol ajoute
  `deliverable_criteria_migration_required` (code `1`) jusqu'à migration
  manuelle en `1.3.0`; ils ne peuvent pas obtenir un statut prêt.
- [x] La version `1.3.0` hérite des règles financières de `1.2.0` : schéma,
  template et validateur de coûts appliquent le contrôle de revue des frais
  externes et des charges itemisées.

## Traçabilité sémantique

- [x] Chaque critère `1.3.0` doit être couvert par au moins un artefact
  `role="deliverable"` ayant un `artifact_id` unique et un stage producteur
  valide qui le déclare dans `output_artifact_ids`.
- [x] Chaque artefact `role="deliverable"` doit référencer au moins un
  `criterion_id`; un critère sans livrable déclenche
  `deliverable_criteria_uncovered`, et un livrable sans critère
  `deliverable_artifact_unmapped`.
- [x] Une référence d'ID de critère inconnue ou portée par un artefact qui
  n'est pas `deliverable` déclenche
  `deliverable_criterion_reference_invalid`.
- [x] Des `criterion_id` dupliqués/ambigus déclenchent
  `deliverable_criterion_id_ambiguous` et ne couvrent pas le critère.
- [x] Les anciens contrôles `deliverable_artifact_missing` et
  `deliverable_artifact_not_generated` continuent d'exiger au moins un livrable
  et sa production unique par un stage valide.
- [x] Le contrôle de traçabilité réutilise le check existant `deliverables`;
  aucun check ID nouveau n'est ajouté aux rapports CLI ou snapshots stricts.
- [x] Les six blockers J76 sont classés actionnables (code CLI `1`); la
  partition globale des codes erreur/actions reste exhaustive et disjointe.

## Contrats et guides préservés

- [x] Le template et l'exemple du runbook montrent les IDs des critères et les
  références d'artefacts; un artefact peut couvrir plusieurs critères, et un
  critère plusieurs livrables.
- [x] README, guide opérateur, runbook, schéma, template, prévol et CLI exposent
  la migration et les mêmes règles; le prévol vérifie les références déclarées
  mais ne lit ni ne juge le contenu des fichiers.
- [x] Les contrôles J72–J75 restent présents : livrables générés, checkpoint
  par étape, collision exacte de chemin de sortie, plancher de durée du
  téléchargement modèle et relation modèle/ingress.
- [x] Les contrôles financiers J61 et le gate de garde restent applicables à
  `1.3.0`; le plafond du test média futur reste **5,00 USD tout compris**.
- [x] Les contrôles statiques autorisés (`git diff --check`, AST, parsing JSON)
  sont consignés sans revendiquer une validation comportementale.

## Vérifications comportementales différées

- [ ] **Différé :** critères et livrables reliés dans les deux sens permettent
  au check `deliverables` de passer.
- [ ] **Différé :** critères absents/non couverts, livrables non mappés,
  références inconnues/non-livrables et IDs ambigus produisent chacun le
  blocker attendu.
- [ ] **Différé :** référence `criterion_id` répétée dans une seule liste
  échoue au schéma (code `2`), tandis qu'une liste absente/vide est bloquée
  sémantiquement (code `1`).
- [ ] **Différé :** les plans `1.1.0`/`1.2.0` restent lisibles mais le prévol
  les bloque jusqu'à migration; une version `1.3.0` conforme peut être prête.
- [ ] **Différé :** les règles de coûts externes restent requises en `1.3.0` et
  les anciens contrôles J72–J75 continuent de classer leurs cas.
- [ ] **Différé :** tests logiciels, build, import/runtime OWOW, API/offres/
  instance Vast, SSH, modèle, téléchargement, lecture ou génération média;
  ces actions restent hors du développement de J76.
