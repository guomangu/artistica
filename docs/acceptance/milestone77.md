# Grille d’acceptation statique — collisions de chemins de checkpoints J77

Cette grille consigne la revue statique du prévol, du CLI, du schéma, du
template et des guides. Elle ne contient pas de tests logiciels; les cas de
comportement restent différés.

Le futur test média de l’artiste reste bloqué pendant le développement. Le
budget total, instance, téléchargements, traitement, revue et corrections
inclus, reste limité à **5,00 USD tout compris**. Aucun média, fournisseur ou
instance n’est utilisé par J77.

## Contrat et revue statique

- [x] J73 continue d’exiger au moins un checkpoint par stage; un stage sans
  checkpoint garde le blocker `stage_checkpoint_missing`.
- [x] Deux checkpoints d’identifiants distincts avec exactement la même
  chaîne `local_path` déclenchent le blocker actionnable
  `checkpoint_path_collision`.
- [x] Un chemin de checkpoint égal à un `artifact.local_path` non nul déclenche
  le même blocker, quel que soit le rôle de l’artefact : les entrées humaines
  comme les sorties sont concernées.
- [x] Un `artifact.local_path=null` est ignoré dans la comparaison; un chemin
  de checkpoint ne collisionne qu’en cas d’égalité exacte avec un chemin
  d’artefact non nul.
- [x] Les chaînes sont comparées littéralement, sans normalisation ni accès au
  système de fichiers. Un chemin de checkpoint qui est le dossier parent du
  chemin d’un artefact est permis; un préfixe n’est pas une collision.
- [x] Le check existant `stage_checkpoints` ne passe que si chaque stage a un
  checkpoint et qu’aucune collision exacte n’existe. Aucun check ID nouveau
  n’est ajouté; les 16 IDs de contrôle restent alignés entre prévol et CLI.
- [x] `checkpoint_path_collision` est classé actionnable (code CLI `1`); la
  partition des erreurs/actions reste exhaustive et disjointe : 13 erreurs,
  73 actions.
- [x] Les règles de chemin sûr et de confinement d’archive restent séparées
  dans `_archive_valid`; le contrôle de collisions ne les remplace pas.
- [x] J74 continue de protéger les chemins de sorties d’artefacts; J76 conserve
  les liens critère-livrable du schéma 1.3.0 et le blocage de migration des
  anciens plans.
- [x] Schéma, template, README, guide, prévol et CLI exposent la même règle.
  Le plafond futur du clip reste **5,00 USD tout compris**.
- [x] Revue statique effectuée uniquement; aucun comportement à l’exécution
  n’est revendiqué.

## Vérifications comportementales différées

- [ ] **Différé :** deux checkpoints distincts ayant exactement le même
  `local_path` produisent `checkpoint_path_collision` et empêchent
  `stage_checkpoints` de passer.
- [ ] **Différé :** un checkpoint partageant son chemin exact avec un artefact
  d’entrée ou de sortie produit `checkpoint_path_collision`.
- [ ] **Différé :** des chemins de checkpoint et d’artefact distincts ne
  déclenchent pas ce blocker.
- [ ] **Différé :** un artefact dont `local_path` est nul ne participe pas à la
  comparaison.
- [ ] **Différé :** un chemin de checkpoint utilisé comme dossier parent d’un
  fichier d’artefact reste permis; seules les chaînes égales collisionnent.
- [ ] **Différé :** les chemins dangereux ou hors de l’archive restent bloqués
  séparément par la validation d’archive.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/offres/
  instance Vast, SSH, modèle, téléchargement, lecture ou génération média;
  ces actions restent hors du développement de J77.
