# Grille d’acceptation statique — planchers de durée des transferts J70

Cette grille porte sur le contrat et la revue statique. Elle n’ajoute ni ne
lance de tests logiciels; aucun cas comportemental n’est déclaré exécuté.
L’estimation utilise les volumes et débits directionnels déclarés dans le
plan : elle ne mesure pas le réseau et ne vérifie pas l’offre en direct.

Le futur test média de l’artiste reste bloqué pendant le développement. Son
budget total, modèles, licences, téléchargements, transferts, revue et
corrections inclus, reste limité à **5,00 USD tout compris**.

## Formule, portée et cohérence des phases

- [x] Le plan utilise des TB décimaux et des débits Mbps. Pour chaque
  direction, le plancher est calculé en secondes par
  `seconds = TB_decimal * 10^12 * 8 / (Mbps * 10^6)`, puis converti en heures
  par division par `3600` avant la comparaison à la durée planifiée.
- [x] `ingress_transfer` couvre tout le volume ingress déclaré, y compris les
  entrées, modèles, outils, runtimes, conteneurs, retries, reprises et overhead.
- [x] `model_download` est une sous-phase de l’ingress. Elle peut chevaucher
  d’autres travaux; ses secondes ne sont pas ajoutées une seconde fois au
  temps d’ingress ni à `instance_active`.
- [x] `egress_transfer` couvre tout le volume egress déclaré, y compris les
  fichiers intermédiaires/checkpoints, retries, reprises et overhead.
- [x] Les débits Mbps sont des déclarations du plan, non une garantie de débit
  ou une preuve de performance de l’offre sélectionnée. Le plancher idéal est
  nécessaire mais non suffisant; le runbook demande une marge réaliste pour
  latence, contention et ralentissements.
- [x] Le schéma, le template et le runbook décrivent les formules directionnelles,
  l’inclusion des volumes et la non-addition de la sous-phase modèle.
- [x] Le code ajoute le blocker actionnable `transfer_duration_underestimated`
  si une direction autrement valide a une durée sous son plancher, ainsi que le
  check distinct `transfer_timing` seulement lorsque les deux directions sont
  valides, non ambiguës et au-dessus de leur plancher.
- [x] Les durées, vitesses ou volumes manquants/invalides réutilisent les
  blockers existants; aucune donnée manquante ou direction invalide ne marque
  `transfer_timing` comme passé.
- [x] Les valeurs JSON numériques sont lues en `Decimal` ou en entier borné,
  puis comparées par multiplication croisée exacte, sans division arrondie ni
  conversion flottante : `hours * Mbps * 10^6 * 3600 >= TB * 10^12 * 8`.
- [x] Un lien stage/provider/offre invalide ou ambigu empêche le check
  `transfer_timing`; les blockers de référence distincts restent responsables
  du diagnostic. Le check n’est passé que si deux directions valides passent.
- [x] Le nouveau blocker est allowlisté comme action code 1, sans chevaucher
  l’ensemble des erreurs code 2; les ensembles restent exhaustifs/disjoints et
  les check IDs CLI/préflight restent alignés.
- [x] Les descriptions de schéma signalent que le prévol ne consulte aucune
  offre live et n’infère pas la durée réelle à partir de la seule formule.

## Vérification statique et compatibilité

- [x] J67 (couverture des volumes de composants) et J68/J69 (provenance et URI
  remote-only) restent présents et distincts du contrôle de durée J70.
- [x] Le guide conserve le plafond du futur clip de **5,00 USD tout compris**;
  aucun lancement, fournisseur, média ou modèle n’est utilisé par J70.
- [x] La revue intégrée statique confirme formule, unités, arithmétique exacte,
  classification des blockers, check ID et cohérence
  préflight/CLI/schema/template/runbook; aucun comportement à l’exécution
  n’est revendiqué.

## Vérifications comportementales différées

- [ ] **Différé :** ingress ou egress sous son plancher produit
  `transfer_duration_underestimated`; une égalité ou marge positive passe la
  comparaison correspondante.
- [ ] **Différé :** `transfer_timing` passe uniquement quand les deux
  directions ont des entrées finies, valides, non ambiguës et des durées au
  moins égales à leurs planchers; un blocker dans l’une ou l’autre interdit le
  check réussi.
- [ ] **Différé :** le modèle est compté comme octets ingress, mais son temps
  reste inclus dans le transfert entrant sans double comptage lorsqu’il
  chevauche d’autres phases.
- [ ] **Différé :** les valeurs de débit du plan ne sont pas vérifiées auprès
  d’une offre live et ne garantissent pas le débit réel; aucune API ou mesure
  réseau n’est appelée.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/Vast,
  SSH, modèle, téléchargement, média, conversion ou instance; ces actions
  restent hors du développement de J70.
