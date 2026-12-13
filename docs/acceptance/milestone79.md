# Grille d’acceptation statique — brief non blanc J79

Cette grille consigne une revue de schéma, du classement CLI et de la
documentation. Elle n’ajoute ni ne revendique de test comportemental.

Le futur clip reste bloqué pendant le développement. Son plafond global,
instance, téléchargements, traitement, transferts, revue et corrections
inclus, reste de **5,00 USD tout compris**. J79 n’utilise aucun média,
fournisseur ou instance.

## Contrat et revue statique

- [x] `job_brief` reste obligatoire et globalement contraint à une chaîne de
  longueur minimale 1; la chaîne vide est donc déjà rejetée pour toutes les
  versions.
- [x] Dans le conditionnel `schema_version=1.3.0`, `job_brief` possède
  `pattern: "\\S"`; une chaîne composée uniquement d’espaces, tabulations ou
  sauts de ligne est une erreur de schéma, classée par l’existant
  `schema_validation_failed` au code CLI `2`.
- [x] Le nouveau motif n’est pas appliqué globalement : les branches 1.1.0 et
  1.2.0 conservent leur comportement de lecture historique. Leurs autres
  règles de migration du prévol ne sont pas modifiées.
- [x] Le diff de schéma se limite à `job_brief` dans le conditionnel 1.3.0;
  les liens critère/livrable de J76, la contrainte de description de critère
  de J78 et les règles financières versionnées restent inchangés.
- [x] Le motif n’altère pas la valeur fournie : aucun trim ni normalisation
  n’est demandé. Un brief non blanc avec des espaces périphériques garde ces
  caractères; le motif ne limite ni la langue ni l’alphabet du texte.
- [x] Le template 1.3.0 conserve un `job_brief` non blanc valide.
- [x] Le classement de schéma existant couvre l’entrée invalide sans nouveau
  blocker ni check ID. La partition CLI demeure de **13 erreurs + 73 actions**,
  disjointe, et les **16 check IDs** restent inchangés.
- [x] La documentation opérateur décrit la règle 1.3.0, l’erreur générique de
  schéma/code `2`, la préservation du texte et le comportement legacy; le
  plafond du futur clip demeure **5,00 USD**.
- [x] Cette vérification est statique uniquement. Aucun scénario n’est déclaré
  exécuté.

## Vérifications comportementales différées

- [ ] **Différé :** chaîne vide rejetée par le schéma pour toutes les versions.
- [ ] **Différé :** brief blanc rejeté uniquement en 1.3.0 et classé
  `schema_validation_failed` au code `2`; les plans 1.1.0/1.2.0 ne subissent
  pas cette nouvelle règle.
- [ ] **Différé :** un brief Unicode contenant un caractère non blanc passe le
  schéma; les espaces périphériques sont préservés sans normalisation.
- [ ] **Différé :** template 1.3.0 et chemins legacy passent leur validation
  respective, sans changement des blockers existants.
- [ ] **Différé :** exécution des tests logiciels, build, import/runtime OWOW,
  API/provider, SSH, modèle, téléchargement, média ou instance cloud; ces
  actions sont hors du développement de J79.
