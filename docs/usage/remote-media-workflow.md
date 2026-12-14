# Planifier un travail multimédia distant

Ce runbook accompagne le schéma [`remote-media-job-plan.schema.json`](../../src/owow/schemas/remote-media-job-plan.schema.json)
et son exemple [`remote-media-job-plan.json`](../templates/remote-media-job-plan.json).
Le plan décrit un graphe multimédia extensible : les artefacts peuvent être du
texte, des images, du son, de la vidéo, des scènes, des documents ou tout autre
format déclaré par un adaptateur. Il reste un brouillon tant que le prévol
n'a pas validé l'offre, les dépendances, les chemins et le budget. Il ne lance
aucune instance.

Le contrat versionné expose `schema_version` (1.3.0 dans le template),
`plan_id` et `status` (`draft`, `preflight_ready` ou `blocked`), ainsi que
`job_brief`, `deliverable_acceptance_criteria`, `provider_offer`,
`session_policy`, `local_preparation`, `resources`, `components`, `artifacts`,
`stages`, `cost_plan`, `human_review`, `recovery` et `archive`. `extensions` est
facultatif et réservé aux ajouts nommés par espace de noms. Les versions 1.1.0
et 1.2.0 gardent leur forme historique lisible pour la migration; le prévol les
bloque avec `deliverable_criteria_migration_required` jusqu'à une conversion
manuelle en 1.3.0. Le statut `preflight_ready` n'est recevable qu'après les
validations sémantiques décrites ci-dessous; il ne constitue pas à lui seul un
ordre de lancement.

## Préparer le travail localement

Inscrire dans le plan un `job_brief` concis et des critères d'acceptation
identifiés pour les livrables obligatoires. En version 1.3.0, chaque entrée de
`deliverable_acceptance_criteria` contient un `criterion_id` stable et une
`description`. La description doit exprimer un résultat observable, pas une
marque de modèle : artefact attendu, type/format, exigence de qualité et méthode
de vérification. Selon le domaine, un critère peut porter sur la durée, les
dimensions, le rythme, la synchronisation, la langue ou une mesure de fidélité.
En 1.3.0, elle doit contenir au moins un caractère non blanc (`\S` dans le
schéma) : une chaîne vide ou uniquement blanche est une erreur de schéma/code
`2`, pas un blocker actionnable. Le texte n'est pas rogné ni autrement modifié;
les espaces périphériques d'une description valide restent tels quels. Le
schéma reste ouvert aux critères propres à chaque adaptateur. Chaque
artefact `role="deliverable"` associe ses critères par
`satisfies_criterion_ids`; la relation est plusieurs-à-plusieurs, avec au moins
un lien dans chaque sens.

Le `job_brief` est lui aussi obligatoire et non vide dans toutes les versions;
la chaîne vide est déjà refusée par `minLength`. Pour `schema_version=1.3.0`, il
doit contenir un caractère non blanc; un brief fait uniquement d'espaces échoue
à la validation du schéma avec le code `2`. Cette contrainte ne crée pas de
blocker sémantique et n'altère pas la valeur saisie. Les plans `1.1.0` et
`1.2.0` conservent leur validation historique; le brief fourni par le template
`1.3.0` est valide.

Avant toute location, figer le plan et préparer localement tout ce qui peut
l'être : inventaire et empreintes des sources, scripts, environnement et
versions, prompts, paramètres, licences, étapes CPU, règles de nommage et
commandes d'archivage. Estimer les tailles d'entrées, de modèles, de sorties et
de checkpoints. Ne pas découvrir les commandes ou installer les outils pendant
la session facturée si ce travail peut être fait avant.

Chaque entrée de `local_preparation` peut rester `planned` dans un brouillon.
Pour obtenir un prévol `ready_for_operator_review`, l'opérateur doit avoir
terminé chaque tâche et déclarer chacune `ready`; une entrée encore `planned`
dans un plan `draft` ou `blocked` conforme au schéma produit le blocker
actionnable `local_preparation_incomplete` (code de sortie `1`). Une liste
vide reste acceptable lorsque rien ne doit être préparé. En revanche, si le
plan déclare déjà `status=preflight_ready`, le schéma exige que chaque tâche
soit `ready` : une tâche `planned` rend alors le document non conforme et le
prévol échoue comme erreur de schéma (code CLI `2`), pas comme blocker
sémantique. Le statut `ready` est une attestation de l'opérateur : le prévol
lit le plan, mais ne vérifie ni les scripts, ni l'environnement, ni la
présence ou le contenu des fichiers, ni l'état du système de fichiers.

