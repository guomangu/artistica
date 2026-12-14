# Utiliser OWOW depuis le terminal

OWOW sépare l'exploration, la planification, le consentement, l'activation d'un
plugin, l'exécution et l'export. Le module de présentation
`owow.presentation.operator` ne pilote aucune de ces actions : il met en forme
les rapports structurés remis par l'appelant.

Depuis la racine du checkout OWOW, le dépôt utilise une arborescence `src/`.
Dans un shell POSIX, ajoute ce répertoire aux imports avant d'utiliser les
commandes ci-dessous :

```sh
export PYTHONPATH=src${PYTHONPATH:+:$PYTHONPATH}
```

Le packaging J6 déclare la distribution `owow-content-framework` version
`0.1.0`, Python `>=3.10`, sans dépendance d'exécution et avec le script
`owow`. L'installation n'a pas été exécutée; vois le guide
[Installation et premier projet](installation.md) pour les deux modes. Depuis
le checkout, les exemples ci-dessous utilisent `PYTHONPATH=src`.

## Parcours explicite

Les formes courtes des commandes opérateur sont :

```text
python -m owow --project PATH init [--project-id ID] [--title TITLE]
python -m owow --project PATH artifact add --path RELATIVE_PATH --artifact-id ID [--kind KIND] [--media-type TYPE] [--format FORMAT]
python -m owow --project PATH artifact import --source PATH --copy-to RELATIVE_PATH --artifact-id ID [--kind KIND] [--media-type TYPE] [--format FORMAT]
python -m owow --project PATH discover
python -m owow --project PATH preview --sources ID... --target-json JSON [--policy-json JSON]
python -m owow --project PATH plan --sources ID... --target-json JSON [--policy-json JSON] --output PLAN.json
python -m owow --project PATH plugin inspect --manifest FILE
python -m owow --project PATH plugin activate --manifest FILE --consent-digest SHA256
python -m owow --project PATH plugin scaffold DIRECTORY --id ADAPTER_ID [--version VERSION]
python -m owow --project PATH consent --digest SHA256 --decision approve|deny
python -m owow --project PATH run --plan PLAN.json [--approval-digest SHA256 ...] [--activate-manifest FILE --plugin-consent-digest SHA256]...
python -m owow --project PATH pause --plan-sha256 SHA256
python -m owow --project PATH resume --plan PLAN.json [--approval-digest SHA256 ...] [--activate-manifest FILE --plugin-consent-digest SHA256]...
python -m owow --project PATH export --artifact-id ID --output PATH
python -m owow --project PATH export-run --run-id ID --output-dir PATH
python -m owow --project PATH remote-plan preflight --plan PLAN --max-quote-age-seconds N [--max-total-usd AMOUNT]
python -m owow --project PATH remote-plan validate-transfer-inventory --inventory FILE
python -m owow --project PATH remote-plan reconcile-transfer-inventory --inventory FILE --plan FILE
python -m owow --project PATH remote-plan estimate-transfer-times --inventory FILE [--report FILE | --output-inventory FILE]
python -m owow --project PATH remote-plan guard-snapshot --plan PLAN --observation OBS --policy POLICY --output SNAPSHOT [--max-total-usd AMOUNT]
python -m owow --project PATH remote-plan budget-guard --snapshot PATH [--report PATH]
python -m owow --project PATH remote-plan archive-stage --plan PLAN --stage-id ID --source-dir PATH --inventory FILE --workspace-root PATH --max-total-bytes N
```

L'option globale `--output-format {json,text}` se place après les options
globales et avant la commande :

```text
python -m owow --project PATH --output-format text plan --sources ID... --target-json JSON --output PLAN.json
```

`json` reste le défaut et conserve la ligne JSON compacte sur stdout pour les
scripts. `text` appelle le formateur opérateur sur le rapport déjà projeté par
la liste blanche CLI. Il résume les états, IDs de contrôles/blocages,
recommandations de garde, montants allowlistés, métadonnées de stage/archive,
étapes et artefacts. Il ne rend ni messages libres, chemins absolus, contenu,
prompts, paramètres, payloads, secrets ni données de plugin non allowlistées.
Les erreurs interceptées gardent leur enveloppe JSON assainie sur stderr avec
code `2`; le format choisi ne modifie pas les codes de sortie J165. Le fichier
facultatif `remote-plan budget-guard --report` reste toujours JSON compact et
créé sans écrasement; le fichier plan demandé par `plan --output` reste aussi
JSON. `--output-format text` ne change que stdout.

Le texte est un résumé borné : chaque collection présente au plus 20 éléments
après un lookahead, l'arbre de collections partage un budget de 2 048 éléments,
la traversée récursive des artefacts est bornée à 81 nœuds/profondeur 8, et la
sortie est plafonnée à 256 lignes/32 768 caractères. Les marqueurs signalent une
troncature. Le JSON par défaut reste la forme à utiliser pour les scripts et
pour consulter toutes les valeurs du rapport autorisées par la liste blanche.

### Codes de sortie locaux

Pour `init`, `artifact add/import`, `discover`, `preview`, `plan`, les
commandes `plugin`, `consent`, `pause`, `export` et `export-run`, le code `0`
signifie que la commande a retourné un rapport; il ne transforme pas un statut
`blocked` de `preview`/`plan` en plan prêt. Une erreur interceptée retourne `2`
et écrit un objet JSON d'erreur assaini sur stderr.

`run` et `resume` utilisent le statut final du rapport :

| Code | Statuts du rapport | Signification |
| --- | --- | --- |
| `0` | `succeeded`, `skipped_cache` | Étape terminée ou résultat du cache réutilisé. |
| `1` | `blocked`, `awaiting_approval`, `paused`, `not_started` | L'étape n'a pas terminé avec succès; intervention, approbation ou reprise requise. |
| `2` | `failed`, statut absent, mal formé ou inconnu; erreur de commande | Échec ou statut non classifiable de façon sûre. |

Une sortie JSON produite n'est donc pas, à elle seule, une réussite shell ni
une preuve d'exécution ou de résultat accepté. Les commandes distantes ont des
codes spécifiques décrits ci-dessous.

### Codes de sortie du prévol distant

`remote-plan preflight` conserve son rapport JSON filtré et ses codes de sortie
font foi pour une invocation par script :

| Code | Signification |
| --- | --- |
| `0` | Le rapport a `status=ready_for_operator_review`; tous les contrôles locaux sont passés. |
| `1` | Le plan lisible et conforme au schéma est bloqué par un contrôle sémantique; une correction ou intervention est requise. |
| `2` | Erreur d’argument, de lecture/JSON, plan non objet ou non conforme au schéma, schéma/validateur absent ou invalide, contrôleur de coût indisponible/corrompu/incohérent, rapport J53 incomplet ou incohérent, ou blocker non reconnu. |

Pour un appel dont les arguments sont valides et qui retourne un rapport J53,
le rapport filtré est écrit sur stdout aussi bien en code `0`, `1` que `2`;
son état reste `blocked` pour les cas d’erreur et seuls des codes et montants
allowlistés sont exposés. Une erreur de syntaxe des arguments produit plutôt
une erreur générique sur stderr avec code `2`, sans rapport de prévol. N'utilise
donc pas le seul fait qu'un rapport JSON a été émis comme signal de réussite.
Le code `1` signale un blocage exploitable, tandis que le code `2` signale que
le prévol n'a pas pu valider de façon fiable l'entrée ou son infrastructure.

`remote-plan validate-transfer-inventory --inventory FILE` valide uniquement
la forme de la fiche de transferts contre le JSON Schema local correspondant à
sa version (`schema_version=1.0.0` historique ou `1.1.0`).
La syntaxe installée (options globales avant la sous-commande) est :

```text
owow --project PATH [--output-format json|text] remote-plan validate-transfer-inventory --inventory FILE
```

`--output-format` ne change que stdout.
L'extra optionnel `.[remote-preflight]` fournit `jsonschema`; le noyau n'ajoute
aucune dépendance obligatoire. La commande lit le fichier d'inventaire borné
à 1 MiB, après vérification de sa taille par `fstat`, mais n'ouvre, ne vérifie
et ne hache aucun chemin local ou distant déclaré dans ses entrées. Elle ne
modifie aucun fichier, ne calcule aucun devis réel et ne contacte ni le
fournisseur ni une instance.

