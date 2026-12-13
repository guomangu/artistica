# Grille d’acceptation statique — publication atomique du snapshot J58

Cette grille porte sur le durcissement de la publication locale du snapshot
J57. C’est une revue statique du contrat, du code et de la documentation; elle
n’ajoute ni ne remplace une suite de tests logiciels. Les cases restent vides
jusqu’à la revue des changements intégrés. Une lecture de code ne prouve pas
le comportement face aux courses, signaux, coupures de courant ou systèmes de
fichiers particuliers; ces cas restent différés ci-dessous.

Aucune instance, aucun fournisseur, média, modèle ou service distant n’est
concerné par cette étape.

## Validation et préparation avant toute mutation

- [x] Le snapshot complet est composé, sérialisé et borné en mémoire avant
  toute création de fichier temporaire; les limites numériques, de profondeur,
  de nombre de valeurs et de taille totale sont explicites.
- [x] Les décimaux sont rendus en tokens JSON exacts et finis, les chaînes sont
  échappées par le sérialiseur JSON, et les types non pris en charge/`float`
  sont refusés; aucune substitution textuelle globale n’est utilisée.
- [x] La validation contre le schéma J54 embarqué et la validation complète de
  la sérialisation précèdent toute mutation du système de fichiers.
- [x] Une entrée JSON invalide, une erreur de schéma/validateur, une valeur non
  sérialisable, un dépassement de borne ou un chemin invalide échoue avant la
  création du temporaire et ne touche aucun contenu préexistant.

## Fichier temporaire et écriture complète

- [x] Le répertoire parent de destination doit déjà exister; cette commande ne
  crée aucun répertoire parent.
- [x] Le fichier temporaire est créé dans le même répertoire que la destination
  finale, avec un nom non ambigu, une création exclusive et sans suivre un
  lien symbolique (`O_EXCL`/`O_NOFOLLOW` ou garantie équivalente documentée).
- [x] Le parcours du chemin parent est composant par composant sans suivre de
  symlink (`O_DIRECTORY|O_NOFOLLOW`); les parents symboliques sont donc
  refusés. Le contrôle rejette les composants `..`, NUL et backslash. La grille
  n’attribue pas de garantie distincte aux formes lexicales normalisées par
  `Path`.
- [x] L’écriture gère les écritures courtes jusqu’à ce que tous les octets du
  payload soient écrits; elle traite les erreurs sans annoncer la publication
  complète.
- [x] Le temporaire est synchronisé (`fsync` du descripteur) avant d’être
  publié; l’ordre d’écriture, de synchronisation et de publication est
  documenté dans le code/runbook.

## Publication atomique sans écrasement

- [x] Le temporaire est publié vers la destination finale par une opération
  atomique `os.link` sans suivi du lien source, qui échoue si le nom final
  existe déjà au moment de la publication, selon les garanties du système de
  fichiers; l’opération ne remplace ni ne tronque un contenu déjà présent à
  cet instant.
- [x] Conclusion de conception statique : le temporaire complet est synchronisé
  avant la création du lien dur atomique. Sous les garanties normales du
  système de fichiers et hors modification concurrente non coopérative, le
  chemin final devrait donc être absent avant le lien, puis désigner le fichier
  complet après celui-ci. Il s’agit d’une déduction du code, pas d’une preuve
  d’interruption; cette preuve comportementale reste différée ci-dessous.
- [x] Le descripteur du répertoire parent est synchronisé après la publication
  du lien final, puis de nouveau après la tentative de retrait du nom
  temporaire, afin de rendre durables les changements de répertoire autant
  que le système de fichiers le permet.
- [x] Si la synchronisation du répertoire échoue après la publication, le
  service échoue sans retirer le fichier final. La CLI renvoie une erreur
  générique; le guide avertit que la destination peut déjà exister et que sa
  durabilité n’est pas confirmée, puis demande de la vérifier avant une
  nouvelle tentative. Aucun code ne prétend avoir annulé la publication ni
  garantir que la destination est absente.

## Nettoyage, fichiers orphelins et limites de durabilité

- [x] Sur une erreur récupérable avant publication, le nettoyage tente de
  vérifier `st_dev`/`st_ino` du temporaire avant son `unlink`. Cette vérification
  est best-effort : le `stat` et l’`unlink` ne forment pas une opération
  atomique, donc un processus non coopératif du même UID peut remplacer le nom
  entre les deux. Le code et la documentation ne promettent pas qu’un tel
  substitut sera toujours préservé.
- [x] Une interruption brutale peut laisser un temporaire orphelin. Le nom et
  l’emplacement sont documentés de façon à éviter de le confondre avec un
  snapshot final; aucun nettoyage après crash ou balayage automatique n’est
  promis sans garantie d’identité.
- [x] Les erreurs après publication ne suppriment pas aveuglément le chemin
  final : le service conserve le fichier après publication, la CLI renvoie le
  code `2`, et le guide explique que le fichier peut exister malgré l’erreur,
  que sa durabilité peut rester incertaine et qu’il faut vérifier avant de
  réessayer.
- [x] La documentation décrit une publication atomique du nom final et les
  limites réelles de durabilité. Elle ne présente pas `fsync` comme une
  garantie absolue contre toute panne matérielle, tout cache de contrôleur ou
  tout comportement de système de fichiers.
- [x] La portée de l’atomicité est bornée à la visibilité du nom final
  (absent ou complet) et au non-écrasement au moment de l’opération atomique,
  dans le modèle normal des primitives locales. Elle ne promet pas une
  isolation contre un autre processus du même UID qui modifie les entrées de
  répertoire ou le temporaire de façon non coopérative avant ou après cette
  opération.
- [x] Les garanties dépendent des primitives disponibles et du système de
  fichiers local; leur absence produit un échec fermé avant toute mutation,
  ou une limite explicitement documentée. Aucun fallback non atomique n’est
  décrit comme équivalent.

## Revue et contrôles différés

- [x] Le code, le contrat CLI, le runbook J57 et cette grille concordent sur
  le comportement de la destination existante, la visibilité du temporaire,
  la publication atomique, le nettoyage et les erreurs après publication.
- [x] Les contrôles statiques autorisés (`git diff --check`, parsing JSON et
  revue statique du chemin d’écriture) passent. Aucun test, build, import ou
  runtime OWOW n’a été lancé.

## Vérifications comportementales différées

- [ ] **Différé :** exécution nominale et confirmation que le fichier final
  obtenu est entier, valide et correctement synchronisé.
- [ ] **Différé :** collision et course avec une destination créée par un
  autre processus; confirmation qu’aucun contenu préexistant n’est écrasé.
- [ ] **Différé :** interruption/kill aux différentes phases; confirmer que le
  final est absent ou complet, que les sources et contenus préexistants sont
  intacts et caractériser tout temporaire orphelin.
- [ ] **Différé :** erreurs d’écriture, `fsync` du fichier, publication et
  `fsync` du répertoire; vérifier le rapport exact des états publiés,
  incertains et non publiés.
- [ ] **Différé :** durabilité après redémarrage/coupure et comportement sur
  les systèmes de fichiers réellement supportés; aucun plafond absolu de
  durabilité n’est déduit de cette revue statique.
