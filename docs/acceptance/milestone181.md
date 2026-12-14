# J181 — enregistrer les estimations dans une copie d'inventaire

## Critères d'acceptation documentaire

- [ ] `remote-plan estimate-transfer-times --inventory FILE` accepte les
  modes `--report FILE` ou `--output-inventory FILE`, qui sont mutuellement
  exclusifs. Le rapport reste facultatif et toute destination existante est
  refusée sans remplacement.
- [ ] Le mode `--output-inventory FILE` est réservé à
  `schema_version=1.1.0` et produit une nouvelle copie JSON complète. Seuls
  `transfer_items[*].estimate.ideal_seconds` et
  `transfer_items[*].estimate.estimated_seconds_with_margin` sont recalculés;
  tous les autres champs et valeurs, l'ordre des propriétés et de tous les
  tableaux sont préservés. La mise en forme des espaces JSON peut être
  normalisée.
- [ ] Le schéma v1.1 exige `wire_bytes_estimated`,
  `declared_direction_speed_mbps`, la propriété `estimate` et tous ses membres
  requis. Une propriété requise omise donne `status=blocked`,
  `validation_code=schema_invalid`, et ne produit aucune copie enrichie.
- [ ] Une valeur d'entrée de calcul explicitement `null` donne
  `not_evaluated` et met à `null` les champs dérivés qu'elle empêche d'évaluer :
  `wire_bytes_estimated` ou le débit déclaré nul rend les deux durées `null`,
  tandis que `margin_percent=null` rend seulement la durée avec marge `null`.
  Les anciennes valeurs source des deux champs dérivés, même `null`, sont
  recalculées et remplacées. La source reste immuable.
- [ ] Le schéma v1.1 conserve la forme historique `number|null` et la
  compatibilité avec les valeurs fractionnaires qu'il admet. J181 ne
  matérialise que les plafonds en secondes entières, bornés à
  `1_000_000_000`, limite du schéma v1.1 inchangé, sans changement de version.
- [ ] En v1.0, le mode reste rapport seul. Une demande `--output-inventory`
  est refusée et `byte_count` n'est jamais utilisé pour dériver des valeurs.
- [ ] La validation complète de l'entrée, les calculs bornés et la
  sérialisation complète précèdent la publication sans écrasement. Une erreur
  de schéma, une durée supérieure à `1_000_000_000`
  (`status=blocked`, `validation_code=duration_out_of_bounds`) ou une collision de destination
  ne crée ni ne remplace aucune copie d'inventaire. En mode rapport seul, une
  destination `--report` libre reçoit le rapport filtré avant stdout; un
  résultat bloqué apparaît dans les deux sorties. Une collision `--report`
  produit une erreur générique sur stderr, laisse le fichier existant intact et
  interrompt le rapport avant stdout.
- [ ] Quand un rapport est produit, stdout ne contient que le rapport J180
  filtré. Les lignes restent identifiées par index et direction; aucun ID ni
  chemin n'est exposé. La copie complète ne part que vers le fichier demandé.
- [ ] Les statuts et garanties J180 sont maintenus : les entrées de calcul
  explicitement `null` restent `null`/`not_evaluated`; une clé requise omise
  reste `schema_invalid`/`blocked`. `validated` signifie seulement qu'un
  rapport local a été produit; `launch_authorized=false`, sans readiness ni
  autorisation de lancement.
- [ ] `BENCHMARKS.md` réutilise les références J179 sur les fichiers de
  métriques et `metrics diff` DVC comme repères conceptuels seulement, indique
  **Apache-2.0**, et exclut la reprise de code, format, schéma ou dépendance.
  DVC ne prouve aucun trafic ou coût réseau OWOW.
- [ ] Le guide opérateur, le runbook distant, le README et cette grille
  concordent sur les options, versions, champs modifiés, limites et statuts.
- [ ] Revue documentaire statique indépendante : PASS.

Tous les critères restent en attente jusqu'à leur revue indépendante. La
validation comportementale de la commande reste **`DEFERRED_USER`**; aucune
autorisation de lancement n'en découle.

Ce jalon est documentaire. Aucun test, build, import, exécution de commande,
média, chemin déclaré, réseau/provider, Vast.ai, SSH ou GPU n'est utilisé.