Le fichier JSON est borné à 1 MiB; le parser borne aussi la profondeur à 32,
le graphe à 100 000 nœuds, chaque chaîne à 16 KiB UTF-8 et chaque objet à 128
propriétés; le texte UTF-8 cumulé est limité à 1 MiB et chaque tableau à 4 096
éléments. Les nombres sont bornés en longueur lexicale (64 chiffres/exposant)
et les entiers doivent tenir dans 64 bits. Ce budget textuel borne le parsing;
il ne représente pas un budget financier ni une readiness budgétaire. Le JSON
Schema local contrôle les clés/types/ranges déclarés et les limites par
collection/champ, y compris les
candidats permis par direction et type d'instance; le handler ajoute les
bornes de parsing/profondeur/nœuds, les limites de nombres, l'unicité des
identifiants et vérifie que chaque `chosen_method` non nul appartient à
`candidate_methods`. Le rapport stdout distingue `schema_valid`
(`true`, `false` ou `null` si la lecture, les caps ou le validateur empêchent
l'évaluation) et `inventory_valid` (vrai seulement si le schéma, les
identifiants uniques et l'appartenance de chaque méthode choisie passent) de
`budget_readiness=not_evaluated` et `remote_verification=not_evaluated`;
`launch_authorized` reste toujours `false`. Le code `0` n'est retourné que si
`inventory_valid=true`; le code `2` couvre `inventory_valid=false`, une erreur
de lecture/JSON/structure ou un validateur absent/invalide. Une fiche valide
n'est donc ni un budget vérifié, ni une vérification distante, ni une
autorisation de lancement. Les rapports d'échec restent génériques et
n'exposent ni contenu brut ni chemin fourni; `chosen_method_not_candidate`
signale une méthode non nulle absente de ses candidates.
Les conseils `<1 GB` pour `scp` via proxy et `large ingress` pour SSH direct
restent des recommandations opérateur : cette commande ne vérifie ni seuils de
taille, ni optimalité, ni compatibilité/disponibilité de l'offre, ni coûts.

En version 1.1.0, une ligne représente un seul triplet
`(stage_id, artifact_id, direction)` et couvre tous ses essais. `payload_bytes`
décrit le contenu utile; `wire_bytes_estimated` et `wire_bytes_observed`
décrivent séparément le total d'octets réseau, y compris les tentatives
partielles, retries et reprises. Les compteurs de retries/reprises expliquent
le nombre d'essais; ils ne créent pas de lignes supplémentaires et ne
s'ajoutent pas aux totaux wire. Une taille inconnue reste `null`.

Le rapport marque la provenance de l'interprétation avec
`byte_totals_basis=declared_v1_1` ou `legacy_unqualified_v1_0`. Il expose
`ingress_payload_bytes`, `ingress_wire_bytes_estimated`,
`ingress_wire_bytes_observed` et leurs équivalents `egress_*`. Une somme n'est
connue que si la direction contient au moins une ligne et si chaque valeur de
cette mesure est connue; sinon elle est `null`. Les sommes sont des additions
exactes de déclarations, bornées à l'entier signé 64 bits; un total connu hors
borne échoue fermé. Elles
ne prouvent ni le volume réellement facturé, ni une mesure réseau, ni la
complétude de l'inventaire. La version 1.0.0 reste prise en charge sans
réinterprétation : son `byte_count` est legacy et non qualifié, donc il ne sert
ni de payload, ni d'octets wire, ni à une somme 1.1.0. Dans le plan distant,
`model_download_bytes` est déjà un sous-total inclus dans `ingress_bytes` : ne
le compte pas une seconde fois au rapprochement avec les sommes ingress de
l'inventaire.

`remote-plan reconcile-transfer-inventory --inventory FILE --plan FILE`
compare localement les déclarations de l'inventaire soumis avec les volumes
du plan. La forme exacte des deux fichiers est validée par les schémas locaux
correspondant à leurs versions; une lecture, une limite ou une validation de
schéma impossible échoue fermé avec un rapport générique. Cette commande ne
remplace pas `validate-transfer-inventory` : elle ajoute des comparaisons au
plan sans modifier le validateur structurel existant.

```text
owow --project PATH [--output-format json|text] remote-plan reconcile-transfer-inventory --inventory FILE --plan FILE
```

`--output-format` ne change que la présentation; les noms et valeurs de
statut restent identiques en JSON et en texte.

Le plan est limité à 8 MiB, profondeur 32, 100 000 nœuds et 8 MiB de texte
UTF-8 cumulé. Le fichier d'inventaire conserve les caps J176 : 1 MiB, profondeur
32, 100 000 nœuds et 1 MiB de texte cumulé, avec ses autres limites par
chaîne, objet et tableau.

Le rapport JSON et le texte exposent les mêmes statuts filtrés :
`inventory_schema_valid`, `plan_schema_valid`, `plan_id_status`,
`provider_offer_quote_status`, `cost_plan_provider_quote_status`,
`ingress_volume_status`, `egress_volume_status`,
`transfer_item_quote_bindings` en v1.1,
`provider_id_binding_status` et `offer_id_binding_status` en v1.1,
`plan_hard_cap_vs_inventory_cap_status`,
`storage_rate_binding_status`, `storage_allocation_binding_status`,
`storage_gb_hours_binding_status`, `storage_estimated_cost_binding_status`
en v1.1, `provider_offer_compute_rate_binding_status` en v1.1,
`reconciliation_scope=submitted_rows_only`,
`budget_readiness=not_evaluated`, `launch_authorized=false` et un
`validation_code` générique. `status=validated` ou `blocked` décrit l'issue de
la validation locale : `validated` signifie seulement que les deux entrées ont
été lues/validées et qu'un rapport a été produit; le code de sortie est `0`.
`blocked` signale un échec d'entrée, schéma, limites ou calcul et retourne le
code `2`. Le code `0` ne signifie ni concordance des IDs/quotes, ni volume
`covered`, ni readiness ou autorisation. Un mismatch reste un statut de champ,
pas une erreur globale. Les mismatches des liens plan/snapshot empêchent les
deux directions d'être évaluées; un binding de ligne mismatch ne bloque que
les totaux de cette direction.
L'identifiant de plan est comparé à celui du plan; le quote ID de l'inventaire
(`selected_offer_snapshot.quote_id`) est comparé séparément à
`provider_offer.quote_id` et `cost_plan.provider_quote_id`. Les statuts de
liaison valent `matched`, `mismatch` ou `not_evaluated`. Un écart entre des
valeurs présentes est un mismatch; une valeur explicitement nulle ou
impossible à évaluer après validation du schéma reste `not_evaluated`, jamais
zéro ni mismatch implicite. Les valeurs
d'ID et les chemins bruts ne sont pas recopiés dans le rapport filtré.

En v1.1 seulement, `transfer_item_quote_bindings` expose pour chaque ligne
soumise son `item_index` (1-based), sa `direction` et
`offer_quote_binding_status`. Ce dernier compare `offer_quote_id` de la ligne à
`selected_offer_snapshot.quote_id`, sans révéler ces identifiants. Deux quotes
présentes et égales donnent `matched`; deux quotes présentes et différentes
donnent `mismatch`. Une quote explicitement `null` donne `not_evaluated`.
L'omission d'une propriété requise ou un type invalide bloque l'inventaire au
niveau du schéma avant tout statut par ligne. La v1.0 conserve strictement la
forme historique du rapport et n'ajoute pas cette collection.
Cette liste décrit le lien ligne/snapshot indépendamment des liaisons
globales au plan. Si une liaison globale ne correspond pas, les statuts par
ligne restent rapportés, mais les deux directions restent `not_evaluated`.

Pour une fiche 1.1, le contrôle ingress additionne une seule fois les
`wire_bytes_estimated` ingress déclarés des lignes soumises et
`cost_plan.volumes.model_download_bytes`, puis compare ce total à
`cost_plan.volumes.ingress_tb × 10^12`. Le contrôle egress compare les
`wire_bytes_estimated` egress déclarés à
`cost_plan.volumes.egress_tb × 10^12`. Le sous-total des modèles complète les
lignes de transferts soumises; il est déjà inclus dans le volume ingress du
plan et ne doit jamais être ajouté une seconde fois à ce volume. Les
comparaisons utilisent une arithmétique décimale exacte, sans flottant
binaire : `covered` signifie que la déclaration ne dépasse pas le volume
déclaré, `not_covered` qu'elle le dépasse, et `not_evaluated` qu'un champ
nécessaire est manquant, nul ou indisponible. Ces contrôles de volume sont
`not_evaluated` tant que les cinq liaisons globales
`plan_id_status`, `provider_offer_quote_status`,
`cost_plan_provider_quote_status`, `provider_id_binding_status` et
`offer_id_binding_status` ne sont pas toutes `matched`, et que toutes les
lignes soumises de la direction ont leur binding de quote `matched`. Une
ligne non liée bloque seulement la direction où elle apparaît; les statuts de
volume et le delta de l'autre direction restent évaluables si ses conditions
sont réunies. Une direction sans lignes
reste `not_evaluated`, même si le plan déclare des octets de modèle. Une
comparaison de volume seule ne doit pas être attribuée à un autre plan ou
devis. Pour la version 1.0, `byte_count` reste non qualifié; aucun contrôle de
volume n'en est déduit et les deux statuts de volume restent
`not_evaluated`. Le validateur ne peut pas démontrer que les octets de modèle
ne sont pas aussi déclarés dans les lignes soumises; il rapporte seulement
l'addition définie par le contrat, sans preuve de non-recouvrement.

#### Comparer les octets wire observés et estimés (J179)

Pour une fiche `schema_version=1.1.0`, le rapport ajoute les champs
`ingress_wire_bytes_delta`, `ingress_wire_bytes_delta_status`,
`egress_wire_bytes_delta` et `egress_wire_bytes_delta_status`. Dans chaque
direction, le delta signé exact en octets est la somme déclarée
`wire_bytes_observed` moins la somme `wire_bytes_estimated` des lignes
soumises, calculée comme entier signé dans la borne
`[-INT64_MAX, INT64_MAX]`, sans flottant ni arrondi. Le delta porte sur des
totaux wire observés/estimés distincts du contrôle de volume, mais partage son
gate de liaisons globales et par ligne; il ne change pas les statuts de volume
ni la couverture du plan.

Les deltas sont calculés uniquement en v1.1 et si les cinq liaisons globales
`plan_id_status`, `provider_offer_quote_status`,
`cost_plan_provider_quote_status`, `provider_id_binding_status` et
`offer_id_binding_status` valent toutes `matched`. Pour chaque
direction, il faut au moins une ligne soumise, un binding de quote `matched`
pour chaque ligne de cette direction et des valeurs `observed` et `estimated`
présentes pour chaque ligne. Sinon le delta est `null` et le
statut `not_evaluated`; `null` signifie inconnu/incomplet et n'est jamais
converti en zéro. En v1.0, `byte_count` reste non qualifié et n'alimente aucun
delta.

Pour un delta évalué, `observed_above_estimate` indique une différence
positive, `matched` une différence nulle et `observed_below_estimate` une
différence négative; `not_evaluated` couvre les cas précédents. `matched`
qualifie ici l'égalité des deux totaux déclarés. `wire_bytes_observed` est une
valeur locale déclarée par l'utilisateur, pas une télémétrie OWOW ou
fournisseur. Le résultat reste limité à `submitted_rows_only`; il n'établit
ni trafic réseau réel, exhaustivité, prix, readiness ou facture.

Les champs numériques du plan respectent aussi les limites de `costing` : le
coefficient décimal comporte au plus 256 chiffres, avec `abs(exponent) <= 1000`
et `abs(adjusted) <= 1000`. Un dépassement renvoie `status=blocked`, le code
générique `numeric_out_of_bounds` et le code de sortie `2`; aucune valeur
numérique brute n'est exposée.

Le périmètre est celui des lignes effectivement soumises. Le résultat ne
prouve pas que l'inventaire est exhaustif, que des octets ont réellement été
transférés ou facturés, ni que l'offre ou ses tarifs sont valides. La commande
ne lit aucun chemin d'artefact, ne calcule aucun prix, ne mesure aucun débit et
ne vérifie aucune readiness financière. `budget_readiness` reste
`not_evaluated` et `launch_authorized` reste toujours `false`; cette
comparaison déclarative n'autorise aucun lancement.

Les codes des commandes voisines gardent un sens distinct : `guard-snapshot`
retourne `0` lorsque le snapshot est créé, même si `preflight_status=blocked`,
et `2` en cas d'erreur; `remote-plan budget-guard` utilise `0` pour
`continue`, `1` pour `checkpoint_and_destroy` ou `manual_intervention`, et `2`
pour une erreur. Consulte aussi le [runbook média distant](remote-media-workflow.md)
pour l'ordre des étapes et les limites financières.

### Vérifier les taux de l'offre déclarée (J184)

Dans la réconciliation locale, la sortie v1.1 ajoute
`provider_offer_ingress_rate_binding_status` et
`provider_offer_egress_rate_binding_status`. Ils comparent respectivement les
taux ingress/egress de `selected_offer_snapshot.rates_usd` à ceux de
`provider_offer.rates`. Le champ `transfer_item_rate_bindings` donne, pour
chaque ligne soumise, seulement son `item_index` (1-based), sa `direction` et
`applicable_rate_binding_status`; ce dernier compare
`applicable_rate_usd_per_tb` au taux snapshot correspondant à la direction.

Les statuts possibles sont `matched`, `mismatch` et `not_evaluated`. La
comparaison est exacte en `Decimal`/entiers, sans float, et zéro reste une
valeur valide. Une valeur requise explicitement `null` est
`not_evaluated`; une propriété requise omise ou mal typée entraîne
`schema_invalid` avant tout statut de binding. Les rapports filtrés texte et
JSON n'exposent ni taux bruts, ni IDs, ni chemins. Ces champs n'existent que
dans le rapport v1.1; la forme historique v1.0 est inchangée.

Un mismatch de taux reste un statut d'intégrité déclarative. Il ne change ni
les rapprochements de volume/delta J183 ni le statut global, et n'effectue
aucun calcul de prix, readiness ou autorisation; `launch_authorized=false`
demeure. Le plan de coût et `budget-guard` continuent de calculer depuis
`provider_offer.rates`. Ces comparaisons ne sont ni une facture ni une preuve
de taux ou d'offre disponibles en direct.

### Vérifier l'identité déclarée du fournisseur et de l'offre (J185)

Pour un inventaire `schema_version=1.1.0`, le rapport filtré ajoute
`provider_id_binding_status` et `offer_id_binding_status`. Ils comparent
respectivement `selected_offer_snapshot.provider_id` à
`provider_offer.provider_id`, puis `selected_offer_snapshot.offer_id` à
`provider_offer.offer_id`. Chaque statut vaut `matched`, `mismatch` ou
`not_evaluated`; aucun identifiant brut n'est recopié dans les sorties texte
ou JSON. `provider_id` est requis et non-null dans le schéma v1.1; seul
`offer_id` est nullable et, s'il est explicitement `null`, son statut est
`not_evaluated`. Une propriété requise omise ou mal typée bloque l'entrée au
niveau du schéma avant le calcul des bindings.

Ces deux bindings rejoignent le gate global des volumes et deltas avec
`plan_id_status`, `provider_offer_quote_status` et
`cost_plan_provider_quote_status`, `provider_id_binding_status` et
`offer_id_binding_status`. Si l'un des cinq statuts n'est pas
`matched`, les volumes et deltas ingress et egress restent
`not_evaluated`/`null`. Les statuts J183 de quote par ligne et J184 de taux
restent néanmoins rapportés; les bindings de taux restent informatifs et
indépendants de ce gate, tandis que les quotes par ligne conservent leur
portée directionnelle. Un mismatch reste un statut de champ :
`status=validated` signifie seulement qu'un rapport a été produit, et
`launch_authorized=false` demeure.

J185 s'applique uniquement au rapport v1.1. La forme historique du rapport
v1.0 reste strictement inchangée. Ces comparaisons portent sur des déclarations
locales; elles ne consultent pas le fournisseur et ne valident ni la fraîcheur
ou la disponibilité de l'offre, ni un prix, une readiness ou une autorisation.

### Comparer les vitesses déclarées au plan (J186)

Pour un inventaire v1.1, le rapport de `reconcile-transfer-inventory` ajoute
`selected_host_ingress_speed_binding_status` et
`selected_host_egress_speed_binding_status`. Ces champs comparent
`selected_offer_snapshot.declared_speed_mbps.ingress` à
`resources.selected_host.ingress_mbps`, et
`selected_offer_snapshot.declared_speed_mbps.egress` à
`resources.selected_host.egress_mbps`. Les comparaisons sont exactes en
`Decimal`/entiers, sans flottant, et le rapport filtré ne contient que les
statuts `matched`, `mismatch` ou `not_evaluated`, jamais les valeurs
numériques. Une valeur explicitement `null` donne `not_evaluated`; une
propriété obligatoire absente ou mal typée bloque l'entrée au niveau du
schéma avant les bindings.

Ces statuts de cohérence déclarative ne bloquent ni ne modifient les volumes
ou deltas J183/J185, les estimations de durée J180–J182, les prix, la
readiness ou l'autorisation (`launch_authorized=false`). Ils ne consultent pas
une offre live et ne prouvent pas le débit réellement atteint ni une
performance garantie. Ils s'ajoutent uniquement au rapport v1.1; la forme
historique v1.0 reste inchangée.

### Comparer les dates du snapshot et du plan (J187)

Pour un inventaire v1.1, le rapport de `reconcile-transfer-inventory` ajoute
`quote_quoted_at_binding_status`, `quote_revalidated_at_binding_status` et
`quote_valid_until_binding_status`. Ils relient respectivement
`selected_offer_snapshot.quoted_at_utc` à `provider_offer.quoted_at`,
`selected_offer_snapshot.revalidated_at_utc` à
`provider_offer.revalidated_at`, et `selected_offer_snapshot.valid_until_utc`
à `provider_offer.valid_until`. Chaque paire est interprétée comme un instant
avec fuseau et normalisée en UTC; deux formats ou offsets valides qui
représentent le même instant sont `matched`.

Les statuts n'exposent aucune date et ne prennent que `matched`, `mismatch` ou
`not_evaluated`. Une valeur explicitement `null`, ou une chaîne non interprétée
comme timestamp après validation du schéma, donne `not_evaluated`. RFC3339
`-00:00` signifie que l'heure UTC est connue, mais que le décalage local ne
l'est pas; l'instant est normalisé à UTC+00:00 et peut correspondre à la même
heure notée `Z` ou `+00:00`. Voir [RFC 9557 §2.2](https://www.rfc-editor.org/rfc/rfc9557.html).
Une propriété requise omise ou d'un type invalide bloque l'entrée avant les
bindings. Ces statuts sont informatifs : ils ne modifient pas les volumes,
deltas, estimations, coûts, readiness ou autorisation. Ils ne vérifient ni la
fraîcheur ni la validité présente du devis et ne consultent pas le fournisseur.
La forme historique du rapport v1.0 reste inchangée; les nouveaux champs
existent uniquement en v1.1.

### Comparer le plafond du plan au plafond cumulatif (J188)

Pour un inventaire v1.1, le rapport de `reconcile-transfer-inventory` ajoute
`plan_hard_cap_vs_inventory_cap_status`. Il compare exactement
`cost_plan.hard_cap_usd` du plan à `cumulative_hard_cap_usd` de l'inventaire :
`within_cap` si le plafond du plan est inférieur ou égal au plafond de
l'inventaire, `exceeds_cap` s'il lui est supérieur, et `not_evaluated` si le
plafond du plan est explicitement `null` ou indisponible après validation du
schéma. Une propriété requise absente ou d'un type invalide bloque l'entrée
comme `schema_invalid` avant le calcul du statut. Le rapport filtré n'expose
aucun montant.

Ce statut informatif ne calcule ni coût, ni dépense cumulée, readiness ou
autorisation; il ne gate pas les volumes ou deltas. `within_cap` ne prouve pas
que le budget réel est suffisant, que le devis est encore valide, ni que
l'offre est disponible en direct. Le rapport v1.0 conserve strictement sa
forme historique; le nouveau statut n'est présent qu'en v1.1.

### Rapprocher les déclarations de stockage (J189)

Pour un inventaire v1.1, le rapport de `reconcile-transfer-inventory` ajoute
`storage_rate_binding_status` pour comparer
`selected_offer_snapshot.rates_usd.storage_usd_per_gb_hour` à
`provider_offer.rates.storage_usd_per_gb_hour`;
`storage_allocation_binding_status` pour comparer
`storage_window.allocation_gb` à `cost_plan.storage.allocation_gb`;
`storage_gb_hours_binding_status` pour comparer
`storage_window.estimated_gb_hours` à `cost_plan.storage.gb_hours`; et
`storage_estimated_cost_binding_status` pour comparer
`storage_window.estimated_storage_usd` à
`cost_plan.line_items_usd.storage`. Chaque paire est évaluée par égalité
exacte `Decimal`/entiers : les statuts sont `matched`, `mismatch` ou
`not_evaluated`. Une valeur explicitement `null` ou non évaluable après le
schéma donne `not_evaluated`; propriété requise omise ou type invalide rend
l'entrée `schema_invalid` avant les statuts. Le rapport filtré n'expose aucun
taux ou montant brut.

Ces statuts sont informatifs : ils ne calculent ni coût, facture, dépense
cumulée, readiness ou autorisation et n'ajoutent aucune condition aux gates de
volume/delta. Les timestamps de revalidation J187 ne sont pas assimilés à des
estimations de stockage et ne les remplacent pas. Il n'y a pas de vérification
d'offre live; les statuts ne prouvent ni allocation facturée ni suffisance du
budget. La forme historique du rapport v1.0 reste inchangée; les nouveaux
champs n'apparaissent qu'en v1.1.

### Rapprocher le tarif compute déclaré (J190)

Pour un inventaire v1.1, `reconcile-transfer-inventory` ajoute
`provider_offer_compute_rate_binding_status`, qui compare
`selected_offer_snapshot.rates_usd.compute_instance_usd_per_hour` à
`provider_offer.rates.compute_instance_usd_per_hour`. L'égalité est exacte en
`Decimal`/entiers; les seules valeurs émises sont `matched`, `mismatch` et
`not_evaluated`. Une valeur explicitement `null` ou non évaluable après
validation du schéma donne `not_evaluated`; une propriété requise absente ou
d'un type invalide bloque l'entrée (`schema_invalid`). Aucun tarif brut n'est
recopié.

Ce statut reste informatif : il ne modifie ni la ligne compute, ni les totaux
ou le budget, et ne participe pas aux gates de volume/delta ou d'autorisation.
Il ne consulte pas l'offre live et ne prouve pas la dépense facturée. Le
rapport v1.0 garde exactement sa forme historique; ce champ est v1.1-only.

## Estimer la durée des transferts déclarés (J180/J181/J182)

`remote-plan estimate-transfer-times --inventory FILE` lit localement
l'inventaire de transferts et produit une estimation par ligne. Par défaut,
l'inventaire reste inchangé. La commande ne contacte ni fournisseur ni
instance, et n'ouvre aucun chemin déclaré dans les lignes. `--report FILE` et
`--output-inventory FILE` sont mutuellement exclusifs : le premier conserve le
mode rapport seul; le second demande une nouvelle copie JSON complète de
l'inventaire v1.1. Une destination existante n'est jamais remplacée.

```text
owow --project PATH [--output-format json|text] remote-plan estimate-transfer-times --inventory FILE [--report FILE | --output-inventory FILE]
```

En mode rapport seul, `--report FILE` est facultatif et son fichier est créé
sans écrasement. En mode `--output-inventory FILE`, seule la version
`schema_version=1.1.0` est admise : la destination reçoit une copie JSON
complète, dont seuls `transfer_items[*].estimate.ideal_seconds` et
`transfer_items[*].estimate.estimated_seconds_with_margin` sont recalculés.
Tous les autres champs et valeurs, y compris `margin_percent`, ainsi que
l'ordre des propriétés et des tableaux, dont les lignes de transfert, sont
préservés. La sérialisation peut normaliser l'espacement JSON. Si
`wire_bytes_estimated` ou le débit déclaré vaut explicitement `null`, les deux
champs dérivés copiés sont `null`; si `margin_percent` vaut `null`, seul
`estimated_seconds_with_margin` est `null` et l'idéal reste calculable quand
ses entrées sont présentes. Le rapport associe à ces valeurs le statut
`not_evaluated`. Les valeurs source de `ideal_seconds` et
`estimated_seconds_with_margin` sont des dérivés périmés possibles, pas des
entrées du calcul : J181 les recalcule et les remplace même si elles sont
elles-mêmes `null`. L'inventaire source reste immuable.
Le schéma v1.1 garde sa forme `number|null` pour ces champs et peut donc
continuer à accepter des valeurs fractionnaires historiques; J181 ne matérialise
que des plafonds en secondes entières, dans la borne du schéma de
`1_000_000_000`, sans changement de schéma ni nouvelle version.

En v1.1, le schéma exige la présence de `wire_bytes_estimated`,
`declared_direction_speed_mbps`, de l'objet `estimate` et de tous ses membres
requis. Une propriété requise omise rend le schéma invalide
(`status=blocked`, `validation_code=schema_invalid`) et aucune copie
d'inventaire enrichie n'est publiée. Les valeurs d'entrée explicitement
`null` sont admissibles et rendent non évaluables les durées qu'elles
empêchent de calculer; le statut de chaque durée est `not_evaluated`.

La version 1.0 reste en mode rapport seul. Si `--output-inventory` est
demandé, la commande le refuse : `byte_count` demeure non qualifié et ne sert
jamais au calcul ni à la copie de valeurs dérivées. La publication de la copie
v1.1 intervient seulement après validation complète de l'inventaire, calculs
bien bornés et sérialisation complète. Une erreur de schéma, un dépassement ou
une destination de copie déjà présente ne crée ni ne remplace aucune copie
d'inventaire. La validation/sérialisation précède la publication sans
écrasement. En mode rapport seul, la destination `--report FILE`, si demandée,
est écrite sans écrasement avant stdout. Un résultat bloqué est donc disponible
comme rapport J180 filtré sur stdout et dans le fichier si la destination est
libre. Si elle est déjà présente, la collision produit une erreur générique sur
stderr et interrompt le rapport avant stdout; le fichier existant reste intact.

Quand un rapport est produit, stdout conserve uniquement le rapport J180
filtré. Il identifie les transferts par index commençant à 1 et direction; il
n'expose ni ID, ni chemin. La copie d'inventaire, lorsqu'elle est demandée,
est écrite uniquement à sa destination et n'est jamais imprimée sur stdout.
Le choix du format `json` ou `text` ne change pas cette séparation.

Chaque ligne du rapport est repérée par son index commençant à 1 et sa
direction (`ingress` ou `egress`). Elle ne contient ni identifiant d'artefact,
ni identifiant de stage, ni chemin. Les valeurs de secondes sont des entiers
nullable accompagnés chacune d'un état `estimated` ou `not_evaluated`.

J182 ajoute, pour les lignes d'un inventaire v1.1 seulement, deux états de
cohérence internes au snapshot :
`offer_quote_binding_status` compare `offer_quote_id` de la ligne à
`selected_offer_snapshot.quote_id`, et `direction_speed_binding_status`
compare `declared_direction_speed_mbps` à
`selected_offer_snapshot.declared_speed_mbps[direction]`. Les états sont
`matched`, `mismatch` ou `not_evaluated`. Les IDs sont comparés sans être
recopiés dans le rapport; les vitesses numériques sont comparées exactement
avec les valeurs `Decimal`/entières bornées, sans conversion flottante. Si une
valeur requise est explicitement `null` ou si une comparaison n'est pas
évaluable après validation du schéma, l'état correspondant est
`not_evaluated`; deux valeurs présentes mais différentes donnent `mismatch`.
L'omission d'une propriété exigée par le schéma v1.1 bloque la validation
globale (`schema_invalid`) avant la production des états par ligne.

Une ligne ne reçoit des durées calculées que si ses deux états de binding sont
`matched`. Un `mismatch` ou `not_evaluated` garde ses deux secondes à `null` avec
`not_evaluated`, sans bloquer le rapport des autres lignes. En mode
`--output-inventory`, les deux anciens champs de durée de cette ligne sont
également effacés à `null`; aucune estimation périmée ne subsiste. Les états du
rapport filtré ne révèlent ni les IDs, ni les vitesses, ni les chemins. Par
exemple, un binding d'offre divergent peut apparaître comme suit :

```json
{
  "item_index": 1,
  "direction": "ingress",
  "offer_quote_binding_status": "mismatch",
  "direction_speed_binding_status": "matched",
  "ideal_seconds_ceiling": null,
  "ideal_seconds_status": "not_evaluated",
  "estimated_seconds_with_margin_ceiling": null,
  "estimated_seconds_with_margin_status": "not_evaluated"
}
```

Le statut global du rapport reste `validated` lorsqu'il a été produit; le
désaccord est propre à la ligne et ne vaut ni validation d'un devis courant ni
autorisation d'action. La sortie v1.0/report-only conserve exactement sa forme
historique : elle n'ajoute pas les nouveaux états de binding, ses durées restent
`null`/`not_evaluated` et `--output-inventory` reste réservé à v1.1.

Pour le format d'inventaire 1.1, le calcul utilise les octets
`wire_bytes_estimated` de la ligne et le débit déclaré correspondant à sa
direction dans `declared_direction_speed_mbps`. Il n'utilise jamais
`observed_speed_mbps` à la place du débit déclaré. En notant `bytes` le total
wire déclaré, `Mbps` le débit directionnel déclaré et `margin` le pourcentage
de marge déclaré, les secondes idéales et avec marge sont calculées par
arithmétique exacte :

```text
ideal_seconds = ceil(bytes * 8 / (Mbps * 1_000_000))
with_margin_seconds = ceil(bytes * 8 * (100 + margin) / (Mbps * 1_000_000 * 100))
```

La marge est appliquée au ratio idéal avant l'unique arrondi supérieur; elle
n'est pas ajoutée après avoir arrondi les secondes idéales. Une marge de 0 %
est valide. Une taille connue égale à zéro donne une durée de 0 seconde. Si
`wire_bytes_estimated` ou le débit déclaré vaut explicitement `null`, les deux
durées sont `null`/`not_evaluated`; si `margin_percent` vaut `null`, seule la
durée avec marge est `null`/`not_evaluated`, jamais zéro par défaut. Si une clé
exigée par le schéma v1.1 est omise, l'inventaire est bloqué comme
`schema_invalid` au lieu de traiter l'absence comme une valeur nulle. Pour
l'inventaire 1.0,
`byte_count` reste non qualifié; aucune durée n'en est déduite et les champs de
durée restent `null`/`not_evaluated`.

En v1.1, les secondes sont bornées par `1_000_000_000`, comme dans le schéma;
un résultat calculé au-delà donne `status=blocked` et
`validation_code=duration_out_of_bounds`,
sans exposer de valeur brute. Aucun inventaire enrichi n'est publié sur ce
blocage. Le rapport filtré reste disponible en mode rapport seul, avec les
règles de non-écrasement ci-dessus.
`status=validated` signifie uniquement qu'un rapport local a été produit. Les
bindings de J182 vérifient seulement la cohérence interne entre chaque ligne et
le snapshot sélectionné. Ils ne prouvent ni fraîcheur du snapshot, ni existence
ou compatibilité d'une offre en direct, ni débit réellement atteint, ni prix,
readiness ou durée garantie. `launch_authorized` reste toujours `false`; cette
estimation n'autorise aucun lancement et ne remplace aucun prévol.

### Archiver les fichiers locaux d'un stage distant

Après avoir placé localement les fichiers reçus d'un stage, `remote-plan
archive-stage` les copie dans l'archive déclarée par le plan. Cette commande
vérifie la structure et les références du plan et du stage, mais ne refait pas
le prévol de fraîcheur du devis et ne consulte aucun fournisseur. Un devis
expiré ne bloque donc pas une copie locale; cette commande ne permet pas de
lancer ou reprendre une instance. Elle n'écrit pas dans le dossier source reçu
ni dans le checkout du projet.

Depuis la racine du checkout `<workspace-root>/workspace/<projet>`, indique
explicitement la racine portable contenant `workspace/`, le dossier local reçu
et une limite positive en octets pour l'ensemble des sorties et checkpoints :

```sh
python -m owow --project . remote-plan archive-stage \
  --plan PLAN.json \
  --stage-id STAGE_ID \
  --source-dir ./stage-received \
  --inventory ./stage-inventory.json \
  --workspace-root ../.. \
  --max-total-bytes 10737418240
```

L'inventaire JSON versionné est strict : il nomme le `plan_id` et le
`stage_id`, puis donne exactement chaque `artifact_id` de
`stages[].output_artifact_ids` et chaque `checkpoint_id` du stage, chacun avec
un `source_path` relatif au dossier source. Les artefacts de sortie doivent
pointer vers un fichier régulier; une source de checkpoint peut être un fichier
régulier ou un dossier. Les tableaux `artifacts` et `checkpoints` ne définissent
aucune destination. Les artefacts vont à leurs `local_path` du plan. Un fichier
de checkpoint va sous son `local_path` au nom déterministe
`checkpoint-<sha256(checkpoint_id)>.bin`; un dossier de checkpoint est copié
récursivement en conservant le chemin relatif des fichiers réguliers. Les
destinations restent confinées dans `stage.archive_directory`, qui est déjà le
chemin canonique complet du plan, par exemple `workspace/media/02_analysis`
depuis `<workspace-root>`, soit `../media/02_analysis` depuis le CWD checkout.
Ne préfixe pas une seconde fois `workspace/media/`.
Un dossier de checkpoint vide, y compris un sous-dossier vide, est refusé.

Les chemins absolus, traversants, symboliques, spéciaux ou ambigus sont
refusés, ainsi que toute collision entre un chemin source et une destination.
Le plafond positif `--max-total-bytes` est vérifié sur le total avant la copie;
l'opération
précompte aussi les entrées régulières des dossiers de checkpoint. Chaque
fichier est ensuite copié localement avec vérification de sa taille et de son
SHA-256. Chaque publication est atomique et sans écrasement.
Une cible déjà présente ne peut être réutilisée que si ses octets vérifiés
correspondent exactement; ce cas permet de relancer une même importation. Une
cible différente bloque l'opération. Une collision entre cible d'artefact et
cible de checkpoint n'est admise que si le chemin relatif source est aussi
identique; les références sont alors fusionnées dans le manifeste.

Le manifeste partagé est `workspace/media/<archive.manifest_file>` relatif à
la racine portable. Il comporte une entrée par stage. Il n'est créé que lorsque
toutes les sorties et tous les checkpoints de l'import ont été vérifiés. Si le
fichier existe déjà, il doit être un manifeste d'import valide du même plan;
sinon l'opération bloque. Une entrée de stage valide peut être mise à jour
atomiquement et idempotemment. En cas d'échec partiel, seuls les temporaires et
fichiers créés par l'appel peuvent être retirés; les copies déjà vérifiées sont
gardées pour une reprise.

L'entrée de stage du manifeste conserve les 22 champs exigés par
`archive.manifest_fields`, dont paramètres/prompts, types/formats, références de
checkpoint, composants avec versions/licences, snapshot de devis et preuves de
copie. `created_at` est l'heure d'écriture de l'entrée locale, pas la fin du
calcul. Les paramètres et prompts sont enregistrés tels qu'ils figurent dans le
plan : n'y mets jamais de secrets. `logs` ne contient que les artefacts de sortie
explicitement déclarés avec `kind` exactement `log` ou `log_file`; ajoute les
autres logs comme artefacts ou dans un checkpoint.

La commande conserve le verrou interne caché
`workspace/media/.owow-archive.lock` en mode privé; ne le supprime pas pendant
un import. Une revalidation du seul devis peut garder le même `plan_id` et le
même manifeste : le fingerprint n'inclut pas le devis ni le plan de coûts
(`provider_offer`/`cost_plan`) et une relance identique conserve le snapshot de
devis archivé. Le fingerprint couvre les données du stage, notamment
`execution.provider_id`, et les artefacts/composants référencés. Toute
modification de ces données (par exemple prompts, paramètres, composants ou
sorties) exige une nouvelle révision avec un `plan_id`, un `manifest_file` et
des chemins d'archive versionnés distincts; les anciennes copies ne sont jamais
écrasées. Une nouvelle étape de correction utilise un `stage_id` propre.

Si l'appel atomique au manifeste ne peut pas être confirmé, le rapport porte
`status=indeterminate`, sans hash confirmé, et la commande retourne le code `2`.
Vérifie alors le manifeste et relance la commande seulement si le stage n'y est
pas enregistré; ne traite pas ce statut comme un succès.

Ces garanties sont documentées et relues statiquement pour J129; aucune
invocation de la commande ni validation comportementale n'a été effectuée.
Les tests et l'exécution restent `DEFERRED_USER`.

Le format de l'objet racine du manifeste est publié en JSON Schema 2020-12 à
`src/owow/schemas/remote-media-archive-manifest.schema.json`, version de
manifeste `1.0.0` distincte de `plan_schema_version`. Il décrit strictement les
clés du manifeste et les champs imbriqués des stages, fichiers, artefacts,
checkpoints, logs, composants, prompts/paramètres et snapshots de devis.

Depuis J158, `remote-plan archive-stage` appelle aussi
`owow.remote_media.schema_validation.validate_local_schema_instance("remote-media-archive-manifest.schema.json", instance)`
pour le manifeste d'archive : il valide le manifeste préexistant avant tout
retour idempotent, le manifeste fusionné avant sa publication atomique et le
manifeste relu après une collision avant de décider s'il peut retourner
idempotemment. La commande requiert l'extra optionnel `.[remote-preflight]`, qui
fournit `jsonschema`; le noyau n'ajoute ni dépendance obligatoire ni commande
CLI séparée de validation du manifeste. Un manifeste invalide ou un validateur
indisponible échoue fermé avec une erreur d'archive générique. Cette validation
de forme complète les contrôles métier et filesystem de `archive.py` — elle ne
les remplace pas — notamment pour les références croisées, les IDs, les cibles,
tailles, hashes et empreintes liés au plan et aux copies.

Le manifeste n'est pas signé; un `copy_verified=true` ou un SHA-256 inscrit
n'est pas une attestation d'origine ni une preuve d'authenticité. Readiness
demeure **NON ÉVALUÉE**, gate fermé et validation comportementale
**`DEFERRED_USER`**.

Les plans multimédias `schema_version=1.1.0` et `1.2.0` restent lisibles, mais
`remote-plan preflight` retourne le code actionnable `1` avec
`deliverable_criteria_migration_required` tant que le plan n'a pas été migré en
1.3.0. Ce n'est pas une erreur de lecture JSON/schema : une conversion manuelle
ajoute un identifiant à chaque critère et ses liens `satisfies_criterion_ids`
aux artefacts livrables. En 1.3.0, les liens absents ou ambigus bloquent aussi
le check `deliverables`; le guide média décrit les blockers précis.

En 1.3.0, la `description` de chaque critère doit contenir au moins un caractère
non blanc. Une description vide ou composée uniquement d'espaces échoue à la
validation du schéma et donne le code d'entrée `2`; elle n'est pas transformée
et aucun blocker sémantique supplémentaire n'est créé. Les espaces présents au
début ou à la fin d'un texte valide sont conservés. Une liste
`deliverable_acceptance_criteria` vide reste valide selon le schéma et déclenche
le blocker existant `deliverable_criteria_missing` (code `1`). La forme texte
historique 1.1.0/1.2.0 reste lisible et conserve son blocker de migration.

Le `job_brief` est obligatoire et non vide dans toutes les versions; une chaîne
vide est déjà refusée par la contrainte globale `minLength`. En `1.3.0`, il doit
également contenir au moins un caractère non blanc : une valeur composée
uniquement d'espaces est rejetée par le schéma avec le code `2`, sans blocker
sémantique supplémentaire. Le texte valide est conservé sans trim ni
normalisation. Les plans `1.1.0` et `1.2.0` gardent leur validation historique;
le template `1.3.0` contient déjà un brief valide.

Dans les artefacts d'un plan `1.3.0`, `role`, `kind`, `media_type` et `format`
sont chacun requis et doivent contenir un caractère non blanc. Les chaînes vides
sont déjà refusées par `minLength`; une valeur uniquement blanche échoue à la
validation du schéma avec le code d'entrée `2`, sans blocker ni check ID ajouté.
Le contrôle conserve des chaînes ouvertes : les rôles, types média et formats
personnalisés restent possibles, et aucune valeur n'est rognée ou normalisée.
Les plans `1.1.0`/`1.2.0` gardent leur validation historique. `artifacts: []`
reste permis dans un draft selon le schéma, sans lever les contrôles métier du
prévol.

En `schema_version=1.3.0`, les descriptions de `local_preparation` et les
raisons de `stages[].checkpoints[]` doivent elles aussi contenir un caractère
non blanc (`pattern: "\\S"`). Le texte de chaque `stages[].prompts[].text`
doit être non vide (`minLength: 1`) et non blanc. Une chaîne vide de prompt ou
une valeur uniquement blanche dans l'un de ces champs échoue à la validation du
schéma et retourne le code `2`; aucun blocker ni check ID sémantique n'est
ajouté. Les chaînes sont conservées sans trim ni normalisation, y compris leurs
espaces périphériques lorsqu'elles contiennent aussi du texte. Les listes
`local_preparation`, `checkpoints` et `prompts` peuvent rester vides selon le
schéma; les règles sémantiques préexistantes sur la préparation locale et les
checkpoints restent distinctes. Les contraintes ajoutées ne s'appliquent pas
aux plans `1.1.0` et `1.2.0`.

Le contrôle `component_provenance` ne porte que sur les composants référencés
par des stages distants. Leur `name` doit être non blanc : le champ est requis
par le schéma, donc son absence est une erreur de schéma/code `2`; un nom formé
uniquement d'espaces passe la forme minimale puis déclenche le blocker existant
`component_provenance_incomplete` (code `1`). Les composants locaux ou non
référencés ne reçoivent pas cette règle; aucune nouvelle catégorie de blocker
ou de check n'est ajoutée. Les champs de provenance J68 et les contrôles de
téléchargement J67 restent distincts; voir le [runbook média distant](remote-media-workflow.md#provenance-des-composants-distants).

Le prévol conserve le check `stage_checkpoints` et le blocker actionnable
`checkpoint_path_collision` (code `1`). Il bloque deux checkpoints distincts
au même chemin exact, ainsi qu'un checkpoint qui partagerait son chemin avec un
artefact d'entrée ou de sortie. Les artefacts sans `local_path` sont ignorés.
La comparaison ne résout ni ne normalise les chemins et n'inspecte pas le
système de fichiers; un chemin de checkpoint qui est le dossier parent du
chemin d'un artefact reste permis. La sûreté et le confinement archive sont
contrôlés séparément.

## Cibles d'artefacts strictes

`preview` et `plan` lisent `--target-json` comme un objet `artifactTarget` du
schéma du manifeste. Le même contrat s'applique aux entrées
`desired_outputs` d'un manifeste et à la construction directe d'une cible :
`kind` est obligatoire, les seules autres clés admises sont `media_type`,
`format`, `role` et `required_capabilities`. Une clé inconnue, une valeur
`null` explicite ou un type JSON incorrect est une erreur d'entrée; la commande
ne remplace pas une cible invalide par une cible permissive.

Les limites sont celles du schéma : `kind` est une chaîne de 1 à 160
caractères; `media_type`, de 1 à 200; `format`, de 1 à 80; `role` est une
chaîne de 0 à 160 caractères. Les quatre champs restent libres de valeurs :
les formats et rôles inconnus sont acceptés s'ils respectent le type et les
limites, car la cible ne prouve pas qu'un plugin sait produire ce format ou ce
rôle. `required_capabilities`, lorsqu'il est fourni, est une liste de chaînes
non vides de 1 à 160 caractères, sans doublons. Son omission équivaut à une
liste vide; un `null`, une chaîne à la place de la liste, un membre de type
incorrect ou une capacité répétée est refusé.

## Limites des listes du manifeste

Le stockage applique aussi les plafonds `maxLength` du schéma à chaque chaîne
des listes du manifeste : les valeurs de `artifact_ids`, `checkpoint_ids` et
`transform_run_ids` peuvent compter au plus 200 caractères chacune. Les valeurs
de `required_capabilities` et `excluded_plugins` peuvent compter au plus 160
caractères chacune; la même limite de 160 s'applique aux valeurs de
`required_capabilities` dans chaque entrée `desired_outputs`. Ces limites
portent sur les chaînes, pas sur le nombre d'éléments de la liste. Les règles
existantes restent applicables : les éléments doivent être des chaînes non
vides et les listes concernées ne peuvent pas contenir de doublons.

Une chaîne au-delà de sa limite rend le manifeste invalide : le stockage la
rejette sans tronquer ni réécrire sa valeur. Les manifestes existants conformes
à ces plafonds restent valides. Cette validation suit le contrat `maxLength`
de JSON Schema Draft 2020-12
([documentation](https://python-jsonschema.readthedocs.io/en/stable/validate/)).
`jsonschema` sert ici de référence conceptuelle
([licence MIT](https://github.com/python-jsonschema/jsonschema/blob/main/COPYING));
il est aussi fourni comme dépendance optionnelle par l'extra
`.[remote-preflight]`, sans devenir une dépendance obligatoire du noyau.
OWOW ne copie pas son code.

Le parseur JSON partagé par `--target-json` et `--policy-json` rejette aussi
les clés répétées dans un objet et les constantes non standard `NaN`,
`Infinity` et `-Infinity`. L'erreur CLI reste concise et ne continue pas avec
des valeurs de remplacement. Cette validation stricte suit à titre de principe
le [mode strict de Pydantic](https://pydantic.dev/docs/validation/latest/concepts/strict_mode/)
([licence MIT](https://github.com/pydantic/pydantic/blob/main/LICENSE)); OWOW
n'en reprend aucun code et n'ajoute pas cette dépendance.

## Politique de ressources stricte

`preview` et `plan` peuvent recevoir une politique JSON avec `--policy-json`;
le même objet `resource_policy` peut être enregistré dans le manifeste. Les
deux chemins appliquent le contrat strict `resourcePolicy` du schéma de
manifeste. Les seuls champs admis sont `max_memory_mb` (entier JSON au moins
égal à 128), `max_cpu_threads` (entier JSON de 1 à 128), `allow_network` et
`allow_gpu` (booléens JSON), `max_external_cost_minor_units` (entier JSON
positif ou nul), `currency` (trois lettres ASCII majuscules) et
`route_priorities` (liste de 1 à 6 valeurs distinctes choisies dans les six
priorités documentées dans [Lire un plan de transformations](graph-planning.md)).
Sans `--policy-json`, le planificateur utilise la politique du manifeste; si
l'option est présente, son objet remplace cette politique. Ainsi, `{}` explicite
utilise les defaults du schéma au lieu d'hériter des valeurs du manifeste.
Au niveau de l'API Python, `ResourcePolicy.from_dict(None)` signifie qu'aucun
objet policy n'a été fourni et choisit les defaults; un manifeste qui omet
entièrement `resource_policy` a la même sémantique. En revanche,
`resource_policy: null` présent dans un manifeste et `--policy-json null` sont
invalides : l'option CLI exige un objet JSON. De même, un membre de policy
présent avec `null`, par exemple `currency: null`, est invalide; seul un membre
omis reçoit son défaut.
Les clés inconnues, les chaînes représentant des nombres, les booléens là où
un entier est requis, les nombres fractionnaires et les valeurs `null`
explicites sont rejetés. Aucun type n'est coercé; une politique invalide est
une erreur d'entrée et la planification ne continue pas avec des permissions
élargies.

L'omission d'un champ utilise sa valeur par défaut : mémoire maximale de
8192 MiB, réseau et GPU désactivés, plafond de coût externe nul, aucune limite
CPU ni devise supplémentaire, et ordre de routes historique si
`route_priorities` est omis. Les anciennes politiques et les anciens
manifestes sans ces champs restent valides. Une propriété présente avec
`null` ne signifie jamais « utiliser la valeur par défaut ».

Par exemple, ce JSON est valide et garde les accès réseau/GPU fermés :

```json
{
  "max_memory_mb": 16384,
  "allow_network": false,
  "allow_gpu": false,
  "max_external_cost_minor_units": 0
}
```

Cette politique stricte suit le principe illustré par le mode strict de
[Pydantic](https://pydantic.dev/docs/validation/latest/concepts/strict_mode/),
qui refuse les conversions implicites de types
([licence MIT](https://github.com/pydantic/pydantic/blob/main/LICENSE)). OWOW
n'en reprend aucun code et n'ajoute pas Pydantic comme dépendance.

`--project PATH` désigne le répertoire du projet. `init` est la commande de
première initialisation; les autres commandes attendent un registre SQLite et
un manifeste versionné. `init` accepte un nouveau chemin ou un dossier existant
sans état OWOW, et refuse sans remplacement un registre `.owow` ou un
`project-manifest.json` présent. Il ne crée pas d'artefact. Après l'initialisation,
`discover` liste les capacités déclarées sans charger de plugin. `preview` et
`plan` prennent les IDs des artefacts source et une cible JSON; `plan` écrit
également le plan demandé dans `--output`. `discover` ne propose pas de filtre
de format. Ces commandes restent distinctes : le résultat d'une inspection ou
d'un aperçu ne lance pas automatiquement l'action suivante.

Depuis la racine du checkout, avec `PYTHONPATH=src`, utilise
`python -m owow --project PATH init`. Après installation, utilise
`owow --project PATH init`. Les options `--project-id ID` et `--title TITLE`
peuvent suivre `init`. Par défaut, l'identifiant est un slug du basename du
chemin projet résolu; le titre dérive du basename normalisé, avec un titre de
secours `Nouveau projet OWOW`. Le guide [installation](installation.md) donne
les règles exactes de génération et de validation. Le rapport de réussite ne
contient que `manifest_name`, `project_id` effectif et `status=initialized`,
sans chemin complet ni titre libre. Le manifeste utilise une date UTC de création
avec `Z`, des listes d'artefacts et de cibles vides, `default_locked=true`,
`overwrite_mode=never` et déverrouillage explicite requis. Réseau et GPU sont
désactivés et le budget externe est nul. Le rapport n'affiche aucun chemin ou
contenu sensible. Les commandes restent non vérifiées et `DEFERRED_USER`.
Si le registre ou le manifeste existe, la commande retourne un échec fixe sans
modifier les fichiers :

```json
{"code":"ProjectAlreadyInitializedError","message":"Le projet contient déjà un registre ou un manifeste; aucun fichier n'a été modifié.","status":"error"}
```

Si une panne survient après la création du registre mais avant le manifeste,
OWOW ne supprime pas automatiquement l'état partiel. Préserve l'arborescence et
fais examiner/récupérer cet état prudemment avant une nouvelle tentative; ce
comportement reste `DEFERRED_USER`.

## Enregistrer un fichier déjà placé dans le projet

Place d'abord le fichier dans l'arborescence du projet, puis enregistre-le avec
un chemin relatif et un identifiant explicite :

```sh
# Depuis un checkout, après avoir défini PYTHONPATH=src
python -m owow --project ./mon-projet artifact add --path assets/source.dat --artifact-id source-1

# Après installation du paquet
owow --project ./mon-projet artifact add --path assets/source.dat --artifact-id source-1
```

`--path` désigne un fichier régulier existant à l'intérieur du projet. Les
chemins absolus, URI distantes, `.` ou `..` comme composants, séparateurs
backslash ou encodages ambigus, sorties du dossier projet, liens symboliques
(y compris les dossiers parents) et fichiers spéciaux sont
refusés. Le fichier doit être placé avant l'appel; la commande n'en copie,
déplace, modifie ni ne remplace jamais les octets.

Place la source dans un sous-dossier de données ordinaire, par exemple
`assets/` ou `sources/`. `.owow/**` et le `project-manifest.json` géré sont
réservés; leurs alias hardlink sont aussi refusés, notamment ceux de la base
SQLite et de ses fichiers WAL, SHM ou journal. Ces fichiers peuvent être
modifiés par le registre ou la mise à jour du manifeste : les enregistrer
comme source ferait pointer l'artefact vers des octets qui changent pendant
l'opération.

La vérification de stabilité compare le descripteur et le chemin pendant la
lecture. Elle ne constitue pas un verrou absolu contre un processus du même
compte qui modifie le fichier en parallèle, ni contre les systèmes de fichiers
dont les garanties no-follow diffèrent. Évite de modifier la source pendant
l'enregistrement et conserve une copie de sauvegarde si sa stabilité importe.

`--artifact-id` est requis. Sans options supplémentaires, les métadonnées
restent volontairement opaques : `kind=opaque_file`,
`media_type=application/octet-stream`, `format=binary`. Pour fournir des
métadonnées connues, ajoute explicitement les options :

```sh
python -m owow --project ./mon-projet artifact add --path assets/brief.txt --artifact-id brief-1 --kind text_document --media-type text/plain --format utf-8
```

`artifact-id` doit contenir 1 à 200 caractères ASCII, commencer par une lettre
ou un chiffre et utiliser uniquement lettres, chiffres, `.`, `_`, `:` et `-`.
`kind`, `media-type` et `format` doivent commencer par une lettre ou un chiffre
ASCII et n'utiliser que lettres, chiffres, `.`, `_`, `+`, `-`, avec au plus
une barre `/` séparant deux éléments de 1 à 100 caractères chacun; leurs
limites totales sont respectivement 160, 200 et 80 caractères. Les valeurs
libres, espaces et caractères Unicode ne sont pas acceptés par ces options.
Les erreurs n'affichent ni chemin ni valeur refusée.

Cette déclaration ne déclenche aucun décodage, analyse sémantique ou plugin;
elle ne prouve que les métadonnées déclarées. Le stockage calcule un SHA-256
et une taille par lecture bornée, vérifie la stabilité du fichier pendant la
lecture et enregistre la provenance `imported`. L'artefact a
`owner=human`, `locked=true` et `overwrite_policy=never`. Un conflit d'ID ou
d'URI échoue sans toucher au fichier existant.

Le rapport ne révèle pas le chemin local ni de métadonnée libre; il retourne
l'identifiant, les métadonnées autorisées, la taille, le SHA-256 et la
provenance d'import (`origin=imported`, `content_hash_algorithm=sha256`). Le
registre conserve aussi la provenance relative et l'horodatage d'import,
sans les exposer dans ce rapport. Ensuite, `discover` permet de retrouver l'artefact, puis
`preview` ou `plan` peut rechercher un chemin compatible. Sans contrat et
adaptateur déclarés, l'artefact reste opaque et aucun convertisseur n'est
inventé. Ces commandes restent non vérifiées et `DEFERRED_USER`.

## Copier une source locale externe dans le projet

Utilise `artifact import` lorsqu'un fichier source se trouve hors de la racine
du projet. Contrairement à `artifact add`, cette commande copie explicitement
les octets vers un nouveau fichier ordinaire dans le projet, puis l'enregistre
comme artefact humain immuable. La source d'origine reste en place. La commande
ne suit aucune URI distante et ne décode ni n'analyse le média.

`--source` peut être un chemin absolu ou un chemin relatif au répertoire courant
du processus. Depuis `workspace/uniw`, `../fichier.mp4` désigne un fichier dans
`workspace/`. `--copy-to` est toujours relatif à la racine du projet. Exemple
depuis la racine `workspace/` quand les sources s'y trouvent :

```sh
python -m owow --project ./uniw artifact import \
  --source ./artiste.mp4 --copy-to inputs/artiste.mp4 --artifact-id artiste-video \
  --kind video --media-type video/mp4 --format mp4
python -m owow --project ./uniw artifact import \
  --source ./musique.aac --copy-to inputs/musique.aac --artifact-id musique-originale \
  --kind audio --media-type audio/aac --format aac
```

Les liens symboliques dans le chemin source ou destination, les fichiers
spéciaux, URI distantes, destinations déjà présentes ou hors projet, chemins
ambigus, conflits d'identifiant et sources modifiées pendant la copie sont
refusés. Le contenu est copié en flux borné et contrôlé par SHA-256/taille.
Les contrôles et relectures sérialisent les écritures OWOW coopérantes, mais ne
verrouillent pas le système de fichiers contre un processus du même compte qui
modifierait ou remplacerait la source ou la destination hors du framework.
Évite toute mutation concurrente de ces fichiers pendant l'import.
Le fichier de destination est visible pendant la copie. Si le processus ou la
machine s'arrête brutalement, une copie partielle non enregistrée peut rester.
En cas d'échec détecté après création, OWOW ne retire que le fichier créé par
cette opération et dont l'identité correspond encore; les répertoires parents
créés peuvent rester vides. Si l'état de validation dans le registre est
incertain, le fichier créé est conservé par prudence. Avant toute nouvelle
tentative, vérifie `discover` et l'état du chemin de destination. OWOW ne
supprime jamais la source ni un fichier préexistant. La provenance détaillée
conserve l'URI source dans le registre du projet, mais le rapport opérateur ne
l'affiche pas. Il s'agit d'une copie supplémentaire locale : prévois l'espace
disque nécessaire. `artifact add` reste adapté aux fichiers déjà sous la racine
du projet et ne les copie pas.

1. **`discover`** lit les manifestes disponibles et présente les formats,
   capacités, opérations et dépendances déclarées. Il ne fait aucun import de
   plugin et n'installe rien.
2. **`preview`** ou **`plan`** calcule les chemins possibles, les entrées et
   sorties attendues, coûts déclarés, pertes, prérequis, consentements et
   limites. Il ne lance aucun handler. Un format sans opération correspondante
   reste opaque. Le champ facultatif `resource_policy.route_priorities` du
   manifeste ou de `--policy-json` choisit l'ordre lexicographique des
   critères; le détail des noms, valeurs par défaut et métriques est dans
   [Lire un plan de transformations](graph-planning.md).
3. **`plugin inspect`** montre l'identité et la version exactes du manifeste,
   son entrypoint, ses opérations, dépendances facultatives, capacités,
   ressources, accès externes et pertes. L'inspection ne charge pas son code.
   **`plugin scaffold`** écrit un squelette de plugin non exécutable et un
   manifeste à compléter. Il ne charge pas le squelette.
4. **`consent`** enregistre `approve` ou `deny` pour le digest d'approbation
   exact fourni dans `approval_requests` par une première commande `run` qui
   renvoie `status=awaiting_approval`. `preview` et `plan` ne calculent pas ces
   digests. Il s'agit du gate métier d'un plan, distinct du consentement plugin.
5. **`plugin activate`** exige `--consent-digest`, calculé comme
   `sha256_json({action: "activate_plugin", fingerprint_sha256})`. Le
   fingerprint couvre le manifeste, le chemin/hash de l'entrypoint, les
   chemins relatifs triés et hashes du package local, sa taille et le nombre
   de fichiers, ainsi que les versions réellement résolues des dépendances.
   L'inspection refuse les liens symboliques, packages namespace, racines
   ambiguës ou échappées de répertoire, plus de 2048 fichiers réguliers du
   package (`__pycache__` exclu), un fichier supérieur à 16 Mio ou plus de
   64 Mio au total. Un package/code/dépendance impossible à fingerprinter
   échoue fermé. Après l'import explicite, le fingerprint est
   vérifié de nouveau avant le binding du mapping exact
   `{operation_id: callable}`. Un changement exige un nouveau digest et
   consentement. Pour chaque invocation via `run`, passe le manifeste et son
   digest avec
   `--activate-manifest FILE --plugin-consent-digest SHA256`, en répétant la
   paire pour chaque plugin requis dans le même ordre; le consentement
   ne s'étend pas aux versions, manifestes, fichiers ou dépendances qui
   changent. Chaque commande `python -m owow` est un nouveau processus :
   l'import et le binding de `plugin activate` ne persistent pas et aucun
   consentement plugin n'est enregistré pour les prochaines commandes. Chaque
   `run` ou `resume` doit donc fournir explicitement les manifestes et digests
   des plugins requis dans sa propre invocation. Même un hit de cache exige
   leurs bindings actifs et ne contourne pas ce consentement.
   OWOW n'installe ni ne télécharge automatiquement les dépendances.
   La découverte,
   l'aperçu, la planification et l'inspection n'importent jamais de plugin.
6. **`run`** prend le fichier `--plan` revu et les digests d'approbation requis.
   Chaque activation/invocation externe exige aussi le manifeste et son digest.
   Une approbation métier ne passe pas outre la politique réseau/GPU, les
   limites d'entrées ou l'absence de handler actif. Les nouvelles sorties
   deviennent des artefacts séparés avec provenance; les fichiers humains
   restent verrouillés.
7. **`pause`** demande une pause coopérative au prochain point sûr entre
   étapes/checkpoints. Elle n'interrompt pas de force un handler Python en
   cours ou bloqué. Aucun arrêt au milieu d'un flux n'est promis sauf si le
   handler documente explicitement un checkpoint partiel et sa reprise.
8. **`resume`** est une commande distincte de `run`; elle reprend uniquement
   à partir du fichier `--plan` et d'un checkpoint validé, associé au plan et
   aux hashes d'entrées, paramètres, versions et sorties. Si le plan exige un
   plugin, passe aussi les paires répétées `--activate-manifest` et digest
   courant `--plugin-consent-digest`. Un run
   partiellement publié ou non déterministe peut rester bloqué; le runtime ne
   rejoue pas un handler non déterministe pour compléter un résultat ambigu.
9. **`export`** copie ou expose un artefact déjà enregistré, choisi par son
   identifiant, avec son empreinte et sa provenance. Un export ne transforme
   pas son format et ne remplace pas la source.
10. **`export-run`** copie ensemble les sorties vérifiées d'un run dans un
    nouveau dossier local. Un run correspond à une étape du plan; reprends son
    `run_id` depuis `steps` dans le rapport de `run` ou `resume`. La commande
    refuse un run absent, incomplet, en échec ou sans sortie, et accepte les
    statuts `succeeded` et `skipped_cache`.
11. **`remote-plan budget-guard`** évalue localement un snapshot de session
    distante avec le contrôleur J54. `--snapshot` désigne un fichier JSON local
    régulier, borné et strict; un chemin relatif est résolu depuis le répertoire
    courant. Le parseur rejette les clés dupliquées et les valeurs non finies,
    et conserve la précision décimale JSON. Elle valide le snapshot J54 et le
    rapport assaini contre leurs schémas Draft 2020-12 embarqués, avec
    références internes uniquement et sans resolver réseau. Cette validation
    nécessite l'extra optionnel déjà utilisé par `remote-plan preflight` :
    `python -m pip install '.[remote-preflight]'` depuis le checkout. Sans
    cet extra, ou si un schéma est absent/invalide, contient une référence
    externe, ou si le rapport ne respecte pas son schéma, la commande échoue
    génériquement avec le code `2`, sans rapport sur stdout ni fichier créé.
    Un JSON lisible mais invalide selon le schéma d'entrée devient
    `manual_intervention`/code `1`; son rapport doit encore passer le schéma de
    sortie avant publication. Une erreur de syntaxe ou de lecture JSON reste le
    code `2`. La commande ne contacte aucun
    réseau, endpoint, API ou fournisseur, ne charge pas de plugin, ne lit aucun
    média et n'effectue ni checkpoint, ni transfert, ni arrêt, ni destruction.
    Elle ne modifie pas le snapshot.
12. **`remote-plan guard-snapshot`** construit un snapshot J54 à partir d'un
    plan de média distant, d'une observation et d'une politique, tous fournis
    comme fichiers JSON locaux. Le plan est prévolé une fois par J53 avec le
    `policy.max_quote_age_seconds` exact; ce n'est pas forcément un plan prêt.
    Les clés et nombres sont lus strictement,
    avec clés dupliquées et non-finis refusés et nombres décimaux conservés en
    `Decimal`. Le builder lie automatiquement `plan_id` et `quote_id`, projette
    uniquement les champs du devis, des ressources et du rapport de coûts
    allowlistés, puis valide le snapshot assemblé contre le schéma J54.
    `--observation` et `--policy` sont chacun un objet JSON correspondant au
    sous-schéma J54 nommé; leurs valeurs sont conservées et contrôlées, sans
    correction automatique. Le seuil de fraîcheur est uniquement
    `policy.max_quote_age_seconds`, sans option de surcharge. L'option
    facultative `--max-total-usd AMOUNT` prend un montant USD décimal exact,
    positif et fini, et le compare au seul `cost_plan.hard_cap_usd` déclaré
    par le plan. Si le plafond du plan est
    supérieur, J53 bloque avec `hard_cap_above_operator_maximum`; la sortie
    préflight l'expose dans `blocker_codes`, et la sortie `guard-snapshot`
    l'expose aussi lorsque l'option est fournie. Le fichier
    `--output` est créé localement avec création exclusive, sans écrasement ni
    suivi de symlink; ses répertoires parents doivent déjà exister et ne sont
    pas créés. Le code `0` intervient après synchronisation du contenu et du
    répertoire parent. Le plan,
    l'observation et la politique sources ne sont pas modifiés. Les erreurs de
    lecture, de validateur, de projection ou de schéma, ainsi qu'une
    destination existante, échouent avec le code `2` sans créer de snapshot.
    Un prévol J53 sémantiquement bloqué est archivable
    si son contrôle `json_schema` a réussi et si le snapshot complet passe le
    schéma J54; J55 le rendra alors `manual_intervention`/code `1`. Une policy dont
    `max_quote_age_seconds` vaut zéro produit après ce contrôle un blocage
    `max_quote_age_invalid`, avec coûts recalculés vides; la commande ne
    substitue jamais un seuil permissif. Le code `0` de `guard-snapshot`
    signifie seulement que le fichier a été créé, pas que le plan est prêt ou
    que J55 recommande `continue`. Aucun chemin ou contenu d'entrée n'est
    renvoyé. Le writer crée un temporaire caché `.owow-snapshot-<32 hex chars>.tmp`
    dans le parent existant (huit tentatives de nom au plus), écrit puis
    synchronise son contenu et le publie par lien dur atomique sans écrasement.
    Après vérification d'identité dev/inode, il synchronise le parent, retire le
    temporaire si son identité correspond toujours et synchronise à nouveau le
    parent. Avant publication, une erreur tente le nettoyage du temporaire par
    identité. Un arrêt brutal ou un échec de nettoyage peut laisser un temporaire
    orphelin. Toute erreur après publication, y compris un échec de fsync ou de
    retrait du temporaire, renvoie le code `2` en conservant le snapshot final
    complet et le temporaire s'il existe encore; vérifier la destination avant
    de réessayer. La publication donne une visibilité atomique au nom final,
    mais un échec de fsync ne garantit pas sa durabilité après panne. Dans un prévol
    bloqué, le snapshot conserve seulement le statut
    `blocked` et les montants allowlistés; il n'archive pas les codes de
    blocage J53. J55 doit être évalué séparément et retournera
    `manual_intervention`/code `1` pour ce snapshot bloqué.
    `--max-total-usd` ne modifie jamais le plan ni son `hard_cap_usd`. Si les
    coûts ou le plafond manquent, J53 conserve ses blocages habituels sans
    renseigner ces champs à partir de l'option. Sans cette option, le
    comportement précédent est inchangé. Ce contrôle compare seulement le
    plafond déclaré; il ne plafonne pas le devis live, la dépense réelle ou une
    facture et ne garantit pas de cap atomique côté fournisseur.
    Après création, appelle séparément `remote-plan budget-guard --snapshot`
    pour obtenir une recommandation J54/J55; la construction ne recommande
    pas `continue` et ne valide pas l'observation au-delà du schéma.
    Elle ne contacte ni réseau, API, fournisseur ou service, n'active aucun
    plugin, ne lit aucun média et n'effectue aucune action distante. Depuis
    J61, la forme courante du plan est v1.2.0; les frais fixes externes
    confirmés sont itemisés par ID et le prévol les ajoute exactement une fois
    au sous-total ou les réserve dans `reserve_usd`. Les valeurs de
    `coverage` sont `prior_confirmed_spend`, `subtotal` et `reserve`;
    les lignes déjà payées comptent une fois dans l'agrégat antérieur, et les
    deux autres sont planifiées et confirmées par ID dans l'observation J54
    v1.1. Les confirmations sont cumulatives, pas des deltas à additionner.
    Une attestation `external_cost_review` est requise; les anciens plans
    v1.1 ne deviennent jamais prêts en traitant des frais manquants comme zéro.
    Un montant manquant, un ID inconnu ou une couverture incohérente donne
    `manual_intervention`; le ledger `external_charge_ledger` reste
    allowlisté et ne vérifie pas une facture réelle.

## Évaluer la garde budgétaire locale

Après validation du schéma de sortie, le rapport JSON assaini est écrit sur
stdout. Avec `--report PATH`, il est aussi écrit dans un nouveau fichier
local; son chemin relatif est résolu depuis le répertoire courant et un chemin déjà existant est
refusé sans écrasement. Le rapport suit le schéma versionné
[`remote-media-session-budget-guard-report.schema.json`](../../src/owow/schemas/remote-media-session-budget-guard-report.schema.json)
et expose uniquement les champs autorisés du contrôleur. Il ne contient pas
les briefs, prompts, URI, chemins fournis, credentials ou messages bruts de
validation JSON Schema.

Le code de sortie rend la recommandation visible à l'automatisation : `0`
signifie uniquement `continue` pour la prochaine fenêtre de surveillance;
`1` signifie qu'un opérateur doit traiter `checkpoint_and_destroy` ou
`manual_intervention`; un snapshot JSON lisible mais bloqué par les contrôles
du guard produit `manual_intervention` et le code `1`. `2` signale une erreur
de commande, de lecture/syntaxe JSON ou d'écriture du rapport. Un code `1`
n'est pas une réussite silencieuse. Même `0` n'est
jamais une permission de lancer ou une garantie de rester sous le plafond.
Le contrôleur fournit une recommandation locale, pas une action ni une mesure
de dépense vérifiée. Le [contrat de garde budgétaire](remote-media-budget-guard.md)
décrit le rapport et ses limites.

Un refus de consentement ou une capacité manquante bloque le chemin; l'outil
affiche le motif au lieu de sauter l'étape. L'activation d'un plugin et le
consentement métier d'une opération sont deux décisions séparées. Toute
activation ou invocation externe demande une décision explicite liée à la
version de manifeste concernée.

## Exécution locale, ressources et secrets

Les sources, checkpoints, caches et sorties sont locaux par défaut. Un plugin
peut demander réseau, GPU ou coût externe, mais ces besoins doivent être
déclarés, visibles à l'aperçu, autorisés par la politique et approuvés quand le
gate s'applique. L'autorisation de politique ne remplace pas le consentement.
Une activation in-process n'est pas une sandbox : ne charge pas de code auquel
tu ne fais pas confiance et ne fournis pas de secrets dans les paramètres,
fichiers de configuration, journaux ou manifestes. Le noyau ne transmet pas
automatiquement de credentials au plugin.

Sur une machine de 8 Go de RAM, commence par des contrats CPU bornés, petits
lots et caches limités. Compare leurs estimations avec la mémoire disponible;
les estimations mémoire/CPU ne confinent pas un plugin. Un timeout en processus
peut être non garanti. Les besoins GPU et les modèles sont facultatifs; aucune
capacité n'est inventée par le noyau quand un adaptateur manque.

Un cache n'est une **réutilisation locale vérifiée** que lorsque les IDs et
hashes des entrées, la provenance, paramètres, versions du
contrat/plugin/adaptateur, fingerprint du code et des dépendances, et
fingerprint complet de l'environnement d'exécution requis correspondent.
L'absence d'une partie de ces éléments entraîne un miss. Deux IDs différents
ne partagent pas un résultat même si leur contenu a le même hash. Les URI
distantes sont inéligibles au cache par défaut, même si une métadonnée les dit
content-addressed; seul un futur contrat CAS vérifié pourrait l'autoriser.
Les opérations non déterministes, à effets de bord ou non pures ne sont pas
cacheables, et le cache ne passe jamais outre un gate humain, coût, réseau ou
GPU. Un hit exige
que les sorties stockées correspondent au plan par port, cardinalité, ordre,
type, média, format et provenance. Le rapport affiche
`status=skipped_cache` et `cached_from_run_id`; ce n'est pas une exécution du
handler. Une clé de cache ne prouve pas qu'un effet externe s'est produit une
seule fois.

L'idempotence se fonde sur le contexte stable et les règles du contrat, pas
sur la ressemblance de deux commandes. Un effet de bord n'est rejouable que si
le contrat et le handler honorent une identité d'opération stable et si le
runtime peut vérifier cette identité après reprise. Si le résultat d'un appel
est incertain, l'étape reste bloquée pour revue au lieu d'être rejouée
automatiquement.

## Exporter les sorties d'une étape

`export-run` reçoit le `run_id` d'une seule étape et un nouveau dossier de
destination. Répète la commande pour les étapes dont tu veux garder les fichiers
hors du registre, en choisissant des noms de dossiers ordonnés et explicites :
avec un projet situé dans `workspace/uniw`, `../media` correspond à
`workspace/media` depuis la racine de ce projet.

```sh
python -m owow --project . export-run \
  --run-id RUN_ID_TRANSCRIPTION \
  --output-dir ../media/01_transcription
python -m owow --project . export-run \
  --run-id RUN_ID_MONTAGE \
  --output-dir ../media/02_montage
```

`artifact import` copie les sources dans `workspace/uniw/inputs`; `export-run`
reste la commande pour ranger les intermédiaires produits sous
`workspace/media/<étape>`.

La destination doit être absente; aucun contenu existant n'est remplacé. Les
sorties sont écrites dans l'ordre du run sous des noms relatifs sûrs et
déterministes (par exemple `0001.wav`; `.bin` si aucun suffixe sûr n'est connu). Le
`manifest.json` du dossier associe chaque fichier à son `artifact_id`, son type
de média, son format, sa taille et son SHA-256, ainsi qu'au run et au contrat
source. Le contenu de chaque artefact est vérifié avant et après sa copie.
Le manifeste est limité à 1 Mio; si sa sérialisation dépasse cette taille,
l'export est refusé avant la création du dossier de destination. Le rapport
JSON donne le manifeste et les fichiers exportés, sans révéler le chemin absolu
du dossier.

Une erreur détectée pendant l'opération déclenche le retrait des fichiers créés
par cette commande; le dossier de destination est retiré s'il est encore vide.
Les dossiers parents éventuellement créés sont conservés. L'écriture n'est pas
atomique pour les lecteurs : les fichiers partiels sont visibles dans le
nouveau dossier pendant l'opération. Une interruption brutale du processus ou
de la machine peut laisser des fichiers partiels; inspecte le dossier avant de
le nettoyer ou de relancer la commande. `export-run` ne transforme ni ne
modifie les artefacts enregistrés.

## Rapport opérateur

Les formateurs de `owow.presentation.operator` sont purs : ils ne lisent pas
le stockage, ne génèrent aucun digest, ne valident pas un consentement et
n'appellent pas le parseur CLI, les adaptateurs ou les plugins. L'appelant leur
transmet des rapports déjà obtenus. `format_operator_report(report,
command=None)` affiche uniquement les champs structurés en liste blanche :
états et codes, IDs, versions, hashes, formats, capacités, coûts chiffrés,
limites, checkpoints, raisons d'approbation, profil de réversibilité et
nombre de pertes déclarées. Il
omet les messages libres, chemins/URI, paramètres, payloads, contenu et champs
de secret.

La CLI n'utilise ces formatteurs que si `--output-format text` est demandé, et
leur transmet le rapport déjà filtré. Sans cette option, `python -m owow` et
`owow` sérialisent le rapport projeté par la liste blanche en JSON compact sur
stdout. Les erreurs restent une enveloppe JSON assainie sur stderr avec code
`2`, y compris en mode texte. Les codes distincts de `remote-plan preflight`,
`budget-guard`, `guard-snapshot`, `archive-stage` et `run`/`resume` sont
documentés dans leurs sections ci-dessus. Le formateur reste pur et séparé du
dispatch : il ne lit pas le stockage, ne charge pas de plugin et ne lance pas
d'action.

Les détails structurés sont des aperçus bornés, pas des exports complets. Pour
les collections séquentielles, ils conservent l'ordre des éléments affichés;
les ensembles suivent l'ordre fourni par leur itérateur, sans promesse de tri.
Chaque aperçu examine au plus 21 éléments : jusqu'à 20 sont rendus et un
élément supplémentaire sert uniquement à déterminer s'il faut ajouter une
ellipse. Le filtrage des clés sensibles reste appliqué avant l'affichage.
`losses_count` conserve le compte exact des collections `Sized` usuelles
(`list`, `tuple`, `set`, `frozenset`). Pour un iterable sans taille, un compte
au plus égal à 20 reste exact; si le lookahead trouve un 21e élément, le libellé
est `20+` et l'itération s'arrête. La liste de formats est elle aussi limitée
au même aperçu, avec son ellipse en cas de troncature.

Cette limite concerne les champs de détail formatés par ces chemins; elle ne
borne pas la taille du rapport déjà fourni à l'appelant, ni les autres
collections utilisées ailleurs dans la présentation.
