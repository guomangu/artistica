# Garde budgétaire d’une session distante

Ce contrat décrit une évaluation locale ponctuelle à partir d’un rapport J53,
d’une liaison plan/devis, d’un instantané de devis normalisé, d’une observation
horodatée de consommation et d’une politique de session. J57 peut construire
localement le snapshot et lier ces identifiants depuis le plan. Le
modèle d’entrée est
[`remote-media-session-budget-guard.json`](../templates/remote-media-session-budget-guard.json).
Le brouillon contient des `null` intentionnels : tant que les données requises
ne sont pas renseignées et cohérentes, la seule recommandation permise est
`manual_intervention`.

## Construire un snapshot local — J57

```text
owow --project PROJECT remote-plan guard-snapshot --plan PLAN --observation OBS --policy POLICY --output SNAPSHOT [--max-total-usd AMOUNT]
```

Cette commande lit trois fichiers JSON locaux bornés et stricts : le plan J52,
un objet `observation` et un objet `policy` conformes à leurs sous-schémas J54.
`--output` est seulement une destination, pas un fichier d'entrée. Les clés
dupliquées et constantes non finies sont refusées; les décimales gardent leur
précision `Decimal`. Elle effectue un prévol J53 unique sur le plan, puis
valide le snapshot assemblé contre le schéma J54 J56. Aucun fichier source
n'est corrigé ou modifié.

L'option facultative `--max-total-usd AMOUNT`, disponible aussi sur
`remote-plan preflight`, accepte un montant USD décimal exact, positif et fini,
et compare uniquement `AMOUNT` au
`cost_plan.hard_cap_usd` numérique déjà déclaré dans le plan. Si ce plafond est
supérieur à l'override, J53 bloque avec `hard_cap_above_operator_maximum`;
`preflight` et `guard-snapshot` exposent alors ce code allowlisté dans leur
sortie. Le snapshot archivé garde le statut J53 `blocked` et les champs J54
autorisés, sans archiver le code; J55 renverra `manual_intervention`/code `1`.
L'override ne modifie ni ne complète le plan. Si des champs de coût manquent,
ils restent omis et J53 conserve ses blocages habituels. Sans l'option, le
comportement existant ne change pas. Ce contrôle vérifie seulement la
cohérence du plafond déclaré: il ne valide pas un devis live, une dépense
réelle ou une facture et ne crée pas de limite atomique chez le fournisseur.
Les frais, taxes et autres charges non représentés dans le plan restent omis;
l'option ne peut ni les découvrir ni les ajouter.

Le builder compose le snapshot de façon déterministe. Il projette du plan
uniquement `plan_id`, l'ID/état/date/devise/taux du devis, l'offre et les
ressources autorisées, et le rapport J53 limité à `status`,
`launch_performed=false`, `provider_quote_fetched=false`,
`recalculated_costs_usd`, `external_cost_review` et `additional_charges`.
Pour un plan 1.2.0, les montants recalculés comprennent
`recalculated_costs_usd.external_charges`, et les frais sont projetés avec
leurs seuls champs contrôlés `charge_id`, `category`, `amount_usd` et
`coverage`. Un rapport bloqué issu d'un plan ancien peut porter
`external_cost_review=null`, `additional_charges=[]`, omettre
`recalculated_costs_usd.external_charges` ou contenir un montant de frais
`null`; ces valeurs signalent une information absente et ne signifient jamais
zéro. Un rapport prêt exige un inventaire explicite et des montants numériques.
Il lie `preflight_binding.plan_id` et
`preflight_binding.quote_id` aux valeurs du plan. `observation` et `policy`
sont copiées depuis leurs fichiers après validation de leur forme. Brief,
prompts, URI et autres champs de plan ne sont pas projetés.

Le seuil J53 est exactement `policy.max_quote_age_seconds`; la commande ne
propose pas d'option de seuil séparée et ne modifie pas la policy conservée.
Une valeur zéro est passée telle quelle au prévol: après réussite du contrôle
`json_schema`, J53 retourne `blocked` avec `max_quote_age_invalid` et des coûts
recalculés vides. Ce rapport sémantiquement bloqué peut être archivé si le
contrôle `json_schema` a réussi et si le snapshot complet passe le schéma J54;
J55 le classera alors `manual_intervention`. Les autres blocages sémantiques
J53 sont également archivables si ces deux validations de forme réussissent.
Une policy absente, mal typée ou hors schéma bloque la construction sans
fichier. Le seuil ne réactualise pas le devis et ne consulte aucun fournisseur.

