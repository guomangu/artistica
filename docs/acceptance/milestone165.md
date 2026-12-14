# J165 — revue statique du parcours opérateur

## Portée et résultat

Le 2026-12-14, une revue documentaire et de code statique trace le parcours
opérateur de `src/owow/operator/cli.py` vers
`src/owow/operator/service.py`, les formatteurs de `src/owow/presentation/`,
`docs/usage/operator.md`, `docs/usage/remote-media-workflow.md` et le
`README.md`. Elle relève deux défauts concrets corrigés pendant J165 : les
statuts de rapports locaux connus étaient exclus de l'allowlist fermée du
sanitizer; de plus, `run`/`resume` pouvaient renvoyer un rapport bloqué ou
échoué avec le code shell `0`. La correction backend conserve les statuts
framework connus et attribue désormais des codes à `run`/`resume` selon le
statut du rapport.

Résultat : **PASS statique sur ce périmètre**, après revue de la matrice des
commandes, de la projection JSON et des corrections backend. Cela ne conclut
pas à la maturité de l'interface et ne prouve aucun comportement en exécution.

## Matrice parser/dispatch et documentation

Toutes les invocations commencent par `--project PATH`. Les commandes et
options présentées dans le guide opérateur sont :

| Parcours | Commande et arguments déclarés | Rapport/documenté |
| --- | --- | --- |
| Initialiser | `init [--project-id ID] [--title TITLE]` | Rapport JSON avec statut `initialized`; refus générique si l'état existe déjà. |
| Ajouter un artefact déjà placé | `artifact add --path RELATIVE_PATH --artifact-id ID [--kind KIND] [--media-type TYPE] [--format FORMAT]` | Rapport JSON filtré; ne copie ni ne décode la source. |
| Importer une source locale | `artifact import --source PATH --copy-to RELATIVE_PATH --artifact-id ID [--kind KIND] [--media-type TYPE] [--format FORMAT]` | Copie locale dans le projet puis rapport JSON; aucune URI distante ni analyse média. |
| Découvrir | `discover` | Inventaire JSON des capacités déclarées, sans chargement de plugin. |
| Prévisualiser / planifier | `preview --sources ID... --target-json JSON [--policy-json JSON]`; `plan --sources ID... --target-json JSON [--policy-json JSON] --output PLAN.json` | Rapport JSON de planification; `preview` n'écrit pas de plan, `plan` écrit aussi le fichier demandé. Un état `blocked` peut être rendu avec code `0`, car la génération du rapport a réussi. |
| Inspecter / activer un plugin | `plugin inspect --manifest FILE`; `plugin activate --manifest FILE --consent-digest SHA256` | Rapports JSON; activation explicitement liée au consentement. |
| Créer un squelette de plugin | `plugin scaffold DIRECTORY --id ADAPTER_ID [--version VERSION]` | Rapport JSON de squelette, pas une activation ni un chargement. |
| Consentir | `consent --digest SHA256 --decision approve|deny` | Rapport JSON de décision. |
| Exécuter / reprendre | `run --plan PLAN.json [--approval-digest SHA256 ...] [--activate-manifest FILE --plugin-consent-digest SHA256]...`; `resume` reprend les mêmes options | Rapport JSON filtré; codes de sortie statut-dépendants détaillés ci-dessous. |
| Demander une pause | `pause --plan-sha256 SHA256` | Rapport JSON de demande de pause; la demande n'affirme pas que l'exécution est déjà arrêtée. |
| Exporter un artefact / un run | `export --artifact-id ID --output PATH`; `export-run --run-id ID --output-dir PATH` | Rapport JSON filtré et erreur générique en cas d'échec. |
| Prévol distant | `remote-plan preflight --plan PLAN --max-quote-age-seconds N [--max-total-usd AMOUNT]` | Rapport local de prévol; aucun contact fournisseur, lancement ou devis vérifié. |
| Capturer un snapshot de garde | `remote-plan guard-snapshot --plan PLAN --observation OBS --policy POLICY --output SNAPSHOT [--max-total-usd AMOUNT]` | Crée un fichier snapshot local même si `preflight_status=blocked`; n'autorise pas une exécution. |
| Évaluer la garde budgétaire | `remote-plan budget-guard --snapshot PATH [--report PATH]` | Rapport JSON stdout et, si demandé, rapport local; la recommandation n'est pas une dépense vérifiée. |
| Archiver un stage déjà reçu | `remote-plan archive-stage --plan PLAN --stage-id ID --source-dir PATH --inventory FILE --workspace-root PATH --max-total-bytes N` | Copie et vérifie localement les fichiers reçus dans l'archive; ne lance pas un fournisseur et ne refait pas le prévol de fraîcheur. |

