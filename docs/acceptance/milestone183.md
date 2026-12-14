# J183 — lier le rapprochement aux quotes de chaque ligne

## Critères d'acceptation

- [ ] Pour l'inventaire v1.1, le rapport JSON et texte expose
  `transfer_item_quote_bindings`, avec une entrée par ligne soumise et
  uniquement `item_index` (1-based), `direction` et
  `offer_quote_binding_status` (`matched`, `mismatch` ou `not_evaluated`).
- [ ] Chaque statut compare `transfer_items[*].offer_quote_id` à
  `selected_offer_snapshot.quote_id` sans recopier l'un ou l'autre. Deux
  valeurs présentes et égales donnent `matched`; deux valeurs présentes et
  différentes donnent `mismatch`; une valeur explicitement `null` donne
  `not_evaluated`. Une propriété requise omise ou mal typée bloque le document
  au niveau du schéma avant tout statut par ligne.
- [ ] Les bindings par ligne comparent l'inventaire au snapshot local
  indépendamment des liaisons snapshot/plan; un mismatch global n'efface pas
  les statuts par ligne mais maintient les deux directions à
  `not_evaluated`.
- [ ] Une direction ne reçoit ses statuts `*_volume_status` et
  `*_wire_bytes_delta_status` que si les trois liaisons globales
  `plan_id_status`, `provider_offer_quote_status` et
  `cost_plan_provider_quote_status` sont `matched`, si la direction contient au
  moins une ligne et si chaque ligne de cette direction a un binding quote
  `matched`.
- [ ] Un binding `mismatch` ou `not_evaluated` bloque seulement le volume et le
  delta de sa direction; tous deux restent `null`/`not_evaluated`. L'autre
  direction peut être évaluée indépendamment lorsque ses conditions sont
  réunies. Une direction sans ligne reste `not_evaluated`, même si
  `model_download_bytes` est renseigné.
- [ ] Les contrôles conservent les règles J178/J179 : `model_download_bytes`
  est ajouté une seule fois au contrôle ingress de volume, jamais au delta;
  le delta est somme des octets observés moins estimés, exactement et avec les
  bornes existantes. Un delta exige une direction non vide et les deux totaux
  observé/estimé de chaque ligne; un total manquant ou `null` laisse le delta
  `null`/`not_evaluated`. Aucune valeur `null` n'est remplacée par zéro.
- [ ] Un mismatch par ligne ne transforme pas le résultat global en erreur :
  `status=validated` signifie seulement qu'un rapport a été produit;
  `launch_authorized=false` demeure inchangé.
- [ ] Le rapport filtré ne contient ni identifiant brut, ni chemin, ni autre
  valeur de quote. Le texte et le JSON décrivent les mêmes états par ligne et
  par direction.
- [ ] La sortie v1.0 reste strictement inchangée et report-only; `byte_count`
  reste non qualifié, sans nouvelles entrées de binding ni calcul de volume ou
  delta.
- [ ] README, guide opérateur, runbook et cette grille concordent. Aucun
  changement de schéma, persistance, dépendance, calcul de prix, readiness,
  disponibilité d'offre ou validation live n'est introduit.
- [ ] Revue statique indépendante : PASS.

## Limites et validation

Les statuts v1.1 vérifient uniquement le lien entre une quote de ligne et le
`selected_offer_snapshot` du même inventaire. Ils ne prouvent ni fraîcheur,
authenticité, offre courante, volume réseau réel, prix, readiness ou facture.
Le comportemental reste **`DEFERRED_USER`**.

Cette grille consigne les critères statiques; elle ne rapporte pas d'exécution
comportementale. Aucun test, build, import, lancement CLI/runtime, média,
provider/réseau, Vast.ai, SSH, modèle ou GPU n'est effectué.
