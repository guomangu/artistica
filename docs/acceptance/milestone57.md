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
  --plan PLAN --observation OBS --policy POLICY --output SNAPSHOT \
  [--max-quote-age-seconds N]
```

- [ ] Le parser accepte cette forme et transmet les chemins à un service
  local; aucun argument ne peut déclencher une consultation provider, un
  transfert ou une action d’instance.
- [ ] L’ordre documenté est explicite : créer le snapshot local avec
  `guard-snapshot`, puis l’évaluer séparément avec
  `remote-plan budget-guard --snapshot SNAPSHOT`.
- [ ] La commande ne prédit pas la recommandation finale J54 et ne fait pas
  passer un snapshot composé pour une décision `continue`.
- [ ] La documentation décrit les codes de sortie et distingue une entrée
  illisible/une erreur d’infrastructure d’un prévol bloqué; aucun code de
  succès ne peut masquer un prévol J53 non prêt ou une erreur de composition.

## Lecture stricte et prévol J53

- [ ] Plan, observation et politique sont des fichiers JSON locaux, réguliers
  et lus avec une taille maximale définie. Les clés dupliquées, `NaN`,
  `Infinity` et `-Infinity` sont rejetés; les nombres décimaux sont conservés
  via `Decimal`, sans conversion silencieuse en `float`.
- [ ] Les sources ne sont jamais corrigées, réécrites, renommées ou supprimées.
- [ ] Le plan est validé et son prévol J53 est exécuté localement avant la
  composition; tout résultat autre que `preflight_ready`/`ready` échoue fermé
  sans produire le fichier destination.
- [ ] Le contrôle d’âge optionnel de la quote s’applique uniquement au prévol
  J53. Il ne modifie ni ne remplace les valeurs de politique transmises à J54.
- [ ] La composition ne se fonde pas sur un chemin relu ou un rapport périmé
  susceptible de ne pas correspondre au plan fourni; le rapport de prévol
  correspond au même contenu de plan utilisé pour construire le snapshot.

## Projection et liaison du snapshot J54

- [ ] Le snapshot est construit de façon déterministe à partir de champs
  allowlistés; aucun plan ou rapport complet n’est copié en bloc.
- [ ] `plan_id` et `quote_id` sont repris directement du plan. Les champs de
  liaison du rapport J53 et du snapshot de quote sont cohérents sans saisie
  manuelle ni possibilité de décaler les identifiants.
- [ ] La quote est normalisée depuis les champs du plan autorisés; le mapping
  des identifiants, statut, horodatages, taux et devise est cohérent avec le
  schéma J54, sans double comptage ni conversion approximative.
- [ ] Les ressources du snapshot proviennent des champs de plan convenus,
  notamment l’allocation de stockage et les débits ingress/egress; elles ne
  sont pas présentées comme une vérification d’offre live.
- [ ] L’observation et la politique fournies sont conservées sous leurs
  sous-objets respectifs; les propriétés inconnues ou invalides ne sont pas
  silencieusement éliminées.
- [ ] Le rapport J53 incorporé contient seulement les champs prévus par le
  schéma J54 (état, indicateurs, montants recalculés); aucune donnée brute,
  prompt, brief ou chemin n’y est propagé.
- [ ] Le snapshot assemblé est validé contre le schéma J54 existant embarqué
  avec le validateur J56 avant toute publication.

## Publication no-clobber et confidentialité

- [ ] La sérialisation JSON préserve exactement les décimaux finis; elle borne
  le nombre de chiffres, les exposants et la taille finale, et refuse les
  `float` ou types inattendus. Les chaînes sont échappées par le sérialiseur
  JSON; aucune substitution textuelle globale n’est utilisée.
- [ ] La taille et la validité complètes du snapshot sont établies avant
  l’ouverture de la destination. L’écriture crée uniquement un nouveau
  fichier local sans écraser un fichier préexistant; les liens symboliques et
  destinations ambiguës sont refusés conformément au contrat.
- [ ] Une entrée invalide, un prévol bloqué, un défaut de schéma/validateur,
  une erreur de sérialisation ou une collision de destination n’écrit aucun
  snapshot final. Le nettoyage éventuel ne touche que l’objet créé par cette
  opération et vérifie son identité.
- [ ] La sortie standard et les erreurs sont allowlistées et génériques : pas
  de contenu brut du plan, brief, prompts, URI, chemins source/destination,
  credentials, valeurs de l’observation/politique ni messages détaillés du
  validateur.
- [ ] Les limites en cas de panne ou interruption lors de l’écriture sont
  documentées sans promettre une atomicité ou un nettoyage plus fort que ce
  que le code garantit réellement.

## Portée locale, documentation et limites

- [ ] Le guide opérateur et la documentation de garde montrent la commande,
  les prérequis locaux, l’ordre avec J55, les codes de sortie et les chemins
  de reprise sans réutiliser un snapshot ancien par erreur.
- [ ] Le traitement reste purement local : pas de réseau, API, credentials,
  Vast, SSH, plugin, import média, lecture de média, modèle, transfert,
  lancement, checkpoint ou destruction d’instance.
- [ ] Le rapport J55 reste une étape séparée; créer un snapshot n’évalue pas
  la garde, ne contacte pas un fournisseur et n’effectue aucune action.
- [ ] La documentation maintient la limite financière honnête : 5,00 USD
  tout compris est le cap planifié du futur test du clip, pas une garantie
  fournie par cette commande.
- [ ] La grille J57 concorde avec le parser/service, les schémas J53/J54,
  l’allowlist et les guides opérateur après intégration.
- [ ] Les contrôles statiques permis (`git diff --check`, parsing JSON et
  revue statique des chemins de code) passent. Aucun test, build, import ou
  runtime OWOW n’a été lancé.

## Vérifications comportementales différées

- [ ] **Différé :** exécution réelle de la commande, y compris cas nominal,
  entrées invalides, contrôles d’âge et codes de sortie.
- [ ] **Différé :** preuve comportementale du no-clobber, de l’absence de
  sortie partielle en erreur, de l’intégrité des sources et de la résistance
  aux courses/interruption.
- [ ] **Différé :** appel J55 effectif avec le snapshot créé, toute observation
  ou quote live, session cloud, transfert et décision de budget réelle.
- [ ] **Différé :** génération ou traitement de média, opérations modèle,
  checkpoint/destroy, et confirmation du respect du cap réel de 5,00 USD.
