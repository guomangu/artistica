# J180 — estimer localement les durées de transferts

## Critères d'acceptation

- [x] `remote-plan estimate-transfer-times --inventory FILE [--report FILE]`
  lit l'inventaire local; la destination du rapport facultatif est créée sans
  remplacement d'un fichier existant.
- [x] La commande ne modifie pas l'inventaire, n'ouvre aucun chemin d'artefact
  déclaré et n'appelle aucun fournisseur, instance ou service distant.
- [x] Chaque ligne du rapport est identifiée par un index commençant à 1 et sa
  direction; aucune sortie ne contient d'ID de ligne/stage/artefact ou de
  chemin. Les secondes sont des entiers nullable avec statuts
  `estimated`/`not_evaluated`.
- [x] La formule idéale exacte est
  `ceil(bytes*8/(declared_direction_speed_mbps*1e6))`; la formule avec marge
  est `ceil(bytes*8*(100+margin)/(Mbps*1e6*100))`. La marge agit sur le ratio
  avant le plafond entier, zéro marge est valide, et `observed_speed_mbps` ne
  remplace jamais le débit déclaré.
- [x] `wire_bytes_estimated` ou le débit déclaré explicitement `null` donne
  deux durées `null`/`not_evaluated`; `margin_percent=null` rend seulement la
  durée avec marge non évaluée. Une taille connue de zéro produit 0 seconde.
  Les anciennes valeurs source des champs dérivés sont recalculées.
  Le schéma v1.1 exige la présence de `wire_bytes_estimated`,
  `declared_direction_speed_mbps`, de `estimate` et de ses membres requis; une
  clé omise rend l'entrée `schema_invalid`/`blocked`.
  En v1.0, `byte_count` reste non qualifié et les durées sont `null`/
  `not_evaluated`.
- [x] Un résultat supérieur à `1_000_000_000` donne
  `status=blocked`, `validation_code=duration_out_of_bounds`, sans valeur brute
  exposée.
  `validated` signifie uniquement qu'un rapport a été produit;
  `launch_authorized=false`, sans readiness ni autorisation de lancement.
- [x] En mode `--report`, une destination libre reçoit le rapport avant stdout;
  un résultat bloqué est disponible comme rapport filtré sur stdout et dans ce
  fichier. Une collision renvoie une erreur générique sur stderr, n'écrase pas
  le fichier existant et interrompt le rapport avant stdout.
- [x] `BENCHMARKS.md` traite rclone de façon conceptuelle, indique MIT, l'absence
  de code/dépendance et l'absence de promesse de débit.
- [x] Revue statique indépendante : PASS.

## Limites et validation

Le calcul utilise les octets et débits déclarés; il ne mesure ni débit réel ni
durée observée et ne garantit aucune durée de transfert. La revue
comportementale reste **`DEFERRED_USER`** et n'est pas modifiée par ce travail
documentaire.

Aucun test, build, import, exécution de commande, média, chemin déclaré,
réseau/provider, Vast.ai, SSH ou GPU n'est utilisé dans ce jalon.
