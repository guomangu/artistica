# Grille d’acceptation statique — garde de budget distant

Cette grille décrit la revue documentaire et statique de J54. Elle n’est pas
une suite de tests logiciels et ne prouve pas le comportement d’un fournisseur
ou d’une session réelle. Les cases cochées ne pourront attester que des
éléments intégrés et relus statiquement. Les contrôles comportementaux restent
reportés à une phase autorisée séparément.

Le garde est un contrôleur local pur : il consomme une projection d’un rapport
de prévol J53, d’un devis normalisé et d’une observation fournie localement.
Il ne consulte pas de service ni ne déclenche de lancement, checkpoint ou
destruction.

## Contrat d’entrée

- [x] Le schéma [`remote-media-session-budget-guard.schema.json`](../../src/owow/schemas/remote-media-session-budget-guard.schema.json)
  est versionné (`schema_version: 1.0.0`), strict pour les champs définis, et
  rejette les propriétés supplémentaires.
- [x] Le snapshot exige les cinq sections `schema_version`, `preflight_report`,
  `preflight_binding`, `quote_snapshot`, `observation` et `policy`.
- [x] Le rapport J53 accepté pour poursuivre est `ready_for_operator_review`,
  avec les coûts recalculés ventilés, `launch_performed: false` et
  `provider_quote_fetched: false`. Un rapport bloqué, incomplet ou absent
  n’autorise jamais une recommandation `continue`.
- [x] Le binding contient `plan_id` et `quote_id`, et le contrôleur compare le
  devis lié au `quote_snapshot.quote_id`. Cette liaison fournie par l’opérateur
  n’est pas une preuve cryptographique que le rapport correspond à ce plan.
- [x] La quote normalisée exige fournisseur, offre, identifiants, devise USD,
  statut, dates cotation/revalidation/expiration, taux séparés et ressources
  déclarées. Une quote absente, invalide, périmée, incohérente ou non revalidée
  assez récemment ne peut pas produire `continue`.
- [x] L’observation est horodatée et porte un état fournisseur, une provenance
  allowlistée, les compteurs cumulatifs séparés compute, stockage, ingress et
  egress, et un état/ code d’erreur sans message libre.
- [x] La policy fournit une heure d’évaluation explicite, un âge maximal de
  quote et d’observation, un intervalle de surveillance et une borne de délai
  de destruction finie. Le schéma borne l’intervalle et le délai de destruction
  à une heure maximum chacun; cette limite de forme ne garantit pas que
  l’opérateur ou le fournisseur respectera le délai.
- [x] Le contrat et l’implémentation ne reçoivent ni plan brut, prompts, médias,
  chemins privés, secrets, identifiants d’accès, ni texte brut d’erreur
  fournisseur.

## Calcul et choix fail-closed

- [x] Le calcul utilise une arithmétique décimale finie et bornée; les valeurs
  absentes, négatives, non finies, excessivement grandes ou incohérentes
  bloquent avec des codes stables et sûrs, sans inclure les valeurs d’entrée.
- [x] Le parseur de dates exige un fuseau explicite (UTC `Z` ou décalage
  numérique) et accepte au plus six chiffres fractionnaires de seconde; une
  précision supérieure est bloquée, jamais tronquée ni arrondie.
- [x] Le consommateur JSON conserve exactement les décimales avec
  `parse_float=Decimal`; les entiers doivent rester `int`, les décimales
  `Decimal`, et les valeurs `float` binaires fournies directement sont
  bloquées au lieu d’être normalisées silencieusement.
- [x] L’observation est fraîche selon `max_observation_age_seconds`, cohérente
  avec `evaluated_at` et correspond à l’état `running` pour recommander de
  continuer. Une observation manquante, future, inconnue, périmée ou un état
  d’erreur fournisseur ne produit jamais `continue`.
