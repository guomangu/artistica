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
- [x] **Jalon 8 — Enregistrement local d'artefacts humains** (`DONE`)
  - Ajouter `owow --project PATH artifact add` pour enregistrer un fichier
    régulier déjà présent dans le projet, avec métadonnées explicites ou une
    description opaque prudente. Calculer taille et SHA-256 par blocs, refuser
    URI distantes, liens symboliques, chemins hors projet et conflits, puis
    conserver `owner=human`, `locked=true`, `overwrite_policy=never`. Ne pas
    copier, modifier ou supprimer les octets source. Le rapport CLI omet le
    chemin. Compléter guide et grille; validations fonctionnelles
    `DEFERRED_USER`. Priorité : I=10, A=10, E=5, S=20; sans cette étape, le
    premier parcours exigeait encore un script Python après `init`. Livré :
    commande `artifact add`, API stockage fd-relative et SHA-256 streaming,
    protection contre chemins/symlinks/hardlinks gérés, verrou humain, rapport
    filtré, guide et grille statique. Revue statique achevée; validations
    comportementales `DEFERRED_USER`.
- [ ] **Validation comportementale après achèvement** (`DEFERRED_USER`)
  - Tests, exécution locale et intégrations de médias ne seront lancés qu'après
    la fin du développement et sur demande ultérieure de l'utilisateur.
- [ ] **Cycle d'amélioration continue** (`IN_PROGRESS`)
  - Cycle post-J6 terminé avec J7 : bootstrap `init` (I=9, A=9, E=2,
    S=40,5). Nouvel audit post-J7 : préserver graphe bidirectionnel, provenance,
    verrous humains, consentement et limites locales; défaut restant — aucun
    chemin CLI pour enregistrer un fichier source après `init`. Aucun
    `BENCHMARKS.md` ni benchmark configuré dans `.env`; sources consultées :
    [DVC](https://github.com/treeverse/dvc) (Apache-2.0) et sa commande
    [`dvc add`](https://doc.dvc.org/command-reference/add), qui suit fichiers
    par métadonnées et checksum. OWOW réutilisera seulement l'idée de registre
    explicite avec hash, adapté à son SHA-256, son stockage local et ses verrous
    humains; aucun code, cache, asset ou dépendance DVC n'est repris. La copie
    récursive de dossiers (I=7, A=8, E=8, S=7) est différée pour contenir
    complexité et comptage; l'import distant (I=6, A=4, E=9, S=2,7) est rejeté
    car A<5 et contraire aux contraintes de coût/téléchargement. L'inspiration
    locale Musicamical n'a pas de licence globale vérifiée.

## Contraintes permanentes

- Aucun modèle d'IA ni instance VastAI pendant le développement.
- Ne pas lancer le projet ni les tests avant la fin du développement.
- Concevoir le workflow comme un graphe orientable et composable, pas comme un
  tunnel T0→T9 uniquement.
- Le white paper est une spécification produit subordonnée à ces contraintes.
