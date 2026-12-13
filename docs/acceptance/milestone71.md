# Grille d’acceptation statique — durée du sous-transfert modèle J71

Cette grille fixe les critères de revue du sous-transfert modèle. Elle n’ajoute
ni ne lance de tests logiciels. La revue statique intégrée J71 est terminée;
seuls les scénarios comportementaux restent différés.

Le futur test média de l’artiste reste bloqué pendant le développement. Son
budget total, modèles, licences, téléchargements, transferts, revue et
corrections inclus, reste limité à **5,00 USD tout compris**. Aucun débit live,
fournisseur, API, réseau ou média n’est consulté.

## Critères statiques

- [x] Le prévol compare `cost_plan.durations_hours.model_download` à
  `cost_plan.durations_hours.ingress_transfer`; le sous-transfert modèle ne
  peut pas dépasser son transfert parent.
- [x] Le blocker de relation est évalué seulement si les deux durées sont
  présentes, finies, bornées et non négatives. Si
  `model_download > ingress_transfer`, le prévol retourne le blocker
  actionnable `transfer_subphase_exceeds_ingress` et ne passe pas
  `transfer_timing`.
- [x] L’égalité `model_download == ingress_transfer` est acceptée par la
  comparaison de sous-phase. Le check `transfer_timing` n’est passé que si les
  deux directions ingress/egress passent aussi les planchers J70 et leurs
  autres préconditions.
- [x] Une durée `model_download` absente, `null` ou non exploitable conserve
  ses blockers de durée/coût existants et n’ajoute pas le blocker de relation.
  Si la forme et les valeurs ingress/egress passent leurs contrôles, le check
  directionnel J70 reste indépendant et peut réussir, même si le rapport global
  reste bloqué par le champ modèle. Si un type ou une valeur hors plage rend le
  document invalide au schéma, `schema_validation_failed` arrête le prévol et
  aucune réussite `transfer_timing` n’est revendiquée. Une durée ingress ou
  egress requise absente/invalide utilise ses blockers existants et ne peut pas
  faire passer `transfer_timing`.
- [x] `transfer_subphase_exceeds_ingress` est allowlisté comme action code 1;
  l’ensemble erreurs/actions reste exhaustif et disjoint, et le check ID
  `transfer_timing` reste aligné entre prévol et CLI.
- [x] Revue statique intégrée confirme les conditions numériques, l’absence du
  check en cas de dépassement, les blockers réutilisés et l’alignement
  préflight/CLI/docs. Aucune preuve d’exécution n’est revendiquée.
- [x] J70 déjà intégré conserve les planchers directionnels exacts avec
  `Decimal`/entiers bornés, la formule TB décimal/Mbps, le blocker
  `transfer_duration_underestimated` et l’absence de double comptage du temps
  modèle dans l’ingress ou `instance_active`.
- [x] J67–J70 restent distincts et préservés; la documentation du clip conserve
  le plafond de **5,00 USD tout compris**.

## Vérifications comportementales différées

- [ ] **Différé :** durée modèle strictement supérieure à ingress déclenche
  `transfer_subphase_exceeds_ingress` et interdit le check `transfer_timing`.
- [ ] **Différé :** durée modèle égale à ingress ne déclenche pas ce blocker;
  les deux planchers J70 doivent toujours passer pour réussir le check global.
- [ ] **Différé :** durée modèle absente, `null` ou non exploitable avec une
  forme valide utilise ses blockers existants, sans blocker de relation; le
  rapport reste bloqué même si le check directionnel J70 est indépendant et ses
  planchers passent. Si le type/la plage échoue au schéma, le prévol s’arrête
  avec `schema_validation_failed`, sans revendication sur le check timing.
- [ ] **Différé :** ingress ou egress manquant/invalide utilise les blockers
  existants et ne produit pas un check `transfer_timing` réussi.
- [ ] **Différé :** les secondes modèle ne sont pas ajoutées une seconde fois
  à ingress ou `instance_active`; aucun débit ou prix réel n’est attesté.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/Vast,
  SSH, modèle, téléchargement, média, conversion ou instance; ces actions
  restent hors du développement de J71.