- [x] La quote est `valid`, la devise est USD, l’ID correspond au binding, les
  dates sont ordonnées (`quoted_at` ≤ `revalidated_at` ≤ `evaluated_at` <
  `valid_until`) et la revalidation respecte l’âge maximal configuré. Ces
  contrôles portent sur les données fournies localement; ils ne revalident pas
  l’offre en direct.
- [x] Le calcul du burn à risque couvre l’intervalle de surveillance **plus**
  la borne de délai de destruction. Il sépare les coûts incrémentaux USD de
  compute d’instance, stockage alloué, ingress et egress.
- [x] Les unités du risque sont cohérentes: taux compute par heure × secondes
  de fenêtre / 3 600; taux stockage par GB-heure × allocation GB × secondes /
  3 600; taux ingress/egress par TB décimal × volume correspondant de la
  fenêtre. Pour convertir les débits directionnels déclarés en volume maximal
  théorique pendant la fenêtre, utiliser Mbps × secondes / 8 000 000 TB
  (1 TB = 10¹² octets). Ces débits ne sont pas un volume mesuré.
- [x] Le calcul reprend les montants USD ventilés de J53, dérive la réserve
  encore disponible depuis la réserve déclarée et le dépassement observé, et
  vérifie la projection totale contre le plafond du job. Il ne fait pas passer
  `human_review_max` pour une dépense à ajouter une seconde fois si elle est
  déjà comprise dans le compute J53.
- [x] Si la marge restante ne couvre pas le risque de la fenêtre complète ou
  si la projection incluant les incertitudes dépasse/atteint le plafond, la
  recommandation devient `checkpoint_and_destroy`; le garde ne déclenche pas
  cette action.
- [x] Toute incertitude sur quote, fraîcheur, compteurs, source, état ou erreur
  fournisseur est fail-closed vers `manual_intervention` (ou un blocker qui
  interdit `continue`). Aucune donnée API/observation indisponible ne peut
  être remplacée implicitement par zéro.
- [x] Une entrée `source_basis=local_estimate` ou l’absence d’une observation
  provider récente ne peut pas produire `continue`; elle mène à
  `manual_intervention` même si l’estimation locale est horodatée.
- [x] Le rapport sépare les estimations locales, les compteurs éventuellement
  rapportés par le fournisseur et les montants effectivement confirmés par la
  facturation. Une observation `provider_estimate`, `provider_metered`,
  `invoice_reported` ou `local_estimate` n’est pas à elle seule une dépense
  vérifiée; tant qu’aucune preuve de facturation confirmée n’est acceptée,
  `actual_spend_verified` doit rester `false`.

## Recommandations et limites financières

- [x] Les seules recommandations sont `continue`, `checkpoint_and_destroy` et
  `manual_intervention`; `continue` est possible uniquement quand les données
  sont complètes, cohérentes et fraîches, sans erreur, et que réserve et
  projection respectent le plafond selon les hypothèses déclarées.
- [x] Le résultat est une recommandation conditionnelle et déterministe pour
  un temps d’évaluation fourni; il ne constitue ni une autorisation de
  lancement ni l’exécution d’une action.
- [x] Le risque prévu suppose que l’observation est à jour et que le checkpoint
  local puis la destruction interviendront au plus tard dans le délai déclaré.
  Le programme n’impose pas ce délai et ne peut pas garantir qu’une action
  humaine ou fournisseur l’atteigne.
- [x] Le rapport n’annonce jamais un hard cap absolu. Retard de télémétrie,
  différence de facturation, transfert réel, croissance des ressources,
  dépassement du délai de destruction, panne ou réaction différée peuvent
  entraîner des frais au-delà de l’estimation. Sans limite atomique appliquée
  par le fournisseur, aucune fonction locale ne peut garantir un plafond exact.
- [x] Une recommandation `checkpoint_and_destroy` signifie que l’opérateur doit
  sauvegarder localement le checkpoint requis, en vérifier la copie et
  détruire l’instance au plus vite; elle n’appelle pas l’API provider. Une
  reprise après destruction exige un nouveau devis et une nouvelle session.
