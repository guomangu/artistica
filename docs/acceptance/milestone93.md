# Grille d’acceptation statique — cardinalités des ports J93

Cette grille décrit le contrat de `ArtifactPort.min_artifacts` et
`ArtifactPort.max_artifacts`. Elle distingue les garanties visibles en revue
statique des scénarios qui restent à vérifier pendant la phase comportementale;
ce document n’est pas une suite de tests.

Le futur essai média reste soumis à un budget cumulatif strict de **5,00 USD
tout compris**, y compris les dépenses déjà confirmées, les devis des sessions
et la réserve. Le gate de maturité reste non évalué et non passé; J93 ne crée
aucune instance et ne lit aucun média.

## Contrat des cardinalités

| Champ | Mapping absent | Valeur présente acceptée | `null` explicite | Construction directe |
| --- | --- | --- | --- | --- |
| `min_artifacts` | Défaut `1` | Entier mathématique `>= 1`, normalisé en `int` | Rejeté | Obligatoire; `None` rejeté |
| `max_artifacts` | `None` | Entier mathématique `>= 1`, normalisé en `int`, et `>= min_artifacts` | `None` | `None` accepté; valeur entière mathématique `>= 1` et `>= min_artifacts` |

Pour les deux champs, un entier mathématique peut être fourni comme `int`
Python exact ou comme `float` exact fini à valeur intégrale. Les flottants
intégraux sont normalisés en `int`; les booléens, chaînes, fractions, valeurs
non finies et valeurs sous la borne sont refusés. Cette règle concorde avec le
type `integer` des schémas JSON. Aucun schéma ni calcul du planner ne change.

## Critères vérifiés par revue statique

- [x] `ArtifactPort.from_dict` n’utilise plus `int()` coercitif pour les
  cardinalités et emploie la validation entière stricte J92.
- [x] `min_artifacts` absent conserve le défaut `1`; s’il est présent, le
  contrôle exige une valeur entière mathématique d’au moins `1`, et un `null`
  explicite est refusé.
- [x] `max_artifacts` absent ou `null` conserve `None`; une valeur présente
  est validée comme entier mathématique d’au moins `1`.
- [x] `ArtifactPort.__post_init__` applique les mêmes minima et types aux
  constructions directes; `min_artifacts=None` est refusé et
  `max_artifacts=None` est accepté.
- [x] Les flottants finis intégralement entiers sont normalisés en `int`;
  booléens, chaînes, fractions, nombres non finis et valeurs sous les bornes
  sont refusés sans conversion permissive.
- [x] La relation `max_artifacts >= min_artifacts` est vérifiée aussi pour les
  mappings et les constructions directes.
- [x] Schéma et calcul du planner restent inchangés; les guides décrivent les
  règles de parsing et de construction directe.
- [x] Revue statique du code, du schéma, des docs et de cette grille; aucun
  test logiciel n’est ajouté ou lancé pour J93.

## Vérifications comportementales différées

- [ ] **Différé :** vérifier l’absence de `min_artifacts` => `1`, et le rejet
  de `null`, booléen, chaîne, fraction, non-fini ou valeur `< 1`.
- [ ] **Différé :** vérifier l’absence et le `null` de `max_artifacts` =>
  `None`, ainsi que les mêmes refus de types/valeurs pour un maximum présent.
- [ ] **Différé :** vérifier `max_artifacts < min_artifacts` en mapping et en
  constructeur direct, et confirmer les flottants intégraux normalisés en
  entier.
- [ ] **Différé :** confirmer les parcours de `TransformContract.from_dict`,
  `TransformRegistry.register` avec mapping et instance déjà construite, puis
  le comportement du planner sans changement de règles.
- [ ] **Différé :** exécuter des tests, build, import/runtime OWOW, API ou
  SSH/Vast.ai, modèle, téléchargement, lecture ou traitement de média ou
  instance distante; rien de cela n’est exécuté pendant J93.
