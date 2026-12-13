# Grille d’acceptation statique — estimations de route J85

Cette grille vérifie statiquement le classement des estimations inconnues dans
les priorités `duration` et `peak_memory`. Elle ne constitue pas un test
comportemental et n’affirme pas que les parcours ont été exécutés. Les champs
d’estimation absents restent inconnus; ils ne représentent jamais une valeur
nulle ou gratuite.

Le futur essai concret du clip reste soumis au plafond distinct de
**5,00 USD tout compris**. J85 n’obtient aucun devis et n’exécute aucun travail
média, plugin ou étape distante.

## Contrat de classement

- [x] Quand `duration` figure dans `route_priorities`, comparer d’abord le
  nombre d’étapes dont `estimated_seconds` est absent; une route complètement
  estimée précède une route incomplète.
- [x] Entre routes ayant le même nombre de durées inconnues, comparer la somme
  des seules durées déclarées. Une valeur absente n’est pas remplacée par zéro.
- [x] Quand `peak_memory` figure dans `route_priorities`, une étape sans
  `cost_profile.peak_memory_mb` est inconnue même si
  `requirements.minimum_memory_mb` est déclaré.
- [x] Pour la mémoire, comparer d’abord le nombre d’étapes avec un pic inconnu,
  puis le maximum connu des valeurs `max(minimum_memory_mb, peak_memory_mb)`;
  les étapes inconnues ne sont pas interprétées comme des pics nuls.
- [x] Les critères ci-dessus ne sont ajoutés que si leur métrique est choisie;
  l’omission de `duration` ou `peak_memory` n’influence pas le classement.
- [x] Le même comparateur lexicographique s’applique à la recherche normale,
  à la recherche de candidats bloqués et au choix du candidat bloqué final.
- [x] Les autres métriques, leur ordre, les blockers et les IDs de métriques
  restent inchangés. Aucun score pondéré ou coût synthétique n’est introduit.
- [x] Les contrats sans estimation gardent leurs champs `None` dans les objets
  de plan. La sérialisation actuelle omet les champs `None` du profil de coût;
  une clé `estimated_seconds` ou `peak_memory_mb` absente signifie « inconnu »
  et ne doit pas être présentée comme zéro.
- [x] Si toutes les routes candidates ont des estimations inconnues pour une
  priorité donnée, la route choisie reste explicitement incertaine; le
  départage par les valeurs connues et la clé structurelle ne transforme pas
  l’absence de données en garantie de meilleure durée ou mémoire.

## Revue statique à l’intégration

- [x] Lire le helper de priorité et confirmer qu’il calcule les deux métriques
  à partir des étapes et distingue le compte d’inconnues des agrégats connus.
- [x] Confirmer que les parcours normal et bloqué appellent le même helper et
  que la clé de déduplication d’état ne supprime pas une route ayant un meilleur
  classement applicable.
- [x] Confirmer que les plans conservent les estimations manquantes comme
  inconnues et que les autres priorités et blockers ne changent pas.
- [x] Relire les guides et vérifier qu’ils ne disent plus que l’absence compte
  pour zéro; toute incertitude lorsque toutes les routes sont incomplètes est
  clairement documentée.
- [x] Vérifier uniquement les diffs, l’AST du module concerné et les documents.
  Aucun test logiciel n’est ajouté ou lancé pour J85.

## Vérifications comportementales différées

- [ ] **Différé :** comparer une route complète et une route partiellement
  estimée, y compris les égalités sur le nombre d’inconnues, pour durée et
  mémoire.
- [ ] **Différé :** vérifier qu’un minimum mémoire déclaré avec un pic absent
  reste inconnu et ne passe pas avant une route entièrement estimée.
- [ ] **Différé :** vérifier les permutations de `route_priorities`, leur
  omission, les égalités structurelles et les résultats de la recherche
  normale et des candidats bloqués.
- [ ] **Différé :** confirmer la représentation de l’inconnu dans les sorties
  sérialisées et le maintien des contrats historiques.
- [ ] **Différé :** tests, build, import/runtime OWOW, API/Vast, SSH, modèles,
  téléchargements, médias et instance distante; rien de cela n’est exécuté
  pendant le développement.
