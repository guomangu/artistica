# Grille d’acceptation statique — plafond opérateur J59

Cette grille suit l’ajout d’un plafond opérateur facultatif aux commandes J53
`preflight` et J57 `guard-snapshot`. Elle porte sur la revue statique du code,
du contrat et de la documentation; elle n’ajoute ni ne remplace des tests
logiciels. Les cases restent décochées jusqu’à l’intégration et à la revue
croisée. Toute vérification d’exécution reste explicitement différée.

Le futur test du clip doit conserver dans la Roadmap un plafond de **5,00 USD
tout compris**. Ce plafond de planification ne devient pas une garantie de
facturation de cette option CLI.

## Interface et analyse exacte

Formes attendues :

```text
owow --project PROJECT remote-plan preflight \
  --plan PLAN --max-quote-age-seconds N [--max-total-usd AMOUNT]

owow --project PROJECT remote-plan guard-snapshot \
  --plan PLAN --observation OBS --policy POLICY --output SNAPSHOT \
  [--max-total-usd AMOUNT]
```

- [x] L’option facultative `--max-total-usd AMOUNT` est acceptée sur les deux
  commandes; son omission conserve exactement le chemin de traitement J53/J57
  et les sorties qui existaient avant J59.
- [x] `AMOUNT` est analysé exactement depuis son texte par `Decimal`, sans
  passage par `float`. La grammaire accepte un entier ou une fraction décimale
  éventuellement suivie d’un exposant `e`/`E` signé; elle refuse les autres
  formes, les valeurs non finies, zéro et les signes négatifs.
- [x] Les bornes du parseur sont vérifiées : texte de 128 caractères au plus,
  96 chiffres de coefficient Decimal au plus, exposant Decimal de −96 à +96, exposant
  ajusté de −64 à +64; le montant doit être strictement positif et fini.
- [x] Les contrôles parser et service appliquent les mêmes limites Decimal
  (96 chiffres de coefficient, exposant −96 à +96, exposant ajusté −64 à +64); la limite
  supplémentaire de longueur textuelle de 128 caractères s’applique à la CLI.

## Comparaison au plafond déclaré du plan

- [x] Le contrôle compare uniquement le plafond fourni par l’opérateur au
  `cost_plan.hard_cap_usd` déclaré dans le plan JSON. Il ne substitue pas
  silencieusement le plafond opérateur aux coûts recalculés ni aux autres
  entrées du plan.
- [x] Si `cost_plan.hard_cap_usd` est supérieur à `--max-total-usd`, le
  résultat est bloqué et expose uniquement le code allowlisté
  `hard_cap_above_operator_maximum` dans le rapport `preflight` comme dans le
  résultat de `guard-snapshot`.
- [x] Si le plafond déclaré est inférieur ou égal au maximum opérateur,
  aucun blocker `hard_cap_above_operator_maximum` n’est ajouté; l’option ne
  modifie ni le plafond déclaré, ni les estimations ou les autres contrôles
  J53/J57. Les blocages indépendants éventuellement présents restent visibles.
- [x] Quand l’option est absente, aucun blocker ni champ de rapport nouveau
  n’altère le comportement antérieur des deux commandes.
- [x] Le plan source n’est jamais réécrit, même si le plafond dépasse la limite
  opérateur. `guard-snapshot` peut archiver un statut bloqué dans son nouveau
  fichier de sortie conformément au contrat J57; il ne modifie ni le plan,
  l’observation ni la policy.
- [x] Un snapshot J57 bloqué par `hard_cap_above_operator_maximum` conserve un
  rapport `preflight_report.status=blocked`; l’évaluation ultérieure par J55
  ne peut alors pas recommander `continue` et renvoie
  `manual_intervention`/code `1` selon le contrat existant.

## Messages, documentation et portée financière

- [x] Les rapports CLI affichent le code blocker sûr prévu, sans recopier la
  valeur libre d’origine, les contenus du plan, ses chemins ou ses champs
  additionnels.
- [x] Les guides précisent que `--max-total-usd` est une comparaison locale
  avec le `cost_plan.hard_cap_usd` déclaré, et non une limite provider ou un
  plafond de facture; ils précisent aussi l’absence de vérification des prix
  live et des dépenses réelles.
- [x] Les docs expliquent explicitement que taxes, frais et autres coûts non
  représentés dans le plan restent omis, donc la comparaison ne peut pas les
  découvrir ou les ajouter.
- [x] Les docs gardent le futur test du clip à **5,00 USD maximum tout
  compris**, sans élargir ce cap à la suite d’un override CLI.
- [x] Le contrat des codes de sortie distingue clairement un prévol bloqué
  d’une erreur de parsing/lecture; `guard-snapshot` ne transforme jamais le
  blocker en succès silencieux ou en indication que J55 autorise une action.
- [x] README, guide opérateur et runbook J57 concordent avec le code CLI/service
  sur le nom `--max-total-usd` et la comparaison au `cost_plan.hard_cap_usd`;
  les guides détaillés et le code utilisent le même type décimal et le blocker
  `hard_cap_above_operator_maximum`, que cette grille reprend.

## Contrôles statiques et comportement différé

- [x] `git diff --check`, la revue statique du parseur/service et la lecture
  des exemples documentaires sont effectués après intégration. Aucun test,
  build, import ou runtime OWOW n’est lancé dans ce jalon.

## Vérifications comportementales différées

- [ ] **Différé :** exécution des deux commandes sans override et comparaison
  de leurs sorties exactes aux versions antérieures.
- [ ] **Différé :** parse exact des valeurs Decimal nominales, frontières,
  arrondis, montants hors bornes, zéros/négatifs, valeurs non finies et
  syntaxes invalides.
- [ ] **Différé :** plafond déclaré supérieur au maximum : code
  `hard_cap_above_operator_maximum` visible dans `preflight` et
  `guard-snapshot`, aucun changement des sources et J55 en
  `manual_intervention`.
- [ ] **Différé :** plafond déclaré égal ou inférieur au maximum et plafond
  supérieur : résultats et calculs attendus, absence de mutation du plan et
  contenu archivé du snapshot.
- [ ] **Différé :** absence d’appel réseau/provider et absence de fuite de
  valeurs, chemins, prompts ou credentials dans stdout/stderr.
