# J171 — réutiliser l’index des empreintes de paramètres

## Critères d’acceptation statiques

Après l’appel existant à `_parameter_hashes`, le runtime construit une seule
table `sequence → sha256` à partir de la liste complète obtenue. La même table
est réutilisée par `_approval_requests` et transmise à `_execute_step` et
`_restored_steps`, y compris au chemin qui vérifie le cache avec le `run_id`.
Ces chemins font une recherche par séquence au lieu de reparcourir la liste des
paramètres et de recalculer une empreinte à chaque étape; `_approval_requests`
ne reconstruit pas un dictionnaire parallèle.

La table est un index de travail uniquement. La liste complète des empreintes
reste disponible aux chemins qui en ont besoin pour les checkpoints et le
contexte persisté; `_approval_requests` utilise le même index. Aucun champ
persisté ni format de rapport ne change.

La revue statique vérifie que les valeurs SHA-256, l’ordre des séquences et le
comportement des valeurs par défaut restent identiques. Elle vérifie aussi que
les plans sans étape continuent de suivre le chemin no-op et que les chemins de
reprise/restauration gardent les mêmes décisions et sorties. L’index ne doit
pas recalculer, réordonner ou remplacer la liste canonique utilisée par les
digests existants.

Aucun test, build, import du projet, CLI ou runtime n’est exécuté; aucune
lecture de média, connexion réseau, fournisseur, Vast.ai, SSH, modèle,
téléchargement ou GPU n’est impliqué. Seuls `git diff --check` et la revue
statique sont autorisés. Le comportement reste **`DEFERRED_USER`**; la maturité
demeure **Non évalué**, le gate reste fermé et le budget cumulatif du clip
reste **5,00 USD**.
