# Grille d’acceptation statique — CLI de garde budgétaire J55

Cette grille porte sur l’exposition locale de la garde J54 via la CLI. C’est
une revue statique du contrat, du code intégré, du schéma et de la
documentation; ce document n’ajoute ni ne remplace une suite de tests
logiciels. Une case ne doit être cochée qu’après lecture du changement intégré
dans `main` et des contrôles statiques autorisés. Toute exécution comportementale
reste différée jusqu’à une autorisation explicite.

La mission future du clip conserve un plafond global de **5,00 USD tout
compris** dans la Roadmap. Cette commande ne l’impose pas par elle-même et ne
garantit aucun plafond fournisseur.

## Contrat de commande et codes de sortie

Commande attendue :

```text
owow --project PROJECT remote-plan budget-guard --snapshot PATH [--report PATH]
```

- [x] Le parser CLI accepte cette forme et transmet le snapshot local au
  service de lecture/évaluation J54, sans rendre le contrôleur dépendant d’un
  parseur propre à la CLI.
- [x] `--report PATH` est facultatif. Le rapport est toujours émis en JSON sûr
  sur stdout; l’option en écrit une copie identique dans un nouveau fichier
  local, sans écrasement. Une destination préexistante est refusée. La
  fonction crée aussi les répertoires parents absents; ils peuvent subsister
  après une erreur d’écriture. Le refus no-clobber porte sur le fichier final.
- [x] Le code `0` signifie uniquement `recommendation=continue` pour la
  prochaine fenêtre d’observation. Il ne signifie jamais « prêt à lancer » et
  ne constitue pas une autorisation de lancement.
- [x] Le code `1` est réservé aux recommandations
  `checkpoint_and_destroy` et `manual_intervention`; les scripts opérateur ne
  peuvent pas assimiler ce code à un feu vert.
- [x] Le code `2` indique une erreur d’usage, de syntaxe/lecture JSON (clés
  dupliquées et constantes non finies incluses) ou d’écriture du rapport. Un
  snapshot lisible mais structurellement ou sémantiquement invalide reçoit la
  recommandation `manual_intervention` et le code `1`. Un échec de génération
  ne peut pas produire un code `0`.
- [x] La sortie JSON décrit la décision et ses montants; elle n’ordonne pas
  `checkpoint`, `Destroy`, `Stop`, `Pause` ni une autre action.

## Entrée locale et rapport allowlisté

- [x] Le snapshot est lu avec la routine JSON stricte et bornée déjà utilisée
  par le projet; son contenu reste local et n’est ni corrigé, ni réécrit, ni
  enregistré dans un registre.
- [x] La lecture rejette les clés dupliquées, `NaN`, `Infinity` et
  `-Infinity`, et conserve les décimales JSON avec `parse_float=Decimal`.
  Toute valeur qui ne passe pas le contrat J54 mène à une erreur/rapport
  fail-closed, jamais à `continue`.
- [x] L’évaluateur J54 applique directement ses contrôles exacts de structure
  et de cohérence; il ne charge ni n’exécute le schéma d’entrée J54. La
  commande n’essaie pas de récupérer ni de résoudre un schéma externe.
- [x] Le résultat est construit à partir d’une liste blanche, sans inclure le
  snapshot brut, valeurs de brief/prompt, chemins, URI, secrets, credentials,
  réponses provider ni messages bruts de validation JSON Schema.
- [x] La structure de rapport produite correspond au schéma versionné
  [`remote-media-session-budget-guard-report.schema.json`](../../src/owow/schemas/remote-media-session-budget-guard-report.schema.json),
  Draft 2020-12, `schema_version=1.0.0`, par comparaison statique au J55.
  L’allowlist ne transmet aucune propriété hors contrat. La validation à
  l’exécution exigée par J56 est suivie dans la section ci-dessous.
- [x] Les champs de résultat correspondent à J54 : recommandation et codes de
  raison, base de dépense, montants USD ventilés, durée de fenêtre, et
  indicateurs `actual_spend_verified`, `cap_guarantee`,
  `provider_quote_fetched`, `launch_performed`, `checkpoint_performed` et
  `destroy_performed`.
- [x] L’option de fichier utilise `O_EXCL` et `O_NOFOLLOW` pour créer le fichier
  final sans écraser un contenu préexistant; une destination déjà existante
  ou une erreur d’écriture est signalée par le code `2`.

## Validation runtime des schémas — J56

Ces critères sont à cocher seulement après intégration du code J56 et revue
statique croisée. Ils décrivent les garanties de code attendues; ils ne
remplacent pas les validations comportementales différées.

- [ ] Le chemin `budget-guard` valide le snapshot local contre le schéma
  d’entrée J54 embarqué
  [`remote-media-session-budget-guard.schema.json`](../../src/owow/schemas/remote-media-session-budget-guard.schema.json)
  et valide le rapport après allowlist/versionnage contre le schéma de sortie
  J55. Le validateur est appelé au bord CLI/service avant toute publication.
