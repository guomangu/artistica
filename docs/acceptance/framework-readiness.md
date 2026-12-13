# Grille de maturité avant l’essai média

Cette grille fixe les conditions permettant de passer du développement à la
phase de validation concrète prévue par le `CAHIER_DES_CHARGES.md`. Elle relie
chaque condition de fin à des preuves locales à examiner. La présence d’un
chemin de fichier indique une cible de revue, pas une preuve que la condition
est déjà satisfaite.

## États de validation

- **Revue statique** : lire les contrats, schémas, code et documentation
  correspondants, sans lancer le framework ni ses exemples.
- **Non évalué** : aucune conclusion de maturité n’est enregistrée ici. Toutes
  les lignes de conditions ci-dessous restent dans cet état jusqu’à une revue
  datée et référencée.
- **`DEFERRED_USER`** : tests, exécution de bout en bout, parcours UI et
  comportement réel restent réservés à la phase d’essai post-développement déjà
  prévue; ils ne sont pas évalués par cette grille.

J84 ne conclut pas que le framework est mature ni que le gate est passé. Les
états du développement doivent être relus dans la `ROADMAP.md` actuelle au
moment de décider du passage.

## Conditions de fin du cahier des charges

| Condition de fin | Preuves locales attendues pour la revue statique | État actuel | Validation comportementale |
| --- | --- | --- | --- |
| Noyau du framework | `src/owow/__init__.py`, `src/owow/operator/service.py`, `src/owow/storage/store.py`, `src/owow/runtime/engine.py`; vérifier les contrats centraux de projet, artefact et exécution bornée. | Non évalué | `DEFERRED_USER` |
| Contrats de plugins | `src/owow/adapters/base.py`, `src/owow/adapters/media/contracts.py`, `src/owow/schemas/adapter-manifest.schema.json`, `docs/usage/plugin-development.md`; vérifier capacités, formats, limites et dépendances optionnelles documentées. | Non évalué | `DEFERRED_USER` |
| Graphe de transformations bidirectionnel | `src/owow/graph/types.py`, `src/owow/graph/planner.py`, `src/owow/graph/registry.py`, `docs/architecture/content_graph_contract.md`, `docs/architecture/workflows_bidirectionnels.md`; vérifier les directions, prérequis, coûts, pertes et possibilités de composition. | Non évalué | `DEFERRED_USER` |
| Reprise et provenance | `src/owow/runtime/engine.py`, `src/owow/storage/store.py`, `src/owow/storage/hashing.py`, les schémas `project-manifest`, `artifact`, `transform-run` et `plan-pause-request`; vérifier historique, empreintes, checkpoints, cache déterministe lorsqu’il est possible et immutabilité des sources humaines. | Non évalué | `DEFERRED_USER` |
| Adaptateurs déterministes documentés | `src/owow/adapters/`, `examples/plugins/`, `docs/usage/adapters.md` et guides des adaptateurs; vérifier les formats pris en charge, les résultats déterministes annoncés, les pertes, limites et prérequis. | Non évalué | `DEFERRED_USER` |
| Interface utilisateur finale | `src/owow/operator/cli.py`, `src/owow/operator/service.py`, `src/owow/presentation/`, `docs/usage/operator.md`; vérifier le parcours opérateur complet et la cohérence des commandes, rapports et erreurs. | Non évalué | `DEFERRED_USER` |
| Consignes d’installation | `pyproject.toml`, `docs/usage/installation.md`, les instructions d’installation du `README.md`; vérifier prérequis, dépendances facultatives, installation du noyau et limites documentées. | Non évalué | `DEFERRED_USER` |

Le contrôle statique ne démontre ni l’exécution correcte des conversions, ni la
qualité des livrables, ni la compatibilité effective avec une machine donnée.
Le socle doit aussi rester conforme aux exigences transversales du cahier des
charges : sources humaines protégées, chargement de plugins explicite, formats
opaques conservables, absence de téléchargement automatique de modèles et
absence de dépendances GPU dans le noyau.

