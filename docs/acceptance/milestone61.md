# Grille d’acceptation statique — inventaire des frais J61

Cette grille porte sur l’ajout d’un inventaire explicite des frais fixes au
plan distant, au prévol et à la garde locale. Elle sert à la revue statique des
changements intégrés; elle n’ajoute ni n’exécute de test logiciel. Les cases
cochées documentent uniquement la revue statique des changements intégrés;
toute validation comportementale reste différée.

Le futur test de clip reste plafonné à **5,00 USD tout compris**, frais
modélisés, réserve, démarrage, modèles, transferts, revue et corrections
compris. Ce plafond de planification ne garantit pas la facture réelle : un
frais omis ou non borné ne peut être découvert par le validateur local.

## Inventaire explicite et plan J53

- [x] Le nouveau contrat de plan versionné (`1.2.0`) contient un inventaire
  explicite `external_cost_review` avec `reviewed` et
  `unbounded_costs_remain`, et une liste `additional_charges` d’éléments
  identifiés par ID sûr, catégorie contrôlée, montant USD décimal fini et
  couverture explicite.
- [x] Un plan ne peut être `preflight_ready` que si l’inventaire a été examiné
  et qu’aucun frais non borné ne reste (`reviewed=true`,
  `unbounded_costs_remain=false`). Une liste vide signifie « inventaire
  examiné, aucun frais supplémentaire connu », jamais « frais non renseignés ».
- [x] Les anciennes versions restent lisibles selon leur contrat, mais un
  plan sans examen explicite des frais supplémentaires ne passe pas le
  prévol-ready; aucune migration ne transforme silencieusement l’absence de
  données en zéro.
- [x] Les montants des frais utilisent les mêmes limites de précision et de
  magnitude que le calcul USD existant. Les identifiants/catégories sont
  validés et leurs valeurs brutes ne sont pas copiées dans les blockers ou
  messages non allowlistés.
- [x] Les valeurs de couverture sont exactement `prior_confirmed_spend`,
  `subtotal` ou `reserve`; une valeur absente ou inconnue bloque le prévol.
- [x] `prior_confirmed_spend` regroupe une seule fois les frais déjà payés
  avant le prévol. Leur somme doit être couverte par le montant agrégé
  `prior_confirmed_spend_usd`; elle n’est ni ajoutée au subtotal, ni ajoutée à
  la réserve, ni recomptée comme une nouvelle dépense observée par J54.
- [x] Les frais de couverture `subtotal` sont additionnés une seule fois à la
  ligne `external_charges`, et le calcul vérifie exactement
  `subtotal = compute + storage + ingress + egress + external_charges`.
- [x] Les frais de couverture `reserve` sont une allocation de la réserve
  existante : leur somme ne dépasse pas `reserve_usd`, ils ne sont pas ajoutés
  une seconde fois au subtotal ou à l’estimation. Le contrôle final conserve
  `prior_confirmed_spend + subtotal + reserve <= hard_cap`.
- [x] Les sommes, comparaisons et blockers restent Decimal exacts; une valeur
  absente, non finie, hors limites, incohérente ou un dépassement produit un
  prévol bloqué, jamais un montant nul implicite ni un état prêt.
- [x] La partition J60 des codes blockers de prévol reste exhaustive et
  disjointe après ajout J61 : `external_cost_review_required`,
  `external_cost_review_invalid`, `additional_charge_invalid`,
  `external_charges_cost_mismatch` et `external_charges_reserve_exceeded` sont
  explicitement classés. Selon la classification du backend, ces blockers de
  plan sont actionnables/code `1`; les erreurs d’infrastructure et
  `numeric_overflow` restent code `2`. Aucun code inconnu ou non classé ne
  peut être ramené à une décision métier ou à un état prêt.

## Observations de dépense et garde J54

- [x] Le snapshot versionné de J54 conserve l’examen de l’inventaire et les
  frais du rapport de prévol dans une projection allowlistée, sans recopier de
  contenu libre du plan.
- [x] L’observation confirme explicitement que l’inventaire des frais
  supplémentaires a été revu et fournit les dépenses cumulées par ID pour
  chaque frais planifié de couverture `subtotal` ou `reserve`.
- [x] Chaque frais planifié dispose d’une confirmation cumulative; sa
  provenance est portée par le champ global `observation.source_basis`, sans
  champ de source libre par ligne. `local_estimate` est refusé par la garde.
  Une dépense encore nulle est représentée explicitement par `0`, et une liste
  vide n’est valide que s’il n’y a aucun frais planifié à confirmer.
