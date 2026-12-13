# Grille d’acceptation statique — prévol de facturation du compte Vast J101

Cette grille porte sur le prévol budgétaire avant le futur traitement média.
Le budget reste limité à **5,00 USD cumulatif, tout compris**. Une attestation
locale décrit ce que l’opérateur a observé; elle ne constitue ni une lecture
automatique de l’état du compte ni un plafond appliqué par Vast. Une acceptation
du risque fournisseur ne relève pas ce montant. Seul un ordre budgétaire
ultérieur explicite de l’utilisateur, indiquant un nouveau montant et sa date,
peut le réviser; même alors, le garde-fou local ne crée aucun plafond fournisseur.

Pendant J101, aucun test, build, installation, import/runtime OWOW, API ou
interface Vast, connexion SSH, modèle, téléchargement, FFmpeg, traitement
média ou instance GPU n’est exécuté. Le gate de maturité demeure non évalué.

## Revue statique après intégration

- [x] Le workflow demande une attestation locale datée avant toute réservation
  ou création de l’instance.
- [x] Le modèle d’attestation identifie le plan et enregistre le solde/crédit,
  les frais visibles et l’heure d’observation sans conserver de numéro de
  carte, clé API ou autre secret.
- [x] Le modèle relève carte enregistrée et auto-rechargement, autres instances
  et volumes y compris arrêtés, ainsi que l’exposition de facturation connue.
- [x] Tant que le plafond absolu approuvé est 5,00 USD, le workflow bloque le
  lancement si aucun plafond fournisseur applicable et vérifiable ne borne
  l’exposition totale du compte/job; une estimation de job seule ne suffit pas.
- [x] Une attestation d’acceptation du risque ne modifie pas le plafond. Seul
  un ordre budgétaire explicite ultérieur de l’utilisateur avec un nouveau
  montant et une date peut le réviser; `hard_cap_usd` et le guard local ne
  deviennent pas pour autant un plafond fournisseur.
- [x] Les risques du solde nul sont explicites : l’instance peut être arrêtée,
  le stockage peut rester facturé et une carte enregistrée peut être débitée
  pour un solde négatif.
- [x] Après le rush, la procédure exige le contrôle des charges réelles, la
  confirmation de `Destroy` et de la suppression du stockage, puis l’archivage
  de l’attestation et du journal de facturation utile.
- [x] Le prévol et le garde budgétaire OWOW sont décrits comme des calculs
  locaux; ils ne consultent pas Billing, n’imposent pas de plafond atomique et
  n’exécutent pas `Destroy`.
- [x] Le mode on-demand `continuous_single_session` est préservé; aucune pause
  ou action `Stop` n’est introduite entre les étapes du rush, et `Destroy`
  intervient après copie et vérification locales.
- [x] Les liens entre la checklist, le workflow et le guide du garde budgétaire
  pointent vers des chemins présents et emploient les mêmes termes.
- [x] `git diff --check` passe après intégration; aucun test automatisé n’est
  créé ou exécuté dans le cadre de J101.

## Vérifications différées à l’utilisateur

- [ ] **DEFERRED_USER :** vérifier dans l’interface Billing du compte les
  crédits, paramètres d’auto-rechargement, moyens de paiement, frais observés
  et éventuels plafonds fournisseur avant de décider d’un lancement.
- [ ] **DEFERRED_USER :** examiner toutes les instances/volumes actifs ou
  arrêtés et confirmer que l’exposition de compte peut être limitée à 5,00 USD.
- [ ] **DEFERRED_USER :** après un futur traitement, comparer les charges
  affichées avec le plan et confirmer que l’instance et le stockage sont
  détruits.
- [ ] **DEFERRED_USER :** évaluer et approuver séparément le gate de maturité,
  puis seulement planifier les tests comportementaux et un essai média.
