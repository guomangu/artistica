# Grille d’acceptation statique — codes de sortie du prévol J60

Cette grille couvre le contrat de codes de sortie de `remote-plan preflight`.
Elle sert à la revue statique des changements intégrés; elle n’ajoute ni
n’exécute de test logiciel. Toutes les vérifications comportementales restent
différées jusqu’à la phase explicitement autorisée.

Le futur test média de l’artiste reste bloqué pendant le développement. Son
budget total, y compris les frais de démarrage, modèles, transferts, revue et
corrections, reste plafonné à **5,00 USD**. Un code de sortie favorable ne
revalide pas une offre en direct et ne garantit ni la dépense réelle ni la
facture.

## `remote-plan preflight`

Forme opérateur concernée :

```text
owow --project PROJECT remote-plan preflight \
  --plan PLAN --max-quote-age-seconds SECONDS [--max-total-usd AMOUNT]
```

- [x] Le code `0` est réservé au rapport cohérent dont le statut est exactement
  `ready_for_operator_review`.
- [x] Le code `1` est réservé à un rapport cohérent `blocked` dont les données
  ont passé les validations d’entrée et d’infrastructure; il indique une
  décision exploitable mais nécessitant une correction ou une intervention
  opérateur (par exemple une référence sémantique ou un devis périmé).
- [x] Le code `2` couvre les erreurs qui empêchent de prendre une décision
  fiable : arguments invalides, lecture impossible, JSON mal formé ou non
  strict, plan non objet, validateur/schéma absent ou invalide, plan rejeté par
  le schéma, contrôleur de coût absent/corrompu (y compris
  `costing_validator_unavailable`, `costing_validation_failed` ou
  `numeric_overflow`), rapport interne incohérent, statut inconnu ou exception
  inattendue.
- [x] Le classement est explicite et fail-closed : statut ou forme de rapport
  inconnus/incohérents, code blocker inconnu, ou combinaison non classée mène
  au code `2`, jamais à `0`.
- [x] Les ensembles de codes d’erreur et de blocage actionnable sont disjoints
  et partitionnent exactement l’allowlist `PREFLIGHT_BLOCKER_CODES`; les
  valeurs manquantes ou ajoutées ne peuvent donc pas être classées comme
  blocage sémantique.
- [x] Un blocker d’erreur d’entrée, de validation de schéma ou d’infrastructure
  ne devient pas un simple blocage sémantique de code `1`. Les blockers
  sémantiques J53, dont `hard_cap_above_operator_maximum`, restent classés en
  décision bloquée `1` lorsque les validations préalables sont satisfaites.
- [x] Le rapport JSON existant reste assaini et allowlisté, y compris les
  blockers. Les erreurs ne révèlent ni contenu JSON, prompt/brief, chemin,
  message brut de validateur, credential ni trace d’exception.
- [x] Pour le rapport J53, la branche dédiée du sanitizer préserve
  explicitement les deux statuts `ready_for_operator_review` et `blocked`;
  `_preflight_exit_code` rejette tout statut J53 absent ou autre, avec code `2`
  et jamais `0` ou `1`.

## Commandes budgétaires existantes

- [x] `remote-plan budget-guard` conserve ses codes établis :
  `continue` → `0`, `checkpoint_and_destroy` ou `manual_intervention` → `1`,
  erreur d’entrée/rapport invalide ou classification inconnue → `2`.
- [x] `remote-plan guard-snapshot` conserve sa sémantique : création réussie
  du snapshot local → `0`, erreur de parsing/lecture/validation/écriture → `2`.
  Si son prévol intégré est `blocked`, le rapport créé le dit explicitement;
  le code `0` ne signifie pas que le plan est prêt. L’évaluation J55 demeure
  distincte.
- [x] Aucun changement de schéma de rapport ni de stockage n’est introduit
  sans lacune démontrée; les codes de sortie sont classés à la frontière CLI.

## Documentation et portée du contrôle

- [x] README et guides distinguent clairement les codes `0`, `1` et `2` du
  prévol, les sorties actuelles de `budget-guard` et `guard-snapshot`, ainsi
  que le sens d’un prévol bloqué dans les chaînes de commandes opérateur.
- [x] La documentation reste locale et ne présente pas le prévol comme une
  vérification d’offre fournisseur, une autorisation de lancement, une preuve
  de dépense réelle ou une garantie de plafond atomique.
- [x] Le plafond du futur clip reste **5,00 USD tout compris** et ses exemples
  passent explicitement `--max-total-usd 5.00`.
- [x] Les critères cochés après intégration correspondent seulement à une
  revue statique des branches de classification, du rapport filtré, des guides
  et de `git diff --check`/parsing statique permis.

## Vérifications comportementales différées

- [ ] **Différé :** exécuter le prévol prêt, vérifier code `0` et JSON filtré.
- [ ] **Différé :** exécuter le prévol sur blockers sémantiques et vérifier
  code `1`, rapport conservé et absence de détails bruts.
- [ ] **Différé :** tester lecture/JSON invalide, top-level non objet,
  schéma/validateur absent ou invalide et contrôleur costing indisponible ou
  corrompu; confirmer code `2` et messages génériques.
- [ ] **Différé :** vérifier qu’un rapport incohérent, un statut inconnu ou un
  blocker non classé ne peut jamais donner code `0` ou `1`.
- [ ] **Différé :** confirmer inchangés les codes `budget-guard` et
  `guard-snapshot`, y compris un snapshot créé dont `preflight_status` est
  `blocked`.
- [ ] **Différé :** confirmer l’usage de `preflight` dans une chaîne shell où
  code `1` ou `2` empêche les étapes suivantes.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/provider,
  SSH, modèle, média ou instance; ces actions restent interdites pendant ce
  jalon.