## Gate objectif de transition

La phase d’essai concret ne peut être ouverte que si chaque condition suivante
est vérifiée et consignée dans une révision ultérieure de cette grille :

- [ ] Aucun jalon de **développement** n’a le statut `PENDING`, `IN_PROGRESS` ou
  `FAILED` dans la `ROADMAP.md` actuelle. Le jalon d’essai du clip, s’il est
  toujours `BLOCKED` parce que l’essai est réservé à la phase suivante, ne
  compte pas comme un jalon de développement; tout autre blocage doit être
  résolu ou explicitement reclassé avant le passage.
- [ ] Les sept conditions de fin du cahier des charges ci-dessus ont chacune
  des preuves locales précises, une revue statique datée et aucune incohérence
  connue entre contrats, code et documentation.
- [ ] La revue statique confirme que le plan et les garde-fous du test concret
  sont prêts à être utilisés; cette confirmation n’est pas une validation du
  comportement réel.
- [ ] Les validations comportementales restent identifiées comme
  `DEFERRED_USER` jusqu’à l’ouverture de la phase d’essai post-développement
  déjà prévue. Elles ne sont ni présumées réussies ni nécessaires pour déclarer
  le développement terminé.

Un seul statut de développement actif ou en échec, une condition de fin sans
preuve statique référencée, ou une incohérence non résolue maintient le gate
fermé. Cette grille ne marque actuellement aucune condition comme satisfaite.

## Plan de l’essai concret après le gate

Ce qui suit décrit une préparation future; aucune offre, média, instance ou
connexion n’est examinée ou utilisée pendant J84.

1. Avant toute création Vast, figer un plan complet, ses dépendances et ses
   livrables; préparer localement scripts, environnement, étapes CPU, tailles
   d’entrées/modèles/sorties, durées et créneaux de revue/corrections. Établir
   l’inventaire des frais fixes et variables, sans supposer qu’un frais omis
   vaut zéro.
2. À l’instant du lancement seulement, obtenir un devis frais et vérifier sa
   validité, les tarifs compute, stockage, ingress/egress, les coûts externes,
   le téléchargement et la durée totale. Comparer les dépenses déjà engagées
   pour ce job **plus** la prévision complète de cette session **plus sa réserve**
   au plafond global : le cumul doit rester ≤ **5,00 USD tout compris**. Une
   reprise ou une nouvelle session ne remet pas les dépenses antérieures à zéro.
   Si un tarif ou un frais nécessaire manque, si le devis est périmé, ou si le
   cumul dépasse 5,00 USD, ne créer aucune instance.
3. Si le gate et le devis autorisent l’essai, réaliser un seul rush continu
   on-demand : pas de pause ou d’arrêt entre étapes; installer le setup et
   télécharger les modèles une seule fois, puis les garder chauds pour les
   prévisualisations et corrections. Prévoir à l’avance un nombre borné de
   rondes de correction et une fenêtre de revue utilisateur, sans attente
   indéfinie.
4. Dès chaque étape, copier les sorties et intermédiaires nécessaires sur le
   PC sous `workspace/media/NN_<stage>`. Conserver pour chaque étape les
   paramètres, prompts, versions, licences, hashes, tailles, logs utiles,
   checkpoints et un manifeste. Vérifier localement les octets et hashes avant
   de détruire la location. `Stop` ou `Pause` ne remplace pas `Destroy` pour
   terminer les frais de stockage.
5. Si une étape doit être corrigée après destruction, repartir des fichiers
   locaux et reprendre au nœud concerné avec seuls ses descendants dépendants;
   tout nouvel usage distant exige un nouveau devis et le respect du même
   plafond global de 5,00 USD.

Le plafond est une règle de décision pour ne pas lancer lorsque l’estimation le
dépasse; cette grille ne prétend pas qu’un service fournisseur fournit un cap
de facturation atomique ni qu’une destruction est garantie en cas de panne.
