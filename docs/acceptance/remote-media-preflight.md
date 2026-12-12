# Grille d’acceptation statique — prévol multimédia distant

Cette grille sert à la revue documentaire et contractuelle de J52. Elle ne
constitue ni une suite de tests logiciels ni une autorisation de lancer une
instance. Les cases restent à cocher par le mini-orchestrateur après intégration
et revue croisée des trois livrables.

## Livrables à relire ensemble

- [ ] Le contrat versionné est dans
  `src/owow/schemas/remote-media-job-plan.schema.json`.
- [ ] Le brouillon JSON est dans `docs/templates/remote-media-job-plan.json`.
- [ ] Le runbook opérateur est dans `docs/usage/remote-media-workflow.md`.
- [ ] Les noms, types, énumérations, chemins et règles décrits correspondent
  entre ces trois fichiers; aucun statut `preflight_ready` ne contourne une
  validation sémantique ou un contrôle de lancement.

## Contrat et portabilité

- [ ] Le schéma porte une version et utilise une structure stricte pour les
  champs définis, tout en prévoyant une extension nommée pour les besoins
  propres à un fournisseur, un adaptateur ou un domaine.
- [ ] Artefacts, composants, livrables, media types et formats sont génériques;
  le contrat peut décrire des types et formats arbitraires sans imposer un
  pipeline audio ou vidéo particulier.
- [ ] Le plan contient un brief de tâche et des critères vérifiables pour les
  livrables obligatoires.
- [ ] Chaque étape a un identifiant, un mode local ou distant, ses entrées,
  sorties, composants, paramètres, prompts, checkpoints et emplacement
  d’archive. `execution.provider_id` est présent: `null` pour une étape locale,
  et l’identifiant du fournisseur pour une étape distante.
- [ ] Chaque composant emploie la forme canonique `cache_status` (`not_assumed`,
  `unknown` ou `verified`); aucun champ parallèle tel que `cache_assumption`
  ne remplace ce statut.
- [ ] `resources.selection_basis` est l’objet strict contenant les booléens
  canoniques `include_total_cost`, `include_storage_bandwidth` et
  `include_reliability_network`, tous à `true`; aucun tableau d’énumérations ne
  le remplace.
- [ ] Chaque artefact contient `produced_by_stage`: l’étape productrice pour
  les artefacts produits, ou `null` pour un artefact source. Les références
  non nulles pointent vers des `stage_id` existants.
- [ ] Les références d’identifiants et l’absence de cycle du DAG sont
  explicitement des validations sémantiques hors JSON Schema. Un schéma valide
  seul ne prouve ni l’existence des références ni l’absence de cycle.
- [ ] Le template est un JSON syntaxiquement valide et ses champs/valeurs
  d’exemple sont compatibles avec le schéma livré.
- [ ] Le template ne contient ni tarif courant figé, ni plafond universel, ni
  exemple spécialisé audio-only, ni secret, mot de passe, token ou clé SSH.
- [ ] Les métadonnées d’un devis ont une source de vérité unique. Si le template
  reprend la forme du runbook, `provider_offer` porte le statut, les horodatages
  et les taux; `cost_plan` référence le devis sans recopier ces données.

## Devis, estimation et plafond

- [ ] Le devis enregistre l’offre/hôte, le fournisseur, le statut, la devise,
  l’heure de cotation, la validité et l’heure de revalidation juste avant le
  lancement. Les tarifs ne sont pas présentés comme fixes ou permanents.
- [ ] Le plan sépare les taux et unités pour compute d’instance par heure,
  allocation de stockage par GB-heure, ingress par TB et egress par TB.
- [ ] Les quantités/durées couvrent le volume des modèles, entrées et sorties;
  la durée GPU active; setup; téléchargements de modèles; transferts; traitement
  non-GPU; revue; corrections; finalisation; et stockage depuis la création
  jusqu’à la destruction de l’instance/allocation.
- [ ] Le calcul sépare les lignes de coût compute, stockage, ingress et egress,
  calcule leur somme, ajoute une réserve et compare le total cumulé à un plafond
  USD configurable et propre au travail, incluant la dépense confirmée
  antérieure lorsqu’il s’agit d’une reprise.
- [ ] Le prévol refuse le lancement si un taux/volume/durée nécessaire manque,
  si le devis manque, est périmé ou n’est pas revalidé, si l’estimation n’est
  pas calculable, ou si total estimé plus réserve et dépense antérieure dépasse
  le plafond. La cause doit rester visible comme blocage; un brouillon incomplet
  ne vaut jamais permission de lancer.
- [ ] `status=preflight_ready` interdit les valeurs nulles, absentes, non finies
  ou incomplètes pour toutes les durées `cost_plan.durations_hours`, tous les
  champs `cost_plan.volumes`, les valeurs de stockage (allocation, durée
  création-à-destruction, GB-heures), `prior_confirmed_spend_usd`, chaque ligne
  de `line_items_usd`, `subtotal_usd`, `reserve_usd`, `estimated_total_usd` et
  `hard_cap_usd`. `provider_offer.offer_id`,
  `cost_plan.provider_quote_id` et `provider_offer.quote_id` sont non vides; le
  lien `cost_plan.provider_quote_id = provider_offer.quote_id` est vérifié
  sémantiquement. Les taux, le devis et sa revalidation sont renseignés et
  valides. `human_review.max_wait_hours`, `total_hours`, `correction_hours` et
  `budget_usd` sont renseignés par des valeurs numériques non `null`. Les
  calculs et l’inégalité cumulée sont contrôlés sémantiquement. Les `null`
  permis dans le schéma restent réservés au brouillon ou au plan bloqué.
- [ ] Le plan n’invente aucun prix lorsque le tarif de l’offre manque. Un devis
  ultérieur et toute reprise nécessitent une nouvelle vérification des prix.