- [x] Confirmation manquante, provenance globale absente/invalide ou locale,
  ID inconnu ou dupliqué, inventaire non revu, valeur invalide ou dépense
  cumulée supérieure au montant planifié mène à
  `manual_intervention`/code `1`, jamais à `continue`.
- [x] Les frais déjà payés (`prior_confirmed_spend`) sont inclus une seule fois
  dans la dépense antérieure agrégée; la garde ne les demande pas de nouveau
  dans l’observation et ne les additionne pas à une seconde baseline.
- [x] Les confirmations des frais `subtotal` réconcilient les montants
  planifiés et les dépenses cumulées sans les recompter au-delà des
  composantes du plan. Les frais `reserve` consomment la réserve allouée une
  seule fois; leur montant payé n’est pas ajouté au forecast en plus de la
  réserve qui le couvrait.
- [x] Toute dépense/charge planifiée sans confirmation exploitable ou toute
  incohérence entre inventaire, prévol et observation reste fail-closed; la
  réserve disponible ne peut pas être surestimée.

## Rapport J55, documentation et compatibilité

- [x] Le rapport J55 versionné `1.1.0` requiert `external_charge_ledger` dans
  son schéma de sortie. Chaque ligne respecte `externalChargeLedgerRow` avec
  uniquement `charge_id`, `category`, `coverage`, `planned_usd`,
  `confirmed_spend_usd` et `remaining_usd`; les montants sont des chaînes USD
  décimales bornées et aucun champ libre du plan ou de l’observation n’est
  exposé.
- [x] L’algèbre du rapport garde distincts le subtotal, la réserve allouée,
  les frais déjà payés et les dépenses cumulées observées; aucun frais n’est
  inclus deux fois dans la dépense, le forecast ou le budget restant.
- [x] Un prévol bloqué par frais non examinés/non bornés, ou un snapshot dont
  les frais planifiés ne peuvent être réconciliés, ne peut donner une action
  `continue`.
- [x] README et guides expliquent les trois catégories de couverture, la
  revue explicite même lorsque la liste est vide, le traitement des frais
  inconnus, la compatibilité des plans anciens, les confirmations cumulées et
  l’absence de garantie de facture réelle.
- [x] La documentation garde le futur test du clip à **5,00 USD maximum tout
  compris**, sans présenter le cap local comme une limite fournisseur
  atomique ou une garantie de coûts non modélisés.
- [x] Après intégration, la revue statique confirme la cohérence du schéma,
  template, costing, prévol, snapshot, garde, rapport et documentation, ainsi
  que `git diff --check` et le parsing permis des fichiers concernés.

## Vérifications comportementales différées

- [ ] **Différé :** plan v1.2 avec inventaire explicitement examiné vide, puis
  frais chacun de couverture `prior_confirmed_spend`, `subtotal` et `reserve`;
  vérifier les sommes exactes, plafonds, et l’absence de double comptage.
- [ ] **Différé :** inventaire absent, non examiné, frais non borné, montant
  absent/non fini/hors limites, ID/catégorie/couverture invalide, somme de
  frais payés incohérente, charge subtotal incorrecte ou allocation reserve
  supérieure à la réserve; confirmer le blocage fermé.
- [ ] **Différé :** plan ancien lisible mais non prêt jusqu’à examen et mise à
  jour explicites, sans migration automatique ni interprétation de champ
  absent comme zéro.
- [ ] **Différé :** observation J54 avec frais planifiés non payés à `0`, frais
  payés partiellement/entièrement, confirmations manquantes ou en doublon,
  ID/source inconnus/absents et montant confirmé au-delà du plan; vérifier
  `manual_intervention` et le ledger J55.
- [ ] **Différé :** les frais déjà payés sont déjà reflétés dans
  `prior_confirmed_spend_usd`, ne sont jamais observés ou comptés une seconde
  fois; les frais `reserve` payés réduisent la réserve allouée sans augmenter
  le forecast deux fois.
- [ ] **Différé :** plafond du clip à 5,00 USD tout compris; aucun appel
  fournisseur, API, lancement, transfert, exécution de média ou instance
  pendant ce jalon.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/provider,
  SSH, modèle, média ou Vast; ces actions restent interdites pendant le
  développement.
