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

- [ ] Le parser CLI accepte cette forme et transmet le snapshot local au
  service de lecture/évaluation J54, sans rendre le contrôleur dépendant d’un
  parseur propre à la CLI.
- [ ] `--report PATH` est facultatif. Le rapport est toujours émis en JSON sûr
  sur stdout; l’option en écrit une copie identique dans un nouveau fichier
  local, sans écrasement. Une destination préexistante est refusée.
- [ ] Le code `0` signifie uniquement `recommendation=continue` pour la
  prochaine fenêtre d’observation. Il ne signifie jamais « prêt à lancer » et
  ne constitue pas une autorisation de lancement.
- [ ] Le code `1` est réservé aux recommandations
  `checkpoint_and_destroy` et `manual_intervention`; les scripts opérateur ne
  peuvent pas assimiler ce code à un feu vert.
- [ ] Le code `2` indique une erreur d’usage, de lecture/validation d’entrée
  ou d’écriture du rapport. Un échec de génération ne peut pas produire un
  code `0`.
- [ ] La sortie JSON décrit la décision et ses montants; elle n’ordonne pas
  `checkpoint`, `Destroy`, `Stop`, `Pause` ni une autre action.

## Entrée locale et rapport allowlisté

- [ ] Le snapshot est lu avec la routine JSON stricte et bornée déjà utilisée
  par le projet; son contenu reste local et n’est ni corrigé, ni réécrit, ni
  enregistré dans un registre.
- [ ] La lecture rejette les clés dupliquées, `NaN`, `Infinity` et
  `-Infinity`, et conserve les décimales JSON avec `parse_float=Decimal`.
  Toute valeur qui ne passe pas le contrat J54 mène à une erreur/rapport
  fail-closed, jamais à `continue`.
- [ ] Le schéma d’entrée J54 reste chargé depuis le paquet local et aucun
  téléchargement ou appel réseau ne résout un schéma externe.
- [ ] Le résultat est construit à partir d’une liste blanche, sans inclure le
  snapshot brut, valeurs de brief/prompt, chemins, URI, secrets, credentials,
  réponses provider ni messages bruts de validation JSON Schema.
- [ ] Le rapport suit le schéma versionné
  [`remote-media-session-budget-guard-report.schema.json`](../../src/owow/schemas/remote-media-session-budget-guard-report.schema.json),
  Draft 2020-12, `schema_version=1.0.0`, et n’ajoute aucune propriété hors
  contrat.
- [ ] Les champs de résultat correspondent à J54 : recommandation et codes de
  raison, base de dépense, montants USD ventilés, durée de fenêtre, et
  indicateurs `actual_spend_verified`, `cap_guarantee`,
  `provider_quote_fetched`, `launch_performed`, `checkpoint_performed` et
  `destroy_performed`.
- [ ] L’option de fichier utilise une création locale no-clobber; si la
  destination existe ou l’écriture échoue, elle ne remplace aucun contenu
  préexistant et le code de sortie signale l’échec.

## Interprétation sûre de la garde

- [ ] Le service appelle uniquement l’évaluateur J54 pur à partir des données
  fournies dans le snapshot; il n’ajoute aucune nouvelle source d’autorité ni
  état implicite.
- [ ] `continue` reste une recommandation locale conditionnelle. Les montants
  provider-reportés et les compteurs restent non vérifiés par la CLI;
  `actual_spend_verified=false` et `cap_guarantee=not_guaranteed` sont
  conservés dans le rapport.
- [ ] Un snapshot incomplet, incohérent, périmé, invalide ou fondé uniquement
  sur `local_estimate` ne peut pas mener à `continue`. Une recommandation
  autre que `continue` est visible et utilise le code `1`.
- [ ] L’absence de quote/observation live, l’erreur fournisseur, un dépassement
  ou un risque qui ne tient pas dans la réserve produisent une décision
  fail-closed; la commande ne récupère pas les données manquantes elle-même.
- [ ] `provider_quote_fetched=false`, `launch_performed=false`,
  `checkpoint_performed=false` et `destroy_performed=false` sont toujours
  conservés : le programme ne contacte pas Vast, ne consulte aucune API, ne
  lit aucun média et n’effectue aucune action distante ou de transfert.

## Limites de portée et contrôles différés

- [ ] La documentation dit explicitement que cette commande est purement
  locale, sans réseau, API, credentials, SSH, plugin, modèle, média ou
  instance.
- [ ] La documentation distingue le rapport imprimé, le code de sortie et
  l’action opérationnelle choisie ensuite par une personne; un résultat
  `continue` ne prouve ni disponibilité de fonds ni maintien sous plafond.
- [ ] La cohérence entre CLI, service, schéma de rapport, guide opérateur et
  cette grille est relue après intégration.
- [ ] Les seuls contrôles exécutés pour cette revue sont le parsing statique
  des JSON et `git diff --check`; aucun test logiciel, build, import ou runtime
  OWOW n’a été lancé.
- [ ] **Différé :** exécution réelle de la CLI et validation comportementale
  du snapshot, des codes de sortie et du no-clobber.
- [ ] **Différé :** toute observation API/provider, confirmation de dépense,
  offre/tarif live, session cloud, transfert ou réaction à une limite de
  budget.
- [ ] **Différé :** toute opération de checkpoint, destruction d’instance,
  traitement ou lecture de médias, génération de modèle ou contrôle du plafond
  de 5,00 USD pendant une session.
