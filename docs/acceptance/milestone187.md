# J187 — rapprocher les timestamps déclarés du devis

## Critères d'acceptation

- [ ] Pour la réconciliation d'un inventaire `schema_version=1.1.0`, le
  rapport JSON et texte ajoute `quote_quoted_at_binding_status`,
  `quote_revalidated_at_binding_status` et
  `quote_valid_until_binding_status`.
- [ ] Les paires comparées sont `selected_offer_snapshot.quoted_at_utc` ↔
  `provider_offer.quoted_at`, `selected_offer_snapshot.revalidated_at_utc` ↔
  `provider_offer.revalidated_at` et
  `selected_offer_snapshot.valid_until_utc` ↔ `provider_offer.valid_until`.
- [ ] Les timestamps avec fuseau sont normalisés en instants UTC. Des
  représentations valides différentes du même instant donnent `matched`.
- [ ] Chaque binding est limité à `matched`, `mismatch` ou `not_evaluated`;
  aucune date brute n'apparaît dans les sorties filtrées.
- [ ] Un `null` ou une chaîne non parsable après validation du schéma produit
  `not_evaluated`. Une propriété requise absente ou d'un type invalide rend
  l'entrée `schema_invalid` avant les bindings.
- [ ] RFC3339 `-00:00` signifie que l'heure UTC est connue mais que le décalage
  local ne l'est pas; il normalise vers UTC+00:00 et peut donc correspondre à
  la même heure représentée par `Z` ou `+00:00`.
- [ ] Ces statuts informatifs ne participent pas aux gates de volume/delta et
  ne valident ni la fraîcheur ni la validité actuelle d'une offre; aucune
  requête fournisseur n'est faite.
- [ ] Le rapport v1.0 garde exactement sa forme historique; ces champs ne
  sont présents qu'en v1.1.
- [ ] README, guide opérateur et runbook sont cohérents avec ce contrat.
- [ ] Revue statique indépendante : PASS.

## Limites et validation

Ces bindings comparent des déclarations locales seulement. Ils n'établissent
ni l'âge ou la validité actuelle du devis, ni la disponibilité d'une offre.
Le comportemental reste **`DEFERRED_USER`**.

Cette grille consigne les critères statiques. Aucun test, build, import,
commande CLI/runtime, média, accès provider/réseau, Vast.ai, SSH, modèle ou GPU
n'est exécuté.
