# J167 — réutiliser les étapes normalisées du plan

## Critères d’acceptation statiques

Dans `src/owow/runtime/engine.py`, `_execute` convertit d’abord le plan avec
`_plain(request.plan)`, le valide avec `canonical_json_bytes`, puis vérifie que
`plan["steps"]` est une liste ou un tuple. La construction de `steps_data` doit
réutiliser les éléments dans leur ordre (`tuple(raw_steps)`) sans appliquer une
seconde normalisation récursive ni recopier leurs sous-arbres.

La revue des consommateurs confirme que `_resolve_steps` lit les mappings des
étapes et les conserve dans `_Step.data`; ses usages ultérieurs lisent ces
données, sans modification visible. `_parameter_hashes` lit également les
séquences et valeurs pour calculer les empreintes, sans modifier les étapes.
Le contrôle canonique du plan reste antérieur à la réutilisation et continue de
refuser les valeurs non JSON normalisables.

Cette optimisation conserve l’ordre et les références des étapes; elle ne
change ni limites, ni digests, ni validation, ni sources. La revue statique
vérifie ces invariants dans le patch backend et réalise `git diff --check` ainsi
qu’une analyse AST sans import. Aucun test, build, import du projet, runtime,
CLI, lecture de média, réseau, fournisseur, Vast.ai, SSH, modèle, téléchargement
ou GPU n’est exécuté.

La preuve comportementale reste **`DEFERRED_USER`**. La maturité du framework
reste **Non évalué**, le gate demeure fermé et le budget cumulatif autorisé
reste **5,00 USD**.
