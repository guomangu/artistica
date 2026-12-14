# J189 — rapprocher les déclarations de stockage

## Statut

Revue statique indépendante **PASS** le 2026-12-14 sur le backend `52ee050` et la documentation `c4f8532`; intégration main `623643d`. `git diff --check` et AST sans import PASS. Aucun test, build, import du projet, CLI ou runtime n’a été exécuté; validation comportementale **`DEFERRED_USER`**.

## Critères d’acceptation

- [x] Pour la réconciliation d’un inventaire `schema_version=1.1.0`, le rapport
  JSON et texte expose quatre statuts : `storage_rate_binding_status`,
  `storage_allocation_binding_status`, `storage_gb_hours_binding_status` et
  `storage_estimated_cost_binding_status`.
- [x] Les paires comparées sont :
  `selected_offer_snapshot.rates_usd.storage_usd_per_gb_hour` ↔
  `provider_offer.rates.storage_usd_per_gb_hour`;
  `storage_window.allocation_gb` ↔ `cost_plan.storage.allocation_gb`;
  `storage_window.estimated_gb_hours` ↔ `cost_plan.storage.gb_hours`;
  `storage_window.estimated_storage_usd` ↔
  `cost_plan.line_items_usd.storage`.
- [x] Les comparaisons utilisent l’égalité exacte `Decimal`/entiers. Les seuls
  statuts sont `matched`, `mismatch` et `not_evaluated`; aucun taux ou montant
  brut n’est exposé.
- [x] Une valeur explicitement `null` ou non évaluable après schéma donne
  `not_evaluated`. Une propriété requise omise ou d’un type invalide bloque
  avant le rapprochement (`schema_invalid`).
- [x] Les quatre statuts sont informatifs : aucun calcul de coût, facture,
  dépense cumulée, readiness ou autorisation; aucun effet sur les gates de
  volume/delta. Les timestamps réactualisés ne sont pas assimilés à des
  estimations.
- [x] Aucun contrôle d’offre fournisseur live n’est ajouté. Le rapport v1.0
  conserve strictement sa forme historique; les nouveaux champs sont v1.1-only.
- [x] README, guide opérateur et runbook sont cohérents avec ce contrat.
- [x] Revue statique indépendante : PASS.

## Limites et validation

Ces statuts comparent seulement des déclarations locales. Ils ne constituent
ni facture, ni calcul financier, ni preuve de coût réel ou de suffisance du
budget. Le comportemental reste **`DEFERRED_USER`**.

Cette grille consigne les critères statiques. Aucun test, build, import,
commande CLI/runtime, média, accès provider/réseau, Vast.ai, SSH, modèle ou GPU
n’est exécuté.
