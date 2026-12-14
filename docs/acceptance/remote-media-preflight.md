# Grille d’acceptation statique — prévol multimédia distant

Cette grille sert à la revue documentaire, contractuelle et statique de J52/J53.
Elle ne constitue ni une suite de tests logiciels ni une autorisation de lancer
une instance. Les cases cochées attestent uniquement les critères documentaires
ou statiques relus. Les cases laissées vides attendent une offre/job réel ou une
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
- [x] Le runbook et le template documentent la normalisation des rates Vast
  depuis le détail de l’offre: `dph_base` alimente compute;
  `dph_total` sert au rapprochement et n’est jamais repris comme compute auquel
  on additionnerait stockage ou bandwidth; `inet_down_cost` alimente ingress
  et `inet_up_cost` alimente egress. Une unité OpenAPI en USD/GB est convertie
  en USD/TB décimal par multiplication par 1000. Le détail live de l’offre
  reste l’autorité pour vérifier unités et sens; les taux d’une offre réelle
  ne sont pas vérifiés ici.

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
- [x] Le template exige d’arrondir `instance_active` à la seconde facturable
  suivante avant conversion en heures et interdit de supposer des économies
  sub-seconde dans l’estimation compute ou `reserve_usd`. La page officielle
  Billing indique une facturation compute pour chaque seconde d’activité; la
  runbook prévoit une réserve explicite pour aléas et variations. Les valeurs
  d’un job réel restent à vérifier
  ([Billing](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx)).
- [ ] L’estimation et la réserve d’un job réel couvrent effectivement les
  secondes facturables prévues; cela reste à revalider avec le devis et les
  durées de l’offre retenue.
- [x] Le plan laisse la réserve en montant propre au job, sans pourcentage
  universel fixé par le schéma ou le template.
- [x] Le schéma exige une réserve positive pour le prévol; le validateur
  renvoie `reserve_invalid` pour zéro ou une valeur négative. Le runbook et le
  template laissent ce montant propre au job, sans pourcentage universel, et
  précisent que le prévol valide positivité et arithmétique, pas l’adéquation du
  tampon au risque réel.
- [ ] L’adéquation de la réserve d’un job réel aux incertitudes et variations
  de son exécution reste à valider par l’opérateur.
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

- [x] Le schéma 1.1.0 et le template portent `min_gpu_count`,
  `min_ingress_mbps` et `min_egress_mbps`, ainsi que les valeurs fournies
  `selected_host.ingress_mbps` et `selected_host.egress_mbps`, toutes les
  capacités réseau étant en Mbps. Le prévol local compare le nombre de GPU et
  chaque débit directionnel positif aux critères; les brouillons peuvent garder
  les champs à `null`, mais le prévol les bloque tant qu’ils ne sont pas
  renseignés. Il n’interroge ni ne revalide l’offre live.
- [x] Le runbook expose ces noms et la distinction ingress entrant / egress
  sortant en Mbps. Les valeurs de l’offre retenue restent à vérifier dans son
  détail live.
- [x] Le schéma 1.1.0 définit `gpu_model_allowlist` comme un tableau canonique
  de chaînes uniques; `[]` signifie aucun filtrage, et une liste non vide exige
  une égalité exacte avec `selected_host.gpu_model`. Le backend bloque les
  valeurs absentes/mal formées et les modèles qui ne correspondent pas; cette
  comparaison est locale et ne revalide pas l’offre live.
- [x] Pour peupler `gpu_model_allowlist`, le runbook précise d’utiliser le nom
  exact retourné par l’offre sélectionnée. Un filtre Search Offers tel que
  `RTX_3090` est un identifiant de recherche et ne doit pas remplacer le nom
  déclaré si les deux diffèrent.
- [x] La documentation des débits Search Offers distingue les unités OpenAPI:
  `inet_down`/`inet_up` en MB/s se convertissent en Mbps par ×8, tandis qu’une
  valeur explicitement en Mbps reste inchangée. Le sens entrant/sortant doit
  être explicite et toute ambiguïté bloque; aucune valeur ni unité n’est
  validée sur une offre live dans cette revue.
