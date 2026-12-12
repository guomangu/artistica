# Grille d’acceptation statique — prévol multimédia distant

Cette grille sert à la revue documentaire et contractuelle de J52. Elle ne
constitue ni une suite de tests logiciels ni une autorisation de lancer une
instance. Les cases cochées attestent uniquement les critères documentaires ou
statiques relus. Les cases laissées vides attendent une offre/job réel ou une
validation comportementale différée.

## Livrables à relire ensemble

- [x] Le contrat versionné est dans
  `src/owow/schemas/remote-media-job-plan.schema.json`.
- [x] Le brouillon JSON est dans `docs/templates/remote-media-job-plan.json`.
- [x] Le runbook opérateur est dans `docs/usage/remote-media-workflow.md`.
- [x] Les noms, types, énumérations et chemins se recoupent entre les trois
  fichiers.
- [ ] Le prévol réel empêche un statut `preflight_ready` de contourner ses
  validations sémantiques et contrôles de lancement.

## Contrat et portabilité

- [x] Le schéma porte une version et utilise une structure stricte pour les
  champs définis, tout en prévoyant une extension nommée pour les besoins
  propres à un fournisseur, un adaptateur ou un domaine.
- [x] Artefacts, composants, livrables, media types et formats sont génériques;
  le contrat peut décrire des types et formats arbitraires sans imposer un
  pipeline audio ou vidéo particulier.
- [x] Le plan contient un brief de tâche et des critères vérifiables pour les
  livrables obligatoires.
- [x] Chaque étape a un identifiant, un mode local ou distant, ses entrées,
  sorties, composants, paramètres, prompts, checkpoints et emplacement
  d’archive. `execution.provider_id` est présent: `null` pour une étape locale,
  et l’identifiant du fournisseur pour une étape distante.
- [x] Chaque composant emploie la forme canonique `cache_status` (`not_assumed`,
  `unknown` ou `verified`); aucun champ parallèle tel que `cache_assumption`
  ne remplace ce statut.
- [x] `resources.selection_basis` est l’objet strict contenant les booléens
  canoniques `include_total_cost`, `include_storage_bandwidth` et
  `include_reliability_network`, tous à `true`; aucun tableau d’énumérations ne
  le remplace.
- [x] Chaque artefact contient `produced_by_stage`: l’étape productrice pour
  les artefacts produits, ou `null` pour un artefact source. Les références
  non nulles pointent vers des `stage_id` existants.
- [x] Le schéma et le runbook placent les références d’identifiants et l’absence
  de cycle du DAG dans une validation sémantique hors JSON Schema. Un schéma
  valide seul ne prouve ni l’existence des références ni l’absence de cycle.
- [x] Le template a une syntaxe JSON valide et ses champs/valeurs d’exemple sont
  compatibles avec le schéma livré.
- [x] Le template ne contient ni tarif courant figé, ni plafond universel, ni
  exemple spécialisé audio-only, ni secret, mot de passe, token ou clé SSH.
- [x] Les métadonnées d’un devis ont une source de vérité unique:
  `provider_offer` porte le statut, les horodatages et les taux;
  `cost_plan` référence le devis sans recopier ces données.

## Devis, estimation et plafond

- [ ] Le devis d’un job réel enregistre une offre/hôte, le fournisseur, le
  statut, la devise, l’heure de cotation, la validité et sa revalidation juste
  avant lancement. Les tarifs effectivement relevés sont validés comme
  dynamiques, jamais permanents.
- [x] Le plan sépare les taux et unités pour compute d’instance par heure,
  allocation de stockage par GB-heure, ingress par TB et egress par TB.
- [x] Les champs couvrent volumes de modèles, entrées et sorties; durée GPU
  active; setup; téléchargements de modèles; transferts; traitement non-GPU;
  revue; corrections; finalisation; stockage création-à-destruction.
- [x] Le calcul documente des lignes séparées compute, stockage, ingress et
  egress, leur somme, une réserve, et le plafond USD par job incluant la dépense
  confirmée antérieure pour une reprise.
- [ ] Le prévol réel refuse le lancement si un taux/volume/durée manque, si le
  devis manque, est périmé ou non revalidé, si l’estimation est incomplète ou
  si dépense antérieure + estimation + réserve dépasse le plafond.
