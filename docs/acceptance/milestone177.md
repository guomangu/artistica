# J177 — qualifier les octets de l'inventaire de transferts

## Contrat et revue documentaire

- [x] Le template emploie la nouvelle version `schema_version: "1.1.0"` et
  garde une seule ligne par `(stage_id, artifact_id, direction)`; une ligne
  n'est pas répliquée pour les retries, transferts partiels ou reprises.
- [x] Chaque ligne 1.1 sépare `payload_bytes`, `wire_bytes_estimated` et
  `wire_bytes_observed`. Payload désigne la taille logique du contenu; les
  totaux wire représentent tous les octets des tentatives, y compris les
  octets partiels/retry/reprise. Les compteurs de tentatives sont explicatifs
  et ne sont pas ajoutés une deuxième fois.
- [x] Une valeur inconnue est `null`. Les sommes ingress/egress sont séparées
  pour chaque mesure, calculées comme des additions entières exactes dans la
  borne signée 64 bits; elles restent `null` si la direction est vide ou si
  une valeur est inconnue. Un total déclaré connu hors borne échoue fermé.
- [x] Le format 1.0 reste disponible avec son schéma d'origine. Son
  `byte_count` demeure legacy et non qualifié : aucune conversion implicite en
  payload/wire ni agrégation à partir de cette valeur.
- [x] La documentation distingue ces agrégats déclarés d'une mesure réseau,
  d'une preuve d'exhaustivité, d'une facture, d'un prix, d'une readiness ou
  d'une confirmation de l'offre. Aucun chemin déclaré n'est lu, staté ou haché.
- [x] Le rapprochement du plan indique que `model_download_bytes` est un
  sous-total d'ingress déjà inclus dans `ingress_bytes`, à ne pas additionner
  deux fois.
- [x] Le rapport expose `byte_totals_basis=declared_v1_1` pour la nouvelle
  interprétation ou `legacy_unqualified_v1_0` pour l'ancien `byte_count`, afin
  que le consommateur n'attribue pas la nouvelle sémantique aux données 1.0.
- [ ] Revue indépendante statique : à confirmer sur le snapshot final après
  correction des deux écarts
  documentaires; aucun comportemental n'a été exécuté.

## Limites

Cette grille atteste l'alignement documentaire statique des versions, des
champs et de leur sémantique. Les résultats restent des valeurs déclarées par
l'opérateur; ils ne prouvent pas le volume transmis ou facturé. Le contrôle ne
calcule aucun tarif, ne vérifie aucune offre, ne lit aucun chemin d'artefact et
n'autorise aucun lancement. La validation comportementale reste
**`DEFERRED_USER`**.

Aucun test, build, import, exécution, accès média, appel fournisseur/Vast.ai,
SSH, réseau ou GPU n'est effectué dans ce jalon.
