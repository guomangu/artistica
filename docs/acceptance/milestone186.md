# J186 — comparer les vitesses déclarées du snapshot et du plan

## Critères d'acceptation

- [ ] Pour la réconciliation d'un inventaire `schema_version=1.1.0`, le rapport
  JSON et texte ajoute `selected_host_ingress_speed_binding_status` et
  `selected_host_egress_speed_binding_status`.
- [ ] Le statut ingress compare exactement
  `selected_offer_snapshot.declared_speed_mbps.ingress` à
  `resources.selected_host.ingress_mbps` du plan; le statut egress compare les
  champs `egress` correspondants.
- [ ] Les statuts sont uniquement `matched`, `mismatch` ou
  `not_evaluated`; les sorties filtrées ne révèlent aucune vitesse. Les
  comparaisons sont exactes en `Decimal`/entiers, sans flottant.
- [ ] Une valeur explicitement `null` donne `not_evaluated`; une propriété
  requise absente ou mal typée est rejetée au niveau du schéma avant les
  statuts.
- [ ] Ces statuts restent informatifs : ils ne participent pas au gate de
  volume/delta J183/J185 et ne modifient ni les estimations J180–J182, ni les
  calculs de prix/readiness, ni l'autorisation (`launch_authorized=false`).
- [ ] Le rapport v1.0 conserve exactement sa forme historique; les nouveaux
  champs existent seulement en v1.1.
- [ ] README, guide opérateur et runbook décrivent le même contrat et ses
  limites.
- [ ] Revue statique indépendante : PASS.

## Limites et validation

La comparaison vérifie seulement deux déclarations locales. Elle ne contacte
pas le fournisseur, ne mesure pas le trafic réel et ne garantit ni débit
soutenu ni durée de transfert. Le comportemental reste
**`DEFERRED_USER`**.

Cette grille consigne les critères statiques. Aucun test, build, import,
commande CLI/runtime, média, accès provider/réseau, Vast.ai, SSH, modèle ou GPU
n'est exécuté.
