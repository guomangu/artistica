# Garde budgétaire d’une session distante

Ce contrat décrit une évaluation locale ponctuelle à partir d’un rapport J53,
d’une liaison déclarée par l’opérateur, d’un instantané de devis normalisé,
d’une observation horodatée de consommation et d’une politique de session. Le
modèle d’entrée est
[`remote-media-session-budget-guard.json`](../templates/remote-media-session-budget-guard.json).
Le brouillon contient des `null` intentionnels : tant que les données requises
ne sont pas renseignées et cohérentes, la seule recommandation permise est
`manual_intervention`.

## Commande CLI locale J55, validation runtime J56

```text
owow --project PROJECT remote-plan budget-guard --snapshot PATH [--report PATH]
```

La commande lit un instantané JSON local borné et régulier; elle résout les
chemins relatifs du snapshot et du rapport depuis le répertoire courant. La
lecture est stricte: les clés JSON dupliquées et les valeurs non finies sont
refusées, et les fractions numériques sont conservées exactement en
`Decimal`. Le rapport de sortie est assaini par liste blanche. Aucun brief,
prompt, URI, chemin fourni, credential ni message brut du validateur de schéma
n'est renvoyé.

J56 valide d'abord le snapshot contre
[`remote-media-session-budget-guard.schema.json`](../../src/owow/schemas/remote-media-session-budget-guard.schema.json),
puis le rapport assaini contre le schéma de sortie ci-dessous; les deux sont
embarqués dans le paquet et suivent Draft 2020-12. Cette validation requiert
l'extra optionnel déjà utilisé par le prévol J53. Depuis le checkout du projet,
installe-le avec :

```sh
python -m pip install '.[remote-preflight]'
```

Le validateur et les schémas restent locaux. Seules les références JSON Schema
internes sont permises; aucun resolver réseau n'est configuré. Les nombres
JSON décimaux sont analysés comme `Decimal`, et le type-checker reconnaît un
`integer` seulement si la valeur `Decimal` est mathématiquement entière; les
flottants binaires ne sont pas acceptés.

Un JSON syntaxiquement lisible qui échoue au schéma d'entrée reste une
recommandation générique `manual_intervention` (code `1`), jamais `continue`;
son rapport assaini doit encore passer le schéma de sortie avant publication.
Un JSON illisible ou syntaxiquement invalide renvoie le code `2`. Si l'extra
manque, si un schéma local est absent ou invalide, si une référence externe
apparaît, ou si le rapport généré ne passe pas son schéma, la commande échoue
génériquement avec le code `2` : aucun rapport n'est publié sur stdout et
aucun fichier `--report` n'est créé. Le rapport n'est écrit qu'après
validation complète de sa forme.

Après validation du schéma de sortie, le rapport JSON est émis sur stdout.
L'option `--report` écrit le même rapport dans un nouveau fichier local; une destination
existante est refusée sans écrasement. Une collision ou une erreur d'écriture
renvoie le code `2` et ne doit pas être interprétée comme une recommandation
favorable. Le document suit
le schéma Draft 2020-12 version `1.0.0`,
[`remote-media-session-budget-guard-report.schema.json`](../../src/owow/schemas/remote-media-session-budget-guard-report.schema.json).
Il contient `schema_version` et les champs J54 allowlistés: `recommendation`,
`reason_codes`, `spend_basis`, `prior_spend_basis`,
`preflight_binding_basis`, `component_amounts_usd`, `amounts_usd`,
`window_seconds`, `actual_spend_verified`, `cap_guarantee`,
`provider_quote_fetched`, `launch_performed`, `checkpoint_performed` et
`destroy_performed`.

Codes de sortie :

- `0` : la recommandation est `continue` pour la prochaine fenêtre seulement;
  cela n'autorise jamais un lancement et ne prouve pas qu'un plafond sera tenu.
- `1` : une intervention est requise (`checkpoint_and_destroy` ou
  `manual_intervention`). Ce code est volontairement distinct d'un succès et
  ne doit pas être ignoré par un script opérateur.
- `2` : erreur de commande, échec de lecture du snapshot ou JSON syntaxiquement
  invalide (dont clés dupliquées et valeurs non finies), ou rapport impossible
  à écrire. Un JSON lisible dont la structure J54 manque de champs ou échoue
  aux contrôles de cohérence est évalué par le guard : il produit
  `manual_intervention` avec le code `1`, et non une erreur de lecture `2`.