En cas de plan illisible ou non conforme au schéma, observation/politique
invalide, schéma absent ou invalide, validateur indisponible, projection
impossible, snapshot non conforme ou destination déjà existante, la commande
échoue génériquement avec le code `2`; aucun snapshot n'est créé et les sources
restent intactes. Un rapport J53 bloqué pour une raison sémantique reste
archivable si le contrôle `json_schema` figure dans `checks_passed` et si le
snapshot composé passe J54. En cas de création, la commande rapporte
`status=created`; son `preflight_status` peut être `blocked`. Le code `0`
signifie uniquement que le fichier a été créé; il ne signifie pas que le plan
est prêt. La publication crée dans le répertoire parent déjà existant un
temporaire `.owow-snapshot-<32 hex chars>.tmp`, avec au plus huit tentatives
O_EXCL de nommage. Elle synchronise le contenu du temporaire, puis le publie au
chemin final par lien dur atomique sans écrasement. Elle vérifie les identités
dev/inode du temporaire et du fichier final, synchronise le répertoire parent,
supprime le temporaire seulement si son identité correspond encore, puis
synchronise à nouveau le parent. Les répertoires parents ne sont jamais créés.
Le contrôle dev/inode suivi de `unlink` n'est pas une opération atomique : un
processus non coopératif du même UID peut remplacer le nom entre les deux.
Cette suppression est donc un nettoyage au mieux, pas une protection contre
une mutation concurrente du système de fichiers par ce processus. La garantie
visée est la visibilité atomique et le non-écrasement dans le fonctionnement
normal coopératif, pas une isolation face à un processus même-UID hostile.
Le nom final n'est visible qu'avec le contenu complet; le temporaire peut être
visible sous son nom caché. Cette atomicité concerne la visibilité du nom final,
pas une garantie universelle de durabilité après panne. Avant publication, une
erreur tente de retirer le temporaire uniquement si son identité correspond;
un arrêt brutal ou un échec de nettoyage peut laisser un temporaire orphelin.
Toute erreur après publication, y compris un échec de synchronisation ou de
suppression du temporaire, renvoie le code `2` et conserve le snapshot final
complet ainsi que le temporaire s'il existe encore. Vérifier la destination
avant toute nouvelle tentative. Si un `fsync` échoue, aucune garantie de
persistance n'est donnée au-delà des garanties du système de fichiers et du
matériel. La commande n'expose pas de chemin ni de contenu d'entrée. Elle ne
valide pas l'état réel du fournisseur et n'effectue aucune action distante.

Ordre conseillé : préparer les fichiers JSON d'observation et de policy,
construire le snapshot (qui relance J53 lui-même), puis l'évaluer séparément
avec J55. Pour le futur clip de l'artiste, définir
`MAX_QUOTE_AGE_SECONDS` comme la valeur exacte de
`policy.max_quote_age_seconds` et inclure explicitement
`--max-total-usd 5.00` dans le prévol diagnostic et dans la création du
snapshot; ce montant ne remplace pas le plafond du plan :

```sh
owow --project "$PROJECT" remote-plan preflight \
  --plan "$PROJECT/remote-media-job-plan.json" \
  --max-quote-age-seconds "$MAX_QUOTE_AGE_SECONDS" \
  --max-total-usd 5.00
owow --project "$PROJECT" remote-plan guard-snapshot \
  --plan "$PROJECT/remote-media-job-plan.json" \
  --observation "$PROJECT/session-observation.json" \
  --policy "$PROJECT/session-policy.json" \
  --output "$PROJECT/remote-media-session-budget-guard.json" \
  --max-total-usd 5.00
owow --project "$PROJECT" remote-plan budget-guard \
  --snapshot "$PROJECT/remote-media-session-budget-guard.json"
```

