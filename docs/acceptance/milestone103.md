# Grille d’acceptation statique — prévol de budget absolu J103

Cette grille consigne la revue documentaire du prévol de compte Vast et de la
convention portable des chemins média. `<workspace-root>` désigne le dossier
contenant le sous-dossier `workspace/`; la racine du checkout est
`<workspace-root>/workspace/<projet>`.

Le plafond absolu actuellement approuvé reste **5,00 USD cumulatif**. Cette
revue statique ne vérifie pas le compte réel, n’autorise pas un lancement et ne
déclare pas le framework prêt pour l’essai média.

## Revue statique

- [x] Le workflow ne présente pas l’estimation du job, `hard_cap_usd` ou le
  garde-fou local comme garantie de dépense maximale fournisseur; le plan seul
  ne prouve pas un plafond de compte.
- [x] La fiche de prévol requiert une observation datée du solde et des frais,
  l’état des moyens de paiement et de l’auto-rechargement, un plafond fournisseur
  applicable/vérifiable avec sa portée, ainsi que l’inventaire et les charges
  des ressources partagées.
- [x] Avec le plafond absolu de 5,00 USD, le gate de lancement reste fermé si
  aucun plafond fournisseur applicable n’est vérifiable ou si l’exposition des
  ressources/charges partagées ne peut pas être bornée.
- [x] Une acceptation d’incertitude ou du risque ne relève pas le plafond et
  n’autorise pas son dépassement. Seule une instruction budgétaire explicite
  ultérieure de l’utilisateur, datée et comportant un nouveau montant, peut
  réviser le montant approuvé; le changement exige ensuite la mise à jour du
  plan et une nouvelle revue.
- [x] La documentation conserve une convention portable :
  `<workspace-root>/workspace/<projet>/../media/...` (ou `../media/...` depuis
  le CWD de la racine projet) correspond à
  `<workspace-root>/workspace/media/...`, forme canonique depuis
  `<workspace-root>`.
- [x] La fiche et le workflow demandent après le rush le rapprochement des
  charges réelles et la confirmation dans le compte de `Destroy` et de la
  suppression de tout stockage facturable; envoyer la requête seule ne suffit
  pas.
- [x] La readiness du framework demeure **NON ÉVALUÉE** : cette revue
  documentaire ne constitue pas la preuve datée requise pour changer cet état.
- [x] Les tests, l’exécution du framework, les exports média et l’essai de bout
  en bout restent `DEFERRED_USER`; aucun test exécutable, build, import/runtime,
  appel au fournisseur ni création de dossier média n’a été effectué pour J103.
- [x] `git diff --check` passe sur la grille et ses changements.

## Vérifications utilisateur différées

- [ ] **DEFERRED_USER :** avant tout lancement futur, vérifier l’interface de
  facturation du compte et établir qu’un plafond fournisseur applicable est
  réellement activé et vérifiable; faute de quoi, garder le gate fermé tant que
  5,00 USD demeure le plafond absolu.
- [ ] **DEFERRED_USER :** évaluer formellement la readiness du framework sur
  preuves référencées et datées, puis ouvrir la phase d’essai seulement après
  la validation prévue.