- [ ] Un plan `preflight_ready` réel rejette les valeurs nulles/incomplètes,
  vérifie l’égalité de devis, les calculs, la fraîcheur et l’inégalité cumulée.
- [x] Le schéma, le template et le runbook n’inventent aucun tarif ni plafond
  universel; ils prévoient un devis et un plafond propres à chaque job.

## Session distante et budget borné

- [x] Le contrat décrit une session on-demand continue, sans pause ni stop
  pendant le rush, avec setup/téléchargement uniques, modèles chauds et
  `Destroy` après vérification. Il précise que l’on-demand réduit le risque de
  préemption sans garantir l’absence de panne.
- [x] Le runbook demande de préparer localement scripts, environnement et
  tâches CPU possibles avant la session distante.
- [x] La frontière de durée est explicite: `cost_plan.durations_hours.local_preparation`
  décrit la préparation locale avant location et est exclue de
  `instance_active` et du compute. `instance_active` est l’unique durée compute
  et couvre toute la location `Running`, y compris attente et toute phase
  transfert, revue ou finalisation CPU qui survient alors; ces durées ne sont
  pas recomptées.
- [ ] Le plan d’un job réel borne la revue par une fenêtre, des rondes et un
  budget renseignés, définit la suite en l’absence de retour et respecte les
  inégalités de durée de revue/corrections.
- [ ] Le checkpoint local, la copie vérifiée puis `Destroy` avant dépassement
  du plafond sont confirmés par exécution réelle.
- [ ] Une reprise après destruction repart d’un devis et d’une session nouveaux
  et ne relance que les descendants impactés, validés par un parcours réel.

## Sélection, cache et transferts

- [ ] Une offre réelle répond aux seuils GPU VRAM, RAM, disque, réseau et
  fiabilité et a été comparée sur son coût total, pas seulement le tarif GPU.
- [x] Le contrat et le template n’assument aucun cache de modèle/poids; le
  runbook distingue la mise en cache possible d’images Vast, à vérifier sur
  l’hôte retenu.
- [ ] Une méthode réelle de transfert est décidée avant session après
  comparaison des coûts et performances de l’offre choisie.
- [ ] Les versions, licences, tailles et empreintes des modèles/outils du job
  réel sont renseignées avant lancement.

## Archives locales, intégrité et reprise

- [x] Les chemins numérotés du schéma/template suivent
  `workspace/media/NN_<stage>` et concordent avec le runbook.
- [x] Le contrat et le runbook déclarent l’archivage des intermédiaires et
  checkpoints, paramètres, prompts, versions, licences, empreintes, logs et
  manifeste, pas seulement du livrable final.
- [ ] Une exécution réelle copie chaque sortie dès qu’elle existe et vérifie
  les tailles et SHA-256 locaux avant `Destroy`.
- [x] Le schéma et le runbook prescrivent l’invalidation d’une étape changée et
  de ses descendants, puis la reprise ciblée à partir des checkpoints locaux.
  Le comportement n’a pas été exécuté dans cette revue.

## Sources et exactitude opérationnelle

- [x] Le runbook cite les pages officielles Vast.ai et date la consultation au
  **2026-12-13**; il décrit les prix comme variables à revalider.
- [x] Il distingue l’état `Loading` Docker indiqué comme non facturé dans la
  FAQ officielle du setup et des téléchargements de modèles pendant `Running`.
- [x] Il sépare compute et stockage, indique que le stockage reste facturé
  jusqu’à destruction malgré un arrêt, et que `Destroy` supprime les données.
- [x] Les références pointent vers les pages officielles Pricing, Billing,
  Managing Instances, Templates et Data Movement.

## Limite de portée de cette revue

Les cases cochées attestent une revue documentaire/statique seulement; elles
ne prouvent pas le comportement d’un prévol, la disponibilité ou le prix d’une
offre, la fraîcheur effective d’un devis, l’arithmétique réelle, un transfert,
une destruction distante ou la qualité d’un résultat multimédia. Aucune
commande OWOW, aucun test, build, import, traitement de média, téléchargement
de modèle, appel API Vast.ai ou lancement/connexion SSH ne fait partie de cette
grille.