- [ ] Les deux schémas sont lus depuis les ressources locales paquetées avec
  une limite de taille; les noms de schéma sont une liste blanche. Aucun
  chemin fourni par l’opérateur ne sert à charger un schéma.
- [ ] Le validateur `Draft202012Validator` vérifie chaque schéma avec
  `check_schema` avant de valider l’instance. Les `$ref`, `$dynamicRef` et
  `$recursiveRef` éventuels sont exclusivement des références-fragments
  internes. Les URLs `$schema` et `$id` identifient le dialecte/la ressource
  mais ne déclenchent aucun accès réseau; aucun resolver distant n’est installé.
- [ ] Le type-checker accepte les `int` JSON exacts et les `Decimal` finis;
  `integer` accepte un `Decimal` seulement s’il est mathématiquement entier.
  Il rejette `bool`, les `float` binaires et les valeurs non finies au lieu de
  les convertir silencieusement.
- [ ] Le validateur reste dans l’extra optionnel existant
  `remote-preflight` (`pip install '.[remote-preflight]'`); le noyau n’ajoute
  pas de dépendance requise. L’extra absent ou un validateur indisponible
  bloque la commande avec une erreur générique et le code `2`.
- [ ] Un snapshot JSON lisible qui échoue au schéma d’entrée produit la
  recommandation `manual_intervention` et le code `1`; il ne peut jamais
  produire `continue` ni être confondu avec une erreur de syntaxe/lecture JSON.
- [ ] Un schéma manquant/illisible/invalide, un `$ref` externe, une erreur du
  validateur ou un rapport assaini non conforme produit une erreur générique
  sans détails sensibles, sans JSON de rapport sur stdout et sans création du
  fichier `--report`. La validation du rapport précède toute écriture et toute
  publication.
- [ ] Les erreurs de validation ne révèlent ni les données brutes du snapshot,
  ni les prompts/briefs, chemins, URI, credentials, messages du validateur ou
  contenu de l’instance.
- [ ] Aucune validation ne contacte réseau, API, fournisseur ou service de
  schémas; la garde sémantique J54 continue de s’exécuter après validation du
  snapshot et conserve ses contrôles exacts.

## Interprétation sûre de la garde

- [x] Le service appelle uniquement l’évaluateur J54 pur à partir des données
  fournies dans le snapshot; il n’ajoute aucune nouvelle source d’autorité ni
  état implicite.
- [x] `continue` reste une recommandation locale conditionnelle. Les montants
  provider-reportés et les compteurs restent non vérifiés par la CLI;
  `actual_spend_verified=false` et `cap_guarantee=not_guaranteed` sont
  conservés dans le rapport.
- [x] Un snapshot incomplet, incohérent, périmé, invalide ou fondé uniquement
  sur `local_estimate` ne peut pas mener à `continue`. Une recommandation
  autre que `continue` est visible et utilise le code `1`.
- [x] L’absence de quote ou d’observation dans le snapshot, l’erreur
  fournisseur, un dépassement ou un risque qui ne tient pas dans la réserve
  produisent une recommandation fail-closed; la commande ne récupère pas les
  données manquantes elle-même.
- [x] `provider_quote_fetched=false`, `launch_performed=false`,
  `checkpoint_performed=false` et `destroy_performed=false` sont toujours
  conservés : le programme ne contacte pas Vast, ne consulte aucune API, ne
  lit aucun média et n’effectue aucune action distante ou de transfert.

## Limites de portée et contrôles différés

- [x] Le guide décrit une évaluation locale sans réseau, API/fournisseur,
  credentials, plugin ou média. Le chemin de service lit le snapshot puis
  appelle uniquement le contrôleur pur; il n’invoque ni SSH, ni modèle, ni
  opération d’instance.
- [x] La documentation distingue le rapport imprimé, le code de sortie et
  l’action opérationnelle choisie ensuite par une personne; un résultat
  `continue` ne prouve ni disponibilité de fonds ni maintien sous plafond.
- [x] La cohérence entre CLI, service, schéma de rapport, guide opérateur et
  cette grille est relue après intégration.
- [x] Les contrôles statiques J55 autorisés — parsing du schéma de rapport
  JSON et `git diff --check` — passent. Aucun test logiciel, build, import ou
  runtime OWOW n’a été lancé. Les contrôles statiques propres à J56 sont suivis
  ci-dessous après intégration.
- [ ] **Différé :** exécution réelle de la CLI et validation comportementale
  du snapshot, des codes de sortie et du no-clobber.
- [ ] **Différé :** toute observation API/provider, confirmation de dépense,
  offre/tarif live, session cloud, transfert ou réaction à une limite de
  budget.
- [ ] **Différé :** toute opération de checkpoint, destruction d’instance,
  traitement ou lecture de médias, génération de modèle ou contrôle du plafond
  de 5,00 USD pendant une session.
