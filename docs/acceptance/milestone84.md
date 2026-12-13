# Grille d’acceptation statique — seuil de maturité du framework J84

Cette grille complète [`framework-readiness.md`](framework-readiness.md). Elle
lie les conditions de fin du cahier des charges à des preuves locales attendues
et sépare leur revue statique des validations comportementales réservées à la
phase suivante. Elle ne déclare ni le framework mature ni une condition déjà
réussie.

Le futur essai concret reste conditionnel et bloqué. Son plafond global, calcul,
stockage, transferts, téléchargement, corrections et revue inclus, reste de
**5,00 USD tout compris**. J84 ne lit ni ne traite de média, n’obtient aucun
devis live, n’appelle aucune API, n’utilise pas SSH et ne crée aucune instance.

## Conditions de fin à relier aux preuves

Chaque statut ci-dessous est **NON ÉVALUÉ** pour la fin du framework. Les
chemins sont des emplacements de preuve attendue, pas une affirmation de
complétude ou de qualité. Une revue ultérieure devra examiner les contrats et
la documentation, puis les comportements resteront à vérifier dans la phase
explicitement réservée.

| Condition du `CAHIER_DES_CHARGES.md` | Preuves locales attendues | État |
| --- | --- | --- |
| Noyau du framework | `src/owow/`, notamment graph, opérateur, runtime, stockage et présentation; `pyproject.toml`; contrats et schémas de `src/owow/schemas/` | [ ] NON ÉVALUÉ |
| Contrats de plugins | `src/owow/adapters/base.py`, `src/owow/graph/types.py`, schémas d’adaptateur et de transformation, `docs/usage/plugin-development.md`, manifestes d’exemples sous `examples/plugins/` | [ ] NON ÉVALUÉ |
| Graphe de transformations bidirectionnel | `src/owow/graph/`, `docs/architecture/content_graph_contract.md`, `docs/architecture/workflows_bidirectionnels.md`, `docs/usage/graph-planning.md` | [ ] NON ÉVALUÉ |
| Reprise et provenance | `src/owow/runtime/`, `src/owow/storage/`, schémas de runs/checkpoints, `docs/usage/execution.md`, revues statiques de stockage et de runtime | [ ] NON ÉVALUÉ |
| Adaptateurs déterministes documentés | `src/owow/adapters/`, manifestes d’adaptateurs et guides `docs/usage/*`; vérifier capacités, formats, limites, pertes, dépendances et preuve attendue par adaptateur | [ ] NON ÉVALUÉ |
| Interface utilisateur finale | `src/owow/operator/`, `src/owow/presentation/`, parcours documentés dans `README.md` et `docs/usage/operator.md`; vérifier les erreurs, confirmations et états d’échec | [ ] NON ÉVALUÉ |
| Consignes d’installation | `pyproject.toml`, `docs/usage/installation.md`, instructions d’installation et de premier projet dans `README.md` | [ ] NON ÉVALUÉ |

## Seuil objectif avant la phase d’essai

Le passage du développement à la préparation de l’essai concret n’est
envisageable qu’après vérification de chacun des points suivants :

- [ ] Aucun jalon de **développement** n’a le statut `PENDING`, `IN_PROGRESS` ou
  `FAILED`. Le jalon explicitement réservé à l’essai du clip peut rester
  `BLOCKED` avant cette transition et n’est pas compté comme travail de
  développement; tout autre blocage doit être résolu ou explicitement
  reclassé.
- [ ] Les sept conditions de fin ci-dessus ont chacune des preuves locales
  identifiées dans la grille readiness et ont fait l’objet d’une revue statique
  de cohérence entre code, contrats et documentation.
- [ ] Les limites et pertes sont décrites sans promettre qu’un format est
  compris sans adaptateur compatible; les adaptateurs déterministes, leurs
  dépendances et leurs capacités sont documentés.