- [x] Le contrat, le validateur et la documentation n’exposent pas de seuil ou
  débit réseau agrégé `min_network_mbps`/`network_mbps`, puisqu’aucune mesure
  d’offre correspondante n’est disponible. Seuls les seuils directionnels
  `min_ingress_mbps`/`min_egress_mbps` et débits fournis
  `ingress_mbps`/`egress_mbps` restent; le schéma/code/template/runbook actuels
  les appliquent par direction. Les valeurs restent des déclarations fournies
  par l’opérateur, pas une validation live.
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

- [x] Le runbook cite les pages primaires Vast.ai et date la consultation au
  **2026-12-14**; il décrit les prix comme variables à revalider.
- [x] Il distingue compute actif/connecté à la seconde, stockage estimé de la
  création jusqu’à `Destroy` et bandwidth compté selon les octets transférés.
- [x] Il conserve explicitement l’ambiguïté de `Loading`: la FAQ ne nomme pas
  la ligne visée par « not charged », tandis que Managing Instances parle du
  téléchargement d’image Docker; les pages n’établissent ni sa source/payeur
  ni sa ligne comptable. Le runbook n’attribue donc pas ce transfert au
  bandwidth utilisateur et ne le déclare pas gratuit par ligne. Il n’en déduit
  pas que l’état entier est gratuit et n’accorde aucune économie Loading au
  prévisionnel, au plafond global de 5,00 USD ou à la réserve. Le CLI hors ligne
  ne détecte pas cet état : l’opérateur laisse le gate bloqué ou couvre
  conservativement l’exposition avant qu’il puisse autoriser. Le stockage est
  évalué jusqu’à `Destroy` même après arrêt, et `Destroy` supprime les données.
- [x] Les références pointent vers les pages officielles Pricing, Billing,
  Managing Instances, Templates et Data Movement.

## Prévol local CLI J53 — revue statique

- [x] La CLI expose `remote-plan preflight --plan PATH
  --max-quote-age-seconds N`; le paramètre d’âge est un entier positif.
- [x] Le service ne lit que le plan local avec `_read_json` borné. La lecture
  rejette les fichiers non réguliers/liens symboliques, vérifie l’identité du
  fichier ouvert, limite les octets lus et exige UTF-8/JSON strict.
- [x] Pour le prévol, `_read_json` active `parse_float=Decimal`, rejette les
  constantes non finies et les clés d'objet dupliquées. Le validateur remplace
  les vérifications JSON Schema `number`/`integer` par un type-checker Decimal;
  il accepte `0.0` pour un champ entier uniquement si la valeur est exactement
  intégrale, sans convertir les nombres décimaux en flottants binaires.
- [x] Le validateur JSON Schema Draft 2020-12 est optionnel; son absence,
  l’absence/invalidité du schéma, ou une référence externe bloquent au lieu de
  sauter la validation. Le contrôle n’installe ni ne résout de schéma réseau.
- [x] Le code contrôle localement unicité des IDs par type, références
  artefacts/composants/étapes/producteurs, acyclicité DAG, chemins et
  correspondance des archives, fournisseur/devis, horodatages et âge maximal
  du devis depuis l’horloge locale.
- [x] Le contrôle de ressources rejette une sélection dont le disque hôte est
  inférieur à `min_disk_gb`; il exige aussi
  `min_disk_gb <= storage.allocation_gb <= selected_host.disk_gb`. Ces relations
  sont cohérentes entre le validateur relu, le runbook et le blocage du template.
- [x] Le validateur compare localement `selected_host.gpu_count` à
  `min_gpu_count`, puis `selected_host.ingress_mbps` et `egress_mbps` à leurs
  minimums directionnels. Les valeurs sont déclarées en Mbps et leur origine
  reste le plan fourni, pas une offre Vast interrogée en direct.
- [x] Le rapport local indique `launch_performed=false` et
  `provider_quote_fetched=false`; le code ne retourne pas le plan brut et le
  formatter CLI filtre les champs et codes par allowlist.
- [x] Le calcul Decimal recalcule et valide chaque ligne compute/stockage/ingress/
  egress, le sous-total, le total avec réserve, puis la dépense antérieure plus
  le total contre le plafond; il vérifie aussi le sous-plafond de revue et les
  bornes de durées, sans ajouter deux fois le coût de revue au compute.
