# Grille d’acceptation statique — priorités de routes J62

Cette grille porte sur la sélection déterministe des routes du planificateur.
Elle sert à la revue statique des changements intégrés; elle n’ajoute ni
n’exécute de test logiciel. Les cases statiques ne seront cochées qu’après
intégration et comparaison du planner, du schéma, des rapports et de la
documentation. Les vérifications comportementales restent différées.

Le futur test média de l’artiste reste plafonné à **5,00 USD tout compris**.
Ce budget est une contrainte du plan de ce test, pas un coût fictif de route ni
une garantie de dépense réelle.

## Interface et ordre lexicographique

- [x] L’appelant peut fournir un ordre de priorités explicite à la
  planification, par le mécanisme de politique existant (`resource_policy` /
  `--policy-json`), avec une liste non vide de priorités connues et sans
  doublons; une valeur inconnue ou mal formée est refusée.
- [x] Les critères acceptés sont ceux réellement pris en charge par le planner
  et le schéma (attendus : `blockers`, `preservation`, `external_cost`,
  `duration`, `peak_memory`, `steps`). L’ordre fourni est comparé
  lexicographiquement; aucun score pondéré, conversion en score opaque ou
  coût monétaire fictif n’est utilisé.
- [x] L’absence de préférence conserve le classement historique documenté
  (`blockers`, puis coût externe comparable, puis durée), pour limiter les
  ruptures de compatibilité.
- [x] Les routes à égalité selon les préférences ont un départage structurel
  stable, indépendant de l’ordre d’enregistrement des contrats. Le même ordre
  de priorités et les mêmes tie-breaks s’appliquent aux propositions bloquées.
- [x] La sortie de plan expose l’ordre effectif utilisé, y compris le profil
  par défaut quand aucune préférence n’a été fournie, afin de rendre le
  classement consultable et reproductible.

## Sémantique des priorités et contrat

- [x] `preservation` utilise les champs de réversibilité et de pertes déclarés
  par les contrats, selon un ordre explicite et documenté; cela ne modifie ni
  ne réinterprète les contrats de pertes eux-mêmes.
- [x] `external_cost` compare uniquement les coûts comparables dans une même
  devise et ne traite pas un montant inconnu ou une devise incomparable comme
  un coût nul favorable.
- [x] `duration` utilise la durée estimée déclarée par les étapes, sans la
  présenter comme une durée observée.
- [x] `peak_memory` compare le pic maximal requis par étape (pas la somme des
  mémoires des étapes séquentielles); le traitement des valeurs inconnues est
  explicite et déterministe.
- [x] `blockers` et `steps` ont une sémantique définie; leur ordre n’est pas
  implicitement mélangé à des pondérations non documentées.
- [x] Si la politique est sérialisée dans un manifeste, le schéma strict
  accepte le champ optionnel avec les mêmes enums, l’unicité et les limites que
  le parseur; les manifestes historiques sans ce champ restent valides.
- [x] Pour un manifeste persisté, `ProjectStore` accepte `resource_policy.route_priorities`
  avec exactement les six enums, une liste non vide de 1 à 6 valeurs uniques et
  des types stricts; il refuse valeurs nulles, inconnues ou mal typées, tout en
  conservant la compatibilité des manifestes historiques où le champ est omis.

## Documentation et revue statique

- [x] Les guides décrivent les noms des priorités, l’ordre par défaut, le
  comportement d’un ordre personnalisé, les tie-breaks et les limites des
  coûts/durées/mémoires déclarés.
- [x] La comparaison conceptuelle à NetworkX est citée comme inspiration de
  poids choisis par l’appelant; licence BSD-3-Clause vérifiée, sans copie de
  code ni dépendance ajoutée.
- [x] Après intégration, la revue statique confirme l’alignement planner,
  `ResourcePolicy`, schéma de manifeste, CLI/service, sortie de plan,
  documentation et cette grille; `git diff --check` et les parsings statiques
  permis sont consignés. Aucun contrôle comportemental n’est revendiqué.

## Vérifications comportementales différées

- [ ] **Différé :** deux routes où chaque priorité choisit un gagnant
  différent; vérifier les permutations lexicographiques et l’ordre reporté.
- [ ] **Différé :** absence de préférence conserve le classement historique;
  manifeste ancien sans `route_priorities` reste lisible.
- [ ] **Différé :** même graphe avec ordre d’enregistrement de contrats
  inversé produit le même choix en cas d’égalité; vérifier aussi le chemin
  bloqué.
- [ ] **Différé :** chemins réversibles/irréversibles et profils de pertes
  `none`, `known_loss`, `lossy`, `unknown` respectent l’ordre documenté sans
  changer les blockers ou les contrats de pertes.
- [ ] **Différé :** coût inconnu ou de devise non comparable, durée absente,
  mémoire absente, pics mémoire par étapes et tie-breaks; confirmer le
  comportement fail-closed/documenté et que la mémoire séquentielle utilise
  le maximum, pas la somme.
- [ ] **Différé :** priorités dupliquées, inconnues, vides ou au-delà des
  limites sont rejetées sans exécution de plugin.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/provider,
  SSH, modèle, média ou Vast; ces actions restent hors du jalon.