- [ ] Les validations comportementales, de charge, médias et interface ne sont
  pas présentées comme réussies : elles restent à vérifier pendant la phase
  post-développement déjà réservée, après le gate et le devis frais requis.

**État J84 :** le seuil n’est pas déclaré atteint par cette grille. L’état réel
du backlog et chacune des preuves doivent être contrôlés au moment de la
transition.

## Plan conditionnel de l’essai concret

Cette section fixe des garde-fous de préparation; elle n’autorise ni devis ni
lancement maintenant.

1. Préparer et figer localement un plan complet propre au livrable : graphe des
   étapes et dépendances, fichiers et volumes, espace disque, outils et modèles
   avec versions et licences, paramètres, prompts, scripts, durées, transferts,
   revue et temps de corrections.
2. À la phase d’essai, obtenir un devis hôte frais et vérifier l’inventaire des
   coûts. Calculer compute, stockage, ingress/egress, téléchargements, setup,
   corrections et réserve. Comparer les dépenses déjà engagées pour le job,
   plus la prévision complète de la session, plus sa réserve au plafond global;
   une reprise ne remet pas les dépenses antérieures à zéro. **Aucune instance
   ne démarre si ce cumul dépasse 5,00 USD, ou si un tarif ou un coût requis
   manque.** Le plafond n’est pas une garantie atomique de facture.
3. Planifier une seule session on-demand continue, sans pause ni arrêt entre
   les étapes. Préparer l’installation et les téléchargements à l’avance;
   récupérer chaque modèle/setup une seule fois, le garder chaud, puis
   effectuer l’analyse, la génération, les corrections bornées et la
   finalisation dans cette session.
4. Dès qu’une étape produit un résultat, le sauvegarder sur le PC sous
   `workspace/media/NN_<étape>` avec ses intermédiaires, paramètres, prompts,
   versions, licences, hashes, journaux utiles et manifeste. Vérifier les
   fichiers et empreintes localement avant destruction de l’instance.
5. Ne détruire l’instance qu’après vérification de la copie locale finale et
   des intermédiaires requis. Pour reprendre après destruction, repartir des
   fichiers locaux au nœud du graphe affecté et recalculer seulement ses
   descendants dépendants; toute nouvelle session nécessite un nouveau devis
   et un recalcul du budget restant.

## Revue statique du livrable J84

- [x] Les sept conditions finales exactes du cahier des charges sont mappées à
  des preuves locales attendues; chacune reste explicitement **NON ÉVALUÉE**.
- [x] Les grilles ne déclarent ni maturité acquise ni gate passé; le seuil
  précise les statuts à contrôler et l’exclusion du clip `BLOCKED` intentionnel.
- [x] Le plan futur exige un devis frais et l’inventaire des frais; le cumul
  engagé + prévision complète + réserve reste ≤ **5,00 USD** sans remise à zéro
  sur reprise. Aucune garantie de facture atomique n’est annoncée.
- [x] La session continue, la préparation/modèles uniques, les corrections
  bornées, l’archive locale et la destruction après vérification sont
  documentées.
- [x] Le lien README vers la grille readiness est présent dans `Validations`.
- [x] Ces cases attestent uniquement la présence et la cohérence statique des
  documents, pas la réalisation des conditions de maturité.

## Vérifications comportementales différées

- [ ] **Différé :** preuve de fonctionnement de chacune des sept conditions de
  fin et cohérence de l’interface dans les parcours réels.
- [ ] **Différé :** installation propre, tests, imports et exécution de bout en
  bout du framework après clôture du développement.
- [ ] **Différé :** essai média concret, disponibilité et qualité des modèles,
  synchronisation éventuelle, transferts, temps d’exécution, corrections,
  contrôle des coûts en direct et destruction effective d’une instance.
- [ ] **Différé :** tout accès au média, devis/API/Vast, SSH, téléchargement,
  modèle, traitement ou instance; ces actions n’ont pas lieu pendant J84.
