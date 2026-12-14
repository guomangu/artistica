# J175 — inventaire de transferts et checkpoints locaux

## Critères documentaires

- [x] Le nouveau gabarit JSON `docs/templates/remote-media-transfer-inventory.json`
  permet de consigner chaque artefact, étape et direction avec volume en
  octets, chemins local/distant, SHA-256 des deux côtés, méthodes candidates et
  choisie, justification, devis/taux, vitesses directionnelles, estimation
  idéale et marge, retries/reprises, checkpoint local et vérification de taille
  et hash. Aucun champ ne demande de secret.
- [x] Le runbook choisit une méthode par direction selon taille, type d'instance
  VM/Docker, capacités de l'offre, vitesse et facturation : Vast.ai `copy`
  (rsync interne, lien unique), Cloud Sync pour Docker selon source/destination
  et support explicite de l'offre;
  pour Docker, `copy` peut servir au transfert local↔instance/chemin compatible;
  pour VM, `copy` se limite à la migration du disque entier VM↔VM, sans
  sous-chemin ni staging PC↔VM. SSH via proxy peut être lent; `scp` via proxy
  est réservé aux petits transferts sous 1 GB; SSH direct est recommandé pour
  les gros ingress seulement, sans étendre cette recommandation à l'egress.
  Les identifiants `candidate_methods` du template distinguent ingress et
  egress : le candidat SSH direct n'apparaît que pour l'ingress et `vastai_copy_docker_*`
  est explicitement réservé aux transferts locaux/chemins compatibles Docker,
  jamais au staging local vers une VM. `cloud_sync_docker_supported_endpoints`
  est également réservé à Docker; aucun Cloud Sync n'est suggéré pour VM sans
  documentation explicite des endpoints et de l'offre.
- [x] Pré-staging uniquement si l'offre et la méthode choisies le permettent.
  Les octets de chaque transfert, reprise et répétition sont comptés selon les
  tarifs applicables; le stockage est estimé séparément de la création à
  `Destroy`. Aucun transfert, stockage ou temps n'est supposé gratuit.
- [x] Le rush demeure continu, sans Pause/Stop entre stages, revue, corrections
  ou copies. Les modèles/outils téléchargés dans le conteneur après `Running`
  restent dans les volumes de transfert et le temps actif du job. Les sorties
  nécessaires sont copiées vers l'hôte et leur taille/SHA-256 vérifiés avant
  `Destroy`; le plafond cumulatif reste **5,00 USD**.
- [x] La documentation décrit la sélection comme une décision opérateur basée
  sur le devis et les capacités réels; le gabarit/runbook n'exécute aucun
  transfert, appel fournisseur ou vérification distante. Les sources primaires
  sont datées du **2026-12-14** dans `BENCHMARKS.md` et le runbook.

## Revue et limites

Revue documentaire statique uniquement. Les débits, tarifs, disponibilité des
méthodes, intégrité des copies et frais réels restent à confirmer pour l'offre
et le transfert concrets (`DEFERRED_USER`). Le gabarit n'est ni un reçu de
facturation ni une preuve cryptographique ou un outil de copie.

Sources primaires : [Vast.ai Data Movement](https://github.com/vast-ai/docs/blob/main/guides/instances/storage/data-movement.mdx) et [Vast.ai Billing](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx), consultées le **2026-12-14**.

Aucun test, build, import, runtime, API/Vast.ai, SSH, réseau, accès média,
téléchargement, modèle ou GPU n'est effectué.
