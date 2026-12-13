# Grille d’acceptation statique — `timeout_seconds` J95

Cette grille décrit le contrat de `ExecutionProfile.timeout_seconds` à partir
du code et du schéma. Elle distingue les garanties vérifiées statiquement des
vérifications comportementales encore différées; elle n’est pas une suite de
tests.

Le futur essai média reste soumis au budget cumulatif strict de **5,00 USD
tout compris**, dépenses historiques, devis de chaque session et réserve
inclus. Le gate de maturité demeure non évalué et non passé; J95 ne lance
aucune instance et ne lit aucun média.

## Contrat du champ

| Voie | Absence / `None` | Valeur acceptée | Valeur rejetée |
| --- | --- | --- | --- |
| Parsing d’un mapping | Clé absente donne `None` | `int` exact ou `float` exact fini intégral `>= 1`, normalisé en `int` | `null`, booléen, chaîne, fraction, non-fini ou valeur `< 1` |
| Construction directe | `None` accepté | Même règle; float intégral normalisé en `int` | Booléen, chaîne, fraction, non-fini ou valeur `< 1` |

Le schéma `transform-contract` déclare le champ comme `integer` avec minimum
`1`. Un timeout déclaré décrit une limite attendue; il ne constitue pas une
garantie d’interruption stricte du runtime in-process. Le runtime expose
`timeout_enforcement="not_guaranteed"` et bloque une exigence de timeout dur
avec `hard_timeout_unavailable`. Le schéma, le planner et la sémantique
d’exécution restent inchangés.

## Critères vérifiés par revue statique

- [x] `ExecutionProfile.from_dict` utilise le helper entier J92 avec minimum
  `1`; une clé absente conserve `None` et un `null` explicite est rejeté.
- [x] `ExecutionProfile.__post_init__` applique la même règle aux objets
  construits directement; `None` reste permis.
- [x] Un float fini mathématiquement entier est normalisé en `int`; booléens,
  chaînes, fractions, valeurs non finies et valeurs inférieures à `1` sont
  rejetés par les helpers partagés.
- [x] `to_dict` omet `timeout_seconds` lorsqu’il vaut `None` et conserve sa
  valeur validée autrement.
- [x] Le schéma, le planner et le comportement d’exécution du timeout ne sont
  pas modifiés; les docs précisent que le timeout dur n’est pas garanti.
- [x] Revue statique du code, du schéma, des docs et des callsites effectuée.
  Aucun test logiciel n’est ajouté ou exécuté pour J95.

## Vérifications comportementales différées

- [ ] **Différé :** essayer mapping absent, `null`, entiers, float intégraux,
  booléens, chaînes, fractions, `NaN`, infinis et valeurs sous `1`; vérifier
  `None`, erreurs et normalisation en `int`.
- [ ] **Différé :** construire directement `ExecutionProfile` avec `None` et
  les classes de valeurs ci-dessus; vérifier les mêmes règles et minima.
- [ ] **Différé :** confirmer les diagnostics de timeout et l’indisponibilité
  d’un timeout dur sans exécuter le runtime pendant J95.
- [ ] **Différé :** exécuter des tests, build, import/runtime OWOW, API ou
  SSH/Vast.ai, modèle, téléchargement, lecture ou traitement de média ou
  instance distante; rien de cela n’est exécuté pendant J95.
