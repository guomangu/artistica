# J173 — transmettre le digest des paramètres au store

## Critères d’acceptation statiques

Le chemin interne d’exécution transmet au store le SHA-256 déjà calculé à
partir des octets canoniques du snapshot frais et borné de `parameters_by_step`.
Le store réutilise ce digest pour construire la clé de cache, sans recalculer
la même empreinte sur le chemin runtime. La validation et la canonisation du
snapshot restent effectuées par le runtime avant ce transfert.

Les méthodes publiques directes du store continuent de canoniser leurs propres
paramètres et d’en calculer le digest. Aucun chemin public n’accepte un SHA
arbitraire fourni par l’appelant : seul le chemin interne de confiance peut
transmettre l’empreinte obtenue du snapshot runtime vérifié.

Le fast path est utilisé uniquement lorsque les méthodes de `ProjectStore`
concernées sont exactes et non surchargées. Les stores duck-typed, sous-classes
ou méthodes surchargées reprennent les méthodes publiques historiques, qui
calculent le digest comme auparavant.

La revue statique confirme que le handoff n’altère ni l’API publique, ni la
clé de cache v2, ni la structure ou les valeurs persistées, ni la validation,
les résultats de hit/miss, les IDs, les checkpoints ou la reprise. Les bytes
et le digest temporaires ne deviennent pas un nouveau champ persistant ou un
paramètre public. Les méthodes directes du store gardent leur comportement
historique; le runtime ne recalcule pas l’empreinte déjà produite pour son
snapshot.

Aucune validation comportementale n’est exécutée : pas de test, build, import,
runtime ou CLI; pas de média, fournisseur, Vast.ai, SSH, réseau, modèle,
téléchargement ni GPU. Seuls `git diff --check` et la revue statique sont
autorisés. Le comportement reste **`DEFERRED_USER`**; la maturité demeure
**Non évalué**, le gate reste fermé et le budget cumulatif du clip reste
**5,00 USD**.
