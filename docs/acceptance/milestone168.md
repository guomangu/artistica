# J168 — réutiliser les octets canoniques du plan

## Critères d’acceptation statiques

Dans `RuntimeEngine._execute`, le plan est converti en données simples, puis
`canonical_json_bytes(plan)` produit ses octets canoniques avant le contrôle du
statut. Dans la branche non prête, réutiliser ces octets pour le digest :
`hashlib.sha256(plan_bytes).hexdigest()`. La fonction locale
`sha256_json(value)` est définie exactement comme
`hashlib.sha256(canonical_json_bytes(value)).hexdigest()`; les deux chemins
produisent donc le même digest pour ce plan, sans seconde sérialisation.

La revue doit confirmer que seul le calcul de digest change : statut
`not_started`, sorties, blocker/message, validation et autres branches restent
inchangés; aucun stockage, limite, source ou contrat de persistance n’est
modifié. La revue statique utilise `git diff --check` et une analyse AST sans
import. Aucun test, build, import du projet, CLI, runtime, accès média, réseau,
fournisseur, Vast.ai, SSH, modèle, téléchargement ou GPU n’est exécuté.

La preuve comportementale reste **`DEFERRED_USER`**. La maturité du framework
reste **Non évalué**, le gate demeure fermé et le budget cumulatif autorisé
reste **5,00 USD**.
