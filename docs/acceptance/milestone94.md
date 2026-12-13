# Grille d’acceptation statique — validation des métadonnées Artifact J94

Cette grille porte sur `Artifact.size_bytes` et `Artifact.sha256`, aux deux
frontières de construction du modèle. Elle distingue les garanties vérifiées
par lecture du code et des contrats des scénarios qui restent différés; ce
n’est pas une suite de tests.

Le futur essai média reste soumis au plafond cumulatif strict de **5,00 USD
tout compris**, dépenses historiques, devis de chaque session et réserve
inclus. Le gate de maturité demeure non évalué et non passé; J94 n’ouvre aucune
instance et ne lit aucun média.

## Contrat des champs

| Champ | Mapping absent | Valeur présente dans un mapping | `null` du mapping | Construction directe |
| --- | --- | --- | --- | --- |
| `Artifact.size_bytes` | `None` | Entier mathématique `>= 0`, stocké en `int` | Rejeté | `None` accepté; sinon même validation |
| `Artifact.sha256` | `None` | `str` exact conforme à `^[a-fA-F0-9]{64}$` | Rejeté | `None` accepté; sinon même validation |

Pour `size_bytes`, un entier mathématique peut être fourni comme un `int`
Python exact ou comme un `float` exact fini à valeur intégrale. Le float est
normalisé en `int`; booléens, chaînes, fractions, valeurs non finies et
nombres négatifs sont refusés. Pour `sha256`, le modèle exige une chaîne
Python exacte de 64 caractères hexadécimaux; la casse fournie est conservée
dans l’objet `Artifact`. Le stockage conserve son comportement antérieur,
notamment sa normalisation lors de l’écriture; J94 ne le modifie pas.

## Critères vérifiés par revue statique

- [x] `Artifact.__post_init__` valide `size_bytes` lorsqu’il est présent avec
  l’helper entier J92, le minimum zéro et la normalisation des floats finis
  intégralement entiers en `int`; `None` reste accepté en construction directe.
- [x] `Artifact.__post_init__` valide tout `sha256` non nul comme chaîne exacte
  avec le motif du schéma; `None` reste accepté en construction directe.
- [x] `Artifact.from_dict` distingue l’absence de `size_bytes` de `null` via
  l’helper optionnel: l’absence donne `None`, `null` explicite est rejeté.
- [x] `Artifact.from_dict` ne confond pas l’absence de `sha256` avec `null`:
  l’absence donne `None`, une valeur présente est validée et `null` échoue.
- [x] Les valeurs SHA-256 valides conservent leur casse dans le modèle; le
  contrat reste celui du schéma et aucun changement au stockage n’est inclus.
- [x] Le schéma `artifact` reste inchangé : `size_bytes` demeure integer
  minimum 0 et `sha256` garde `^[a-fA-F0-9]{64}$`.
- [x] Revue statique du diff, des chemins `from_dict`/directs, du schéma et du
  stockage effectuée. Aucun test logiciel n’est ajouté ou exécuté pour J94.

## Vérifications comportementales différées

- [ ] **Différé :** fournir `size_bytes` absent, nul, négatif, booléen, chaîne,
  entier, float intégral, fractionnaire, `NaN` ou infini dans les mappings et
  constructions directes; vérifier None, les rejets et la normalisation.
- [ ] **Différé :** fournir `sha256` absent, nul, de mauvais type, trop court,
  trop long, avec caractères non hexadécimaux, en minuscules et majuscules;
  vérifier les refus et la casse conservée dans le modèle.
- [ ] **Différé :** confirmer la frontière entre le modèle Artifact et la
  normalisation préexistante du stockage, sans changement de persistance.
- [ ] **Différé :** exécuter des tests, build, import/runtime OWOW, API ou
  SSH/Vast.ai, modèle, téléchargement, lecture ou traitement de média ou
  instance distante; rien de cela n’est exécuté pendant J94.
