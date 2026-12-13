# Grille d’acceptation statique — composition du snapshot J57

Cette grille sert à la revue statique du contrat, du code intégré, des schémas
et de la documentation J57. Elle n’ajoute ni ne remplace une suite de tests
logiciels. Une case n’est cochée qu’après lecture du changement intégré dans
`main` et des contrôles statiques autorisés. Toute exécution comportementale
reste différée jusqu’à une autorisation explicite.

Le cap total de **5,00 USD** pour le futur test du clip reste inscrit dans la
Roadmap. La commande décrite ici ne fixe pas ce budget, ne contacte pas Vast et
ne garantit pas qu’une session réelle restera sous un plafond.

## Contrat et ordre des commandes

Commande attendue :

```text
owow --project PROJECT remote-plan guard-snapshot \
  --plan PLAN --observation OBS --policy POLICY --output SNAPSHOT
```

- [x] Le parser accepte cette forme et transmet les chemins à un service
  local; aucun argument ne peut déclencher une consultation provider, un
  transfert ou une action d’instance.
- [x] L’ordre documenté est explicite : créer le snapshot local avec
  `guard-snapshot`, puis l’évaluer séparément avec
  `remote-plan budget-guard --snapshot SNAPSHOT`.
- [x] La commande ne prédit pas la recommandation finale J54 et ne fait pas
  passer un snapshot composé pour une décision `continue`.
- [x] La documentation décrit les codes de sortie et distingue une entrée
  illisible/une erreur d’infrastructure d’un prévol bloqué; aucun code de
  succès ne peut masquer une erreur de lecture, de validation structurelle ou
  de composition. Un prévol sémantiquement bloqué reste explicitement visible
  dans le snapshot si les conditions ci-dessous sont satisfaites.

## Lecture stricte et prévol J53

- [x] Plan, observation et politique sont des fichiers JSON locaux, réguliers
  et lus avec une taille maximale définie. Les clés dupliquées, `NaN`,
  `Infinity` et `-Infinity` sont rejetés; les nombres décimaux sont conservés
  via `Decimal`, sans conversion silencieuse en `float`.
- [x] Les sources ne sont jamais corrigées, réécrites, renommées ou supprimées.
- [x] Le plan est validé et le prévol J53 est exécuté localement avant la
  composition. Un prévol sémantiquement bloqué peut être archivé si sa
  validation `json_schema` a réussi et si le snapshot complet satisfait le
  schéma J54; son état bloqué reste présent dans le rapport incorporé pour que
  J55 puisse rendre sa décision fail-closed. Une erreur de lecture ou un échec
  de validation structurelle ne produit aucun fichier destination.
- [x] L’âge maximal de quote est fourni par `policy` seulement. La commande
  n’accepte pas de surcharge d’âge et ne modifie ni ne remplace la politique
  transmise à J54.
- [x] La composition ne se fonde pas sur un chemin relu ou un rapport périmé
  susceptible de ne pas correspondre au plan fourni; le rapport de prévol
  correspond au même contenu de plan utilisé pour construire le snapshot.

## Projection et liaison du snapshot J54

- [x] Le snapshot est construit de façon déterministe à partir de champs
  allowlistés; aucun plan ou rapport complet n’est copié en bloc.
- [x] `plan_id` et `quote_id` sont repris directement du plan. Les champs de
  liaison du rapport J53 et du snapshot de quote sont cohérents sans saisie
  manuelle ni possibilité de décaler les identifiants.
- [x] La quote est normalisée depuis les champs du plan autorisés; le mapping
  des identifiants, statut, horodatages, taux et devise est cohérent avec le
  schéma J54, sans double comptage ni conversion approximative.
- [x] Les ressources du snapshot proviennent des champs de plan convenus,
  notamment l’allocation de stockage et les débits ingress/egress; elles ne
  sont pas présentées comme une vérification d’offre live.
- [x] L’observation et la politique fournies sont conservées sous leurs
  sous-objets respectifs; les propriétés inconnues ou invalides ne sont pas
  silencieusement éliminées.
