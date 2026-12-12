# Installation et premier projet

## Cible de packaging

Le packaging J6 déclare la distribution `owow-content-framework` version
`0.1.0`, Python `>=3.10`, le module importable `owow` et la commande console
`owow`. Le seul prérequis de build prévu est `setuptools==75.8.0`; le noyau
n'a aucune dépendance Python d'exécution. Aucun extra audio, vidéo, image, 3D,
GPU ou IA n'est installé par le paquet central. Ces opérations relèvent des
plugins et de leurs dépendances déclarées séparément.

Les schémas JSON canoniques sont des ressources du paquet sous
`owow/schemas/`; ils sont installés avec le package sans copie séparée à la
racine. Le runtime et les outils d'intégration peuvent lire les mêmes contrats
depuis l'installation.

**L'installation, le build et les commandes restent non vérifiés.** La
configuration décrit le paquet; elle n'a pas été installée ou construite
pendant le développement. N'exécute pas ces étapes avant la demande ultérieure
de validation concrète du projet.

## Depuis un checkout

Le dépôt utilise `src/`. Depuis sa racine, configure le chemin d'import dans
le shell courant :

```sh
export PYTHONPATH=src${PYTHONPATH:+:$PYTHONPATH}
```

Les commandes du checkout s'écrivent ensuite sous cette forme :

```sh
python -m owow --project ./mon-projet discover
python -m owow --project ./mon-projet preview --sources ARTIFACT_ID --target-json '{"kind":"text_document","media_type":"text/plain","format":"utf-8"}'
```

Ces exemples n'ont pas été invoqués. Le deuxième exemple ne produit un chemin
que si un artefact source et un contrat compatible sont déjà enregistrés.

## Installer le paquet

Quand l'exécution sera autorisée, la procédure visée est une installation
isolée :

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
owow --project ./mon-projet discover
```

Ces commandes sont des instructions, pas une preuve d'installation réussie.
Le backend de build épinglé est `setuptools==75.8.0`; l'installation peut
résoudre ce prérequis de build selon l'environnement pip. OWOW n'installe pas
automatiquement les dépendances des plugins. Pour un checkout sans installer
le paquet, utilise `PYTHONPATH=src` et `python -m owow`.

## Créer le registre d'un projet

Le CLI ne fournit pas encore de commande `init`. Il attend un répertoire de
projet dont le registre SQLite et le manifeste versionné sont initialisés.
L'API locale correspondante est `ProjectStore.initialize`; voici la forme
minimale du manifeste conforme à
[`project-manifest.schema.json`](../../src/owow/schemas/project-manifest.schema.json) :

```python
from owow.storage import ProjectStore

ProjectStore("./mon-projet").initialize(
    {
        "schema_version": "1.0.0",
        "project_id": "mon-projet",
        "title": "Mon projet de contenu",
        "created_at": "2026-01-01T00:00:00Z",
        "artifact_ids": [],
        "desired_outputs": [],
        "human_input_policy": {
            "default_locked": True,
            "overwrite_mode": "never",
            "unlock_requires_explicit_action": True,
        },
    }
)
```

Ce fragment documente l'API; il n'a pas été importé ni exécuté. Il crée un
registre vide, pas un artefact média. La protection des entrées humaines est
activée par défaut. Le dépôt ne fournit pas encore de commande opérateur pour
initialiser ce premier manifeste.

## Capacités et parcours

Les contrats natifs présents couvrent les transformations structurelles de
texte/JSON/CSV/SVG. Les adaptateurs média natifs ne sondent que des signatures
et métadonnées structurelles bornées : ils ne décodent pas les images ou
l'audio et ne rendent ni vidéo ni scène 3D. Les formats inconnus restent des
artefacts opaques et exportables.

Exemple conditionnel de création :

```text
brief texte verrouillé
  → plugin d'analyse vers une spécification (interprétation estimative)
  → plugin de synthèse vers une scène 3D
  → plugin renderer/codec vers une vidéo
```

Exemple conditionnel de déconstruction :

```text
scène 3D verrouillée → plugin renderer/codec → vidéo
  → plugin d'extraction → métadonnées et images échantillonnées
  → plugin OCR/vision éventuel → texte estimatif
```

Ces chaînes ne sont pas livrées comme convertisseurs universels. Chaque
flèche exige un contrat déclaré et un handler compatible, ses prérequis, un
consentement explicite et une politique de ressources qui l'autorise. Une
vidéo plate ne reconstitue pas la géométrie 3D d'origine. Le texte extrait
peut guider une nouvelle création vidéo ou 3D, mais ce n'est pas un inverse
exact. Pour les formats et pertes, voir
[les parcours bidirectionnels détaillés](../architecture/operator_examples.md).

## Limites d'installation et d'exécution

- Les plugins Python tiers s'exécutent dans le processus OWOW. Le fingerprint,
  le consentement, les budgets déclarés et les permissions réseau/GPU ne sont
  pas une sandbox ni une garantie de limite RSS/CPU.
- Les besoins réseau, GPU et les coûts externes doivent être déclarés; ils
  restent refusés si la politique les interdit et soumis à l'approbation
  correspondante. Une activation de plugin ne vaut pas approbation métier.
- Une pause agit aux frontières d'étape/checkpoint et n'interrompt pas un
  handler bloqué. Les sorties partielles restent non finales.
- Le cache inter-runs n'est disponible qu'avec les IDs et hashes d'entrée,
  provenance, paramètres, versions et fingerprint d'environnement exacts. Il
  ne rapproche pas deux IDs d'artefacts différents par leur seul contenu.
- Les plugins ou outils média doivent être installés et examinés séparément;
  aucune dépendance ni aucun modèle n'est téléchargé automatiquement.

Tous les tests, builds, imports, commandes, plugins, médias et validations
BrowserOS restent **`DEFERRED_USER`** jusqu'à la demande ultérieure. La grille
de statut est dans
[`docs/acceptance/milestone6.md`](../acceptance/milestone6.md).
