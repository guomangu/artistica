# J182 — lier l'estimation au snapshot d'offre sélectionné

## Critères d'acceptation

- [ ] Pour chaque ligne d'inventaire v1.1, le rapport expose
  `offer_quote_binding_status` et `direction_speed_binding_status`, chacun
  limité à `matched`, `mismatch` ou `not_evaluated`.
- [ ] Le binding d'offre compare `transfer_items[*].offer_quote_id` à
  `selected_offer_snapshot.quote_id` sans recopier l'un ou l'autre dans le
  rapport filtré. Deux identifiants disponibles égaux donnent `matched`, deux
  différents donnent `mismatch`, et une valeur nécessaire explicitement
  `null` donne `not_evaluated`.
- [ ] Le binding de débit compare exactement
  `transfer_items[*].declared_direction_speed_mbps` à
  `selected_offer_snapshot.declared_speed_mbps[direction]`. Les valeurs sont
  bornées selon le schéma et traitées en nombres `Decimal`/entiers, sans float.
  Deux valeurs disponibles égales donnent `matched`, différentes donnent
  `mismatch`, et une valeur nécessaire explicitement `null` donne
  `not_evaluated`. Une comparaison non évaluable après validation du schéma
  reçoit aussi `not_evaluated`.
- [ ] L'omission d'une propriété exigée par le schéma v1.1 est une erreur
  `schema_invalid` globale, sans rapport par ligne ni copie enrichie.
- [ ] Une ligne v1.1 n'est calculée que lorsque ses deux bindings sont
  `matched`. En cas de `mismatch` ou `not_evaluated`, ses deux champs de durée
  restent `null` avec les statuts `not_evaluated`; ce résultat par ligne ne
  bloque pas les autres lignes ni la production du rapport.
- [ ] Dans une copie `--output-inventory`, les durées dérivées d'une ligne dont
  un binding n'est pas `matched` sont effacées à `null`, même si elles
  contenaient une valeur ancienne. Aucune sortie partielle n'est publiée.
- [ ] La sortie v1.0/report-only conserve exactement sa forme historique :
  aucun nouveau statut de binding, aucun calcul de `byte_count` et aucune copie
  d'inventaire enrichie.
- [ ] Les rapports filtrés JSON/texte révèlent seulement index, direction,
  statuts de binding, durées et leurs statuts; ils ne révèlent ni IDs, ni
  vitesses, ni chemins. `launch_authorized=false` demeure inchangé.
- [ ] Les documents distinguent cette cohérence interne de toute vérification
  de fraîcheur du snapshot, offre en direct, débit réel, prix, readiness ou
  autorisation.
- [ ] README, guide opérateur, runbook et cette grille concordent; les plafonds,
  schémas, API et persistance existants restent inchangés.
- [ ] Revue statique indépendante : PASS.

## Exemples de rapport filtré

Exemple : l'identifiant d'offre est différent mais le débit déclaré concorde.
Les valeurs brutes ne figurent pas dans le rapport :

```json
{
  "item_index": 1,
  "direction": "ingress",
  "offer_quote_binding_status": "mismatch",
  "direction_speed_binding_status": "matched",
  "ideal_seconds_ceiling": null,
  "ideal_seconds_status": "not_evaluated",
  "estimated_seconds_with_margin_ceiling": null,
  "estimated_seconds_with_margin_status": "not_evaluated"
}
```

Lorsque l'un des deux états n'est pas `matched`, les durées de cette ligne ne
sont pas estimées. Une valeur explicitement nulle ou impossible à comparer
après validation du schéma est `not_evaluated`; un désaccord entre deux valeurs
disponibles est `mismatch`.

## Limites et validation

Cette opération compare uniquement les déclarations d'une ligne à celles du
`selected_offer_snapshot` conservé dans le même inventaire. Elle ne prouve pas
la fraîcheur ou l'authenticité du snapshot, ne contacte pas le fournisseur et
ne vérifie ni l'offre actuelle, le débit réel, le prix, la readiness financière
ou une autorisation de lancement. `status=validated` signifie seulement qu'un
rapport local a été produit. Le comportemental reste **`DEFERRED_USER`**.

Cette grille consigne les critères statiques; elle ne rapporte pas d'exécution
comportementale. Aucun test, build, import, lancement CLI/runtime, média,
provider/réseau, Vast.ai, SSH, modèle ou GPU n'est effectué.
