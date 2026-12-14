# J185 — lier l'identité déclarée du fournisseur et de l'offre

## Critères d'acceptation

- [ ] Pour la réconciliation d'un inventaire v1.1, le rapport JSON et texte
  ajoute `provider_id_binding_status` et `offer_id_binding_status`.
- [ ] Ces statuts comparent respectivement
  `selected_offer_snapshot.provider_id` à `provider_offer.provider_id` et
  `selected_offer_snapshot.offer_id` à `provider_offer.offer_id`. Leurs seules
  valeurs sont `matched`, `mismatch` et `not_evaluated`.
- [ ] `provider_id` est requis et non-null dans le schéma v1.1; seul
  `offer_id` est nullable. Un `offer_id: null` explicite donne
  `not_evaluated`. Une propriété requise absente ou mal typée bloque la
  validation du schéma avant les bindings.
- [ ] Les rapports filtrés n'exposent aucune valeur de provider/offre, quote,
  rate ou chemin. Le texte et le JSON présentent les mêmes nouveaux statuts.
- [ ] Le gate global volume/delta v1.1 exige les cinq bindings
  `plan_id_status`, `provider_offer_quote_status`,
  `cost_plan_provider_quote_status`, `provider_id_binding_status` et
  `offer_id_binding_status` à `matched`. Si l'un ne l'est pas, les deux
  directions restent `null`/`not_evaluated`.
- [ ] Les statuts de quote J183 par ligne et de rate J184 restent émis même
  lorsque les bindings d'identité ne correspondent pas. Les bindings de taux
  restent informatifs et indépendants du gate; les quotes par ligne conservent
  leur portée directionnelle.
- [ ] Un mismatch d'identité reste un statut de champ, pas un échec global :
  `status=validated` signifie seulement qu'un rapport a été produit et
  `launch_authorized=false` demeure.
- [ ] Le rapport v1.0 conserve exactement sa forme historique. Aucun schéma,
  persistance, dépendance, calcul de coût/readiness ou contrôle de fournisseur
  live n'est ajouté.
- [ ] README, guide opérateur et runbook sont cohérents avec ce contrat.
- [ ] Revue statique indépendante : PASS.

## Limites et validation

Ces bindings comparent des déclarations locales seulement. Ils ne valident ni
le fournisseur ou l'offre en direct, ni la fraîcheur ou la disponibilité des
identifiants, ni un prix, une readiness ou une autorisation. Le comportemental
reste **`DEFERRED_USER`**.

Cette grille consigne les critères statiques; elle ne rapporte pas d'exécution
comportementale. Aucun test, build, import, lancement CLI/runtime, média,
provider/réseau, Vast.ai, SSH, modèle ou GPU n'est effectué.
