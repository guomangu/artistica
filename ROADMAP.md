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
- [x] **Jalon 3 — Adaptateurs déterministes multimodaux** (`DONE`)
  - Définir un socle utile pour texte, images, audio, vidéo, 3D/CAO et
    documents, avec dépendances optionnelles et capacités explicites. Livré :
    dix handlers déterministes texte/JSON/CSV/SVG, sondages structurels bornés
    PNG/JPEG/WAV/glTF/GLB/STL et inventaire lazy des plugins. Les codecs,
    rendus vidéo et décodages 3D restent des plugins facultatifs indisponibles.
    Revue statique propre; aucun test ni lancement.
- [x] **Jalon 4 — Moteur d'exécution multimodal borné et reprise** (`DONE`)
  - Exécuter explicitement les étapes planifiées, relier les ports aux artefacts,
    écrire sorties et provenance, enregistrer chaque étape et reprendre un plan
    depuis un checkpoint. Livré : runtime explicite, batches multi-sorties,
    quotas, approbations par digest, checkpoints vérifiés, publication no-clobber
    progressive et reprise sûre des runs interrompus. Revue statique achevée;
    aucun test, import ou lancement. Les opérations multimédias restent
    facultatives et dépendent des plugins disponibles.
- [x] **Jalon 5 — Interface opérateur, lifecycle plugins & réutilisation** (`DONE`)
  - Fournir les commandes de découverte, aperçu, planification, consentement,
    exécution, pause/reprise et export, avec kit de création de plugins et
    exemples bidirectionnels couvrant texte, vidéo et 3D via le graphe. Relier
    explicitement les entrypoints consentis aux handlers; fournir un
    `ExecutionContext` et une clé d'idempotence stable avant d'autoriser les
    effets de bord; intégrer le cache inter-runs uniquement lorsque hashes,
    versions, provenance et sorties vérifiées concordent. Les codecs/IA restent
    optionnels et désactivés pendant le développement. Livré : CLI/service,
    activation liée au fingerprint, gate approbation exact, pause sûre,
    `skipped_cache` persistant et grilles d'acceptation. Revue statique achevée;
    les validations comportementales restent différées.
- [x] **Jalon 6 — Packaging reproductible, sécurité & préparation à la livraison** (`DONE`)
  - Auditer les frontières d'import, chemins, fichiers, limites mémoire, coûts,
    provenance et extensions; compléter les guides, l'inventaire des capacités
    natives/optionnelles et la grille de validation différée. Ajouter un
    `pyproject.toml`, un chemin d'installation sans dépendance multimédia lourde
    et des instructions reproductibles pour checkout et environnement installé;
    documenter les limites de confinement et vérifier statiquement les messages,
    schémas, licence des inspirations et parcours de démarrage. Livré : paquetage
    Python sans dépendance runtime, six schémas installés comme ressources,
    guides checkout/installation, audits chemins/stockage/plugins et grille
    d'acceptation. Revue statique achevée; aucun import ou lancement d'OWOW,
    aucun test, build ou installation. Les validations comportementales restent
    `DEFERRED_USER`.
- [x] **Jalon 7 — Initialisation CLI d'un premier projet** (`DONE`)
  - Ajouter une commande `owow --project PATH init` qui crée le manifeste
    versionné et le registre SQLite avec des valeurs sûres par défaut, sans
    écraser un dossier, manifeste ou registre existant. Documenter checkout et
    installation. Livré : identifiant et titre dérivés/surchargés, politiques
    humaines et ressources prudentes, création stricte no-clobber, messages
    filtrés, guide et grille statique. Les validations comportementales restent
    `DEFERRED_USER`; aucun test, build, import ou lancement d'OWOW.
    Priorité du cycle : I=9, A=9, E=2, S=40,5; la friction observée est
    l'obligation d'écrire un script Python avant la première commande opérateur.
- [ ] **Validation comportementale après achèvement** (`DEFERRED_USER`)
  - Tests, exécution locale et intégrations de médias ne seront lancés qu'après
    la fin du développement et sur demande ultérieure de l'utilisateur.
- [ ] **Cycle d'amélioration continue** (`IN_PROGRESS`)
  - Audit après J6 : forces à préserver — graphe bidirectionnel, provenance,
    consentement explicite et bornes locales; défaut DX — aucun `init` CLI.
    Sources consultées : [Dagster](https://github.com/dagster-io/dagster)
    (Apache-2.0) pour lineage d'assets, [Node-RED](https://github.com/node-red/node-red)
    (Apache-2.0) pour partage de flows JSON, [ComfyUI](https://github.com/Comfy-Org/ComfyUI)
    (GPL-3.0) pour sous-graphes réutilisables. Idées reportées : import/export
    de workflows (I=7, A=9, E=5, S=12,6) et éditeur de sous-graphes (I=6, A=8,
    E=6, S=8), faute de besoin immédiat et d'interface graphique. Aucun code,
    asset ou modèle n'est repris; l'inspiration locale Musicamical n'a pas de
    licence globale vérifiée.

## Contraintes permanentes

- Aucun modèle d'IA ni instance VastAI pendant le développement.
- Ne pas lancer le projet ni les tests avant la fin du développement.
- Concevoir le workflow comme un graphe orientable et composable, pas comme un
  tunnel T0→T9 uniquement.
- Le white paper est une spécification produit subordonnée à ces contraintes.
