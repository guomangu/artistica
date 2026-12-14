# J190 — rapprocher le tarif compute déclaré

## Critères d'acceptation

- [ ] Pour la réconciliation d'un inventaire `schema_version=1.1.0`, les
  rapports texte et JSON ajoutent `provider_offer_compute_rate_binding_status`.
- [ ] Le statut compare exactement
  `selected_offer_snapshot.rates_usd.compute_instance_usd_per_hour` à
  `provider_offer.rates.compute_instance_usd_per_hour`.
- [ ] Les seules valeurs sont `matched`, `mismatch` et `not_evaluated`; les
  rapports filtrés ne divulguent pas le tarif.
- [ ] Une valeur explicitement `null` ou non évaluable après validation du
  schéma donne `not_evaluated`; une propriété requise absente ou mal typée
  bloque l'entrée au niveau du schéma.
- [ ] Le statut est informatif : il ne modifie pas la ligne compute, les
  totaux, le budget, les gates volume/delta ou l'autorisation; il ne prouve ni
  une offre live ni la dépense réellement facturée.
- [ ] Le rapport v1.0 conserve strictement sa forme historique; le nouveau
  champ n'existe qu'en v1.1.
- [ ] README, guide opérateur et runbook sont cohérents avec ce contrat.
- [ ] Revue statique indépendante : PASS.

## Limites et validation

Cette comparaison rapproche uniquement des déclarations locales. Elle ne
calcule aucun coût, dépense ou budget et ne vérifie pas les montants réellement
facturés. Le comportemental reste **`DEFERRED_USER`**.

Cette grille consigne les critères statiques. Aucun test, build, import,
commande CLI/runtime, média, accès provider/réseau, Vast.ai, SSH, modèle ou GPU
n'est exécuté.