`guard-snapshot` appelle une seule fois le prévol J53 sur le plan au moment de
la construction; il n'utilise pas un rapport J53 indépendant fourni par
l'opérateur. Pour un résultat bloqué, le snapshot conserve uniquement
`preflight_report.status=blocked`, les indicateurs fixes et les montants
allowlistés; les `blocker_codes` et `checks_passed` du rapport J53 ne sont pas
projetés. Si un prévol diagnostic a été lancé séparément, son rapport n'est
pas réutilisé. `budget-guard` reste l'étape qui donne `continue`, `checkpoint_and_destroy` ou
`manual_intervention`; un snapshot qui passe son schéma peut toujours mener à
`manual_intervention`. Ni la composition ni `continue` ne garantissent un
plafond dur : les estimations locales ne prouvent pas la dépense réelle et
aucun tarif live n'est vérifié. Le test futur du clip reste `BLOCKED` avec un
plafond tout compris de **5,00 USD**.

Le statut du prévol J53 est associé à un code shell distinct : `0` seulement
pour `ready_for_operator_review`, `1` pour un plan conforme au schéma mais
bloqué par un contrôle sémantique, `2` si l'entrée ou l'infrastructure locale
ne permet pas une validation fiable. Un rapport J53 filtré est conservé sur
stdout pour un appel valide, même en code `2`; les erreurs d'arguments utilisent
un message générique sur stderr. `guard-snapshot` conserve `0` pour un fichier
créé et `2` pour une erreur, sans refléter le statut du prévol dans son code.
`budget-guard` garde ses codes `0=continue`, `1=action/intervention requise`,
`2=erreur`. Voir [Utiliser OWOW](operator.md#codes-de-sortie-du-prévol-distant)
pour la classification complète de J53.

## Frais fixes itemisés — J61

Le plan v1.2.0 projette dans le snapshot la revue des coûts externes et la
liste allowlistée des charges supplémentaires. L'observation J54 v1.1 doit
porter `external_charges_reviewed=true` et confirmer par `charge_id` chaque
charge planifiée sous `coverage=subtotal` ou `coverage=reserve` dans
`external_charge_confirmations[]`, avec son `confirmed_spend_usd` cumulatif.
La source de ces confirmations est le `observation.source_basis` global,
commun à l’observation des compteurs et des charges; aucune source texte par
charge n’est acceptée. `local_estimate` est refusé pour `continue`, comme pour
les autres mesures.
Une charge planifiée non encore payée doit être déclarée avec un montant
confirmé explicite de zéro; une liste de confirmations vide n'est valide que
si l'inventaire a été revu et qu'il n'y a aucune charge planifiée dans ces deux
catégories. Les lignes `coverage=prior_confirmed_spend` sont déjà réglées,
comptées une fois dans l'agrégat `prior_confirmed_spend_usd`, et ne doivent
pas être confirmées à nouveau dans l'observation. Ne pas traiter un ID requis
manquant, une charge inconnue ou une déclaration absente comme zéro.

Les confirmations doivent correspondre exactement une fois à chaque ID de
charge planifiée sous subtotal ou réserve du prévol. Elles décrivent un cumul
courant par ID, pas un delta depuis le dernier poll; un snapshot ultérieur
remplace le montant cumulatif précédent au lieu de le sommer à nouveau. Une
charge non planifiée, manquante, dupliquée, inconnue, excessive ou non revue
conduit à `manual_intervention`/code `1`. Le garde n'infère jamais que des
frais inconnus sont nuls.

Le rapport J55 versionné `1.1.0`, validé par le schéma de sortie J56, contient
un `external_charge_ledger[]` allowlisté par ID avec
`category`, `coverage`, `planned_usd`, `confirmed_spend_usd` et
`remaining_usd`. Une ligne `coverage=prior_confirmed_spend` reprend
`amount_usd` en `planned_usd` et `confirmed_spend_usd`, avec
`remaining_usd=0`; elle sert à la provenance seulement et n'est pas ajoutée
au rapporté courant ni à la prévision, puisque l'agrégat antérieur la compte
déjà. Pour `coverage=subtotal`, les montants confirmés réduisent
le restant de la charge planifiée. Pour `coverage=reserve`, les charges
confirmées consomment la réserve une seule fois; `remaining_usd` dans la
ligne de ledger est informatif et n'est pas ajouté une deuxième fois au
restant de réserve ou à la prévision. Toute incohérence ou incapacité à lier
ce ledger au prévol et à l'observation impose `manual_intervention`; le garde
ne doit jamais montrer plus de budget restant que le cumul déclaré permet.
`actual_spend_verified` reste faux : ces déclarations et le ledger ne
prouvent ni le débit réel ni la facture fournisseur.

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
le schéma Draft 2020-12 version `1.1.0`,
[`remote-media-session-budget-guard-report.schema.json`](../../src/owow/schemas/remote-media-session-budget-guard-report.schema.json).
Il contient `schema_version` et les champs J54 allowlistés: `recommendation`,
`reason_codes`, `spend_basis`, `prior_spend_basis`,
`preflight_binding_basis`, `component_amounts_usd`, `amounts_usd`,
`window_seconds`, `actual_spend_verified`, `cap_guarantee`,
`provider_quote_fetched`, `launch_performed`, `checkpoint_performed`,
`destroy_performed` et, en version `1.1.0`, `external_charge_ledger`.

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
J53 local, pas le rapport complet. L’allowlist contient `status`
(`ready_for_operator_review` ou `blocked`), `launch_performed=false`,
`provider_quote_fetched=false`, `recalculated_costs_usd`,
`external_cost_review` et `additional_charges`. Pour un plan `1.2.0`,
`external_cost_review` et les charges déterministes sont projetés depuis le
plan; `recalculated_costs_usd.external_charges` est requis pour un rapport
prêt. Pour compatibilité, un rapport issu d’un plan ancien peut porter
`external_cost_review=null` et `additional_charges=[]`; ces valeurs signalent
l’absence d’inventaire J61 et ne veulent pas dire « aucun frais ». Ces anciens
plans restent bloqués par J53. N’ajouter aucun champ au-delà de cette
allowlist. Une projection `blocked` mène à `manual_intervention`. Pour
`ready_for_operator_review`, les montants requis sont les chaînes décimales
non négatives `compute_instance`, `storage`, `ingress`, `egress`,
`external_charges` (plan `1.2.0`), `subtotal`, `reserve`, `estimated_total`,
`prior_confirmed_spend`, `cumulative_estimate` et `hard_cap`;
`human_review_max` est le seul montant facultatif. Recalculer avec une
arithmétique décimale, jamais avec des flottants binaires. Les nombres JSON doivent être chargés avec
`parse_float=Decimal` (les entiers restent des `int`), ou fournis comme `int`
ou `Decimal`; le guard refuse toute valeur `float` binaire et échoue fermé afin
de préserver l’exactitude des montants, compteurs et durées.

Le rapport J53 indépendant n’expose pas `plan_id`, `quote_id`, `provider_id`
ou `offer_id`. J57 les projette depuis le plan et lie automatiquement
`preflight_binding.plan_id`, `preflight_binding.quote_id` et les identifiants
du devis aux valeurs sources. Cette association par composition locale n’est
ni une signature, ni une preuve cryptographique, ni une validation live par
le guard. Pour un snapshot créé ou édité manuellement, renseigner ces valeurs
explicitement. Dans les deux cas, exiger une égalité exacte entre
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
dynamiques. La documentation Billing sépare le compute actif/connecté,
facturé à la seconde, le stockage et le bandwidth facturés selon leurs lignes
et unités respectives. L'estimation du stockage part de la création de
l'allocation et va jusqu'à la confirmation de `Destroy`, y compris un arrêt
intermédiaire. Tous les octets transférés entre l'opérateur et l'instance
(entrées, modèles téléchargés une fois `Running`, résultats) sont comptés aux
tarifs ingress/egress de l'offre, sans remise liée à l'état; les mises à jour
de facturation/solde peuvent être retardées de quelques secondes.

La portée de `Loading` reste ambiguë : la FAQ dit que « not charged » sans
préciser quelle ligne de facturation elle vise, tandis que Managing Instances
décrit le téléchargement de l'image Docker comme non facturé. Ces pages
n'établissent ni la source/le payeur de ce transfert ni son traitement dans
chaque ligne; n'affirmez donc ni qu'il est facturé à l'utilisateur ni qu'il est
gratuit par catégorie. Elles ne prouvent pas non plus que tout l'état
`Loading`, son stockage ou les autres transferts sont gratuits. N'accordez
aucune économie `Loading` au prévisionnel, ne réduisez ni le `hard_cap` ni la
réserve sur cette base. Si le poste ne peut pas être clarifié, l'opérateur
laisse le plan bloqué ou ajoute une couverture conservative dans les durées,
montants ou la réserve avant qu'un prévol hors ligne puisse l'autoriser. Le
CLI hors ligne ne détecte pas automatiquement l'état `Loading` ni la ligne de
facturation concernée. Les sources primaires
[Pricing](https://github.com/vast-ai/docs/blob/main/guides/instances/pricing.mdx),
[Billing](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx)
et [Managing Instances](https://github.com/vast-ai/docs/blob/main/guides/instances/manage-instances.mdx)
ont été consultées le **2026-12-14**; les tarifs restent à revalider.

Chaque évaluation est une borne prédictive sur les données reçues à cet
instant. Elle n’interroge ni l’API billing ni l’offre, ne vérifie pas la
dépense réelle, ne garantit pas le plafond et n’ordonne jamais `Destroy`.

## Vérifier aussi la facturation du compte avant le rush

Le `hard_cap` du plan et `--max-total-usd` sont des contrôles locaux du budget
déclaré pour le job. Ils ne représentent pas un plafond de facturation appliqué
au compte Vast. `preflight`, `guard-snapshot` et `budget-guard` ne lisent pas le
solde du compte, les moyens de paiement, les réglages d’auto-rechargement, les
autres instances ou volumes, ni les frais réels du fournisseur. Les valeurs
`prior_confirmed_spend` et `external_charge_confirmations` sont des données
fournies par l’opérateur; le guard ne les authentifie pas.

Avant toute location, renseigner la [fiche locale de prévol du compte](../templates/remote-media-account-preflight.md)
avec la date et l’heure de consultation, le solde/crédit et les frais visibles,
l’état du rechargement automatique et du moyen de paiement enregistré, ainsi
que les instances et volumes actifs ou arrêtés de l’espace facturé. Utiliser un
identifiant de compte pseudonymisé; ne jamais y inscrire numéro de carte,
identifiants de connexion ou clé API. Inclure dans l’exposition les autres
ressources susceptibles de consommer le même compte, ou les isoler du budget du
job. Revalider le devis et le relevé juste avant le lancement, puis relire les
charges après le rush et archiver la fiche avec le snapshot.

Un solde nul ne constitue pas un coupe-circuit financier : Vast peut arrêter
l’instance GPU alors que le stockage continue à être facturé; une carte
enregistrée peut régler un solde négatif, et l’auto-rechargement peut ajouter
des paiements. Les montants affichés peuvent également être en retard sur
l’usage. Vérifier séparément le seuil d’auto-rechargement et le comportement
d’une carte enregistrée lorsque le solde devient négatif; désactiver le seul
seuil automatique ne prouve pas qu’aucun débit ultérieur est possible.
Consulter la [documentation de facturation Vast](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx)
et les [règles de tarification](https://github.com/vast-ai/docs/blob/main/guides/instances/pricing.mdx)
à nouveau avant chaque projet, car elles peuvent évoluer.

Pour annoncer un plafond strict de **5,00 USD cumulatif**, ne lancer que si
l’exposition compte est comprise dans ce plafond et qu’un plafond réellement
imposé par le fournisseur peut être vérifié pour le périmètre concerné. Si la
limite ne peut pas être vérifiée, bloquer le mode strict; une décision de
continuer avec un budget seulement prévisionnel doit être indiquée et acceptée
séparément, avec son risque de dépassement. Le guard peut recommander
`checkpoint_and_destroy`, mais l’opérateur doit lui-même sauvegarder les
artefacts, demander `Destroy`, puis confirmer dans le compte que l’instance et
tout stockage facturable ont bien été supprimés. Ne pas utiliser `Stop` entre
les stages du rush continu; la seule fermeture normale reste `Destroy` après
la vérification des copies locales.