- [x] `validate_cost_plan` compare en `Decimal` chaque durée de phase Running
  (`remote_setup`, `model_download`, `ingress_transfer`, `gpu_active`,
  `remote_non_gpu_processing`, `review`, `corrections`, `egress_transfer`,
  `finalization`) séparément à `instance_active`; il émet
  `phase_exceeds_instance_active` si l’une dépasse. Il ne somme pas ces phases,
  qui peuvent se chevaucher. Il exige aussi que les deux durées de stockage,
  `durations_hours.storage_create_to_destroy` et
  `storage.duration_hours_create_to_destroy`, couvrent au moins
  `instance_active` (`storage_shorter_than_instance_active`). Review et
  corrections restent bornées chacune par leur plafond, puis ensemble par
  `human_review.total_hours`; leur coût est déjà compris une seule fois dans le
  compute.
- [x] Les volumes de transfert utilisent des octets et des TB décimaux
  (`1 TB = 10^12 octets`); le validateur compare
  `ingress_tb × 10^12 >= input_bytes + model_download_bytes` et
  `egress_tb × 10^12 >= output_bytes` avec `Decimal`. La doc du validateur exige
  que `output_bytes` représente tous les outputs, intermédiaires et checkpoints
  copiés au retour.
- [x] Le template et le runbook demandent de compter retries, reprises et
  transferts répétés dans les totaux d'octets ingress/egress. Le prévol vérifie
  uniquement les totaux soumis et ne peut pas établir les octets effectivement
  transférés ni les répétitions qui auront lieu pendant l'exécution.
- [ ] L’exhaustivité réelle de `output_bytes` par rapport aux fichiers qui
  seront effectivement copiés reste à vérifier par l’opérateur; le prévol ne lit
  aucun média/fichier de transfert et ne valide pas un transfert réel.
- [ ] Pour un job réel, l’opérateur fournit une estimation conservatrice de tout
  le temps passé `Running`, y compris attente et ralentissements, ainsi que de
  la durée stockage jusqu’à `Destroy`. Les bornes du prévol ne déduisent pas la
  durée réelle et ne prouvent pas que les durées soumises couvrent l’exécution.
- [x] `human_review.budget_usd` est un sous-plafond USD pour
  `human_review.total_hours`: vérifier
  `provider_offer.rates.compute_instance_usd_per_hour ×
  human_review.total_hours <= human_review.budget_usd`. Ce coût est déjà compris
  dans `instance_active`/compute et ne s’ajoute pas au `subtotal_usd` ni à la
  `reserve_usd`; le validateur applique le sous-plafond et garde le coût de
  revue inclus une seule fois dans le compute.
- [x] Le rapport expose les montants recalculés comme chaînes décimales
  canoniques sous des clés explicitement allowlistées, sans sortie des valeurs
  brutes du plan; le prévol vérifie aussi la présence des montants requis si
  aucune autre erreur de coût ne subsiste.
- [x] Le chemin de code du prévol est en lecture seule et ne contacte ni réseau
  ni fournisseur, n’active aucun plugin, ne lit ni ne traite de média, n’écrit
  aucun plan/registre et ne lance aucune instance.
- [x] Le runbook distingue les contrôles locaux de ce qui reste différé : devis
  live et disponibilité d’offre, sélection/achat, transferts, traitement des
  médias, qualité du livrable, copies/hashes réels et `Destroy` après vérification.

## Limite de portée de cette revue

Les cases cochées attestent une revue documentaire et de source seulement; elles
ne prouvent pas par exécution le comportement du prévol, la disponibilité ou le
prix d’une offre, la fraîcheur live d’un devis, l’arithmétique finale, un
transfert (y compris les retransmissions dues aux retries/redémarrages), une
facturation réelle à la seconde, une destruction distante ou la qualité d’un
résultat multimédia.
Aucune commande OWOW, aucun test, build, import, traitement de média,
téléchargement de modèle, appel API Vast.ai ou lancement/connexion SSH ne fait
partie de cette revue.
