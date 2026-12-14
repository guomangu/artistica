# J166 — format texte facultatif de la CLI

## Contrat

La CLI accepte l'option parent `--output-format {json,text}` avant la commande.
`json` reste le défaut afin de préserver la sérialisation JSON compacte sur
stdout pour les appels existants et les scripts. En mode `text`, la CLI appelle
`format_operator_report` uniquement avec le rapport déjà projeté par son
allowlist; aucun rapport brut de service ne doit lui être transmis.

Le texte résume les états, IDs de contrôles/blocages, recommandations de garde,
montants financiers allowlistés, données de plan/stage/archive, étapes,
checkpoints et artefacts. Seuls les champs reconnus et validés sont rendus;
messages libres, chemins absolus, contenu média, prompts, paramètres, payloads,
secrets et données de plugin non allowlistées restent omis. Les erreurs
interceptées conservent leur enveloppe JSON assainie sur stderr avec code `2`.
Le chemin `remote-plan budget-guard --report` écrit toujours du JSON compact
sans écrasement; le fichier plan demandé par `plan --output` reste également
JSON. Le choix du format concerne stdout uniquement.

Les codes de sortie J165 restent inchangés :

- `run`/`resume`: `0` pour `succeeded`/`skipped_cache`; `1` pour
  `blocked`/`awaiting_approval`/`paused`/`not_started`; `2` pour `failed`, un
  statut manquant/mal formé/inconnu ou une erreur.
- `remote-plan preflight`: `0` prêt à revue opérateur, `1` blocker sémantique,
  `2` erreur d'entrée/validation/infrastructure.
- `remote-plan budget-guard`: `0` `continue`, `1` checkpoint/destruction ou
  intervention manuelle, `2` erreur.
- `guard-snapshot`/`archive-stage`: `0` lorsque l'artefact local demandé a été
  créé/archivé, `2` en cas d'erreur ou d'état indéterminé.

Les champs distants rendus en texte restent informatifs : un rapport prêt ne
prouve ni une offre fournisseur actuelle, ni un lancement, ni une dépense
observée. Le texte est un résumé; le rapport JSON filtré est requis pour
consulter toutes les valeurs autorisées ou pour un traitement automatisé.

## Bornes et vérification prévue

Chaque collection montre au plus 20 membres après un élément de lookahead; un
marqueur indique la troncature. Le parcours des collections partage un budget
de 2 048 membres, la traversée imbriquée des artefacts s'arrête à 81 nœuds et à
la profondeur 8, et l'ensemble de la sortie est plafonné à 256 lignes et
32 768 caractères. La sortie JSON par défaut n'est pas soumise au formatage
texte.

La revue statique vérifie l'aiguillage CLI, les champs formatés et filtrés, les
caps globaux/par collection, les codes de sortie inchangés et la cohérence du
guide. La maturité Interface reste **Non évalué**, le gate de transition reste
fermé, les preuves comportementales restent **`DEFERRED_USER`** et le budget
cumulatif autorisé reste **5,00 USD**. Aucun test, build, import du projet,
installation, CLI, runtime, accès média, réseau, fournisseur, Vast.ai, SSH,
modèle, téléchargement ou GPU n'est effectué.