La commande n'effectue aucune action distante et ne modifie aucun registre,
plan ou snapshot du projet. `--report` peut créer le nouveau fichier demandé
et les répertoires parents manquants; ces répertoires peuvent rester après un
échec d'écriture. Elle n'accède pas au réseau, à une API, à Vast.ai, aux
credentials, aux plugins ou aux médias; elle ne crée pas de checkpoint, ne
transfère aucun fichier, et n'arrête ni ne détruit une instance. Un rapport
`continue` est une recommandation calculée à partir des données locales, pas
une autorisation pour lancer ni une preuve de consommation réelle.

## Évaluation sans action distante

L’évaluation ne fait qu’analyser les données fournies localement. Elle ne
contacte aucun endpoint, ne récupère pas de devis, n’appelle aucune API ou
extension, ne lance, ne met en pause, n’arrête et ne détruit aucune instance,
et ne déclenche pas de checkpoint. Elle ne modifie pas le plan, le rapport J53
ou l’observation. Ses seules recommandations sont `continue`,
`checkpoint_and_destroy` et `manual_intervention`; un opérateur choisit et
exécute toute action. `checkpoint_and_destroy` signifie transférer et vérifier
les fichiers locaux requis, puis demander explicitement `Destroy`, jamais
`Stop` ou `Pause` pour couper le stockage.

Le résultat expose toujours `actual_spend_verified=false` et rend visible le
`observation.source_basis` fourni. Une valeur d’usage rapportée ou estimée ne
devient pas une dépense confirmée parce que le calcul local est cohérent.

## Lier les données et vérifier leur fraîcheur

`preflight_report` est une projection stricte des champs budgétaires du rapport
J53 local, pas le rapport complet. Elle contient uniquement `status`
(`ready_for_operator_review` ou `blocked`), `launch_performed=false`,
`provider_quote_fetched=false` et `recalculated_costs_usd`. N’ajouter aucun
champ au-delà de cette allowlist. Une projection `blocked` mène à
`manual_intervention`. Pour `ready_for_operator_review`, les montants requis
sont les chaînes décimales non négatives `compute_instance`, `storage`,
`ingress`, `egress`, `subtotal`, `reserve`, `estimated_total`,
`prior_confirmed_spend`, `cumulative_estimate` et `hard_cap`; `human_review_max`
est le seul montant facultatif. Recalculer avec une arithmétique décimale,
jamais avec des flottants binaires. Les nombres JSON doivent être chargés avec
`parse_float=Decimal` (les entiers restent des `int`), ou fournis comme `int`
ou `Decimal`; le guard refuse toute valeur `float` binaire et échoue fermé afin
de préserver l’exactitude des montants, compteurs et durées.

Le rapport J53 et sa projection n’exposent pas `plan_id`, `quote_id`,
`provider_id` ou `offer_id`. L’opérateur renseigne donc
`preflight_binding.plan_id` et `preflight_binding.quote_id` pour associer le
rapport exact au plan et au devis utilisés. Cette association manuelle n’est
ni une signature, ni une preuve cryptographique, ni une identité vérifiée par
le guard. Exiger une égalité exacte entre
`preflight_binding.quote_id` et `quote_snapshot.quote_id`; les valeurs
`quote_snapshot.provider_id` et `offer_id` doivent être présentes, mais le
guard ne peut pas les comparer au rapport J53. Une liaison absente ou
incohérente impose `manual_intervention`.

