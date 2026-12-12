# Roadmap OWOW — framework universel de contenu

- [x] **Jalon 1 — Architecture bidirectionnelle & contrats** (`DONE`)
  - Définir les artefacts universels, capacités de plugins, transformations
    aller/retour, provenance, immutabilité humaine et limites de réversibilité.
    Livré : contrat de graphe, workflows et 4 schémas JSON; contrôle statique
    propre. Les validations d'exécution restent différées jusqu'à la fin.
- [x] **Jalon 2 — Noyau du graphe & registre de projets** (`DONE`)
  - Planification de chemins, manifestes, checkpoints, cache et reprise à toute
    étape; aucun lancement du projet pendant le développement. Livré : moteur
    de planification, registre de plugins, stockage JSON/SQLite et formateur;
    revue statique propre, exécutions différées.
- [ ] **Jalon 3 — Adaptateurs déterministes multimodaux** (`IN_PROGRESS`)
  - Construire un socle utile pour texte, images, audio, vidéo, 3D/CAO et
    documents, avec dépendances optionnelles et extraction/création déclarées.
- [ ] **Jalon 4 — Interface opérateur & expérience de plugin** (`PENDING`)
  - Fournir des commandes/workflows cohérents, inspection des transformations,
    prévisualisation des changements et aide à l'ajout de formats.
- [ ] **Jalon 5 — Qualité, sécurité & préparation à la validation** (`PENDING`)
  - Finaliser les contrôles statiques, la documentation et les critères de
    validation. L'exécution et les tests automatisés attendront la fin du
    développement, conformément à la demande utilisateur.
- [ ] **Cycle d'amélioration continue** (`PENDING`)
  - Après chaque version complète, auditer les défauts et améliorer seulement
    les points utiles; ne pas ajouter de fonctionnalités décoratives.

## Contraintes permanentes

- Aucun modèle d'IA ni instance VastAI pendant le développement.
- Ne pas lancer le projet ni les tests avant la fin du développement.
- Concevoir le workflow comme un graphe orientable et composable, pas comme un
  tunnel T0→T9 uniquement.
- Le white paper est une spécification produit subordonnée à ces contraintes.