## Session distante et budget borné

- [ ] La politique exprime une session on-demand continue unique et interdit
  explicitement pause et arrêt pendant tout le rush, y compris entre étapes.
  Elle exige `stop_allowed_during_rush=false`,
  `checkpoint_before_budget_destroy=true` et
  `destroy_instance_after_final_verification=true`.
  L’on-demand est décrit comme un choix qui réduit le risque de préemption,
  sans garantie contre les pannes ou l’indisponibilité de l’hôte.
- [ ] La préparation et les traitements CPU possibles sont effectués
  localement. Setup et téléchargement des modèles sont planifiés une seule
  fois dans la session; composants et modèles restent chauds pour les previews,
  corrections et la finalisation.
- [ ] Le plan borne la revue par une durée/fenêtre de réponse, un nombre de
  rondes de correction et un budget. Il définit quoi faire en l’absence de
  réponse et interdit toute attente indéfinie avec l’instance facturée active.
  Sémantiquement, `cost_plan.durations_hours.review <=
  human_review.max_wait_hours`, `cost_plan.durations_hours.corrections <=
  human_review.correction_hours` et leur somme ne dépasse pas
  `human_review.total_hours`. Ces durées sont comprises une seule fois dans
  `cost_plan.durations_hours.instance_active`; JSON Schema peut documenter ces
  relations, mais leur calcul relève du prévol sémantique.
- [ ] Une limite budgétaire qui menace la finition déclenche un checkpoint,
  copie locale des artefacts nécessaires et vérification de leur présence,
  taille et SHA-256; ensuite, détruire l’instance avant dépassement du plafond.
  Ne pas la mettre en pause ni l’arrêter pendant ce checkpoint. Aucune poursuite
  payante n’est implicite.
- [ ] Après destruction, toute reprise exige un nouveau devis et une nouvelle
  session, en partant des artefacts locaux vérifiés.

## Sélection, cache et transferts

- [ ] La sélection d’offre vérifie au minimum VRAM GPU, RAM, disque, réseau et
  fiabilité, ainsi que le coût total estimé; elle ne se fonde pas sur le seul
  tarif GPU.
- [ ] La disponibilité d’une image, d’un modèle ou de poids en cache n’est
  jamais présumée. Le cache d’image de base parfois présent sur un hôte doit
  être vérifié pour l’offre retenue.
- [ ] La méthode de transfert est décidée avant la session après comparaison
  des options disponibles, des volumes, des performances attendues et des
  coûts de l’offre; les frais de transfert ne sont pas supposés nuls.
- [ ] Les outils, modèles et images nécessaires sont identifiés avant le
  lancement avec versions, licences et empreintes lorsque disponibles.

## Archives locales, intégrité et reprise

- [ ] Les sorties nécessaires de chaque étape sont copiées dès qu’elles
  existent dans des répertoires locaux stables numérotés selon
  `workspace/media/NN_<stage>`; le nom d’étape et les chemins du template,
  schéma et runbook sont cohérents.
- [ ] L’archive inclut les intermédiaires/checkpoints requis, et pas seulement
  le livrable final, ainsi que paramètres, prompts, versions, licences,
  empreintes, journaux utiles et manifeste reliant sorties, étape et plan.
- [ ] Avant destruction, chaque copie locale requise est présente et sa taille
  et son SHA-256 sont vérifiés. La destruction attend cette vérification pour
  le checkpoint budgétaire comme pour la livraison normale. Après ce contrôle,
  détruire l’instance distante afin de supprimer ses données et couper les frais
  de stockage; une simple pause ou un arrêt ne remplace pas la destruction.
- [ ] Tout changement de prompt, composant, paramètre ou entrée invalide
  l’étape concernée et ses descendants. Les étapes non impactées restent
  réutilisables; après destruction, seules les étapes descendantes impactées
  sont candidates à une nouvelle session, sur devis frais.

## Sources et exactitude opérationnelle

- [ ] Le runbook cite les pages officielles Vast.ai et donne la date de
  consultation **2026-12-13**; tout prix en direct est présenté comme une
  cotation variable à revalider, jamais comme un tarif garanti.
- [ ] Il distingue explicitement l’état `Loading` du conteneur Docker, indiqué
  comme non facturé dans la FAQ officielle, du setup et des téléchargements de
  modèles exécutés pendant `Running`, qui consomment du temps d’instance actif.
- [ ] Il explique que stockage et compute sont des postes séparés, que le
  stockage alloué peut rester facturé jusqu’à destruction même si une instance
  est arrêtée, et que détruire l’instance efface ses données distantes.
- [ ] Les références du runbook pointent vers les sources primaires suivantes:
  [Pricing](https://github.com/vast-ai/docs/blob/main/guides/instances/pricing.mdx),
  [Billing](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx),
  [Managing Instances](https://github.com/vast-ai/docs/blob/main/guides/instances/manage-instances.mdx),
  [Templates](https://github.com/vast-ai/docs/blob/main/guides/templates/introduction.mdx)
  et [Data Movement](https://github.com/vast-ai/docs/blob/main/guides/instances/storage/data-movement.mdx).

## Limite de portée de cette revue

La revue de J52 est limitée à la forme du schéma, à la syntaxe JSON, à la
cohérence documentaire et à l’examen statique des garde-fous déclarés. Elle ne
prouve pas l’exécution du prévol, la disponibilité ou le prix d’une offre, la
validité effective d’un devis, l’arithmétique d’un calcul, l’intégrité d’un
transfert, ni la qualité d’un résultat multimédia. Aucune commande OWOW, aucun
test, build, import, traitement de média, téléchargement de modèle, appel API
Vast.ai ou lancement/connexion SSH ne fait partie de cette grille.
