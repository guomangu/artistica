# J178 — rapprocher l'inventaire des volumes du plan de job

## Critères statiques

- [ ] `remote-plan reconcile-transfer-inventory --inventory FILE --plan FILE`
  est distinct de `validate-transfer-inventory`; cette dernière garde son
  comportement existant.
- [ ] Les deux entrées sont lues en JSON strict et borné, validées par leurs
  schémas locaux versionnés, et les chemins qu'elles déclarent ne sont jamais
  ouverts, statés ou hachés.
- [ ] Le plan garde les caps de 8 MiB, profondeur 32, 100 000 nœuds, 8 MiB de
  texte cumulé; l'inventaire garde les caps J176 de 1 MiB et ses limites
  existantes par chaîne, objet et tableau.
- [ ] `plan_id`, le quote snapshot de l'inventaire, `provider_offer.quote_id`
  et `cost_plan.provider_quote_id` sont comparés séparément. Un écart présent
  est `mismatch`; une donnée manquante ou impossible à évaluer reste
  `not_evaluated`.
- [ ] Pour la version 1.1, ingress compare les sommes
  `ingress_wire_bytes_estimated` des lignes soumises plus
  `model_download_bytes` une seule fois à `ingress_tb × 10^12`; egress compare
  `egress_wire_bytes_estimated` à `egress_tb × 10^12`. Les sommes décimales
  sont exactes et une valeur absente/nulle n'est jamais assimilée à zéro.
- [ ] Les statuts de volume valent `covered`, `not_covered` ou
  `not_evaluated`, et ne sont calculés que si le plan et ses deux quotes sont
  liés (`matched`). En v1.0, `byte_count` reste non qualifié et les deux
  contrôles de volume sont `not_evaluated`.
- [ ] Le rapport JSON et texte concorde : `status=validated|blocked`, états
  `inventory_schema_valid`/`plan_schema_valid`, `plan_id_status`,
  `provider_offer_quote_status`, `cost_plan_provider_quote_status`, statuts
  `ingress_volume_status`/`egress_volume_status` et `validation_code` générique.
  Il filtre IDs/chemins, limite son périmètre à
  `reconciliation_scope=submitted_rows_only`, garde
  `budget_readiness=not_evaluated` et `launch_authorized=false`, sans prix,
  readiness, mesure ou preuve de facture.
- [ ] `status=validated` signifie seulement que les deux entrées ont été
  lues/validées et qu'un rapport a été produit (code `0`), même si les statuts
  de champ sont `mismatch`, `not_covered` ou `not_evaluated`. `status=blocked`
  retourne le code `2`; un `numeric_out_of_bounds` échoue fermé. Un mismatch
  reste field-level et laisse les statuts de volume `not_evaluated`; il ne
  produit jamais `covered`.
- [ ] Les champs décimaux du plan conservent les bornes `costing` : coefficient
  d'au plus 256 chiffres, `abs(exponent) <= 1000`, `abs(adjusted) <= 1000`;
  le dépassement est filtré et n'expose aucune valeur brute.
- [ ] `model_download_bytes` est distinct des lignes soumises mais déjà inclus
  dans le volume ingress déclaré par le plan; le rapprochement ne le compte
  qu'une fois.
- [ ] Revue indépendante statique : PASS.

## Limites

Cette commande compare des valeurs déclarées pour les seules lignes soumises.
Elle ne prouve ni l'exhaustivité de l'inventaire, ni l'absence de recouvrement
entre des lignes soumises et les acquisitions de modèles, ni des octets
réellement transférés ou facturés. Elle ne consulte pas de fournisseur,
n'évalue pas l'offre ou ses tarifs et n'autorise aucun lancement. La validation
comportementale reste **`DEFERRED_USER`**.

Aucun test, build, import, exécution, média, chemin déclaré, API/provider,
Vast.ai, SSH, réseau ou GPU n'est utilisé dans ce jalon.
