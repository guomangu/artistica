# J184 — vérifier les liaisons de taux déclarés

## Critères d'acceptation

- [ ] Pour la réconciliation d'un inventaire v1.1, le rapport JSON et texte
  expose les statuts globaux
  `provider_offer_ingress_rate_binding_status` et
  `provider_offer_egress_rate_binding_status`, chacun limité à `matched`,
  `mismatch` ou `not_evaluated`.
- [ ] Le statut global ingress compare exactement
  `selected_offer_snapshot.rates_usd.ingress_usd_per_tb` à
  `provider_offer.rates.ingress_usd_per_tb`; le statut egress compare les
  champs `egress_usd_per_tb` correspondants.
- [ ] Le rapport v1.1 ajoute `transfer_item_rate_bindings`, une entrée par ligne
  soumise, contenant seulement `item_index` (1-based), `direction` et
  `applicable_rate_binding_status` (`matched`, `mismatch` ou
  `not_evaluated`). Le statut compare
  `transfer_items[*].applicable_rate_usd_per_tb` au taux snapshot de la
  direction de la ligne.
- [ ] Les comparaisons utilisent `Decimal`/entiers exacts, sans float; zéro est
  un taux valide. Une valeur explicitement `null` donne `not_evaluated`, jamais
  zéro ou `mismatch` implicite. Une propriété requise omise ou mal typée rend
  l'entrée `schema_invalid` avant tout statut de binding.
- [ ] Les sorties filtrées texte/JSON ne révèlent aucun taux brut, quote ID,
  autre identifiant ni chemin. Elles présentent les mêmes statuts.
- [ ] Un mismatch de taux reste un constat d'intégrité par champ/ligne; il ne
  change ni les statuts de volume/delta J183, ni le statut global, ni aucun
  calcul de coût/readiness/autorisation. `launch_authorized=false` demeure.
- [ ] Le calcul des coûts et le `budget-guard` continuent d'utiliser
  `provider_offer.rates`. Les bindings ne sont ni facture ni preuve d'offre ou
  de taux actuels/disponibles.
- [ ] Le rapport de réconciliation pour un inventaire v1.0 conserve exactement
  sa forme historique et
  ne reçoit aucun champ ou calcul J184. Aucun schéma, persistance, dépendance,
  calcul de prix ou autre comportement J183 n'est modifié.
- [ ] README, guide opérateur et runbook sont cohérents avec ce contrat.
- [ ] Revue statique indépendante : PASS.

## Limites et validation

Les statuts rapprochent uniquement les déclarations locales de l'inventaire et
du plan. Ils ne contactent pas le fournisseur et n'attestent ni l'exactitude,
la fraîcheur ou la disponibilité des taux, ni un montant facturé. Le
comportemental reste **`DEFERRED_USER`**.

Cette grille consigne les critères statiques; elle ne rapporte pas d'exécution
comportementale. Aucun test, build, import, lancement CLI/runtime, média,
provider/réseau, Vast.ai, SSH, modèle ou GPU n'est effectué.
