# Grille d’acceptation statique — nombres de coût et de ressources J92

Cette grille décrit le contrat numérique des mappings `Requirements` et
`CostProfile`. Elle sépare les constats de revue statique des vérifications
comportementales différées; elle ne constitue pas une suite de tests.

Le futur essai média reste soumis à un plafond cumulatif strict de **5,00 USD
tout compris**, dépenses historiques, devis de chaque session et réserve
inclus. Le gate de maturité reste non évalué et non passé; J92 ne lance aucune
instance et ne lit aucun média.

## Champs concernés

| Champ | Type exact accepté | Borne | Mapping omis | Mapping `null` | Construction directe avec `None` |
| --- | --- | --- | --- | --- | --- |
| `Requirements.minimum_memory_mb` | `int` exact ou `float` exact fini mathématiquement entier (bool exclu), stocké en `int` | `>= 128` | `None` conservé | Rejeté | Accepté |
| `CostProfile.estimated_seconds` | `int` ou `float` exacts (bool exclu) | fini et `>= 0` | `None` conservé | Rejeté | Accepté |
| `CostProfile.peak_memory_mb` | `int` exact ou `float` exact fini mathématiquement entier (bool exclu), stocké en `int` | `>= 0` | `None` conservé | Rejeté | Accepté |
| `CostProfile.external_cost_minor_units` | `int` exact ou `float` exact fini mathématiquement entier (bool exclu), stocké en `int` | `>= 0` | `None` conservé | Rejeté | Accepté |

Pour les trois champs integer, un float fini mathématiquement entier est
normalisé en `int`; aucune autre coercition n’est ajoutée. Ni la formule du
planner ni les schémas ne changent. Un coût `external_cost_minor_units` négatif
pourrait diminuer le coût cumulé d’un chemin et le faire passer à tort sous le
plafond de ressources.

## Construction directe

`Requirements` et `CostProfile` acceptent directement `None` pour chacun de
leurs champs numériques optionnels. Toute valeur non `None` passe par les
mêmes validateurs et minima que les mappings. Les flottants finis à valeur
entière des trois champs integer sont normalisés en `int` dans `__post_init__`;
les booléens, fractions, non-finis et valeurs sous les bornes sont refusés.

Cette voie directe diffère volontairement du parsing d’un mapping : une clé
absente donne `None`, tandis qu’une clé présente avec `null` est rejetée au
parsing. Cette distinction préserve l’absence comme valeur optionnelle sans
traiter `null` comme une omission.

## Critères à confirmer par revue statique intégrée

- [x] `minimum_memory_mb` accepte les `int` et `float` exacts finis à valeur
  entière, les normalise en `int`, et refuse booléens, fractions, `null` et
  valeurs inférieures à 128.
- [x] `estimated_seconds` n’accepte que les types exacts `int`/`float` (donc
  pas `bool`), rejette les valeurs non finies et négatives, et conserve les
  valeurs valides.
- [x] `peak_memory_mb` et `external_cost_minor_units` acceptent chacun les
  `int` et `float` exacts finis à valeur entière, les normalisent en `int`, et
  refusent booléens, fractions, `null` et valeurs négatives.
- [x] Les champs absents conservent `None`; les champs présents avec `null` ou
  un type incompatible échouent au parsing.
- [x] `Requirements` et `CostProfile` acceptent `None` sur leurs champs
  numériques optionnels en construction directe, mais valident toute valeur
  présente avec les mêmes types, minima et normalisations.
- [x] `__post_init__` normalise les flottants finis intégralement entiers des
  trois champs integer en `int` et rejette les valeurs invalides.
- [x] Aucun schéma, calcul du planner ou autre règle métier n’est modifié; les
  minima/types restent alignés sur les contrats existants.
- [x] Revue statique du diff, des callsites, `git diff --check` et de l’AST
  effectuée sans exécuter le framework. Aucun test logiciel n’est ajouté ou
  lancé pour J92.

## Vérifications comportementales différées

- [ ] **Différé :** essayer les limites, `int`, floats à valeur entière et
  fractions, booléens, valeurs négatives, `NaN`, infinis et `null` par les
  chemins de mapping concernés; vérifier la normalisation en `int` des trois
  champs de type JSON Schema `integer`.
- [ ] **Différé :** vérifier que chaque champ omis conserve `None`, que les
  valeurs acceptées gardent leur sens numérique et que les floats entiers des
  trois champs integer sont stockés sous forme `int`.
- [ ] **Différé :** construire directement `Requirements` et `CostProfile`
  avec `None`, valeurs limites, floats intégraux, fractions, booléens,
  `NaN`/infinis et nombres hors bornes; confirmer les erreurs et la normalisation.
- [ ] **Différé :** confirmer par exécution du planner qu’un coût externe
  négatif ne peut pas réduire le total d’un chemin.
- [ ] **Différé :** exécuter tests, build, import/runtime OWOW, API ou SSH/Vast,
  modèle, téléchargement, lecture ou traitement de média ou instance distante;
  rien de cela n’est exécuté pendant J92.
