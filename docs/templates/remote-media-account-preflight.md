# Fiche locale de prévol de facturation du compte

Cette fiche documente les observations opérateur avant un job distant et le
rapprochement après celui-ci. Elle ne contacte pas le fournisseur et n'impose
aucun plafond. `<workspace-root>` désigne le dossier portable qui contient
le sous-dossier `workspace/`; la racine du dépôt projet est
`<workspace-root>/workspace/<projet>`. Conserver une copie par job sous
`../media/00_preparation/account_preflight.md` lorsque les commandes sont
lancées depuis cette racine/CWD. Cela correspond au chemin canonique
`workspace/media/00_preparation/account_preflight.md` relatif à
`<workspace-root>`; les deux désignent le même emplacement physique. Les
chemins relatifs, dont `--output-dir`, suivent le CWD : lancer les commandes
depuis la racine du dépôt projet. Compléter la section de clôture après
`Destroy`.

**Ne jamais saisir de numéro de carte, code de sécurité, clé API, mot de passe,
jeton, clé privée ni donnée d'authentification.** Utiliser un alias de compte
non sensible et des états oui/non/inconnu.

## Observation avant lancement

- Alias local du compte (aucun identifiant secret) :
- Identifiant du job / plan et version :
- Date et heure de vérification, avec fuseau :
- Plafond absolu approuvé par l’utilisateur (USD) : `5.00`
- Instruction/date/contexte si l’utilisateur a explicitement approuvé un autre plafond :
- Dépenses confirmées déjà imputées à ce job (USD) :
- Devis d'offre revalidé le :
- Solde de crédits affiché (USD), relevé à :
- Dépenses de compute, stockage et transferts affichées mais pas encore rapprochées :
- Carte de paiement enregistrée : `oui / non / inconnu`
- Auto-rechargement activé : `oui / non / inconnu`; seuil affiché (USD), si connu :
- Débit automatique possible sur solde négatif, selon le compte : `oui / non / inconnu`
- Limite de dépense fournisseur réellement imposée au compte/job : `oui / non / inconnu`
- Source et portée de cette limite (compte, période, ressources incluses) :

| Ressource déjà présente sur le compte | État (active/arrêtée) | Frais visibles ou prévus (USD) | Inclus dans le plafond de ce job ? |
| --- | --- | ---: | --- |
| Instance ou volume 1 |  |  |  |
| Instance ou volume 2 |  |  |  |
| Autre ressource |  |  |  |

- Dépenses partagées, charges en attente ou ressources sans coût borné :
- Source de l'offre et taux compute/stockage/ingress/egress observés :
- Coût total prévu du job, réserve incluse (USD) :
- Marge conservée pour transfert, rafraîchissement du ledger et destruction (USD) :
- Mode de session vérifié : `on_demand`, session continue unique; aucune pause ni action `Stop` entre les étapes : `oui / non`

## Décision de lancement

- [ ] **BLOQUÉ** : avec le plafond absolu actuellement approuvé, un plafond fournisseur applicable n'est pas vérifiable ou les ressources/charges partagées ne sont pas bornées.
- [ ] **PRÊT** : un plafond fournisseur applicable et toutes les charges partagées sont vérifiés; la prévision et la réserve tiennent sous le montant absolu approuvé consigné ci-dessus.

Une acceptation de risque ou une case « estimation à risque » ne change pas le plafond approuvé et n'autorise jamais un dépassement. Seule une instruction budgétaire explicite ultérieure de l'utilisateur peut approuver un autre montant. Consigner ce montant, la date et le contexte de l'instruction, mettre à jour le plan et refaire les vérifications; un nouveau montant ne lève pas les exigences de plafond fournisseur et de bornage des charges.

Décision, justification et date :

Nom/initiales de l'opérateur (facultatif) :

Un solde nul peut interrompre le calcul GPU sans arrêter les frais de stockage.
Une carte enregistrée ou l'auto-rechargement peut entraîner des débits. Ne pas
lancer un job en mode strict si ces coûts ne sont pas bornés; le prévol local et
le `hard_cap_usd` ne contrôlent que les valeurs du job déclarées.

## Rapprochement après le rush

- Date et heure de vérification, avec fuseau :
- Instance et identifiant local/label :
- État final confirmé dans le compte : `détruite / encore présente / inconnu`
- Volumes associés : `aucun / supprimés / encore présents / inconnu`
- Lignes de charges revues (compute, stockage, ingress, egress, frais externes) :
- Montant réellement affiché à cette vérification (USD) :
- Comparaison au budget et explication des écarts :
- Confirmation qu'aucun autre frais de stockage associé ne subsiste : `oui / non / inconnu`
- Preuve locale non sensible archivée (journal, facture/ledger expurgé) :
- Action corrective requise :

Une vérification ultérieure peut être nécessaire si le ledger ou le solde est
encore en cours de mise à jour. `Destroy` doit être confirmé dans le compte; la
commande envoyée seule ne prouve pas la suppression des frais.
