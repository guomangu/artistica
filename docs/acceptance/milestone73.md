# Grille d’acceptation statique — checkpoint par étape J73

Cette grille consigne la revue statique des contrats et du code. Elle
n’ajoute ni ne lance de tests logiciels; tous les scénarios réels restent
différés.

Le futur test média de l’artiste reste bloqué pendant le développement. Son
budget total, instance, téléchargements, traitement, revue et corrections
inclus, reste limité à **5,00 USD tout compris**. Aucun média, fournisseur ou
instance n’est utilisé par J73.

## Contrat et revue statique

- [x] L’archive exige `save_each_stage_immediately=true`; toutes les étapes,
  locales ou distantes, sont concernées. Aucun type d’étape explicitement
  dispensé n’existe dans le contrat.
- [x] Un draft peut rester valide selon JSON Schema avec `checkpoints=[]`;
  le schéma garde `checkpoints` comme tableau sans `minItems`.
- [x] Le prévol applique le contrôle à chaque stage, quel que soit le statut
  du plan. Une liste de checkpoints vide déclenche le blocker actionnable
  `stage_checkpoint_missing`.
- [x] Le check ID `stage_checkpoints` ne passe que si le plan contient des
  étapes et que chaque étape déclare au moins un checkpoint.
- [x] La présence d’un checkpoint est distincte de la validité de son chemin:
  `_archive_valid` continue de vérifier séparément que les chemins déclarés
  sont sûrs et sous le répertoire d’archive du stage.
- [x] Les blockers d’identifiants, de références et d’archive existants restent
  présents; les nouveaux contrôles ne les remplacent ni ne les affaiblissent.
- [x] `stage_checkpoint_missing` est allowlisté comme action code 1; la
  partition erreurs/actions reste exhaustive et disjointe, et `stage_checkpoints`
  est aligné dans les check IDs préflight/CLI.
- [x] Schéma, template, README, runbook, prévol et CLI décrivent le même
  contrôle sémantique; les drafts restent souples et les chemins sont validés
  à part.
- [x] Les jalons J67–J72 restent distincts et préservés. Le plafond du futur
  clip reste **5,00 USD tout compris**.
- [x] Revue statique intégrée effectuée; aucun comportement à l’exécution
  n’est revendiqué.

## Vérifications comportementales différées

- [ ] **Différé :** une étape avec `checkpoints=[]` ajoute
  `stage_checkpoint_missing` et empêche le check `stage_checkpoints`.
- [ ] **Différé :** un checkpoint déclaré sur chaque étape permet au check
  `stage_checkpoints` de passer; les IDs restent soumis aux contrôles existants.
- [ ] **Différé :** un chemin de checkpoint dangereux ou hors de l’archive
  reste refusé par le contrôle d’archive, même si le check de présence passe.
- [ ] **Différé :** le contrôle s’applique aux étapes locales et distantes;
  aucun type d’étape n’est dispensé.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/offres/
  instance Vast, SSH, modèle, téléchargement, lecture ou génération média;
  ces actions restent hors du développement de J73.
