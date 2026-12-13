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

- [ ] L’option facultative `--max-total-usd AMOUNT` est acceptée sur les deux
  commandes; son omission conserve exactement le chemin de traitement J53/J57
  et les sorties qui existaient avant J59.
- [ ] `AMOUNT` est analysé en décimal exact depuis son texte, sans passage par
  `float`; `NaN`, infinis, signe négatif, zéro, précision/exposant hors bornes
  et syntaxe ambiguë sont refusés par une erreur générique et fail-closed.
- [ ] Les bornes de chiffres, d’exposant et de montant maximal sont définies
  une seule fois ou restent strictement cohérentes entre le parser, le service
  et les guides opérateur.

## Comparaison au plafond déclaré du plan

- [ ] Le contrôle compare uniquement le plafond fourni par l’opérateur au
  `cost_plan.hard_cap_usd` déclaré dans le plan JSON. Il ne substitue pas
  silencieusement le plafond opérateur aux coûts recalculés ni aux autres
  entrées du plan.
- [ ] Si `cost_plan.hard_cap_usd` est supérieur à `--max-total-usd`, le
  résultat est bloqué et expose uniquement le code allowlisté
  `hard_cap_above_operator_maximum` dans le rapport `preflight` comme dans le
  résultat de `guard-snapshot`.
- [ ] Si le plafond déclaré est inférieur ou égal au maximum opérateur,
  l’option ne modifie pas le plafond déclaré, les estimations ni les autres
  contrôles J53/J57; seul le résultat existant est conservé.
- [ ] Quand l’option est absente, aucun blocker ni champ de rapport nouveau
  n’altère le comportement antérieur des deux commandes.
- [ ] Le plan source n’est jamais réécrit, même si le plafond dépasse la limite
  opérateur. `guard-snapshot` peut archiver un statut bloqué dans son nouveau
  fichier de sortie conformément au contrat J57; il ne modifie ni le plan,
  l’observation ni la policy.
- [ ] Un snapshot J57 bloqué par `hard_cap_above_operator_maximum` conserve un
  rapport `preflight_report.status=blocked`; l’évaluation ultérieure par J55
  ne peut alors pas recommander `continue` et renvoie
  `manual_intervention`/code `1` selon le contrat existant.

## Messages, documentation et portée financière

- [ ] Les rapports CLI affichent le code blocker sûr prévu, sans recopier la
  valeur libre d’origine, les contenus du plan, ses chemins ou ses champs
  additionnels.
- [ ] Les guides précisent que `--max-total-usd` est une borne opérateur
  locale comparée à `cost_plan.hard_cap_usd`; ce n’est ni un tarif live, ni une
  limite appliquée par le fournisseur, ni un plafond de facture.
- [ ] Les docs expliquent que coûts/taxes/frais non représentés dans le plan
  restent omis : la comparaison ne peut pas les découvrir ou les ajouter.
  Elle ne contacte aucune API/Vast, ne revalide pas une quote et n’est pas une
  garantie de prix, de dépenses réelles ou de facturation.
- [ ] Les docs gardent le futur test du clip à **5,00 USD maximum tout
  compris**, sans élargir ce cap à la suite d’un override CLI.
- [ ] Le contrat des codes de sortie distingue clairement un prévol bloqué
  d’une erreur de parsing/lecture; `guard-snapshot` ne transforme jamais le
  blocker en succès silencieux ou en indication que J55 autorise une action.
- [ ] README, guide opérateur, runbook J57, code CLI/service et cette grille
  concordent sur le nom d’option, le type décimal, le blocker et la règle de
  comparaison.

## Contrôles statiques et comportement différé

- [ ] `git diff --check`, la revue statique du parseur/service et la lecture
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
