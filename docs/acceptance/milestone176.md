# J176 — valider la structure de l'inventaire de transferts

## Critères documentaires statiques

- [x] Le template transfer inventory expose `schema_version: "1.0.0"`, sans
  version de template concurrente; la commande documentée est :

  ```text
  owow --project PATH [--output-format json|text] remote-plan validate-transfer-inventory --inventory FILE
  ```

- [x] Le guide décrit une validation structurelle par le schéma local
  `remote-media-transfer-inventory.schema.json`, disponible avec l'extra
  optionnel `remote-preflight` (`jsonschema`); aucune dépendance obligatoire
  n'est ajoutée au noyau.
- [x] Les bornes sont alignées : fichier ≤1 MiB, profondeur ≤32, ≤100 000
  nœuds, chaîne ≤16 KiB UTF-8, ≤128 propriétés/objet, texte UTF-8 cumulé
  ≤1 MiB et ≤4 096 éléments/tableau; nombres bornés à 64 chiffres/exposant,
  entiers dans 64 bits. Le template initialise `instance_kind` à `docker`; le
  schéma fixe les propriétés/types/ranges, limites locales et candidats permis
  par direction et type d'instance; le handler impose également les
  budgets du parseur, d'identifiants uniques, de profondeur/nœuds et de texte
  global. La commande n'ouvre, ne vérifie et ne hache aucun chemin
  d'artefact/checkpoint déclaré et ne modifie aucun fichier.
- [x] Le rapport expose `schema_valid` (`true`/`false`/`null` si impossible à
  évaluer) et `inventory_valid` (schéma, unicités handler et appartenance des
  `chosen_method` non nuls à leurs `candidate_methods`; un choix final n'est
  pas requis et `null` reste valide), distincts de
  `budget_readiness=not_evaluated` et `remote_verification=not_evaluated`;
  `launch_authorized=false` reste fixe. Code `0` uniquement si
  `inventory_valid=true`; code `2` couvre entrée/structure invalide,
  `chosen_method_not_candidate` ou validateur absent/invalide. Une violation
  d'appartenance a `schema_valid=true` et `inventory_valid=false`.
  Une forme valide ne certifie pas le budget, l'offre, le transfert, le remote,
  l'authenticité ou l'autorisation de lancer.
- [x] Les choix de transfert restent directionnels et conditionnels à l'offre :
  `vastai copy` pour local/chemin uniquement sur Docker; sur VM, migration de
  disque complet VM↔VM seulement, sans staging PC↔VM ni sous-chemin. Cloud Sync
  est proposé pour Docker selon endpoints/offre; aucune option VM n'est suggérée
  en v1.0, car le schéma n'accepte aucun candidat Cloud Sync VM. Une future
  prise en charge nécessiterait une nouvelle version du schéma après preuve
  officielle des endpoints et de l'offre. SSH direct est candidat pour gros
  ingress seulement, jamais pour l'egress.

La commande accepte `chosen_method=null` sans exiger une sélection finale; si
la valeur est renseignée, elle doit figurer dans la liste des candidates. Elle
ne vérifie pas que la taille recommandée (<1 GB pour `scp` via proxy ou gros
ingress pour SSH direct) est respectée, ni que la méthode est optimale,
disponible, compatible avec l'offre ou au bon coût. Le plafond de texte UTF-8
cumulé de 1 MiB est une limite du parseur, distincte d'un budget financier ou
de readiness, qui reste `not_evaluated`.

## Limites

La revue de ce jalon est documentaire et statique. Le résultat de structure ne
calcule aucun devis, ne lit aucun chemin référencé, ne confirme ni octets,
hashes, vitesses, frais ou disponibilité de méthode; il n'autorise aucun
lancement. Toute validation comportementale reste **`DEFERRED_USER`**.

Aucun test, build, import, média, appel API/provider/Vast.ai, SSH, réseau, GPU
ou téléchargement n'est effectué.