Le devis fourni dans `quote_snapshot` est un instantané normalisé par
l’opérateur; le guard ne le récupère et ne le vérifie pas auprès du fournisseur.
Le guard consomme uniquement les taux USD et ressources déjà normalisés dans
ce snapshot; il n’interprète jamais les champs OpenAPI bruts. Exiger
`currency=USD`, un `quote_status=valid`, les quatre taux normalisés, les
ressources nécessaires au calcul et une chronologie valide. Les états `pending`,
`stale` et `missing` imposent `manual_intervention`. Avec les instants UTC
`quoted_at`, `revalidated_at` et `policy.evaluated_at`, vérifier
`quoted_at <= revalidated_at <= evaluated_at < valid_until` et que l’âge de
`revalidated_at` ne dépasse pas `max_quote_age_seconds`. L’observation doit
être présente, explicitement en état `running`, et son âge à `evaluated_at` ne
doit pas dépasser `max_observation_age_seconds`. Rejeter les compteurs
manquants ou négatifs. L’opérateur ou la source doit fournir des compteurs
cumulatifs depuis le début de la session; un reset connu ou suspecté, ou une
provenance qui ne permet pas de confirmer ce cumul, impose
`manual_intervention`. L’entrée ne contient qu’une observation : sans historique
de relevés, le guard ne détecte pas indépendamment un reset ni une rupture de
compteur. Si le devis ou l’observation est périmé, manquant ou incohérent, si
une erreur fournisseur est signalée, si l’instance n’est pas `running`, ou si
le délai maximal de `Destroy` n’est pas borné, recommander
`manual_intervention`.

Les champs temporels sont des horodatages RFC 3339 avec fuseau. La fraction
de seconde peut contenir jusqu’à six chiffres, comme le représente
`datetime` de Python; plus de six chiffres sont refusés plutôt que tronqués.

Les états d’instance autorisés sont `unknown`, `provisioning`, `running`,
`stopping`, `stopped`, `destroying`, `destroyed` et `failed`; seul `running`
peut aboutir à `continue`. `source_basis` doit être l’un de
`provider_estimate`, `provider_metered`, `invoice_reported` ou `local_estimate`.
`local_estimate` décrit une entrée possible, mais mène toujours à
`manual_intervention` : une estimation locale seule ne suffit pas à autoriser
`continue`. Seules des observations provider-reportées récentes et valides
(`provider_estimate`, `provider_metered` ou `invoice_reported`) peuvent être
candidates à `continue`; elles restent non vérifiées par le guard, qui ne fait
aucun appel réseau.
`provider_error_state` est un objet `{occurred, code}` où `occurred` est
booléen et `code` vaut `none`, `unavailable`, `authorization_denied`,
`rate_limited`, `timeout`, `not_found`, `invalid_response`, `unsupported` ou
`unknown`; `occurred=false` doit correspondre à `code=none`, et
`occurred=true` à un code différent de `none`. Toute erreur signalée impose
`manual_intervention`.

`policy.evaluated_at` et les âges maximaux doivent être renseignés et
non négatifs. `monitor_interval_seconds` est compris entre 1 et 3600,
`destroy_delay_bound_seconds` entre 1 et 3600. Utiliser une borne
conservatrice et justifiable qui couvre checkpoint, copie vérifiée puis
destruction; une valeur absente ou non bornée impose `manual_intervention`.

## Coût constaté et coût restant

Pour chaque catégorie `c` — compute, stockage, ingress et egress — calculer le
coût d’usage rapporté à partir des compteurs cumulatifs et des taux du même
`quote_snapshot` :

```text
usage_compute = compute_seconds / 3600 × compute_instance_usd_per_hour
usage_storage = storage_gb_hours × storage_usd_per_gb_hour
usage_ingress = ingress_tb × ingress_usd_per_tb
usage_egress = egress_tb × egress_usd_per_tb
```

`observation` doit, selon l’attestation de l’opérateur ou de la source,
représenter le cumul depuis le début de l’instance jusqu’à `observed_at`, avec
`source_basis` visible (par exemple, valeur rapportée par le fournisseur ou
estimation opérateur). Le guard ne dispose pas d’un relevé précédent pour
comparer les compteurs ou prouver qu’ils n’ont pas été remis à zéro. Les
compteurs et leur coût restent des observations non confirmées par le guard.

Comparer chaque coût rapporté `usage_c` au coût total planifié `planned_c` de
la ligne correspondante dans `preflight_report.recalculated_costs_usd` :

```text
baseline_remaining_c = max(planned_c - usage_c, 0)
category_overrun_c = max(usage_c - planned_c, 0)
consumed_reserve = sum(category_overrun_c)
remaining_reserve = max(planned_reserve - consumed_reserve, 0)
```

Présenter les quatre coûts d’usage, les quatre coûts planifiés, les coûts de
base restants, les dépassements par catégorie, la réserve consommée et la
réserve restante. Un dépassement est déjà reflété dans `max(usage_c,
planned_c)` ci-dessous; ne pas le facturer une deuxième fois.

