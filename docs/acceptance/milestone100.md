# Grille d’acceptation statique — extensions du graphe J100

Cette grille décrit le contrat attendu pour les maps `extensions` lues par
`Artifact.from_dict` et `TransformContract.from_dict`. Elle sert à la revue
statique et ne constitue pas une suite exécutable ni une validation du
comportement à l’exécution.

Le futur traitement média reste limité à **5,00 USD cumulatif, tout compris**.
Le gate de maturité n’est pas évalué. J100 ne lance aucun test, build,
import/runtime OWOW, API ou SSH, modèle, téléchargement, média ou instance
distante.

## Contrat déclaré par les schémas

`artifact.schema.json` et `transform-contract.schema.json` déclarent le même
contrat pour `extensions` : le nom de chaque clé suit le motif
`^[a-z][a-z0-9_-]*(\.[a-z][a-z0-9_-]*)+$`, et chaque valeur est un objet.
Le parsing Python doit appliquer ces contraintes à la map externe et préserver
le contenu de chaque objet d’extension sans en fermer les propres clés ou
valeurs.

| Champ parsé | Exemple accepté | Exemples refusés après implémentation |
| --- | --- | --- |
| `Artifact.extensions` | `{"owow.asset": {"preview": true}}` | Clé `owow`, clé `OWOW.asset`, ou valeur `"enabled"`, `[]` ou `null` |
| `TransformContract.extensions` | `{"owow.adapter": {"input_mode": "stream"}}` | Clé `plugin`, clé `owow.Adapter`, ou valeur scalaire/liste/null |

Un objet d’extension accepte ses clés internes texte et leur contenu libre; la
validation J100 porte sur la clé namespacée externe et sur le fait que sa valeur
soit un objet. Un objet Python avec une clé interne non texte reste invalide
pour le mapping, comme pour les autres maps JSON reçues par les parseurs.

## Frontières préservées

- `Artifact.metadata` ne reçoit pas la règle de namespace; il garde son espace
  de clés propre et ouvert.
- `PluginDescriptor.metadata` reste hors du changement et garde son contrat
  actuel.
- Les constructors directs d’`Artifact` et de `TransformContract` restent hors
  de cette validation; J100 vise uniquement leurs méthodes `from_dict`.
- Aucun schéma, stockage, exemple ou contenu d’extension n’est modifié.

## Revue statique après intégration

- [x] Les deux schémas ont le même motif `propertyNames` et exigent une valeur
  `object` pour chaque entrée `extensions`.
- [x] Le helper applique le motif de namespace et exige une valeur Mapping
  dont les clés sont des chaînes exactes, sans valider le contenu interne.
- [x] `Artifact.from_dict` et `TransformContract.from_dict` utilisent ce
  contrôle pour `extensions`; leurs champs `metadata` restent distincts.
- [x] Les constructors directs n’appellent pas le nouveau contrôle.
- [x] `git diff --check`, revue AST du helper/appels et comparaison statique du
  motif/code avec les deux schémas sont effectués après fusion.
- [x] Le parsing statique des 14 manifestes d’exemple et des schémas JSON
  concernés réussit; aucune donnée d’exemple n’a changé.
- [x] Aucun test logiciel n’est créé ou exécuté pendant J100.

## Vérifications comportementales différées

- [ ] **Différé :** transmettre des namespaces conformes associés à des objets
  et confirmer leur acceptation par les deux parseurs.
- [ ] **Différé :** essayer les noms sans point, avec majuscules ou autrement
  hors motif, puis les valeurs scalaires, listes et `null`; chaque cas doit
  échouer.
- [ ] **Différé :** confirmer qu’un objet d’extension conserve sans
  restriction ses clés et valeurs internes conformes aux types de mapping.
- [ ] **Différé :** confirmer que `Artifact.metadata`,
  `PluginDescriptor.metadata` et les constructors directs gardent leur
  comportement.
- [ ] **Différé :** exécuter des tests uniquement après évaluation et validation
  explicite du gate de maturité.
