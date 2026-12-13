# Grille d’acceptation statique — plancher du temps de téléchargement modèle J75

Cette grille consigne uniquement la revue statique du prévol, du CLI, du schéma,
du template et des guides. Elle n’ajoute ni ne lance de tests logiciels. Les
scénarios comportementaux restent différés.

Le futur test média de l’artiste reste bloqué pendant le développement. Son
budget total, instance, téléchargements, traitement, revue et corrections
inclus, reste limité à **5,00 USD tout compris**. J75 n’utilise aucun média,
fournisseur ni instance.

## Contrat et critères vérifiés statiquement

- [x] Le plancher modèle emploie la relation exacte
  `model_download_hours × ingress_mbps × 10^6 × 3600 >= model_download_bytes × 8`,
  avec `Decimal` borné et sans conversion par `float`.
- [x] Le nouveau blocker `model_download_duration_underestimated` est produit
  seulement si durée et nombre d’octets sont valides et non négatifs et si le
  débit entrant déclaré est valide et strictement positif; les valeurs
  manquantes ou invalides restent classées par les blockers existants.
- [x] Le blocker est actionnable (code CLI `1`) et empêche le check existant
  `transfer_timing` de passer. Aucun nouveau check ID n’a été ajouté; les IDs
  prévol/CLI restent alignés. La partition est statiquement exhaustive et
  disjointe : 13 erreurs et 66 blockers actionnables.
- [x] Les planchers directionnels J70 ingress/egress sont préservés; le
  téléchargement modèle est vérifié comme sous-phase de l’ingress, sans être
  ajouté une seconde fois à la durée d’ingress ou à `instance_active`.
- [x] La relation J71 `model_download <= ingress_transfer` reste présente et
  classée séparément avec `transfer_subphase_exceeds_ingress`.
- [x] Schéma, template, README, guide, prévol et CLI exposent une règle
  cohérente; les vitesses sont des déclarations du plan, pas une mesure réseau
  ni une garantie de performance.
- [x] Le contrôle est une borne nécessaire; le plan doit garder une marge pour
  ralentissements et il ne contacte aucune offre en direct.
- [x] Revue statique effectuée; aucun résultat d’exécution n’est revendiqué.
  AST préflight/CLI et parsing JSON strict du schéma/template passent; aucun
  test n’a été lancé.

## Vérifications comportementales différées

- [ ] **Différé :** sous-plancher modèle avec valeurs valides ajoute le blocker
  et omet `transfer_timing` des contrôles passés.
- [ ] **Différé :** durée exactement au plancher, ou au-dessus, ne produit pas
  le nouveau blocker si les autres contrôles passent.
- [ ] **Différé :** durée, octets ou débit manquants/invalides gardent leurs
  blockers existants et n’ajoutent pas `model_download_duration_underestimated`.
- [ ] **Différé :** les planchers ingress/egress J70 et la relation parent/
  sous-phase J71 continuent à se classer indépendamment.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/offres/
  instance Vast, SSH, modèles, téléchargements, lecture ou génération média;
  ces actions restent hors du développement de J75.