- [x] Le rapport J53 incorporé contient seulement les champs prévus par le
  schéma J54 (état, indicateurs, montants recalculés); aucune donnée brute,
  prompt, brief ou chemin n’y est propagé.
- [x] Le snapshot assemblé est validé contre le schéma J54 existant embarqué
  avec le validateur J56 avant toute publication.

## Publication no-clobber et confidentialité

- [x] La sérialisation JSON préserve exactement les décimaux finis; elle borne
  le nombre de chiffres, les exposants et la taille finale, et refuse les
  `float` ou types inattendus. Les chaînes sont échappées par le sérialiseur
  JSON; aucune substitution textuelle globale n’est utilisée.
- [x] La destination doit être située dans des répertoires parents déjà
  existants. Les chemins contenant `..` ou des backslashes sont refusés; les
  répertoires parents sont ouverts composant par composant sans suivre de
  symlink. La taille et la validité complètes du snapshot sont établies avant
  l’ouverture du fichier final. L’écriture utilise `O_EXCL` et `O_NOFOLLOW`
  pour refuser une destination finale préexistante ou un lien symbolique.
- [x] Une entrée illisible/structurellement invalide, un défaut de
  schéma/validateur, une erreur de sérialisation ou une collision de
  destination échoue avant la création du fichier final. Un prévol J53
  sémantiquement bloqué peut être archivé uniquement si la validation JSON
  Schema a réussi et si le snapshot entier valide contre J54; le blocage
  reste visible pour l’évaluation J55. Sur une erreur d’écriture récupérable,
  le nettoyage est best-effort et ne retire le fichier que si son identité
  inode correspond à celle créée par cette opération; une interruption
  brutale peut laisser un fichier partiel.
- [x] La sortie standard et les erreurs sont allowlistées et génériques : pas
  de contenu brut du plan, brief, prompts, URI, chemins source/destination,
  credentials, valeurs de l’observation/politique ni messages détaillés du
  validateur.
- [x] La limite de publication est explicite : le fichier final est visible
  pendant l’écriture, l’écriture n’est pas atomique, et une interruption
  brutale peut laisser un fichier partiel. Sur une erreur récupérable après
  création, le nettoyage ne retire que le fichier dont l’identité inode
  correspond à celui créé par cette opération; aucun nettoyage après crash
  n’est promis.

## Portée locale, documentation et limites

- [x] Le guide opérateur et la documentation de garde montrent la commande,
  les prérequis locaux, l’ordre avec J55, les codes de sortie et les chemins
  de reprise sans réutiliser un snapshot ancien par erreur.
- [x] Le traitement reste purement local : pas de réseau, API, credentials,
  Vast, SSH, plugin, import média, lecture de média, modèle, transfert,
  lancement, checkpoint ou destruction d’instance.
- [x] Le rapport J55 reste une étape séparée; créer un snapshot n’évalue pas
  la garde, ne contacte pas un fournisseur et n’effectue aucune action.
- [x] La documentation maintient la limite financière honnête : 5,00 USD
  tout compris est le cap planifié du futur test du clip, pas une garantie
  fournie par cette commande.
- [x] La grille J57 concorde avec le parser/service, les schémas J53/J54,
  l’allowlist et les guides opérateur après intégration.
- [x] Les contrôles statiques permis (`git diff --check`, parsing JSON et
  revue statique des chemins de code) passent. Aucun test, build, import ou
  runtime OWOW n’a été lancé.

## Vérifications comportementales différées

- [ ] **Différé :** exécution réelle de la commande, y compris cas nominal,
  entrées invalides, validation de l’âge de quote issu de la policy et codes
  de sortie.
- [ ] **Différé :** preuve comportementale du no-clobber, de l’absence de
  sortie partielle en erreur, de l’intégrité des sources et de la résistance
  aux courses/interruption.
- [ ] **Différé :** appel J55 effectif avec le snapshot créé, toute observation
  ou quote live, session cloud, transfert et décision de budget réelle.
- [ ] **Différé :** génération ou traitement de média, opérations modèle,
  checkpoint/destroy, et confirmation du respect du cap réel de 5,00 USD.
