# J163 — revue statique des consignes d’installation

## Portée et résultat

Le 2026-12-14, une revue documentaire statique compare la configuration de
packaging à `pyproject.toml`, `docs/usage/installation.md`, aux renvois et
exemples d’installation du `README.md`, ainsi qu’aux descriptions de
`remote-preflight` dans `README.md` et `docs/usage/operator.md`. Résultat :
**PASS statique** pour l’alignement des métadonnées et instructions examinées;
aucune divergence n’a été relevée.

`pyproject.toml` déclare la distribution `owow-content-framework` version
`0.1.0`, `requires-python = ">=3.10"`, le backend `setuptools.build_meta` et le
prérequis de build `setuptools==75.8.0`. La liste `project.dependencies` est
vide. L’extra `remote-preflight` déclare `jsonschema>=4.18` et
`rfc3986-validator>=0.1.1`. L’entrypoint console est
`owow = "owow.operator.cli:main"`; `tool.setuptools.package-data` inclut
`owow/schemas/*.schema.json` dans les données du paquet.

`docs/usage/installation.md` donne le même nom/version, Python minimum,
prérequis setuptools, absence de dépendances d’exécution du noyau, entrypoint
et emplacement des schémas. Le guide indique explicitement que l’installation,
le build et les commandes n’ont pas été vérifiés. Le `README.md` renvoie vers
ce guide pour la procédure de checkout et d’installation, et documente des
usages de l’extra `remote-preflight`; `docs/usage/operator.md` précise que
`jsonschema` fournit la validation de schémas. Ces descriptions sont
compatibles avec la déclaration complète de l’extra dans `pyproject.toml`.

## Statut de readiness

La revue concerne uniquement la cohérence statique des consignes. Elle ne
prouve pas que le paquet a été construit, installé ou que la commande `owow`
fonctionne. Les sept conditions de maturité restent **Non évalué**, y compris
les consignes d’installation; seul l’alignement documentaire est **PASS**. Le
gate reste fermé. Installation, build, commande et comportement réel restent
**`DEFERRED_USER`**.

## Vérification

Revue des fichiers et champs mentionnés ci-dessus, sans exécuter de commande
OWOW, de build, d’installation, de test, d’import du projet ni de runtime. Le
diff documentaire a été contrôlé avec `git diff --check`.