- [x] Le flux de session prévu reste continu: aucune Pause/Stop entre les
  étapes; les seules actions envisagées par ce garde sont une recommandation
  de continuer, d’intervenir manuellement ou de sauvegarder puis détruire.
- [x] Distinction de facturation revue pour J174: modèles/outils et composants
  job `kind=container` téléchargés dans le conteneur après `Running` comptent
  comme ingress par volume et comme temps compute actif; leur sous-phase ne
  s’ajoute pas une seconde fois. Ce n’est pas le pull de l’image de base hôte.
- [x] Le pull de l’image Docker gérée par le fournisseur pendant `Loading`
  reste non attribué faute de ligne/source/payer établis. Il n’est déclaré ni
  gratuit ni automatiquement comme ingress utilisateur; le CLI hors ligne ne
  détecte pas ce coût. Aucune déduction `Loading` ne réduit le total ou le
  plafond de 5,00 USD; ambiguïté non couverte = gate bloqué ou réserve
  conservative.
- [x] Le stockage est estimé depuis la création de l’allocation jusqu’à
  confirmation de `Destroy`, y compris quand l’instance est arrêtée; tous les
  volumes ingress/egress sont comptés selon les octets et tarifs de l’offre.
  Le rush reste continu, sans Pause/Stop; le total n’est pas supposé nul.

## Contrôles statiques et comportements différés

- [x] Le schéma, le code du contrôleur, le template et le runbook concordent sur
  les noms/types/unités, les valeurs allowlistées et les conditions de
  recommandation.
- [x] La revue du code confirme que le contrôleur est pur, déterministe,
  provider-neutral, sans horloge système implicite, I/O, réseau, credentials,
  dépendance de persistance ou effet de bord.
- [x] Les rapports n’exposent que les champs et codes explicitement allowlistés;
  ils n’incluent aucune valeur brute issue d’un brief, d’un chemin ou d’une
  réponse d’erreur.
- [x] Les validations statiques permises (diff whitespace et syntaxe JSON)
  passent après intégration.
- [ ] L’intégration réelle d’une source d’observation fournisseur/API reste
  différée; aucune intégration Vast live n’est incluse dans J54.
- [ ] La réaction opérationnelle, le checkpoint local réel, la durée de
  destruction, les montants de facture, la latence provider et la maîtrise
  réelle d’un plafond restent à valider ultérieurement avec une session
  explicitement autorisée.
- [ ] Les tests comportementaux, tests logiciels, build, exécution OWOW, API,
  SSH, création d’instance, transferts et traitement média sont reportés et
  n’ont pas été effectués dans cette revue statique.

## Références officielles

- [x] Portée documentaire J174 revue le **2026-12-14**; ces références ne
  donnent aucun accès API et ne remplacent pas une quote applicable.
- [x] [Vast.ai Pricing](https://github.com/vast-ai/docs/blob/main/guides/instances/pricing.mdx): tarifs de marché variables, compute à la seconde, stockage et
  bandwidth facturés séparément; le stockage continue tant que l’instance
  existe et sa destruction termine cette facturation.
- [x] [Vast.ai Billing](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx): granularités et états de facturation; les informations affichées
  peuvent être actualisées avec retard et le trafic est facturé à l’usage.
- [x] [Vast.ai Managing Instances](https://github.com/vast-ai/docs/blob/main/guides/instances/manage-instances.mdx): `Loading` télécharge l’image Docker selon la documentation, mais la FAQ « not charged » ne précise pas la ligne, source ou payeur; elle ne justifie aucune déduction globale.
- [x] [Vast.ai OpenAPI](https://github.com/vast-ai/docs/blob/main/api-reference/openapi.yaml): contrat public des offres; ce garde ne fait aucun appel à ces
  endpoints et consomme seulement une quote normalisée fournie localement.
