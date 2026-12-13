# Grille d’acceptation statique — collisions de chemins d’artefacts J74

Cette grille consigne la revue statique des livraisons du prévol, du CLI, du
schéma, du template et des guides. Elle n’ajoute ni ne lance de tests logiciels.
Les scénarios comportementaux restent différés.

Le futur test média de l’artiste reste bloqué pendant le développement. Le
budget total, instance, téléchargements, traitement, revue et corrections
inclus, reste limité à **5,00 USD tout compris**. J74 n’inspecte aucun média,
fichier d’archive, fournisseur ni instance.

## Contrat et critères d’acceptation

- [x] Le nouveau check ID `artifact_paths` est aligné entre le prévol et le CLI.
- [x] Le contrôle compare les chaînes `local_path` non nulles telles quelles,
  sans résolution, normalisation ni accès au système de fichiers.
- [x] Le blocker actionnable `artifact_output_path_collision` est ajouté si
  deux artefacts distincts partagent exactement le même `local_path` et qu’au
  moins l’un d’eux a un `produced_by_stage` non nul.
- [x] Deux artefacts qui sont tous deux des entrées (sans producteur) peuvent
  partager le même chemin; un chemin nul ne participe pas à la comparaison.
- [x] Le check `artifact_paths` ne passe pas lorsque la collision définie par
  J74 est présente. Les erreurs d’ID ou de référence restent attribuées à
  leurs contrôles existants.
- [x] `artifact_output_path_collision` est classé comme blocker actionnable
  code 1; la partition globale erreur/action reste exhaustive et disjointe.
- [x] La détection d’alias reste distincte de `_archive_valid`, qui continue de
  vérifier les chemins dangereux et leur inclusion sous l’archive de l’étape.
- [x] Schéma, template, README, guide, prévol et CLI décrivent le même contrat;
  les autres contrôles J73 et précédents restent préservés.
- [x] Revue statique des livraisons effectuée; aucun résultat comportemental n’est
  revendiqué.

## Vérifications comportementales différées

- [ ] **Différé :** deux artefacts distincts avec le même chemin et au moins
  une sortie produisent `artifact_output_path_collision` et omettent
  `artifact_paths` des contrôles passés.
- [ ] **Différé :** deux artefacts d’entrée seuls avec le même chemin ne
  produisent pas ce blocker.
- [ ] **Différé :** chemins distincts, chemins nuls, collisions incluant une
  sortie, IDs dupliqués et références invalides sont classés selon leurs
  contrôles respectifs.
- [ ] **Différé :** chemins dangereux ou hors de l’archive restent bloqués par
  la validation d’archive, sans normalisation ni accès au système de fichiers.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/offres/
  instance Vast, SSH, modèle, téléchargement, lecture ou génération média;
  ces actions restent hors du développement de J74.
