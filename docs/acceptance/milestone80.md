# Grille d’acceptation statique — noms de composants distants J80

Cette grille consigne une revue de code, schéma et documentation uniquement.
Elle n’ajoute ni ne revendique de tests logiciels ou de validation à
l’exécution.

Le futur clip reste bloqué pendant le développement. Le plafond de coût global,
instance, téléchargements, traitement, transferts, revue et corrections inclus,
reste **5,00 USD tout compris**. J80 ne consulte aucun média, fournisseur ou
instance.

## Contrat et revue statique

- [x] Le schéma garde `components[].name` obligatoire. Une propriété `name`
  absente est donc une erreur de schéma/entrée, classée par l’existant
  `schema_validation_failed` au code CLI `2`.
- [x] Le schéma n’ajoute pas de contrainte non-blanche globale à `name` : un
  texte composé d’espaces seuls reste de forme valide et peut atteindre le
  contrôle sémantique du prévol.
- [x] `_component_provenance_blockers` vérifie maintenant que `name` n’est pas
  blanc avec `version`, `license`, `source_uri` et `sha256`, uniquement pour
  l’union des composants référencés par des stages distants. Un nom blanc
  entraîne le blocker existant `component_provenance_incomplete`; le check
  `component_provenance` n’est pas ajouté lorsque ce blocker existe.
- [x] Les composants uniquement locaux ou non référencés par un stage distant
  ne sont pas inclus dans cette validation sémantique de provenance.
- [x] La vérification de `name` est additive à J68 : provenance complète
  déclarative (`version`, `license`, `source_uri`, `sha256`) et URI absolue
  syntaxiquement valide restent exigées pour les composants distants. Aucune
  résolution réseau, inspection de fichiers, validation de licence ou
  vérification de hash d’assets n’est effectuée.
- [x] Le contrôle de téléchargement J67 reste distinct : il considère les
  composants référencés par des stages distants, leur cache déclaré et leurs
  octets d’acquisition; il n’est pas remplacé par le contrôle de provenance.
- [x] Aucun blocker ni check ID n’est ajouté. La partition CLI demeure de
  **13 erreurs + 73 actions** disjointe, et les **16 check IDs** restent
  inchangés.
- [x] La documentation et cette grille conservent le plafond futur du clip à
  **5,00 USD tout compris**.
- [x] Aucun scénario comportemental n’est déclaré exécuté.

## Vérifications comportementales différées

- [ ] **Différé :** `name` absent échoue au schéma et produit une erreur
  d’entrée/code `2`.
- [ ] **Différé :** un `name` blanc passe la forme du schéma, mais bloque
  `component_provenance` avec `component_provenance_incomplete` (code `1`)
  lorsque le composant est référencé par un stage distant.
- [ ] **Différé :** un `name` non blanc ne déclenche pas ce blocker; la réussite
  globale dépend toujours des autres valeurs de provenance, URI, ressources et
  contrôles du plan.
- [ ] **Différé :** composants locaux uniquement ou non référencés non affectés
  par cette nouvelle règle sémantique.
- [ ] **Différé :** contrôles J67 de taille/cache/téléchargement et J68 de
  provenance URI/hash gardent leur résultat et leur portée prévus.
- [ ] **Différé :** tests logiciels, build, import/runtime OWOW, API/provider,
  SSH, modèle, téléchargement, média, conversion ou instance cloud; ces actions
  restent hors du développement de J80.
