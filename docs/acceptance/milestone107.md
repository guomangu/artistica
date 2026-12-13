# Grille d’acceptation statique — requirements réseau/GPU J107

Cette grille prépare la revue de cohérence entre prévol de plan, politique
réseau/GPU, runtime et documentation. Les cases cochées rapportent les
constats confirmés par revue statique du diff code/doc; elles ne constituent
pas une validation comportementale ni une readiness globale.

Aucun test, build, installation, import/runtime OWOW, plugin, GPU, média,
requête Vast ou SSH n’est exécuté pour J107.

## Constats confirmés par revue statique

- [x] `network="not_required"` et `gpu="not_required"` restent sans blocker.
- [x] `network="required"` et `gpu="required"` gardent les mêmes conditions
  d’autorisation de policy; leurs codes de blocage sont alignés sur le runtime.
- [x] `network="optional"` est bloqué au prévol si `allow_network=false` avec
  `network_not_allowed`; `gpu="optional"` est bloqué si `allow_gpu=false` avec
  `gpu_not_allowed`.
- [x] `gpu="required"` sans capacité `gpu` ou `gpu.*` ajoute
  `gpu_unavailable`, en parité avec le runtime.
- [x] La règle `gpu_unavailable` se limite à `gpu="required"` : un
  `gpu="optional"` permis par la policy n’est pas indisponible pour cette
  seule raison; les capacités explicites sont contrôlées séparément.
- [x] Les messages nomment l’accès réseau ou la ressource GPU refusée; les
  codes et messages restent cohérents entre prévol et runtime.
- [x] Aucune policy n’est relâchée et aucun schéma, stockage/DB ou dépendance
  n’est modifié par J107.
- [x] La revue frontend confirme `framework-readiness.md` conserve **NON
  ÉVALUÉE**, le gate fermé et les validations comportementales
  `DEFERRED_USER`.
- [x] Il s’agit d’une revue statique du diff code/doc seulement; aucun
  comportement n’a été exécuté ou validé.

## Contrôles de portée

- [x] J107 ne contient que cette grille d’acceptation dans le worktree tests.
- [x] Aucun test exécutable, build, installation, import/runtime, plugin,
  connexion Vast/SSH, GPU ou traitement média n’a été effectué par ce worker.
- [ ] `git diff --check` passe après intégration des changements J107.

## Validation comportementale différée

- [ ] **DEFERRED_USER :** après évaluation de readiness et ouverture autorisée
  de la phase de tests, vérifier les quatre valeurs (`not_required`,
  `required`, `optional` avec allow activé et refusé) pour réseau et GPU entre
  prévol et runtime.
- [ ] **DEFERRED_USER :** confirmer les codes/messages observés et que les
  contrôles restent fermés lorsque la politique interdit réseau ou GPU.