## Fenêtre de risque et borne prévisionnelle

La fenêtre de risque couvre l’intervalle avant la prochaine observation et un
délai maximal fini pour checkpoint/copie vérifiée puis `Destroy` :

```text
risk_window_seconds = monitor_interval_seconds + destroy_delay_bound_seconds
risk_window_hours = risk_window_seconds / 3600
```

Évaluer séparément le coût futur majoré de chaque catégorie pendant toute
cette fenêtre :

```text
risk_compute = compute_instance_usd_per_hour × risk_window_hours
risk_storage = storage_allocation_gb × storage_usd_per_gb_hour × risk_window_hours
risk_ingress_tb = ingress_mbps × risk_window_seconds / 8_000_000
risk_egress_tb = egress_mbps × risk_window_seconds / 8_000_000
risk_ingress = risk_ingress_tb × ingress_usd_per_tb
risk_egress = risk_egress_tb × egress_usd_per_tb
risk_window_cost = risk_compute + risk_storage + risk_ingress + risk_egress
```

Les volumes de risque sont en TB décimal (`1 TB = 10^12 bytes`); les champs
de débit sont des mégabits/s. Pour compute, appliquer la granularité de
facturation du fournisseur telle que documentée dans l’offre; pour une offre
Vast.ai, compter les secondes entières facturables. Cette borne suppose que
les débits déclarés peuvent être soutenus durant toute la fenêtre. Si l’un des
taux, débits, volumes ou délais requis manque, ne pas inventer une valeur et
recommander `manual_intervention`.

Additionner le coût prévu ou déjà rapporté par catégorie, le coût de la fenêtre
de risque et la réserve qui reste, puis comparer le cumul à `hard_cap` :

```text
category_forecast = sum(max(usage_c, planned_c))
forecast_at_destroy = prior_confirmed_spend
                    + category_forecast
                    + risk_window_cost
                    + remaining_reserve
```

Ce calcul ne remplace pas le plafond du job et ne transforme pas les compteurs
en facturation vérifiée. Le sous-plafond humain de J53 ne doit pas être ajouté
à compute une seconde fois.

## Recommandation

Appliquer les conditions dans cet ordre :

1. Recommander `manual_intervention` si le rapport, la liaison, l’instantané,
   l’observation, la source ou la politique manque ou est incohérent; si le
   devis ou l’observation est périmé; si le fournisseur signale une erreur; si
   `source_basis=local_estimate`; si l’état n’est pas `running`; ou si un délai
   `Destroy` n’est pas borné.
2. Sinon, recommander `checkpoint_and_destroy` si
   `remaining_reserve < risk_window_cost` ou si
   `forecast_at_destroy >= hard_cap`. Cela demande une sauvegarde et une
   vérification locale, puis une destruction explicite de l’instance.
3. Sinon, recommander `continue` pour la prochaine fenêtre d’observation.

Les recommandations n’effectuent aucune étape de cette procédure. Un résultat
`continue` n’autorise pas un lancement et ne garantit pas de rester sous le
plafond. Sans cap atomique, une fenêtre de surveillance finie ne peut pas
protéger contre une panne, un délai `Destroy` supérieur à la borne, un volume
ou tarif inattendu, une erreur de liaison opérateur, ou une consommation
facturée avant que le fournisseur l’affiche. Une requête `Destroy` ne prouve
pas que l’instance ou son stockage a effectivement été détruit; il faut une
confirmation séparée. Les tarifs marketplace restent
dynamiques. Vast indique que le compute est facturé à la seconde, le stockage
jusqu’à `Destroy` même si l’instance est arrêtée, et que les mises à jour de
facturation/solde peuvent être retardées de quelques secondes; `Loading`
n’est pas facturé, tandis que le temps `Running` et les transferts peuvent
engendrer des coûts. Voir les [tarifs](https://github.com/vast-ai/docs/blob/main/guides/instances/pricing.mdx)
et la [documentation de facturation](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx).

Chaque évaluation est une borne prédictive sur les données reçues à cet
instant. Elle n’interroge ni l’API billing ni l’offre, ne vérifie pas la
dépense réelle, ne garantit pas le plafond et n’ordonne jamais `Destroy`.
