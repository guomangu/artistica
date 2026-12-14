# J179 — comparer les octets wire observés et estimés

## Critères statiques

- [x] `remote-plan reconcile-transfer-inventory --inventory FILE --plan FILE`
  expose en JSON et en texte les champs `ingress_wire_bytes_delta`,
  `ingress_wire_bytes_delta_status`, `egress_wire_bytes_delta` et
  `egress_wire_bytes_delta_status`.
- [x] En `schema_version=1.1.0`, chaque delta signé exact en octets est la
  somme déclarée `wire_bytes_observed` moins la somme
  `wire_bytes_estimated` des lignes soumises dans la même direction.
- [x] Le delta est un entier signé borné à `[-INT64_MAX, INT64_MAX]`, calculé
  sans flottant ni arrondi.
- [x] Un delta n'est évalué que lorsque les trois liaisons
  `plan_id_status`, `provider_offer_quote_status` et
  `cost_plan_provider_quote_status` sont toutes `matched`.
- [x] Chaque direction doit contenir au moins une ligne et chaque ligne doit
  fournir ses valeurs observée et estimée. Si une valeur manque, est `null`,
  ou si une liaison n'est pas `matched`, le delta est `null` et le statut
  `not_evaluated`; `null` ne vaut jamais zéro.
- [x] Les statuts d'un delta évalué sont `observed_above_estimate` pour un
  delta positif, `matched` pour zéro et `observed_below_estimate` pour un
  delta négatif. `matched` ici qualifie l'égalité des deux totaux, sans
  remplacer les statuts de liaison plan/devis.
- [x] En version 1.0.0, `byte_count` reste non qualifié; aucun delta n'en est
  calculé, et les champs delta sont `null` avec statut `not_evaluated`.
- [x] `wire_bytes_observed` est documenté comme déclaration locale de
  l'utilisateur, pas comme télémétrie OWOW ou fournisseur.
- [x] Le rapprochement demeure `submitted_rows_only`; il n'affirme ni prix,
  readiness, trafic réel ou exhaustivité, ni transfert ou volume facturé. Il
  ne modifie pas les statuts de volume, ne calcule aucun prix et n'autorise
  aucun lancement.
- [x] `status=validated` signifie seulement qu'un rapport a été généré (code
  `0`); `status=blocked` demeure une erreur d'entrée/validation/calcul (code
  `2`). Un mismatch de liaison laisse les deltas et les volumes
  `not_evaluated` sans devenir un verdict global de volume.
- [x] `BENCHMARKS.md` décrit DVC `metrics diff` comme comparaison conceptuelle
  seulement, indique la licence Apache-2.0, l'absence de code ou dépendance
  repris, et précise que DVC ne prouve aucun trafic ou coût réseau OWOW.
- [x] Revue documentaire statique indépendante : PASS.

## Limites

Les deltas comparent les seules déclarations des lignes soumises. La valeur
`wire_bytes_observed` n'est pas mesurée par OWOW et ne prouve ni un transfert
réel, ni une facture. La validation comportementale reste
**`DEFERRED_USER`**.

Aucun test, build, import, exécution, média, chemin déclaré, API/provider,
Vast.ai, SSH, réseau ou GPU n'est utilisé dans ce jalon.