Cette barrière s'inspire conceptuellement des dépendances de tâches Airflow,
où les tâches aval attendent la réussite des tâches amont; aucun code ni
dépendance Airflow n'est repris. Voir la
[documentation officielle des DAG Airflow](https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/dags.html)
et sa [licence Apache-2.0](https://github.com/apache/airflow/blob/main/LICENSE).

Chaque artefact déclare son `artifact_id`, son type, son `media_type` et son
format. Chaque stage a un `stage_id`, ses `depends_on`, son mode local ou
distant, ses artefacts d'entrée et de sortie, ses composants requis, ses
paramètres, prompts, checkpoints et son répertoire d'archive. Les références
d'ID et l'absence de cycle dans le DAG sont des contrôles sémantiques du
prévol : JSON Schema valide la forme du document, mais ne peut pas prouver que
les références existent ou que le graphe est acyclique.

Dans `schema_version=1.3.0`, les quatre champs d'artefact requis `role`, `kind`,
`media_type` et `format` doivent contenir au moins un caractère non blanc
(`pattern: "\\S"`). Une chaîne vide reste interdite par `minLength`; les
valeurs uniquement blanches échouent à la validation du schéma et donnent le
code `2`, sans nouveau blocker ni check ID. Leurs valeurs restent des chaînes
ouvertes : rôles, types et formats personnalisés sont acceptés, sans trim ni
normalisation. Tout caractère non blanc, y compris Unicode, convient; les
espaces périphériques d'une valeur valide sont conservés. Les règles historiques
de schéma `1.1.0`/`1.2.0` ne changent pas. `artifacts: []` est toujours permis
par le schéma d'un draft; le prévol garde ses contrôles métier existants.

En `schema_version=1.3.0`, les textes opérationnels suivent aussi une règle de
non-blancheur : `local_preparation[].description` et
`stages[].checkpoints[].reason` doivent contenir un caractère non blanc
(`pattern: "\\S"`). Chaque `stages[].prompts[].text` doit être non vide
(`minLength: 1`) et contenir un caractère non blanc. Une valeur vide de prompt
ou une chaîne composée uniquement d'espaces échoue à la validation du schéma
avec le code `2`; aucun blocker ni check ID ne change. Les textes ne sont pas
rognés ni normalisés, donc leurs espaces périphériques sont préservés s'ils
contiennent aussi un caractère non blanc. Les listes
`local_preparation`, `stages[].checkpoints` et `stages[].prompts` peuvent rester
vides selon le schéma; les exigences sémantiques préexistantes, notamment la
préparation locale et la présence de checkpoints par stage, restent distinctes.
Ces contraintes de non-blancheur et de longueur sont limitées à la version
1.3.0; les formes `1.1.0` et `1.2.0` gardent leur validation historique.

### Déclarer les livrables à rapatrier

Le prévol exige au moins un artefact de sortie avec `role="deliverable"`;
sinon il retourne le blocker actionnable `deliverable_artifact_missing`. Chaque
artefact portant ce rôle doit nommer dans `produced_by_stage` un stage existant
et ce stage doit inclure son `artifact_id` dans `output_artifact_ids`; une
sortie sans producteur ainsi déclaré donne
`deliverable_artifact_not_generated`. Le check `deliverables` ne passe que
lorsqu'il existe au moins un livrable et que tous ces liens producteur-sortie
sont valides. Ces blockers s'ajoutent aux contrôles existants de références,
producteurs et d'archive, sans les remplacer. Le contrôle d'archive vérifie
séparément les chemins locaux sûrs sous le répertoire du stage.

Le check `artifact_paths` refuse aussi deux artefacts distincts qui déclarent
exactement la même chaîne `local_path` non nulle dès qu'au moins l'un d'eux est
produit par un stage (`produced_by_stage` non nul). Le blocker actionnable est
`artifact_output_path_collision`. Des artefacts d'entrée seuls peuvent partager
un chemin : cette règle évite qu'une sortie écrase une entrée ou une autre
sortie déclarée. La comparaison porte uniquement sur les chaînes fournies; elle
ne résout ni ne normalise les chemins et n'inspecte pas le système de fichiers.
Les contrôles de chemin sûr et de confinement sous l'archive du stage restent
séparés.

### Relier les critères aux livrables

En `schema_version=1.3.0`, `deliverable_acceptance_criteria` est une liste
d'objets `{criterion_id, description}`. Chaque `criterion_id` est unique dans
le plan. Un artefact indique les critères qu'il couvre dans
`satisfies_criterion_ids`; un critère peut être couvert par plusieurs livrables
et un livrable peut couvrir plusieurs critères. Pour passer le check existant
`deliverables`, chaque critère doit référencer au moins un artefact unique,
généré et de rôle `deliverable`, et chaque artefact `deliverable` doit porter
au moins une référence. Cet extrait illustre une relation plusieurs-à-plusieurs
(le vrai plan doit aussi remplir les autres champs d'artefact et de stage
requis par le schéma) :

```json
{
  "deliverable_acceptance_criteria": [
    {"criterion_id": "output-validity", "description": "The output opens and passes the agreed validation."},
    {"criterion_id": "quality-target", "description": "The output meets the agreed quality target."}
  ],
  "artifacts": [
    {"artifact_id": "primary-output", "role": "deliverable", "produced_by_stage": "finalize", "satisfies_criterion_ids": ["output-validity", "quality-target"]},
    {"artifact_id": "preview-output", "role": "deliverable", "produced_by_stage": "preview", "satisfies_criterion_ids": ["output-validity"]}
  ]
}
```

Les liens absents ou superflus sont actionnables (code CLI `1`) : liste de
critères vide, `deliverable_criteria_missing`; critère sans livrable,
`deliverable_criteria_uncovered`; livrable sans critère,
`deliverable_artifact_unmapped`; ID de critère inconnu ou référence associée à
un rôle différent de `deliverable`, `deliverable_criterion_reference_invalid`;
IDs de critère dupliqués et donc ambigus,
`deliverable_criterion_id_ambiguous`. Ces erreurs ne remplacent pas les
contrôles existants de producteur, de référence ni d'archive. Aucun nouveau
check ID n'est ajouté, afin de garder stable la forme des rapports de prévol et
des snapshots de garde budgétaire.

Les versions 1.1.0 et 1.2.0 restent lisibles sous leur ancienne forme de
critères textuels, mais ne peuvent pas obtenir un prévol prêt : le code `1` et
`deliverable_criteria_migration_required` exigent une migration manuelle vers
1.3.0 avec des identifiants et des liens explicites. Le schéma de 1.3.0 permet
des drafts incomplets, dont les critères ou correspondances peuvent être
absents; le prévol les bloque actionnablement au lieu de déclarer une réussite.
Une liste `deliverable_acceptance_criteria` vide reste valide pour un draft et
déclenche le blocker existant `deliverable_criteria_missing` (code `1`); une
entrée dont la description est vide ou uniquement blanche échoue plutôt à la
validation du schéma (code `2`). Les chaînes historiques de critères des
versions 1.1.0 et 1.2.0 restent lisibles sans cette conversion de forme, mais
le prévol leur impose toujours la migration explicite décrite ci-dessus.
Le contrôle valide la cohérence des références déclarées, pas la qualité du
texte ni le contenu des fichiers : aucun média ou système de fichiers n'est
inspecté.

Résoudre les stages CPU locaux en premier. Choisir ensuite une offre qui
satisfait `resources.selection_criteria.min_gpu_count`, VRAM, RAM, disque,
débits ingress/egress et fiabilité. `resources.selection_criteria.gpu_model_allowlist`
est une liste de noms de modèles : vide, elle n'ajoute aucune restriction; non
vide, `resources.selected_host.gpu_model` doit correspondre exactement à l'un
des noms. Pour cibler un RTX 3090, `RTX_3090` peut servir d'identifiant de
filtre dans la recherche d'offres, mais la allowlist doit copier exactement la
chaîne `resources.selected_host.gpu_model` retournée par l'offre sélectionnée;
ne pas substituer ou transformer le libellé du filtre. Le modèle annoncé
reste une donnée d'offre du plan; le prévol local compare cette valeur, sans
vérifier le matériel live.

Déclarer `resources.selection_criteria.min_ingress_mbps` et
`resources.selection_criteria.min_egress_mbps` comme débits minimaux entrant
dans l'instance et sortant de l'instance. `resources.selected_host.ingress_mbps`
et `resources.selected_host.egress_mbps` sont les débits directionnels
déclarés par l'offre, en Mbps (mégabits par seconde, pas MB/s). L'endpoint
OpenAPI Search Offers documente `inet_down` et `inet_up` en MB/s dans
[`search_offers.yaml`](https://github.com/vast-ai/docs/blob/main/api-reference/openapi/yaml/search_offers.yaml) :
convertir leurs valeurs en Mbps par `valeur × 8`; `inet_down` est l'ingress
vers l'instance et `inet_up` l'egress depuis l'instance. Si une définition
d'endpoint indique déjà Mbps, utiliser sa valeur directement. Confirmer unité
et sens depuis la définition précise de l'endpoint et le détail de l'offre;
bloquer et faire préciser si l'un des deux est ambigu. Le prévol compare
localement les valeurs fournies à leurs minima; il ne consulte ni ne valide
l'offre live. Comparer le coût projeté
complet, pas seulement le prix horaire du GPU. Enregistrer
l'identifiant de l'offre, le fournisseur, les spécifications et la date du
devis dans `provider_offer` et `resources`. Les prix de Vast.ai sont ceux
d'une place de marché et varient selon l'hôte et le moment; les taux du plan
ne sont jamais des tarifs permanents. `provider_offer` est l'unique source de
la quote, de son statut, de ses horodatages et de ses taux. Son `quote_status`
est `pending`, `valid`, `stale` ou `missing`; le prévol exige `valid`, la
devise `USD`, un devis toujours valide (`quoted_at`, `valid_until`) et sa
revalidation juste avant lancement (`revalidated_at`). Les quatre taux
USD s'appellent `compute_instance_usd_per_hour`,
`storage_usd_per_gb_hour`, `ingress_usd_per_tb` et `egress_usd_per_tb` dans
`provider_offer.rates`. `cost_plan` référence cette quote par
`provider_quote_id`; `cost_plan.provider_quote_id` doit être égal à
`provider_offer.quote_id`. Le prévol contrôle sémantiquement cette égalité,
la fraîcheur temporelle réelle de la quote et l'arithmétique des coûts avant
lancement; JSON Schema ne peut pas valider ces relations ou ces calculs. Le
plan ne duplique ni les taux ni le statut de la quote.

Pour normaliser une offre Vast, partir de son détail live et de la
[spécification OpenAPI officielle](https://github.com/vast-ai/docs/blob/main/api-reference/openapi.yaml).
Utiliser `dph_base` pour `compute_instance_usd_per_hour`. Ne jamais prendre
`dph_total` comme taux compute puis lui ajouter stockage ou bandwidth : il sert
seulement au rapprochement du total. Garder `storage_cost` ou
`storage_total_cost` dans la ligne stockage et les convertir en
`storage_usd_per_gb_hour` uniquement après confirmation de l'unité et de
l'allocation concernées. `inet_down_cost` correspond au trafic entrant dans
l'instance (`ingress`); `inet_up_cost` correspond au trafic sortant (`egress`).
L'OpenAPI exprime ces coûts Internet en USD/GB tandis que le plan utilise le TB
décimal : multiplier par 1000 pour obtenir des USD/TB. Confirmer unités et sens
dans le détail d'offre live; en cas d'ambiguïté, bloquer la normalisation au
lieu de deviner. Le prévol local n'atteste pas l'actualité de ces valeurs. Pour
tout autre fournisseur, appliquer ses unités, sens et granularités documentés.

Ne présumer ni que l'image Docker, le modèle ou ses poids sont déjà présents.
Les images de base Vast.ai sont souvent mises en cache chez certains hôtes, ce
qui peut accélérer un démarrage, mais cette disponibilité doit être vérifiée
pour l'offre retenue. La présence d'un modèle ou de poids cachés n'est jamais
une précondition implicite. Déclarer les modèles, outils et images avec leurs
versions, empreintes et licences dans `components`.

## Chiffrer avant le lancement

Un devis doit être daté, associé à l'offre et revalidé juste avant le lancement
de la session. Si un taux manque, si le devis a expiré ou si le contrôle de
lancement ne confirme pas encore les mêmes taux, **ne pas lancer**. Conserver
les champs de taux absents comme non chiffrés dans un brouillon; ne pas les
remplacer par un prix supposé.

Le plan de coût `cost_plan` sépare le calcul et les volumes :

```text
cost_plan.line_items_usd.compute_instance = provider_offer.rates.compute_instance_usd_per_hour
                                             × cost_plan.durations_hours.instance_active
cost_plan.line_items_usd.storage = provider_offer.rates.storage_usd_per_gb_hour
                                    × cost_plan.storage.gb_hours
cost_plan.line_items_usd.ingress = provider_offer.rates.ingress_usd_per_tb
                                    × cost_plan.volumes.ingress_tb
cost_plan.line_items_usd.egress = provider_offer.rates.egress_usd_per_tb
                                   × cost_plan.volumes.egress_tb
cost_plan.line_items_usd.external_charges = somme(
  cost_plan.additional_charges.amount_usd où coverage = "subtotal"
)
cost_plan.subtotal_usd = somme(compute_instance, storage, ingress, egress,
                               external_charges)
cost_plan.estimated_total_usd = cost_plan.subtotal_usd + cost_plan.reserve_usd
cost_plan.launch_gate.launch_allowed = cost_plan.prior_confirmed_spend_usd
                                      + cost_plan.estimated_total_usd
                                      <= cost_plan.hard_cap_usd
```

Le plan v1.2.0 itemise les charges fixes dans
`cost_plan.additional_charges[]`, chacune avec un `charge_id` sûr, une
`category` contrôlée par le schéma, un `amount_usd` exact et un `coverage`.
Une charge `coverage="subtotal"` entre une seule fois dans
`line_items_usd.external_charges`; une charge `coverage="reserve"` est une
allocation finie à l'intérieur de `reserve_usd`, pas une ligne à additionner au
sous-total. Une charge `coverage="prior_confirmed_spend"` a déjà été payée :
son montant est compté une seule fois dans l'agrégat
`prior_confirmed_spend_usd`, jamais dans le sous-total ni dans la réserve.
Ne recomptez pas une ligne déjà payée parmi les charges planifiées.

`cost_plan.external_cost_review.reviewed` atteste que l'inventaire des frais
externes a été examiné. Pour qu'un plan soit `preflight_ready`, cet indicateur
doit être vrai et `unbounded_costs_remain` doit être faux. Une liste vide n'est
donc pas une preuve de coût nul : elle signifie « aucun frais connu après
examen » seulement si ces deux déclarations sont conformes. Toute charge
identifiée mais pas encore chiffrée doit rester explicitement non bornée et
bloquer le prévol; une incertitude finie peut être allouée dans la réserve. Les
charges couvertes par `reserve` doivent être financées dans la réserve sans
être ajoutées une seconde fois au calcul. Les plans schema v1.1 restent
structurellement lisibles, mais J53 les bloque avec
`external_cost_review_required` tant qu'ils ne sont pas mis à jour et que
leur inventaire n'a pas été revu. Aucune migration, attestation ou valeur zéro
n'est appliquée automatiquement.

`human_review.budget_usd` est un sous-plafond USD propre au job pour
`human_review.total_hours`. Pour qu'un prévol soit recevable, la condition
suivante doit être satisfaite :
`provider_offer.rates.compute_instance_usd_per_hour × human_review.total_hours
<= human_review.budget_usd`.
Un brouillon peut conserver `budget_usd=null`, mais le prévol garde alors un
blocker. Ce maximum de revue est déjà inclus dans le coût compute via
`instance_active`; il ne s'ajoute ni à `subtotal_usd` ni à `reserve_usd`.

Dans le JSON, `cost_plan.durations_hours.instance_active` est l'unique durée
utilisée pour calculer les frais compute. Elle couvre toute la location pendant
laquelle l'instance est active/`Running`, pas seulement les kernels GPU : elle
inclut l'attente ainsi que setup, téléchargements, transferts,
revue/corrections, traitements et finalisation quand ils ont lieu pendant
`Running`. Une finalisation CPU locale faite pendant que l'instance reste
`Running` compte aussi. `cost_plan.durations_hours.local_preparation` décrit
au contraire le travail local effectué avant la création/allocation distante;
il est exclu de `instance_active` et des frais compute. Les durées détaillées
sont `local_preparation`, `remote_setup`, `model_download`,
`ingress_transfer`, `gpu_active`, `remote_non_gpu_processing`, `review`,
`corrections`, `egress_transfer`, `finalization`, `instance_active` et
`storage_create_to_destroy`. Elles décrivent les phases, mais ne s'ajoutent pas
une seconde fois à la durée unique `instance_active` pour le calcul compute.
Le prévol contrôle, comme bornes nécessaires mais non suffisantes, que chacune
des durées `remote_setup`, `model_download`, `ingress_transfer`, `gpu_active`,
`remote_non_gpu_processing`, `review`, `corrections`, `egress_transfer` et
`finalization` est inférieure ou égale à `instance_active`, et que
`storage_create_to_destroy` est supérieure ou égale à `instance_active`.
Certaines phases peuvent se chevaucher : ne pas les additionner pour déduire
`instance_active`. `local_preparation` se termine avant la création/allocation
distante et n'entre dans aucune de ces durées facturées. Le prévol local
vérifie seulement ces bornes sur les valeurs fournies; il ne déduit pas la
durée réelle totale. L'opérateur doit estimer avant lancement tout le temps
passé en `Running`, y compris attente, ralentissements et chevauchements.
Comme `model_download` est une sous-phase de l'ingress, le prévol exige aussi
`cost_plan.durations_hours.model_download <= cost_plan.durations_hours.ingress_transfer`.
Si la sous-phase excède son parent, il ajoute le blocker actionnable
`transfer_subphase_exceeds_ingress` (code CLI `1`) et ne marque pas
`transfer_timing` comme passé. Cette relation est contrôlée seulement lorsque
les deux durées sont présentes et valides. Si `model_download` est absent ou
invalide, son blocker de durée existant demeure sans ajouter le blocker J71; le
check J70 `transfer_timing` peut passer si ses deux directions satisfont leurs
planchers, même si le prévol reste bloqué par la durée invalide. Cette relation
ne rajoute pas les secondes de téléchargement à `instance_active` une seconde
fois.
Vast facture le compute à la seconde (source
[Billing](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx)).
Pour chiffrer `compute_instance`, arrondir la durée totale unique
`instance_active` à la seconde supérieure avant de la convertir en heures et
d'appliquer le taux; ne pas compter d'économie pour une fraction de seconde.
La réserve ne doit pas non plus supposer de gain sur ces fractions.
Le prévol valide sémantiquement que
`cost_plan.durations_hours.review <= human_review.max_wait_hours`,
`cost_plan.durations_hours.corrections <= human_review.correction_hours` et
`cost_plan.durations_hours.review + cost_plan.durations_hours.corrections
<= human_review.total_hours`. Ces deux durées sont déjà incluses une seule
fois dans `cost_plan.durations_hours.instance_active`; ne pas les additionner
une deuxième fois au total facturé. JSON Schema ne peut pas vérifier ces
relations ni le total sans risque de double comptage.
`cost_plan.storage` distingue `allocation_gb`,
`duration_hours_create_to_destroy` et les `gb_hours` facturés.
`cost_plan.volumes` déclare `model_download_bytes`, `input_bytes`,
`output_bytes`, `ingress_tb` et `egress_tb`. Utiliser les taux de
`provider_offer.rates` et leur unité déclarée;
les volumes détaillés rendent le calcul vérifiable sans facturer deux fois les
mêmes octets en dehors des lignes ingress/egress ou stockage. Les lignes
`cost_plan.line_items_usd` donnent compute, storage, ingress et egress;
`cost_plan.subtotal_usd` en est la somme.

Les champs de transfert utilisent le TB décimal : `1 TB = 10^12 bytes`.
Sans compression ni déduplication, le prévol exige les couvertures suivantes :

```text
cost_plan.volumes.ingress_tb × 10^12 >= cost_plan.volumes.input_bytes
                                       + cost_plan.volumes.model_download_bytes
cost_plan.volumes.egress_tb × 10^12 >= cost_plan.volumes.output_bytes
```

`cost_plan.volumes.output_bytes` comprend tous les fichiers copiés vers le PC,
y compris les résultats intermédiaires et checkpoints. `ingress_tb` et
`egress_tb` décrivent le total des octets envoyés/reçus pendant la session,
y compris retries, reprises et transferts répétés; ils ne représentent pas
seulement la taille des fichiers uniques. Si la compression ou la déduplication
change les octets transmis, calculer les volumes ingress et egress depuis une
estimation explicite des octets réellement transférés après transformation,
retries compris, et refléter cette estimation dans `cost_plan.volumes`; ne pas
supposer de réduction ou de partage implicite.

### Borne de durée des transferts directionnels

`resources.selected_host.ingress_mbps` et `egress_mbps` sont les débits
directionnels déclarés dans le plan. Le prévol compare chaque durée de transfert
au plancher théorique correspondant, en arithmétique décimale :

```text
ingress_seconds_floor = ingress_tb × 10^12 bytes/TB × 8 bits/byte
                        / (ingress_mbps × 10^6 bits/second)
egress_seconds_floor  = egress_tb  × 10^12 bytes/TB × 8 bits/byte
                        / (egress_mbps  × 10^6 bits/second)
ingress_hours_floor = ingress_seconds_floor / 3600
egress_hours_floor  = egress_seconds_floor / 3600
```

`cost_plan.durations_hours.ingress_transfer` doit être au moins
`ingress_hours_floor`; `egress_transfer` doit être au moins
`egress_hours_floor`. Une durée inférieure produit le blocker actionnable
`transfer_duration_underestimated`. Le check `transfer_timing` n'est réussi
que si les deux volumes, vitesses et durées sont présents, valides et passent
leurs bornes. Pour le sous-temps de téléchargement modèle, le prévol calcule
aussi le plancher au même débit entrant déclaré :

```text
model_download_seconds_floor = model_download_bytes × 8 bits/byte
                              / (ingress_mbps × 10^6 bits/second)
model_download_hours_floor = model_download_seconds_floor / 3600
```

La borne équivalente, évaluée en Decimal sans float, est :

```text
durations_hours.model_download × selected_host.ingress_mbps × 10^6 × 3600
    >= cost_plan.volumes.model_download_bytes × 8
```

Quand la durée, le volume en octets et le débit entrant sont valides et
non-négatifs, avec un débit strictement positif, une durée sous ce plancher
produit le blocker actionnable `model_download_duration_underestimated` (code
CLI `1`) et empêche `transfer_timing` de passer. Si une de ces valeurs manque
ou est invalide, les blockers existants de durée, volume ou ressource restent
applicables sans ajouter ce blocker J75; le check peut passer pour les contrôles
de transfert valides, alors que le rapport global demeure bloqué.

Lorsque les deux valeurs de sous-phase/parent sont présentes et valides, le
check exige également que
`durations_hours.model_download <= durations_hours.ingress_transfer`; un
dépassement produit le blocker actionnable `transfer_subphase_exceeds_ingress`
(code `1`) et empêche le check de passer. Si une valeur manque ou est invalide,
aucun blocker J71 n'est ajouté; les blockers de durée existants s'appliquent et
le check J70 peut passer si ses propres entrées directionnelles sont valides et
passent leurs planchers, alors que le rapport global demeure bloqué. Ces
vérifications utilisent les débits déclarés du plan; elles ne consultent aucune
offre live ni ne mesurent le réseau.

`ingress_transfer` couvre les octets reçus par l'instance depuis l'opérateur
ou téléchargés par le job dans le conteneur pendant le rush (modèles, outils,
runtimes), ainsi que les retries et reprises, selon les taux de l'offre. Le
téléchargement d'un modèle une fois l'instance `Running` est une sous-phase
`model_download` de l'ingress et occupe aussi du temps `instance_active`; il ne
faut pas ajouter ses octets ou sa durée une seconde fois. Cette activité
continue sans action Pause/Stop entre les étapes. `model_download_bytes` est
déjà inclus dans `ingress_tb`. De même, ne pas sommer les durées directionnelles
pour reconstituer la durée active lorsque des transferts se chevauchent. Les
transferts utilisateur entrant/sortant sont comptés selon tous les octets réels
et les tarifs applicables, sans remise liée à l'état de l'instance.

Le pull d'une image Docker gérée par le fournisseur pendant `Loading` est une
catégorie différente des téléchargements de modèles effectués depuis le
conteneur pendant le rush. Les sources citées n'établissent ni si le pull
Docker relève d'un transfert utilisateur ni à qui et sur quelle ligne il est
facturé. Ne l'attribuez pas automatiquement à l'ingress utilisateur, mais ne le
déclarez pas gratuit non plus. Le budget, les transferts de l'utilisateur et
la durée de stockage restent comptés; l'ambiguïté du pull doit être clarifiée
ou couverte par une réserve conservative avant toute autorisation de lancement.

Cette borne de débit idéal est nécessaire, mais elle ne garantit ni le débit
atteint ni la durée réelle : latence, contention, protocoles, reprises et autres
ralentissements peuvent l'allonger. Les vitesses du plan ne prouvent pas la
performance d'une offre. Déclarer une durée réaliste avec marge pour ces aléas;
le prévol ne remplace ni un devis fournisseur revalidé ni une mesure live.

### Composants acquis par les stages distants

Le contrôle local `component_downloads` considère l'ensemble unique des
`component_id` référencés par au moins un stage dont `execution.mode` vaut
`remote`. Un même composant requis par plusieurs stages est compté une seule
fois, conformément à `download_once_per_session=true`. Les composants utilisés
seulement par des stages locaux, ou jamais référencés par un stage, ne sont pas
comptés dans ce contrôle.

Un composant déclaré `kind=container` est une image explicitement acquise par
le job dans le conteneur après `Running`; lorsqu'elle doit être téléchargée,
sa taille figure dans `model_download_bytes`/`ingress_tb` et son temps dans la
session active. Ce composant du job n'est pas le pull de l'image Docker de base
gérée par l'hôte Vast pendant `Loading`, qui reste d'attribution financière
ambiguë. Le template fournit un exemple de composant `kind=container` référencé
par un stage distant pour illustrer le premier cas; l'opérateur doit remplacer
ou retirer ce placeholder selon l'offre et le job réels.

Pour chaque composant distant dont `cache_status` vaut `not_assumed` ou
`unknown`, l'acquisition reste possible. `download_size_bytes` doit alors
contenir un nombre connu; sinon le prévol retourne le blocker actionnable
`component_download_size_missing`. La somme des tailles attendues pour ces
composants uniques doit être couverte par
`cost_plan.volumes.model_download_bytes`; une valeur inférieure produit
`component_download_volume_underreported`. Les bytes supplémentaires déclarés
peuvent couvrir les retries et l'overhead estimé. Cette borne du téléchargement
des composants reste distincte du contrôle ingress : le prévol exige aussi
`ingress_tb × 10^12 >= input_bytes + model_download_bytes`.

`download_size_bytes` décrit le nombre d'octets attendu pour transférer le
contenu complet, pas sa taille une fois installé ou décompressé. Si la
compression modifie la taille transférée, déclarer les bytes du contenu
transféré attendu. Le descripteur OCI lie notamment le digest et la taille en
octets du contenu; il sert ici d'inspiration de contrat, sans code ni
dépendance repris (voir les [sources OCI et Vast.ai](#sources-officielles-vastai-et-oci)).

`cache_status=verified` signifie que l'opérateur atteste que la version complète
choisie est déjà présente sur l'offre sélectionnée pour cette session; elle est
alors exclue du volume de téléchargement calculé. Ce statut ne déclenche aucune
requête au fournisseur, inspection du cache ou vérification du système de
fichiers. Le prévol ne peut pas confirmer cette présence; la responsabilité de
l'attestation reste à l'opérateur.

### Provenance des composants distants

Le contrôle `component_provenance` examine le même ensemble unique de composants
référencés par au moins un stage distant. Chaque composant doit déclarer un
`name` non blanc ainsi que des valeurs non vides pour `version`, `license`,
`source_uri` et `sha256`; une valeur absente, `null` ou blanche dans ces
métadonnées déclenche le blocker actionnable `component_provenance_incomplete`.
Le champ `name` est obligatoire dans le schéma : s'il est absent ou nul, le plan
échoue à la validation de schéma/code `2`; un nom présent mais composé seulement
d'espaces passe la forme (`minLength: 1`) et est bloqué sémantiquement/code `1`.
Cette distinction n'ajoute aucun blocker ni check ID. Les composants utilisés
seulement par les stages locaux, ou jamais référencés, restent hors de ce
contrôle. La provenance reste obligatoire même si `cache_status=verified`
exclut le téléchargement.

Ces champs sont des déclarations opérateur, pas des résultats de vérification.
Le prévol ne résout pas `source_uri`, n'inspecte aucun fichier ou cache, ne
calcule pas le hash et ne le compare à aucun asset; il ne mène pas non plus de
revue juridique de licence. `NOASSERTION` est une valeur non vide qui consigne
l'incertitude sur la licence; elle ne valide ni ne clarifie les droits. Un hash
syntaxiquement valide ne prouve pas l'identité de la ressource distante.

Pour un composant référencé par un stage distant, `source_uri` doit aussi être
une URI absolue syntaxiquement valide au sens de RFC 3986. Le champ accepte par
exemple `https://example.org/model`, `oci://registry.example/repository`,
`urn:example:model:1` et tout schéma futur respectant la grammaire URI; il
n'existe pas de liste blanche de schémas. Une URI relative comme `unknown` ou
`./model.bin`, ou une URI non vide mal formée, produit le blocker actionnable
`component_source_uri_invalid` (code CLI `1`). Une valeur `null`, vide ou
composée d'espaces reste un placeholder de brouillon et produit le blocker J68
`component_provenance_incomplete` (code `1`). Les URI absolues invalides sont
ainsi distinguées des champs de provenance absents. Ces règles concernent
uniquement `components[].source_uri`; elles ne changent pas les URI des
artefacts.

Le `FormatChecker` du prévol vérifie la syntaxe seulement. Pour ce champ,
l'échec de format est rapporté comme `component_source_uri_invalid` (code `1`);
il ne consulte pas DNS, ne résout ni ne contacte l'URI et n'atteste pas que la
ressource existe. Installer l'extra optionnel `remote-preflight`, qui fournit
`rfc3986-validator` au `FormatChecker`. Si le checker URI manque ou est
indisponible, le prévol échoue fermé avec `schema_validator_unavailable`
(erreur CLI code `2`), distincte du blocker actionnable d'URI invalide (code
`1`). Il ne saute jamais le contrôle de format.

Cette syntaxe générique suit RFC 3986, section 4.3, où une URI absolue commence
par un schéma suivi de `:`. CycloneDX 1.7 illustre également des références
externes URL/URN à schéma libre. Ces contrats servent d'inspiration; aucun code
ni dépendance n'est repris : [CycloneDX 1.7 JSON Reference](https://cyclonedx.org/docs/1.7/json/),
[licence Apache-2.0](https://github.com/CycloneDX/specification/blob/master/LICENSE),
[RFC 3986, section 4.3](https://www.rfc-editor.org/rfc/rfc3986#section-4.3).

Le prévol bloque aussi l'offre si les trois bornes disque ne sont pas
satisfaites :

```text
resources.selected_host.disk_gb >= resources.selection_criteria.min_disk_gb
cost_plan.storage.allocation_gb >= resources.selection_criteria.min_disk_gb
cost_plan.storage.allocation_gb <= resources.selected_host.disk_gb
```

Chaque valeur doit être renseignée avant que le prévol soit recevable.

La durée stockage commence à la création de l'instance ou de son allocation et
se termine seulement à sa destruction. Pour un plan `preflight_ready`,
`cost_plan.reserve_usd` doit être explicitement strictement positif et couvrir
les incertitudes retenues pour ce job, y compris les lignes
`coverage="reserve"` et les risques finis non tarifés; aucun pourcentage ni
minimum universel n'est imposé. Leur somme doit tenir dans `reserve_usd`; ne
l'ajoutez pas encore à `subtotal_usd`. Un brouillon peut conserver
`reserve_usd=null`. Le prévol local vérifie la positivité et l'arithmétique,
mais ne peut pas juger si la réserve est suffisante pour les incertitudes
réelles : l'opérateur doit l'estimer.
`cost_plan.estimated_total_usd` est le sous-total de la session plus la
réserve. Le prévol ajoute la dépense confirmée antérieure
(`prior_confirmed_spend_usd`) pour comparer le cumul à `hard_cap_usd`; le
lancement est bloqué si ce cumul dépasse le plafond configuré pour ce travail.
Ce plafond est obligatoire et propre à chaque job; le modèle universel ne fixe
aucune limite budgétaire ni aucun tarif. Une reprise ne remet pas le compteur à
zéro : déduire la dépense confirmée antérieure avant de chiffrer la nouvelle
session et sa réserve. Laisser un taux manquant, un devis périmé, une
revalidation absente ou un dépassement apparaître dans
`cost_plan.launch_gate.blockers` avec `launch_allowed=false`; la forme JSON
seule ne valide ni fraîcheur de quote, ni arithmétique, ni respect du plafond.

La [documentation de facturation Vast.ai](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx), consultée le **2026-12-14**, distingue le compute des instances actives/connectées facturé à la seconde, le stockage selon l'allocation et sa durée, et l'ingress/egress selon le volume d'octets et les tarifs applicables. La [page Pricing](https://github.com/vast-ai/docs/blob/main/guides/instances/pricing.mdx) indique que le stockage reste facturable tant que l'instance existe. Estimer ce stockage depuis la création de l'allocation jusqu'à la confirmation de `Destroy`, même si l'instance est arrêtée entre-temps. Compter tous les transferts opérateur→instance et instance→opérateur selon le volume d'octets et les taux ingress/egress de l'offre, sans remise liée à l'état. Les modèles et outils téléchargés dans le conteneur après `Running` sont des transferts du job : compter leurs octets en ingress et leur temps dans `instance_active`/compute. Ce temps peut chevaucher d'autres activités; ne l'ajouter qu'une fois.

Le pull d'une image Docker gérée par le fournisseur pendant `Loading` est
distinct des téléchargements de modèles dans le conteneur une fois le rush
lancé. La [FAQ de Managing Instances](https://github.com/vast-ai/docs/blob/main/guides/instances/manage-instances.mdx), consultée le **2026-12-14**, indique « not charged » sans préciser la ligne; la même page rattache une déclaration de non-facturation au téléchargement de l'image Docker. Elle n'établit ni la source/payer de ce pull, ni sa ligne; ne l'attribuez donc pas automatiquement à l'ingress de l'utilisateur et ne déclarez pas qu'il est gratuit. Ces textes ne permettent pas non plus de conclure que tout l'état `Loading` exonère compute, stockage et bandwidth.

Ne retranchez aucune économie supposée de `Loading` du prévisionnel, de la
réserve ou du plafond global de **5,00 USD**, et ne présumez jamais un coût
total nul. Le CLI de prévol hors ligne ne détecte pas automatiquement cet état
ni sa ligne de coût. Tant que l'opérateur n'a pas une clarification ou une
quote applicable, il garde le gate bloqué ou couvre cette exposition par des
durées et montants ou une réserve conservative avant d'autoriser. Si une durée
`Loading` non attribuable peut toucher le compute actif/connecté, provisionnez
le coût au taux applicable ou traitez-le comme un risque réservé. La session
planifiée reste continue : ne pas utiliser Pause/Stop entre les étapes ou
pendant les téléchargements; conserver assez de réserve jusqu'à la fin du rush
et la confirmation de `Destroy`.

Choisir chaque transfert selon sa direction, son volume, le type d'instance
(VM ou Docker), les méthodes permises par l'offre et les tarifs ingress/egress.
La fiche modifiable [d'inventaire des transferts et checkpoints](../templates/remote-media-transfer-inventory.json)
enregistre, pour chaque artefact et étape, les octets, les SHA-256 local et
distants, les méthodes candidates/choisies, le devis exact, taux, vitesse,
estimation avec marge, reprises et chemin local de checkpoint. Ne jamais y
placer de token, mot de passe, clé privée ou autre secret.
Les méthodes listées dans le gabarit sont des pistes à évaluer, pas une
déclaration de disponibilité ou de compatibilité universelle; filtrer cette
liste pour chaque direction, taille, type d'instance et offre.
Ses identifiants sont directionnels : SSH direct ne figure que parmi les
candidats d'ingress; `vastai_copy_docker_*` et
`cloud_sync_docker_supported_endpoints` ne s'appliquent qu'aux transferts
Docker compatibles. Ils ne suggèrent aucun staging hôte↔VM ni Cloud Sync pour
une VM : les schémas v1.0 et v1.1 n'acceptent et les templates ne proposent
aucun candidat Cloud Sync VM. Une prise en charge future nécessiterait une
nouvelle version du schéma après preuve officielle des endpoints et de l'offre.

Vast.ai `copy` utilise rsync en interne et reste un transfert à lien unique;
ce n'est pas une méthode multi-liens garantie. Pour une instance Docker, il
peut transférer entre le poste local et l'instance ou un chemin compatible;
Cloud Sync peut aussi convenir pour Docker si ses sources/destinations et
l'offre le permettent. Pour une VM, les schémas v1.0 et v1.1 n'acceptent et les
templates ne proposent aucun candidat Cloud Sync; une prise en charge future
exigerait une nouvelle version du schéma après preuve officielle des endpoints
et de l'offre. Pour une instance VM, `copy` sert à migrer le
disque entier entre instances VM; il ne copie pas un sous-chemin et ne
transfère pas entre le PC et une VM, donc ne le choisissez pas pour le staging
local de cette dernière.
Évaluer les méthodes disponibles pour le type d'instance et l'offre retenus.
SSH via proxy peut être lent; `scp` via
proxy est à réserver aux petits transferts de moins de 1 GB. SSH direct est
recommandé pour les gros transferts entrants (>1 GB) quand l'offre le permet;
cette recommandation concerne l'ingress et ne s'étend pas à l'egress. Choisir
et noter une méthode par sens, sans présumer que l'Internet, le stockage,
Cloud Sync ou une copie locale est gratuit.

Pré-stager les inputs uniquement si l'offre retenue et sa méthode le
permettent. Inclure les octets des retries/reprises et des transferts répétés
dans l'estimation; budgéter séparément stockage selon l'allocation et la durée
de la création à `Destroy`. Les modèles/outils téléchargés dans le conteneur
après `Running` sont des transferts du job et leur temps appartient au rush
actif. Garder la session continue, sans Pause/Stop entre les étapes, revue,
corrections ou copies. Copier chaque sortie d'étape requise sur l'hôte et
vérifier octets et SHA-256 avant `Destroy`; conserver les checkpoints locaux.
Le plafond cumulatif reste **5,00 USD**, avec une réserve couvrant les lignes
et incertitudes applicables.

## Valider la forme de l'inventaire de transferts (J176)

La commande facultative ci-dessous vérifie localement la structure de
`remote-media-transfer-inventory.json` contre le schéma versionné; son global
`--output-format {json,text}` est facultatif et JSON reste le défaut :

```sh
PROJECT=./workspace/mon-projet
TRANSFER_INVENTORY="$PROJECT/remote-media-transfer-inventory.json"
owow --project "$PROJECT" remote-plan validate-transfer-inventory \
  --inventory "$TRANSFER_INVENTORY"
```

La taille du fichier fourni est vérifiée par `fstat` avant lecture et limitée
à 1 MiB; le parser borne aussi la profondeur à 32, le graphe à 100 000 nœuds,
chaque chaîne à 16 KiB UTF-8 et chaque objet à 128 propriétés. Le texte UTF-8
cumulé est limité à 1 MiB, chaque tableau à 4 096 éléments, les nombres à 64
chiffres/exposant et les entiers à 64 bits.
Le JSON Schema local contrôle les clés, types, ranges et limites par collection
ou champ qu'il déclare, y compris les candidats permis par direction et type
d'instance; le handler ajoute les limites de lecture/parsing, profondeur/nœuds,
nombres, budget de texte UTF-8 cumulé et unicité des identifiants, et vérifie
que chaque `chosen_method` non nul appartient à `candidate_methods`. Le
contrôle requiert
l'extra optionnel `remote-preflight` pour `jsonschema`; le noyau ne gagne aucune
dépendance obligatoire. Si le schéma ou le validateur local est indisponible,
la commande échoue fermé.

Seul le fichier d'inventaire et le schéma local sont lus. Les chemins d'artefacts
et checkpoints inscrits dans la fiche ne sont ni ouverts, ni statés, ni hachés;
aucun fichier n'est modifié. Le rapport distingue `schema_valid` (`true`,
`false` ou `null` si l'évaluation est impossible) de `inventory_valid` (schéma,
unicités handler et appartenance des méthodes choisies valides),
`budget_readiness=not_evaluated` et `remote_verification=not_evaluated`, et
garde toujours `launch_authorized=false`; seul `inventory_valid=true` rend le
code 0, sinon le code est 2. Une sélection finale n'est pas requise :
`chosen_method=null` reste valide, mais toute valeur renseignée doit être une
candidate de la même entrée. Une violation d'appartenance peut être signalée
par `chosen_method_not_candidate` avec `schema_valid=true` et
`inventory_valid=false`. Un résultat de forme valide ne
calcule aucun devis, ne confirme aucun transfert ni coût et ne donne aucune
autorisation de lancement. Les décisions de budget, capacité d'offre,
vérification distante et lancement restent des étapes séparées et humaines.
Le runbook recommande `scp` via proxy pour les petits transferts (<1 GB) et
SSH direct pour les gros ingress; ces seuils sont des conseils opérateur et ne
sont pas évalués par la commande. Elle ne juge pas la taille adaptée, la
méthode optimale, la disponibilité/compatibilité de l'offre ou les coûts.

## Séparer les octets de payload et les octets wire (J177)

Le template utilise `schema_version=1.1.0`; les schémas sont versionnés et la
commande choisit celui qui correspond au document. Le format historique
`1.0.0` reste lisible selon son schéma d'origine : son `byte_count` est une
valeur legacy non qualifiée. Il n'est ni renommé implicitement en payload ou
en trafic réseau, ni inclus dans les nouvelles sommes directionnelles.

Dans la version 1.1.0, une ligne unique représente un triplet
`(stage_id, artifact_id, direction)`. Il ne faut pas dupliquer une ligne pour
chaque tentative, reprise ou transfert partiel. `payload_bytes` décrit la
taille logique de l'artefact transféré. `wire_bytes_estimated` et
`wire_bytes_observed` sont des totaux séparés d'octets réseau pour tous les
essais de ce triplet; ils incluent les octets transmis lors des tentatives
incomplètes, retries et reprises. Les compteurs de retries et reprises restent
des explications du nombre d'essais et ne s'ajoutent pas aux octets wire.
Utiliser `null` lorsqu'une mesure n'est pas connue. Les champs de
`verification.local_byte_count` et `remote_byte_count` décrivent les tailles
de payload déclarées aux endpoints; ce ne sont pas des compteurs wire.

Le rapport indique `byte_totals_basis=declared_v1_1` ou
`legacy_unqualified_v1_0` pour rendre visible l'interprétation utilisée. Il
retourne les sommes `ingress_payload_bytes`,
`ingress_wire_bytes_estimated`, `ingress_wire_bytes_observed` et leurs
équivalents `egress_*`. Chaque somme est une addition entière exacte des
valeurs déclarées, dans la borne signée 64 bits. Elle n'est connue que si la
direction comprend au moins une ligne et
si toutes les valeurs correspondantes sont renseignées; en l'absence de ligne
ou d'une valeur, le résultat reste `null`. Un total déclaré connu qui dépasse
la borne échoue fermé, sans saturation ni valeur approximative. Le résultat ne
prouve ni que la liste couvre tous les transferts, ni que les totaux ont été
mesurés, ni qu'ils correspondent à une facture ou à l'offre retenue. Il ne
calcule aucun prix, readiness ou autorisation de lancement.

Pour rapprocher l'inventaire du `remote-media-job-plan`, comparer les sommes
ingress aux `cost_plan.volumes.ingress_bytes` déclarés et vérifier séparément
les catégories incluses dans ce volume. `cost_plan.volumes.model_download_bytes`
est un sous-total d'ingress déjà inclus dans `ingress_bytes`; ne l'ajouter pas
une deuxième fois à la somme ingress. L'inventaire et le plan sont des
déclarations distinctes : leur cohérence ne mesure pas un transfert réel.

## Rapprocher l'inventaire des volumes du plan (J178)

La commande facultative ci-dessous lit l'inventaire local et le plan local,
valide chaque document avec le schéma versionné correspondant et compare
uniquement leurs déclarations. Elle ne modifie pas
`remote-plan validate-transfer-inventory` : cette dernière reste limitée à la
forme de l'inventaire et à ses invariants locaux.

```sh
PROJECT=./workspace/mon-projet
TRANSFER_INVENTORY="$PROJECT/remote-media-transfer-inventory.json"
PLAN="$PROJECT/remote-media-job-plan.json"
owow --project "$PROJECT" remote-plan reconcile-transfer-inventory \
  --inventory "$TRANSFER_INVENTORY" --plan "$PLAN"
```

Les deux fichiers sont bornés et analysés en JSON strict; un schéma absent,
invalide ou une entrée impossible à évaluer échoue fermé avec un rapport
filtré. Seuls ces deux documents et les schémas locaux sont lus. Aucun chemin
local ou distant décrit dans l'inventaire n'est ouvert, staté ou haché. Les
identifiants de plan/devis et les chemins ne sont pas recopiés dans la sortie.
Le rapport JSON et texte expose les mêmes champs : `status=validated` ou
`blocked`, `inventory_schema_valid`, `plan_schema_valid`, `plan_id_status`,
`provider_offer_quote_status`, `cost_plan_provider_quote_status`,
`transfer_item_quote_bindings` en v1.1,
`provider_id_binding_status` et `offer_id_binding_status` (v1.1),
`plan_hard_cap_vs_inventory_cap_status` (v1.1),
`storage_rate_binding_status`, `storage_allocation_binding_status`,
`storage_gb_hours_binding_status`, `storage_estimated_cost_binding_status`
(v1.1), `provider_offer_compute_rate_binding_status` (v1.1),
`ingress_volume_status`, `egress_volume_status`,
`reconciliation_scope=submitted_rows_only`,
`budget_readiness=not_evaluated`, `launch_authorized=false` et un
`validation_code` générique. `validated` décrit l'issue de la comparaison
locale et signifie seulement que les deux entrées ont été lues/validées et
qu'un rapport a été produit; le code de sortie est `0`. `blocked` désigne une
erreur d'entrée, de schéma, de limite ou de calcul et retourne le code `2`.
Le code `0` ne garantit ni la concordance des IDs/quotes, ni `covered`, ni la
readiness. Les mismatches restent dans leurs champs; ils empêchent le volume
d'être `covered` sans devenir un verdict global de volume.

Le plan est limité à 8 MiB, profondeur 32, 100 000 nœuds et 8 MiB de texte
UTF-8 cumulé. L'inventaire conserve les caps J176 : 1 MiB, profondeur 32,
100 000 nœuds et 1 MiB de texte cumulé, avec ses autres limites par chaîne,
objet et tableau. Les bornes numériques du plan sont détaillées ci-dessous.

La concordance compare l'`inventory.plan_id` au `plan_id` du plan, puis
`selected_offer_snapshot.quote_id` à la fois avec
`provider_offer.quote_id` et `cost_plan.provider_quote_id`. Ces comparaisons
ne consultent aucune offre ni aucun fournisseur. Un écart entre des valeurs
présentes est un mismatch; une valeur explicitement nulle ou impossible à
évaluer après validation du schéma reste `not_evaluated`.

En v1.1 seulement, `transfer_item_quote_bindings` donne pour chaque ligne
soumise son `item_index` (1-based), sa `direction` et
`offer_quote_binding_status`. Il compare `offer_quote_id` à
`selected_offer_snapshot.quote_id` sans recopier l'ID. Deux quotes présentes
égales donnent `matched`, différentes donnent `mismatch`; une valeur
explicitement `null` donne `not_evaluated`. Une propriété requise omise ou mal
typée rend le schéma global invalide avant toute entrée par ligne. Cette liste
évalue le lien ligne/snapshot indépendamment des liens au plan; si un lien
global ne correspond pas, les statuts par ligne restent rapportés, mais les
deux directions restent `not_evaluated`. Le rapport v1.0 conserve exactement
sa forme historique et n'ajoute pas cette liste.

Pour un inventaire 1.1 seulement, l'ingress déclaré à comparer est la somme
`ingress_wire_bytes_estimated` des lignes soumises, plus
`cost_plan.volumes.model_download_bytes` une seule fois. Cette quantité est
comparée à `cost_plan.volumes.ingress_tb × 10^12`. Le sous-total des modèles
est distinct des lignes de transfert soumises, mais déjà compris dans le
volume ingress du plan : ne le rajoutez pas une seconde fois à ce volume. Le
contrôle egress compare la somme soumise `egress_wire_bytes_estimated` à
`cost_plan.volumes.egress_tb × 10^12`. Les comparaisons utilisent une
arithmétique décimale exacte. Elles renvoient `covered` lorsque la déclaration
reste dans le volume déclaré, `not_covered` lorsqu'elle le dépasse, et
`not_evaluated` si un total, volume ou sous-total requis est absent, nul ou
indisponible. Aucune valeur manquante n'est remplacée par zéro. Pour l'ancien
format 1.0, `byte_count` reste non qualifié : aucune comparaison de volume
n'est calculée et les deux statuts de volume restent `not_evaluated`. En v1.1,
les statuts de volume ne sont évalués que si le plan ID et les deux quotes sont
tous `matched` et si chaque ligne soumise de la direction a un binding quote
`matched`. Un mismatch ou une quote nulle bloque seulement le volume de sa
direction; l'autre peut rester évaluable selon ses propres conditions. Une
direction sans ligne reste `not_evaluated`, même si
`model_download_bytes` est renseigné. La commande ne prouve pas que le
téléchargement modèle est absent des lignes de transfert soumises; elle rapporte
uniquement l'addition déclarée, sans garantie de non-recouvrement ni
d'exhaustivité.

### Comparer les octets wire observés et estimés (J179)

Pour un inventaire `schema_version=1.1.0`, le rapport de
`reconcile-transfer-inventory` inclut les champs
`ingress_wire_bytes_delta`/`ingress_wire_bytes_delta_status` et
`egress_wire_bytes_delta`/`egress_wire_bytes_delta_status`. Chaque delta est
une différence signée exacte en octets : somme `wire_bytes_observed` moins
somme `wire_bytes_estimated` des lignes soumises dans la direction concernée.
Le téléchargement des modèles du plan n'entre pas dans cette comparaison; il
reste pris en compte une seule fois dans le contrôle de volume ingress.

Le calcul n'est fait que pour la version 1.1 et lorsque les cinq liaisons
globales — `plan_id_status`, `provider_offer_quote_status`,
`cost_plan_provider_quote_status`, `provider_id_binding_status` et
`offer_id_binding_status` — sont toutes `matched`. La direction doit
contenir au moins une ligne, chaque ligne doit avoir son binding quote
`matched` et ses deux totaux observé/estimé. Si la direction est vide, si l'une
des valeurs est absente ou `null`, ou si une liaison ne correspond pas, le
delta reste `null` et son statut est `not_evaluated`; une valeur inconnue
n'est jamais assimilée à zéro.
En version 1.0, `byte_count` reste non qualifié et ne produit aucun delta.

Les statuts d'un delta évalué sont `observed_above_estimate` pour une valeur
positive, `matched` pour zéro et `observed_below_estimate` pour une valeur
négative; `not_evaluated` indique un delta indisponible. Ici, `matched`
signifie que les totaux observé et estimé sont égaux, et non que les
identifiants plan/devis sont liés. `wire_bytes_observed` reste une déclaration
locale de l'utilisateur, pas une télémétrie OWOW ou fournisseur. Le delta et
le volume ont des calculs distincts, mais partagent le gate des cinq liaisons
globales et des quotes de chaque ligne de la direction. Le rapport porte sur
`submitted_rows_only` et ne prouve ni trafic réel, ni inventaire complet,
prix, readiness ou facture.

Les champs décimaux du plan conservent leurs bornes de `costing` : coefficient
d'au plus 256 chiffres, `abs(exponent) <= 1000` et `abs(adjusted) <= 1000`.
Un nombre hors borne produit le rapport filtré `status=blocked` avec
`validation_code=numeric_out_of_bounds` et le code `2`; aucune valeur brute
n'est reflétée dans le rapport.

Le résultat couvre seulement les lignes soumises; il ne prouve ni
l'exhaustivité de l'inventaire, ni un transfert ou une facture réelle, ni la
compatibilité de l'offre, de son devis ou de ses taux. La commande ne calcule
aucun prix, ne valide aucune fraîcheur de quote, ne mesure aucun débit et ne
confirme pas la readiness financière. `budget_readiness` reste
`not_evaluated`; `launch_authorized` reste `false`. Cette comparaison ne
remplace pas `remote-plan preflight` et n'autorise aucun lancement.

### Comparer les taux déclarés de l'offre (J184)

La commande `reconcile-transfer-inventory` produit, pour un inventaire
`schema_version=1.1.0`, les statuts globaux
`provider_offer_ingress_rate_binding_status` et
`provider_offer_egress_rate_binding_status`. Ils comparent les taux de
`selected_offer_snapshot.rates_usd` aux taux de direction correspondante dans
`provider_offer.rates`. Le tableau `transfer_item_rate_bindings` relie ensuite
chaque ligne soumise — désignée uniquement par `item_index` (1-based) et
`direction` — à son taux snapshot avec `applicable_rate_binding_status`; la
valeur comparée est `applicable_rate_usd_per_tb`.

Chaque statut vaut `matched`, `mismatch` ou `not_evaluated`. Les comparaisons
numériques sont exactes (`Decimal`/entiers), sans conversion flottante, et
zéro est valide. Une valeur explicitement `null` donne
`not_evaluated`; l'omission ou le type invalide d'une propriété requise rend le
document `schema_invalid` avant l'émission des bindings. Aucun taux brut, ID ou
chemin n'est recopié dans les sorties filtrées JSON ou texte. Ces champs
n'apparaissent qu'en v1.1; le rapport v1.0 garde exactement sa forme
historique.

Les mismatches de taux sont des observations d'intégrité distinctes. Ils ne
bloquent ni ne modifient les statuts de volume/delta J183 ou le statut global,
et ne déclenchent aucun calcul de prix, readiness ou autorisation;
`launch_authorized=false` reste requis. Le `cost_plan` et le
`budget-guard` continuent d'utiliser `provider_offer.rates`. Un binding ne
constitue ni une facture ni une preuve d'offre actuelle ou de taux disponibles.

### Vérifier l'identité déclarée du fournisseur et de l'offre (J185)

Pour un inventaire `schema_version=1.1.0`, la sortie de
`reconcile-transfer-inventory` ajoute `provider_id_binding_status` et
`offer_id_binding_status`. Ils comparent respectivement
`selected_offer_snapshot.provider_id` à `provider_offer.provider_id` et
`selected_offer_snapshot.offer_id` à `provider_offer.offer_id`. Les statuts
sont `matched`, `mismatch` ou `not_evaluated`; le rapport ne révèle pas les
identifiants. `provider_id` est requis et non-null dans le schéma v1.1; seul
`offer_id` est nullable et, s'il est explicitement `null`, son statut est
`not_evaluated`. Une propriété obligatoire absente ou mal typée bloque la
validation du schéma avant les bindings.

Les deux statuts rejoignent le gate global des volumes et des deltas, avec
`plan_id_status`, `provider_offer_quote_status` et
`cost_plan_provider_quote_status`, `provider_id_binding_status` et
`offer_id_binding_status`. Si l'un de ces cinq liens n'est pas
`matched`, les volumes et deltas ingress et egress restent `null`/
`not_evaluated`. Les bindings quote J183 par ligne et taux J184 restent
rapportés indépendamment; les taux sont informatifs et n'entrent pas dans le
gate, alors que le binding quote d'une ligne garde son effet sur sa seule
direction.

Ce mismatch reste un statut de champ : `status=validated` indique seulement
qu'un rapport a été produit, jamais que les valeurs concordent. La sortie
garde `launch_authorized=false`. Ces comparaisons locales ne vérifient ni
l'offre en direct, ni sa fraîcheur, sa disponibilité, son prix, la readiness
ou une autorisation. J185 n'ajoute aucun champ au rapport v1.0, dont la forme
historique reste inchangée.

### Comparer les vitesses déclarées du snapshot et du plan (J186)

Pour un inventaire v1.1, `reconcile-transfer-inventory` ajoute
`selected_host_ingress_speed_binding_status` et
`selected_host_egress_speed_binding_status`. Le premier compare
`selected_offer_snapshot.declared_speed_mbps.ingress` à
`resources.selected_host.ingress_mbps`; le second compare les valeurs `egress`
correspondantes. Les nombres sont comparés exactement en `Decimal`/entiers,
sans flottant. Le rapport filtré ne révèle que `matched`, `mismatch` ou
`not_evaluated`, sans exposer de vitesse. Une valeur explicitement `null`
reste `not_evaluated`; une propriété requise omise ou mal typée rend l'entrée
`schema_invalid` avant les bindings.

J186 ajoute des statuts informatifs seulement. Ils ne font pas partie du gate
global qui contrôle volumes et deltas, ne changent pas les estimations de
durée de transfert J180–J182, et n'affectent ni prix, readiness ou
autorisation. Ils vérifient la cohérence de deux déclarations locales, sans
interroger le fournisseur : une vitesse déclarée n'est ni une mesure de trafic
réel, ni une garantie de débit soutenu ou de durée. Ces champs n'apparaissent
qu'en v1.1; la forme du rapport v1.0 reste strictement inchangée.

### Comparer les timestamps du devis (J187)

Pour un inventaire v1.1, `reconcile-transfer-inventory` ajoute
`quote_quoted_at_binding_status`, `quote_revalidated_at_binding_status` et
`quote_valid_until_binding_status`. La commande compare
`selected_offer_snapshot.quoted_at_utc`, `.revalidated_at_utc` et
`.valid_until_utc` aux champs `provider_offer.quoted_at`,
`.revalidated_at` et `.valid_until` du plan. Elle interprète chaque date avec
son fuseau et compare l'instant après normalisation UTC; les offsets ou
écritures ISO différentes du même instant donnent `matched`.

Les valeurs publiées sont seulement `matched`, `mismatch` ou
`not_evaluated`, sans date brute. Un `null` ou une chaîne qui n'est pas
interprétable après validation du schéma donne `not_evaluated`. RFC3339
`-00:00` indique une heure UTC connue avec un décalage local inconnu; la
normalisation la traite comme UTC+00:00, qui peut correspondre à la même heure
écrite avec `Z` ou `+00:00`. L'omission d'une propriété requise ou un type
invalide bloque la validation du schéma.
Ces états n'affectent ni le rapprochement de volume/delta ni les estimations.
Ils ne disent rien sur l'âge, la validité actuelle ou la fraîcheur du devis et
ne contactent aucun fournisseur. J187 n'ajoute ces champs qu'au rapport v1.1;
la forme v1.0 reste strictement inchangée.

### Comparer les plafonds déclarés (J188)

Pour un inventaire `schema_version=1.1.0`,
`reconcile-transfer-inventory` ajoute le statut filtré
`plan_hard_cap_vs_inventory_cap_status`. La commande compare exactement le
`cost_plan.hard_cap_usd` du plan à `cumulative_hard_cap_usd` de l'inventaire.
`within_cap` signifie plan inférieur ou égal au plafond inventaire,
`exceeds_cap` signifie plan supérieur et `not_evaluated` signifie que le
plafond du plan est explicitement `null` ou indisponible après validation du
schéma. Une propriété requise absente ou mal typée bloque avec
`schema_invalid`. Aucun montant brut n'est publié.

Ce contrôle est informatif seulement : il ne calcule ni coût ni dépense
cumulée, readiness ou autorisation; il ne change pas les statuts de volume ou
de delta. `within_cap` ne prouve ni la suffisance du budget réel ni la
validité ou la disponibilité d'une offre. Il s'agit d'une comparaison locale
de plafonds déclarés; aucun fournisseur n'est interrogé. Le rapport v1.0 garde
exactement sa forme historique et n'ajoute pas ce statut.

### Rapprocher les déclarations de stockage (J189)

Pour un inventaire `schema_version=1.1.0`, `reconcile-transfer-inventory`
compare quatre paires numériques déclarées et ajoute leurs statuts filtrés :

- `storage_rate_binding_status` :
  `selected_offer_snapshot.rates_usd.storage_usd_per_gb_hour` ↔
  `provider_offer.rates.storage_usd_per_gb_hour`;
- `storage_allocation_binding_status` : `storage_window.allocation_gb` ↔
  `cost_plan.storage.allocation_gb`;
- `storage_gb_hours_binding_status` :
  `storage_window.estimated_gb_hours` ↔ `cost_plan.storage.gb_hours`;
- `storage_estimated_cost_binding_status` :
  `storage_window.estimated_storage_usd` ↔
  `cost_plan.line_items_usd.storage`.

Les valeurs sont comparées exactement en `Decimal`/entiers. Chaque statut est
`matched`, `mismatch` ou `not_evaluated`; une valeur `null` ou impossible à
évaluer après schéma reste `not_evaluated`, jamais zéro. Une propriété requise
absente ou d'un type invalide bloque au niveau du schéma (`schema_invalid`).
La sortie filtrée ne contient aucun taux ni montant brut.

Ces comparaisons ne calculent ni coût, facture, dépense cumulée, readiness ou
autorisation et ne participent pas aux gates de volume/delta. Les timestamps
revalidés du devis J187 ne sont pas des estimations et ne les actualisent pas.
Aucun fournisseur n'est interrogé; les déclarations locales ne prouvent ni
l'allocation ou le coût réellement facturés ni la suffisance du budget. Les
quatre champs sont présents seulement en v1.1; la forme historique v1.0
reste strictement inchangée.

### Rapprocher le tarif compute déclaré (J190)

Pour un inventaire v1.1, la réconciliation ajoute
`provider_offer_compute_rate_binding_status` en comparant exactement
`selected_offer_snapshot.rates_usd.compute_instance_usd_per_hour` à
`provider_offer.rates.compute_instance_usd_per_hour`. Les nombres sont
comparés en `Decimal`/entiers; seuls les statuts `matched`, `mismatch` et
`not_evaluated` sont publiés. `null` ou une valeur non évaluable après schéma
donne `not_evaluated`; une propriété requise omise ou mal typée bloque avant
le rapprochement. Le rapport n'expose aucun tarif.

Cette comparaison est informative : elle ne change pas le coût compute, les
totaux ou le budget, ne gate pas les volumes/deltas ou l'autorisation, et ne
prouve ni le tarif d'une offre live ni les dépenses facturées. La forme du
rapport v1.0 reste inchangée; ce statut n'apparaît qu'en v1.1.

## Estimer les durées et produire une copie d'inventaire (J180/J181)

Depuis le checkout local, produire une estimation consultable avant toute
opération distante :

```sh
PROJECT=./workspace/mon-projet
TRANSFER_INVENTORY="$PROJECT/remote-media-transfer-inventory.json"
owow --project "$PROJECT" remote-plan estimate-transfer-times \
  --inventory "$TRANSFER_INVENTORY" \
  --report "$PROJECT/transfer-time-report.json"
```

`--report` est facultatif. Lorsqu'il est fourni, la destination doit être
absente; le rapport n'écrase aucun fichier. Pour demander plutôt une nouvelle
copie complète v1.1 qui porte les valeurs calculées, lancer une invocation
distincte avec `--output-inventory` à la place de `--report` :

```sh
owow --project "$PROJECT" remote-plan estimate-transfer-times \
  --inventory "$TRANSFER_INVENTORY" \
  --output-inventory "$PROJECT/remote-media-transfer-inventory-estimated.json"
```

`--report FILE` et `--output-inventory FILE` sont mutuellement exclusifs. La
commande lit l'inventaire et ses valeurs déclarées seulement : elle ne modifie
pas la source, ne consulte aucun fournisseur ou instance et n'ouvre, ne
vérifie ni ne hache les chemins locaux ou distants inscrits dans les lignes.

`--output-inventory` n'accepte que `schema_version=1.1.0`. Il produit une
copie JSON complète et recalculée où seuls
`transfer_items[*].estimate.ideal_seconds` et
`transfer_items[*].estimate.estimated_seconds_with_margin` changent. Tous les
autres champs et valeurs, dont `margin_percent`, ainsi que l'ordre des
propriétés et des tableaux, restent préservés; les espaces de sérialisation
peuvent être normalisés. Si `wire_bytes_estimated` ou le débit déclaré vaut
explicitement `null`, les deux champs dérivés copiés sont `null`; si
`margin_percent` vaut `null`, seul `estimated_seconds_with_margin` est `null`
et l'idéal reste calculable quand ses entrées sont présentes. Le rapport leur
associe `not_evaluated`. Les anciennes valeurs source de `ideal_seconds` et
`estimated_seconds_with_margin` sont des dérivés, pas des entrées du calcul :
J181 les recalcule et les remplace même si elles sont `null`. La source reste
immuable.
Le schéma v1.1 conserve `number|null` pour ces champs et reste compatible avec
les valeurs fractionnaires historiques qu'il admet; la copie J181 ne produit
que des plafonds en secondes entières bornés à `1_000_000_000`, conformément au
schéma v1.1 inchangé. Aucun changement de schéma ou de version n'est introduit.

Le schéma v1.1 exige la présence de `wire_bytes_estimated`,
`declared_direction_speed_mbps`, de l'objet `estimate` et de tous ses membres
requis. Une propriété exigée omise rend l'entrée `schema_invalid`/`blocked` et
aucune copie d'inventaire enrichie n'est publiée. Une valeur d'entrée
explicitement `null` reste admissible et donne `null`/`not_evaluated` seulement
pour les durées qu'elle empêche d'évaluer.

La version 1.0 reste disponible en mode rapport seul; `--output-inventory`
est refusé pour cette version et `byte_count` n'est jamais réutilisé. Avant
publication, l'entrée entière est validée, les calculs doivent rester dans les
bornes et la copie JSON complète doit être sérialisée. Un échec de schéma,
dépassement ou collision de destination ne crée ni ne remplace aucune copie
d'inventaire. La copie est publiée sans écrasement. Quand un rapport J180 est
produit, stdout ne contient que sa forme filtrée : index et direction par
ligne, sans ID ni chemin; la copie complète reste uniquement dans le fichier
demandé.

En mode rapport seul, si `--report FILE` est demandé et que sa destination est
libre, le rapport est écrit sans écrasement avant stdout. Un résultat bloqué
reste alors disponible dans le fichier et sur stdout. Si la destination
existe déjà, la collision renvoie une erreur générique sur stderr et interrompt
le rapport avant stdout; le fichier existant reste intact.

Pour chaque ligne, le rapport expose un index commençant à 1, sa direction et
les champs de durée en secondes entières nullables avec leurs statuts
`estimated` ou `not_evaluated`; il ne révèle aucun ID ni chemin. En version
1.1, l'estimation idéale repose sur `wire_bytes_estimated` divisé par le débit
`declared_direction_speed_mbps` associé à la direction. Le calcul exact est
`ceil(bytes × 8 / (Mbps × 10^6))`. La durée avec marge utilise
`ceil(bytes × 8 × (100 + margin) / (Mbps × 10^6 × 100))` : la marge est incluse
avant l'arrondi supérieur. Le champ `observed_speed_mbps` n'est pas utilisé
comme remplacement du débit déclaré. Une marge de 0 % est valide; une taille
connue de zéro produit 0 seconde. Si `wire_bytes_estimated` ou le débit
déclaré vaut explicitement `null`, les deux durées restent
`null`/`not_evaluated`; si `margin_percent` vaut `null`, seule la durée avec
marge est ainsi non évaluée. Une clé exigée par le schéma v1.1 qui est omise
rend l'entrée `schema_invalid`/`blocked` et empêche la copie d'inventaire.

J182 ajoute uniquement aux lignes v1.1 deux statuts filtrés :
`offer_quote_binding_status` indique si l'ID d'offre déclaré sur la ligne
correspond à `selected_offer_snapshot.quote_id`; `direction_speed_binding_status`
indique si son débit correspond exactement au `declared_speed_mbps` du snapshot
pour `direction`. Les statuts sont `matched`, `mismatch` ou `not_evaluated`.
Les IDs et valeurs de débit ne sont jamais exposés; les nombres sont comparés
en `Decimal`/entiers exacts, sans flottant. Une valeur nécessaire `null` ou
inutilisable donne `not_evaluated`, tandis que deux valeurs présentes et
différentes donnent `mismatch`. Les durées ne sont évaluées que si les deux
statuts sont `matched`; sinon elles restent `null`/`not_evaluated`, et une
copie d'inventaire efface aussi les anciennes durées de la ligne à `null`.
Un mismatch n'interrompt pas les autres lignes et ne bloque pas la production
du rapport. La sortie v1.0/report-only conserve exactement sa forme historique
et ne reçoit pas les statuts J182.

En v1.1, une durée entière calculée qui dépasse `1_000_000_000` produit
`status=blocked` avec `validation_code=duration_out_of_bounds`; aucune valeur brute ou copie
d'inventaire n'est publiée. En mode rapport seul, le rapport filtré bloqué
reste disponible, avec la règle de non-écrasement.

En version 1.0, `byte_count` reste non qualifié : aucune durée n'en est déduite
et le résultat garde `null`/`not_evaluated`.
`status=validated` signifie seulement qu'un rapport a été
produit. Cela ne valide ni le débit réellement atteint, ni la durée réelle, ni
la readiness financière, et ne constitue aucune autorisation de lancement;
`launch_authorized` reste `false`. Aucune promesse de débit ou de performance
n'est faite.

## Prévol financier du compte fournisseur

Le calcul de `cost_plan` et son plafond concernent le job déclaré; ils ne
inspectent pas le compte Vast, les autres instances ou volumes, les charges
non encore affichées ni les règles de paiement. Avant chaque lancement, remplir
la [fiche locale de prévol du compte](../templates/remote-media-account-preflight.md)
et la conserver avec le dossier du job sous
`../media/00_preparation/account_preflight.md` depuis la racine du dépôt projet
`<workspace-root>/workspace/<projet>`. `<workspace-root>` désigne le dossier
portable qui contient le sous-dossier `workspace/`. Ce chemin correspond au
même emplacement physique que `workspace/media/00_preparation/account_preflight.md`
relatif à `<workspace-root>`. Les chemins relatifs de `--output-dir` suivent le
CWD : lancer ces commandes depuis la racine du dépôt projet. Noter l'heure de
la lecture, le solde de crédits, les coûts déjà visibles, les ressources actives
ou arrêtées et les volumes persistants du compte, ainsi que l'état observé de
la carte enregistrée et de l'auto-rechargement. Inclure les dépenses communes
dans la limite du job ou établir qu'elles sont séparées.

La [documentation de facturation Vast](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx) décrit le prépaiement des crédits, l'arrêt automatique du GPU au solde nul, la poursuite de frais de stockage après arrêt et le débit périodique d'une carte enregistrée en cas de solde négatif; l'auto-rechargement peut aussi créditer le compte depuis une carte. Un solde de crédits de 5 USD, un seuil
d'alerte, la désactivation de l'auto-rechargement ou le plafond local du plan
ne sont donc pas, seuls, une limite de dépense atomique. Vérifier si une limite
financière réellement imposée par le fournisseur s'applique à la dépense totale
de ce job et au compte concerné, et consigner sa portée. Tant que le plafond
absolu approuvé est de 5,00 USD, bloquer le lancement si un plafond fournisseur
applicable et l'exposition des ressources partagées ne peuvent pas être
vérifiés et bornés. Une acceptation d'incertitude ou une requalification en
« estimation à risque » ne modifie pas le montant approuvé et n'autorise pas à
le dépasser. Seule une instruction budgétaire explicite ultérieure de
l'utilisateur peut approuver un autre montant; consigner alors le nouveau
montant, la date et le contexte, mettre à jour le plan puis revérifier tous les
plafonds et les charges partagées avant toute autorisation de lancement.
Garder la réserve de transfert, de délai d'affichage et de `Destroy` dans le
calcul et arrêter avant d'atteindre le plafond approuvé.

Après le rush, consulter la page de facturation et ses lignes de charges à
nouveau, rapprocher compute, stockage et transferts du journal local, confirmer
que l'instance a été détruite et qu'aucun volume facturable ne subsiste, puis
archiver l'observation datée. Les écritures de solde peuvent être retardées;
une requête `Destroy` seule ne confirme ni la suppression ni la fin des frais.
La fiche est une attestation humaine locale: elle ne lit pas le compte, ne
verrouille pas les autres dépenses et ne prouve pas la limite fournisseur.

## Prévol local sans exécution

Avant toute revue opérateur, lancer le prévol sur le plan JSON local. Depuis la
racine du dépôt, remplacer le chemin du projet par celui du job et choisir une
durée maximale de devis adaptée à ce job :

```sh
PROJECT=./workspace/mon-projet
MAX_QUOTE_AGE_SECONDS=300
owow --project "$PROJECT" remote-plan preflight \
  --plan "$PROJECT/remote-media-job-plan.json" \
  --max-quote-age-seconds "$MAX_QUOTE_AGE_SECONDS"
```

Le `300` est une valeur d'exemple, pas une durée imposée. La commande accepte
aussi l'override facultatif `--max-total-usd AMOUNT`; sans lui, le comportement
précédent reste inchangé. Le contrôle est local
et ne lit comme données que le plan et le schéma JSON. Il ne fait aucun appel
réseau, ne contacte pas le fournisseur, ne lance pas d'instance, ne charge pas
de plugin et ne lit aucun média. Il n'écrit ni ne corrige automatiquement le
plan, son `status` ou le registre local; seul le rapport est envoyé sur stdout.
Pour activer le validateur Draft 2020-12 optionnel, installer l'extra depuis
le checkout :

```sh
python -m pip install '.[remote-preflight]'
```

Si le validateur est absent ou si le schéma est absent ou invalide, le prévol
renvoie `schema_validator_unavailable` (erreur CLI code `2`) au lieu de sauter
la validation.

Le prévol contrôle la forme JSON, les identifiants uniques et références
d'artefacts/composants/étapes, l'absence de cycle du DAG, la présence d'au
moins un `role="deliverable"` et sa production déclarée par un stage, l'égalité de
`cost_plan.provider_quote_id` et `provider_offer.quote_id`, la devise USD et
les taux requis. Il valide aussi la couverture des volumes ingress/egress et
les trois bornes du disque hôte/stockage avant le lancement. Il valide
sémantiquement les horodatages du plan : ils doivent
inclure un fuseau horaire et respecter
`quoted_at <= revalidated_at <= now < valid_until`. La limite
`--max-quote-age-seconds` porte sur l'âge de `revalidated_at` par rapport à
l'horloge du poste, pas sur l'âge initial de `quoted_at`. Il vérifie aussi les
bornes de revue/corrections. Ces contrôles horodatés ne récupèrent pas un
nouveau devis et ne confirment pas que l'offre ou ses tarifs sont encore
disponibles chez le fournisseur.

Les montants sont recalculés avec `Decimal`, selon les unités déclarées :
compute USD/heure × `instance_active` en heures, stockage USD/GB-heure ×
`storage.gb_hours`, ingress/egress USD/TB × leurs volumes en TB. Le prévol
vérifie chaque ligne, le sous-total, le sous-total plus réserve, puis la
dépense antérieure plus ce total contre le plafond USD. Il vérifie les valeurs
requises et la cohérence des durées sans compter deux fois revue/corrections.
Pour le trafic, il compare les TB décimaux déclarés aux octets ingress/egress
estimés avec `1 TB = 10^12 bytes`; toute compression ou déduplication doit être
représentée par les octets réellement transférés estimés explicitement. Les
totaux soumis doivent compter retries, reprises et transferts répétés; le
prévol local ne peut pas vérifier les tentatives réellement effectuées pendant
un transfert en exécution.
Le rapport expose aussi `recalculated_costs_usd.human_review_max`, calculé
comme le taux compute × `human_review.total_hours`; il le compare séparément à
`human_review.budget_usd`. Ce sous-plafond n'est jamais ajouté une deuxième
fois au coût compute, au sous-total ou à la réserve.

Le rapport JSON sur stdout indique `ready_for_operator_review` avec
`checks_passed` si les contrôles locaux réussissent, ou `blocked` avec des
`blocker_codes` sûrs si un contrôle échoue. Il ne contient que des codes et
contrôles explicitement autorisés : aucun chemin, URI ou prompt du plan n'est
exposé. Dans les deux cas, il inclut `launch_performed=false` et
`provider_quote_fetched=false`. Le succès signifie uniquement que le plan local
a passé ces contrôles; il ne vaut ni validation d'un devis live, ni
approbation opérateur, ni permission de lancement.

Le code de sortie empêche un script shell de traiter un rapport `blocked` comme
un succès : `0` est réservé à `ready_for_operator_review`; `1` signifie que le
plan lisible et conforme au schéma a un blocker sémantique à corriger ou à
examiner; `2` signale une erreur d'argument ou de lecture/JSON, un plan non
objet ou non conforme au schéma, un schéma/validateur manquant ou invalide, ou
un contrôleur de coûts local indisponible, corrompu ou incohérent. Sur un appel
avec arguments valides, le rapport J53 filtré reste écrit sur stdout pour les
trois codes, y compris les rapports `blocked` du code `2`; seuls ses champs
allowlistés sont exposés. Une erreur d'analyse des arguments renvoie un message
générique sur stderr et le code `2`, sans rapport J53. Le code `1` reste un
résultat exploitable à corriger; le code `2` indique que la décision ne peut
pas être établie de façon fiable.

Dans ce contrôle sémantique, une tâche `local_preparation` encore `planned`
dans un plan `draft` ou `blocked` valide rend le rapport `blocked` avec
`local_preparation_incomplete`; après l'attestation `ready` de toutes les
tâches, le rapport inclut le contrôle `local_preparation` dans `checks_passed`.
Une liste vide passe ce contrôle par absence de tâches à attester. Un document
qui déclare `status=preflight_ready` tout en gardant une tâche `planned` échoue
plutôt au schéma et relève du code `2`. Aucune de ces déclarations ne prouve
que les fichiers ou outils annoncés existent sur l'hôte.

Pour préparer l'évaluation locale de session, J57 assemble un snapshot J54
avec `remote-plan guard-snapshot --plan PLAN --observation OBS --policy POLICY
--output SNAPSHOT [--max-total-usd AMOUNT]`; les deux derniers JSON doivent
correspondre aux sous-schémas J54 `observation` et `policy`. Cette commande
relance elle-même J53 et prend
`policy.max_quote_age_seconds` comme seul seuil de fraîcheur. Un prévol
sémantiquement bloqué reste archivable si le contrôle de schéma du plan et le
schéma du snapshot réussissent; le code `0` signifie uniquement que le fichier
a été créé. Évaluer ensuite séparément avec
`remote-plan budget-guard --snapshot SNAPSHOT`; les formats, erreurs et limites
sont détaillés dans le [contrat de garde budgétaire](remote-media-budget-guard.md).
Le code `0` de `guard-snapshot` indique uniquement la création du fichier;
une erreur de lecture, schéma, validateur, projection ou destination renvoie
`2`. L'évaluation indépendante J55 conserve sa convention `0=continue`,
`1=intervention requise`, `2=erreur`; ne remplace jamais l'étape de garde par
le statut de création du snapshot.

J61 fait évoluer le snapshot J54 au schéma v1.1. Il conserve
`preflight_report.external_cost_review` et les charges J53, puis exige dans
`observation` l'attestation `external_charges_reviewed` et une confirmation
cumulative par ID pour chaque charge planifiée sous `subtotal` ou `reserve`.
Les lignes déjà payées sous `prior_confirmed_spend` sont déjà incluses dans
l'agrégat antérieur du plan et ne sont ni re-observées ni ajoutées au forecast.
Un manque, un ID supplémentaire/inconnu, une valeur non cumulative ou une
revue incomplète mène à `manual_intervention`. Le rapport J55 présente le
ledger J61 par charge; les lignes couvertes par réserve restent une allocation
de réserve et ne sont jamais ajoutées une seconde fois à la prévision. Il
reste local et n'atteste pas les débits réels ni une facture fournisseur.

L'option `--max-total-usd` prend un montant USD décimal exact, positif et fini,
et compare uniquement ce montant au
`cost_plan.hard_cap_usd` numérique déjà déclaré. Si celui-ci dépasse la valeur
de l'override, J53 bloque avec `hard_cap_above_operator_maximum`; ce code sûr
est visible dans la sortie de `preflight` et, si l'override est fourni, dans
celle de `guard-snapshot`. Un snapshot archivé conserve le statut `blocked`,
pas les codes J53, et J55 renverra `manual_intervention`. L'option ne modifie
ni ne complète le plan; des champs de coût absents restent absents et les
blocages J53 habituels s'appliquent. Ce contrôle ne valide aucun prix live,
dépense réelle ou facture, et ne crée pas de plafond atomique côté fournisseur.
Pour le futur clip, transmettre `--max-total-usd 5.00` à chacune des deux
commandes, prévol et snapshot; le cap global de **5,00 USD** reste requis tout
compris.

Restent à effectuer et à confirmer séparément avant toute instance : devis
live et revalidation auprès du fournisseur, sélection effective de l'offre,
transfert des fichiers, lecture et traitement des médias, vérification de la
qualité des livrables, copie/hashes locaux et `Destroy` après vérification.

## Exécuter une seule session continue

Pour ce travail, renseigner dans `session_policy` `rental_mode=on_demand`,
`session_mode=continuous_single_session`,
`setup_and_download_once=true`, `keep_models_warm=true`,
`pause_allowed=false`, `stop_between_stages=false`,
`stop_allowed_during_rush=false`,
`checkpoint_before_budget_destroy=true` et
`destroy_instance_after_final_verification=true`. Ces règles s'appliquent
jusqu'à la fin du rush. Le mode on-demand est choisi pour éviter la
préemption des instances interruptibles; il ne garantit pas l'absence de panne
ou d'indisponibilité de l'hôte. L'instance reste active pendant tout le rush :
setup et téléchargement des modèles une fois, traitement du DAG,
prévisualisations, revue/corrections bornées puis finalisation. Garder les
modèles chauds pour les étapes de preview et de correction. Ne pas mettre en
pause l'instance ni utiliser l'action `Stop` entre deux stages ou pendant le
rush. À la fin normale, après sauvegarde locale et vérification des livrables
et intermédiaires requis, utiliser `Destroy` pour supprimer l'instance. `Stop`
ne coupe pas les frais de stockage tant que l'instance existe.

L'arrêt anticipé pour respecter le plafond est l'unique sortie avant la
finalisation : ne lancer aucun traitement supplémentaire, créer le checkpoint,
copier les artefacts requis sur le PC, vérifier leurs tailles et SHA-256, puis
utiliser `Destroy` avant de dépasser le plafond. Ne pas utiliser `Stop` pour
ce checkpoint; réserver du budget au transfert et à la vérification avant la
session, comme l'exige `checkpoint_before_budget_destroy`.

Prévoir dans `human_review` une durée maximale, un nombre maximal de rondes de
correction et le coût réservé. Fixer la fenêtre de réponse de l'utilisateur et
la suite en cas d'absence de retour (chemin de finalisation déjà autorisé ou
checkpoint local puis sortie selon le plan). Ne jamais attendre indéfiniment
avec l'instance active. Le temps de revue et de corrections doit être inclus
dans la durée active et la réserve.

Si les dépenses réelles approchent le plafond avant la fin, appliquer le
checkpoint anticipé et le `Destroy` décrits ci-dessus. Ne pas continuer à
dépenser pour terminer à tout prix. Une reprise après destruction exige une
nouvelle session et un nouveau devis revalidé; le plan repart des checkpoints
locaux.

## Archiver et reprendre par dépendance

Dès qu'un stage produit des éléments réutilisables, les copier dans son dossier
local `workspace/media/NN_<stage>`, où `NN` est son numéro d'archive stable à
deux chiffres défini dans le plan (`stages[].archive_directory`). Dans les
champs du plan, la forme canonique `workspace/media/...` est relative à
`<workspace-root>`, le dossier portable qui contient `workspace/`. Depuis la
racine/CWD du dépôt projet `<workspace-root>/workspace/<projet>`, les commandes
à chemins relatifs utilisent `../media/...`; `--output-dir` est résolu depuis
ce CWD. Les deux formes désignent le même emplacement host. La racine locale
déclarée dans `archive.local_root_path` reste `workspace/media`; le motif est
aussi décrit par `archive.stage_directory_pattern`. Enregistrer les
sources intermédiaires, analyses, transcriptions ou prompts, paramètres,
références de modèles/outils et licences, hashes, journaux utiles,
prévisualisations, checkpoints et manifeste. Archiver les étapes, pas
uniquement le MP4 final. Le plan exige `save_each_stage_immediately=true` et
au moins un checkpoint déclaré dans chaque stage, local ou distant; aucun type
d'étape n'est dispensé. Une étape dont `checkpoints` est vide produit le
blocker actionnable `stage_checkpoint_missing`; le check `stage_checkpoints`
ne passe que si chaque stage a au moins un checkpoint. Ce contrôle est
sémantique : un draft peut rester conforme au JSON Schema avec `checkpoints=[]`
tout en étant bloqué au prévol. Il ne vérifie ni l'écriture ni l'existence des
fichiers. Les chemins des checkpoints déclarés restent validés séparément avec
les règles de chemin sûr sous le répertoire d'archive de leur stage.

Le check `stage_checkpoints` vérifie également l'absence de collision de chemin.
Le blocker actionnable `checkpoint_path_collision` (code CLI `1`) est ajouté si
deux checkpoints distincts ont exactement la même chaîne `local_path`, ou si
un checkpoint partage exactement son `local_path` avec celui d'un artefact.
Les artefacts d'entrée et de sortie sont tous concernés pour préserver leur
immutabilité; un `local_path=null` d'artefact n'est pas comparé. Les chaînes
sont comparées telles quelles, sans résolution, normalisation ni accès au
système de fichiers. Un chemin de checkpoint qui désigne un dossier parent
d'un `local_path` d'artefact reste permis : un préfixe n'est pas une collision.
Les validations de chemin sûr et de confinement sous le dossier d'archive du
stage restent distinctes. J77 n'ajoute aucun check ID : `stage_checkpoints` ne
passe que si chaque stage déclare un checkpoint et qu'aucune de ces collisions
exactes n'existe.

Déclarer `archive.manifest_file` comme `manifest.json` et renseigner
`archive.manifest_fields` pour relier chaque sortie au stage, au plan, à ses
versions, à ses paramètres, aux prompts, aux licences, à sa taille et à son
empreinte SHA-256. Le manifeste est partagé à la racine `workspace/media/`,
avec une entrée par stage, et non dans chaque sous-dossier d'étape. Archiver
aussi les journaux utiles de chaque stage. Avant
destruction, appliquer
`verify_size_and_sha256_before_destroy=true` et
`destroy_only_after_verified_copy=true` : la copie locale doit exister et sa
taille ainsi que son SHA-256 doivent être vérifiés.

Après chaque copie, confirmer sur le PC la présence, la taille et le SHA-256 de
chaque fichier avant de détruire l'instance. Le stockage de l'hôte continue
d'être facturé tant que l'instance existe, même si les fichiers ont été copiés.
Ne détruire qu'après vérification de tous les livrables et intermédiaires
attendus, ou après le checkpoint d'arrêt anticipé imposé par le plafond.

Si un prompt, un composant ou une entrée change, invalider le stage modifié et
ses descendants du DAG, puis recalculer seulement ces descendants. Pendant la
session continue, réutiliser les étapes non invalidées et les modèles chauds.
Après destruction, une reprise conserve les étapes déjà vérifiées sous
`workspace/media/` depuis `<workspace-root>`, soit `../media/` depuis la racine
du dépôt projet. Toute commande à chemin relatif doit être lancée depuis cette
racine; la reprise demande un nouveau devis et une nouvelle session, puis ne
rejoue que les descendants impactés.

## Importer un stage distant reçu localement

Une fois un dossier de sortie reçu sur le PC, `remote-plan archive-stage`
publie ses fichiers dans l'archive du stage, selon le plan. Cette commande
locale lit le plan et valide sa structure, les références et le stage demandé;
elle ne refait pas le prévol de fraîcheur du devis et n'appelle aucune API
fournisseur. Elle reste donc utilisable après expiration du devis pour ranger
une copie déjà reçue, mais ne lance, ne reprend et ne détruit aucune instance.
Elle n'écrit pas dans le dossier source reçu ni dans le checkout du projet.

Depuis la racine du checkout `<workspace-root>/workspace/<projet>`, indique le
dossier source local, un inventaire JSON strict, la racine portable contenant
`workspace/` et un plafond positif en octets pour le total des fichiers :

```sh
python -m owow --project . remote-plan archive-stage \
  --plan PLAN.json \
  --stage-id STAGE_ID \
  --source-dir ./stage-received \
  --inventory ./stage-inventory.json \
  --workspace-root ../.. \
  --max-total-bytes 10737418240
```

Le plan est l'autorité pour la destination. L'inventaire JSON versionné contient
`plan_id`, `stage_id`, `artifacts` et `checkpoints`; il donne une entrée
`artifact_id`/`source_path` pour chaque valeur de `output_artifact_ids`, et une
entrée `checkpoint_id`/`source_path` pour chaque checkpoint du stage. Les deux
collections sont exactes : une entrée manquante, en surplus ou dupliquée bloque
l'import. Les sources d'artefacts sont des fichiers réguliers; un
`source_path` de checkpoint peut désigner un fichier régulier ou un dossier.
Tous ces chemins sont relatifs à `--source-dir`; les chemins absolus, les
traversées, symlinks et fichiers spéciaux sont refusés. L'inventaire ne peut
pas choisir ou remplacer un `local_path`.

Les artefacts sont copiés à leurs `local_path` planifiés. Un checkpoint source
fichier est placé, sous le `local_path` de checkpoint, au nom déterministe
`checkpoint-<sha256(checkpoint_id)>.bin`. Un checkpoint source dossier est
parcouru récursivement et ses fichiers réguliers sont copiés en conservant
leurs chemins relatifs sous la cible de checkpoint; aucun symlink ou objet
spécial n'est accepté. `stage.archive_directory` est déjà le chemin canonique
complet de l'étape, tel que `workspace/media/02_analysis` depuis
`<workspace-root>`; il ne faut pas préfixer ce champ avec
`workspace/media/`. Les `local_path` planifiés doivent rester confinés dans ce
répertoire. Son équivalent depuis le CWD checkout est `../media/02_analysis`.
Avant la copie, l'import énumère/précompte les entrées régulières et additionne
leurs tailles; le total doit respecter le plafond positif `--max-total-bytes`.

Pendant chaque copie locale, la taille et le SHA-256 sont vérifiés. Les
changements de chemin pendant l'opération et toute collision entre un chemin
source local et une destination sont refusés. Les publications de fichiers
sont atomiques et sans clobber. Une
cible existante est réutilisée uniquement si les octets vérifiés sont
identiques; un contenu différent bloque. Une collision entre cible d'artefact
et cible de checkpoint n'est permise que si le chemin relatif source exact est
également identique; leurs références sont alors fusionnées dans le manifeste.
Un dossier de checkpoint vide, comme tout sous-dossier vide dans son arbre, est
refusé puisqu'il ne fournit aucun fichier à vérifier et archiver.

Le manifeste partagé se trouve à `workspace/media/<archive.manifest_file>`
relatif à `<workspace-root>` et porte une entrée par stage. Il contient les
références plan/stage/artefact ou checkpoint, les cibles, tailles et SHA-256.
Il est publié ou mis à jour atomiquement après vérification de toutes les
sorties/checkpoints. Si le fichier existe, il doit être un manifeste
d'importateur valide du même plan, sinon l'import bloque. Une relance du même
stage et des mêmes octets met à jour son entrée de façon idempotente. En cas
d'échec partiel, seuls les temporaires ou les inodes créés par cet appel sont
retirés; les copies déjà vérifiées restent disponibles pour relancer le stage.

Chaque entrée de stage conserve les 22 valeurs requises par
`archive.manifest_fields` : identifiants plan/stage/artefacts, chemins relatifs,
tailles, SHA-256, types et formats média, paramètres et prompts, versions et
licences des composants utilisés, checkpoints, heure de création de
l'enregistrement d'archive, snapshot de l'offre/du devis et vérification de la
copie. `created_at` indique quand l'entrée locale du manifeste est écrite; ce
n'est pas l'heure de fin du calcul distant. Les logs sont recensés seulement
parmi les artefacts de sortie déclarés dont `kind` vaut exactement `log` ou
`log_file`; déclare les autres logs comme artefacts ou inclus-les dans un
checkpoint. Les paramètres et prompts du plan sont conservés dans le manifeste,
donc n'y place jamais de secret, jeton ou identifiant d'accès.

L'import crée ou conserve `workspace/media/.owow-archive.lock`, un fichier
interne caché aux permissions privées utilisé pour sérialiser les imports. Il
ne fait pas partie des sorties média et ne doit pas être supprimé pendant un
import.

Une revalidation du seul devis garde le même `plan_id`, le même manifeste et
les enregistrements déjà archivés : le fingerprint de stage exclut le devis et
le plan de coûts (`provider_offer`/`cost_plan`), et une reprise identique
conserve le snapshot du devis initialement consigné pour ce stage. Le fingerprint
couvre les données du stage, y compris son `execution.provider_id`, ainsi que
les artefacts et composants qu'il référence. Toute modification de ces données
(par exemple prompts, paramètres, composants ou sorties) demande une nouvelle
révision avec un nouveau `plan_id`, un `archive.manifest_file` distinct et des
chemins `local_path` / répertoires d'étape versionnés. Recalcule les descendants
touchés et référence les nouveaux artefacts; ne modifie pas les anciennes
copies vérifiées. Une étape de correction ajoutée doit avoir son propre
`stage_id`.

Si le système de fichiers ne permet pas de confirmer l'opération atomique du
manifeste, le rapport est `status=indeterminate`, le code CLI est `2` et aucun
hash de manifeste n'est confirmé. Des copies vérifiées peuvent déjà exister;
inspecte le manifeste local et relance la même commande si l'entrée du stage
n'y figure pas. Ne traite pas `indeterminate` comme un succès.

Cette copie locale ne valide pas un devis, le compte fournisseur, la qualité
des médias ou l'achèvement du rush. Pour J129, documentation et code ne sont
pas encore validés par un parcours comportemental : la readiness reste
**NON ÉVALUÉE**, le gate fermé et tests/runtime **`DEFERRED_USER`**.

## Format du manifeste d'archive (J130)

Le format local de manifeste est décrit dans
`src/owow/schemas/remote-media-archive-manifest.schema.json`, un JSON Schema
Draft 2020-12 dont `schema_version` vaut `1.0.0`. Il s'agit de la version du
format du manifeste; `plan_schema_version` conserve séparément la version du
plan source. Les objets fermés et leurs champs imbriqués suivent la structure
écrite par J129 : objet racine du manifeste, entrées de stage, vérifications de
fichiers, artefacts, checkpoints, logs, informations de composants et snapshot
du devis. Les `parameters` restent un objet de données de plan avec contenu
ouvert; les prompts conservent leurs objets déclarés par le plan.

Le schéma est dans l'allowlist de `schema_validation.py`. Depuis J158,
`remote-plan archive-stage` appelle
`owow.remote_media.schema_validation.validate_local_schema_instance("remote-media-archive-manifest.schema.json", instance)`
sur le manifeste existant avant tout retour idempotent, puis sur le manifeste
fusionné avant sa publication atomique. Ces contrôles s'ajoutent à
`_validate_manifest_and_files` et aux vérifications filesystem : un schéma
valide ne remplace ni les règles métier ni la vérification des octets copiés.

Le schéma vérifie la forme JSON versionnée, les types, les clés fermées, les
valeurs simples et les limites locales de tableaux. Le code d'archive vérifie
en plus les relations entre le plan, les stages, les artefacts et checkpoints,
la correspondance exacte de `files`/`copy_verification`, le fingerprint, le
confinement des chemins et l'existence, la taille et le SHA-256 des fichiers.
Le refus du validateur ou son indisponibilité bloque l'opération avec une
erreur d'archive générique; les diagnostics internes ne sont pas exposés et le
manifeste n'est pas publié. Le même extra optionnel `.[remote-preflight]` fournit
déjà `jsonschema` pour les schémas du plan et de l'inventaire; J158 n'ajoute
aucune dépendance et le noyau n'a pas de dépendance obligatoire.

Il n'existe pas de sous-commande CLI séparée pour valider un manifeste. La
validation du schéma n'atteste pas l'auteur ni l'origine du manifeste : les
hashes établissent seulement l'égalité d'octets constatée localement au moment
de la copie et du contrôle.

Le `maxItems: 10000` du JSON Schema borne chaque tableau individuellement; ce
n'est pas un budget cumulatif du manifeste. En plus de ces bornes par tableau,
`archive.py::_MAX_ENTRIES = 10_000` limite au total les entrées de `files` de
toutes les étapes lors de la relecture du manifeste. Ce plafond global est une
règle runtime de l'importateur, non exprimable par ces `maxItems` seuls.

Le manifeste est un enregistrement local **non signé** : sa structure valide et
ses hashes ne prouvent ni l'origine distante des fichiers, ni l'identité de
l'opérateur, ni l'authenticité du plan. Toute personne pouvant modifier à la
fois les fichiers locaux et le manifeste peut remplacer ces assertions; ne le
présente pas comme une attestation cryptographique ou une preuve fournisseur.
Le format a été comparé conceptuellement au [Statement in-toto](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md)
(sujet, digest, prédicat versionné) et à la
[provenance de build SLSA v1.2](https://slsa.dev/spec/v1.2/build-provenance)
(entrées, exécution et sorties). Les liens suivants sont les sources primaires
utilisées pour vérifier les licences : [Apache-2.0 in-toto](https://github.com/in-toto/attestation/blob/main/LICENSE)
et [Community Specification License 1.0 SLSA](https://github.com/slsa-framework/slsa/blob/main/LICENSE.md).
Aucun code ni dépendance de ces projets n'est repris.

Cette correspondance schema/code est revue statiquement pour J130; aucun
parcours comportemental n'a été exécuté. La readiness reste **NON ÉVALUÉE**,
le gate fermé et validation/test/runtime **`DEFERRED_USER`**.

## Sources officielles Vast.ai et OCI

Consultées le **2026-12-14**; les tarifs restent dynamiques et doivent être
relevés à nouveau au moment du lancement.

- [Pricing — modèle marketplace, compute, stockage et bandwidth](https://github.com/vast-ai/docs/blob/main/guides/instances/pricing.mdx)
- [Billing — taux séparés et facturation par seconde/volume](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx)
- [API OpenAPI — champs d'offre, coûts Internet et stockage](https://github.com/vast-ai/docs/blob/main/api-reference/openapi.yaml)
- [Search Offers OpenAPI — débits `inet_down` et `inet_up` en MB/s](https://github.com/vast-ai/docs/blob/main/api-reference/openapi/yaml/search_offers.yaml)
- [Managing Instances — états `Loading`, stop/destroy et FAQ sur le chargement Docker](https://github.com/vast-ai/docs/blob/main/guides/instances/manage-instances.mdx)
- [Templates — images de base Vast.ai et cache fréquent, non garanti](https://github.com/vast-ai/docs/blob/main/guides/templates/introduction.mdx)
- [Data Movement — copy, Cloud Sync, CLI, scp/sftp et tarifs de transfert](https://github.com/vast-ai/docs/blob/main/guides/instances/storage/data-movement.mdx)
- [OCI Content Descriptor — type, digest et taille exacte en octets](https://github.com/opencontainers/image-spec/blob/main/descriptor.md) ([licence Apache-2.0](https://github.com/opencontainers/image-spec/blob/main/LICENSE))
