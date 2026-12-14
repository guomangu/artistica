# J188 — comparer les plafonds déclarés de l'inventaire et du plan

## Critères d'acceptation

- [ ] Pour la réconciliation d'un inventaire `schema_version=1.1.0`, les
  sorties JSON et texte ajoutent seulement le champ
  `plan_hard_cap_vs_inventory_cap_status` pour ce rapprochement.
- [ ] Le champ compare exactement `cost_plan.hard_cap_usd` du plan à
  `cumulative_hard_cap_usd` de l'inventaire, sans révéler aucun montant.
- [ ] Les seuls statuts sont `within_cap` (plan inférieur ou égal au plafond
  de l'inventaire), `exceeds_cap` (plan supérieur) et `not_evaluated`
  (plafond du plan explicitement `null` ou indisponible après validation).
- [ ] Une propriété requise absente ou d'un type invalide bloque l'entrée au
  niveau du schéma avant le statut.
- [ ] Ce statut ne calcule aucun coût, dépense cumulée, readiness ou
  autorisation, et ne modifie/gate pas les statuts de volume ou de delta.
- [ ] `within_cap` ne prouve ni budget réel suffisant, ni devis/offre valide ou
  disponible en direct.
- [ ] Le rapport v1.0 conserve exactement sa forme historique; le nouveau
  champ n'est présent qu'en v1.1.
- [ ] README, guide opérateur et runbook sont cohérents avec ce contrat.
- [ ] Revue statique indépendante : PASS.

## Limites et validation

La comparaison porte uniquement sur deux plafonds déclarés localement. Elle
ne calcule pas la dépense prévue ou observée, ne prouve pas la suffisance du
budget de compte et n'autorise aucun lancement. Le comportemental reste
**`DEFERRED_USER`**.

Cette grille consigne les critères statiques. Aucun test, build, import,
commande CLI/runtime, média, accès provider/réseau, Vast.ai, SSH, modèle ou GPU
n'est exécuté.