Le guide donne ces syntaxes et leurs règles de validation dans
[`operator.md`](../usage/operator.md). Les opérations `artifact add` et
`artifact import` sont des parcours locaux distincts. De même, le prévol
`remote-plan preflight` ne télécharge ni n'importe de fichiers; `archive-stage`
importe localement des sorties déjà reçues. Le runbook décrit leur ordre sans
les confondre.

## Rapports, formatteurs, statuts et codes

La CLI sérialise sur stdout une ligne JSON compacte projetée sur une allowlist
de métadonnées. Une erreur interceptée produit un objet JSON d'erreur assaini
sur stderr et le code `2`; les erreurs d'arguments du parseur ne produisent pas
de rapport de commande. Les formatteurs texte
`format_operator_report`, `format_execution`, `format_plan`,
`format_adapter_manifest`, `format_format_support` et
`format_adapter_inventory` sont des fonctions de présentation distinctes : le
dispatch CLI ne les appelle pas. Ils ne constituent donc pas la sortie de
`python -m owow`/`owow`.

La projection `status` est fermée : les statuts opérateur connus sont
`initialized`, `ready`, `registered`, `imported`, `consent_required`,
`activated_for_this_process`, `blocked`, `ready_for_operator_review`,
`archived`, `indeterminate`, `created`, `pause_requested`, `approved`,
`denied`, `exported`, `scaffolded_placeholder`, `planned`, `running`,
`succeeded`, `failed`, `cancelled`, `stale`, `skipped_cache`,
`awaiting_approval`, `paused` et `not_started`. Les seuls statuts de diagnostic
du plan ajoutés à l'union fermée sont `unknown`, `unknown/currency_missing` et
`unknown/currency_mismatch`. Une chaîne arbitraire/plugin ou inconnue n'est pas
transmise comme statut valide.

| Commande | Codes documentés et sens |
| --- | --- |
| Commandes locales ordinaires, `preview` et `plan` | `0` signifie que la commande a produit son rapport; un rapport `blocked` de `preview`/`plan` n'est pas un plan prêt. Erreur interceptée : `2`. |
| `run` / `resume` | `0`: `succeeded` ou `skipped_cache`; `1`: `blocked`, `awaiting_approval`, `paused` ou `not_started`; `2`: `failed`, statut absent/mal formé/inconnu, ou erreur de commande. Le statut non-success du rapport ne doit pas être interprété comme succès shell. |
| `remote-plan preflight` | `0`: `ready_for_operator_review`; `1`: blocker sémantique exploitable; `2`: entrée, schéma, validateur, infrastructure ou état non classifiable. Pour un rapport de prévol retourné avec arguments valides, le JSON filtré est émis sur stdout, même pour les codes `1`/`2`; l'erreur de syntaxe d'arguments est sur stderr. |
| `remote-plan guard-snapshot` | `0` si le snapshot local a été créé, même avec prévol bloqué; `2` en cas d'erreur. |
| `remote-plan budget-guard` | `0`: `continue`; `1`: `checkpoint_and_destroy` ou `manual_intervention`; `2`: erreur/statut non reconnu. |
| `remote-plan archive-stage` | `0` si le rapport indique `archived`; `2` pour les autres états ou erreur. `indeterminate` n'est jamais un succès. |

## Vérification statique et limites

Les chemins parser, dispatch et appels de formatteurs ont été lus sans lancer
OWOW. Les options ci-dessus sont confrontées au parser et aux guides. Les
différences corrigées sont la conservation des statuts connus par la projection
fermée et le mapping des codes de sortie de `run`/`resume`; les codes distincts
de prévol, snapshot, garde et archivage demeurent documentés séparément. La
revue ne prouve ni l'exécution d'un plan, ni l'obtention d'une offre/prix
fournisseur, ni la validité opérationnelle d'une archive importée. Un rapport
`ready_for_operator_review` n'est pas une exécution vérifiée.

Aucun test, build, import du projet, installation, CLI, runtime, accès ou
traitement de média, fournisseur, Vast.ai, SSH, modèle, téléchargement ou GPU
n'a été exécuté. Ces preuves comportementales restent **`DEFERRED_USER`**; le
budget cumulatif du clip reste **5,00 USD**, et cette revue n'ouvre pas le gate
de maturité.
