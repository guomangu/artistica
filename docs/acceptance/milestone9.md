# Revue d’acceptation — Jalon 9

## Portée et statut

Cette grille couvre le plugin de référence vidéo local, optionnel, qui assemble
une séquence PNG en MP4 et inspecte un MP4 pour produire des métadonnées
structurelles et une seule image échantillonnée. Le manifeste
`examples/plugins/ffmpeg_reference/adapter.json` a été lu statiquement au
commit de worker DB `82abf7c`. À cette revue, le code du handler et les guides
restent à intégrer; le manifeste seul ne prouve donc pas que les opérations
sont exécutables. Leur présence et leur concordance devront être vérifiées
statiquement avant intégration finale.

**Toutes les validations fonctionnelles restent `DEFERRED_USER`.** Aucun test
n’est ajouté ou lancé. Aucun build, installation, import du package OWOW, CLI,
application, runtime, handler, plugin, serveur, BrowserOS, média, modèle d’IA,
instance VastAI, téléchargement, rendu ou appel de FFmpeg/ffprobe n’est
effectué. BrowserOS est sans objet pour ce plugin CLI/local. Les validations
comportementales attendront l’achèvement du projet et une demande ultérieure de
l’utilisateur.

## Contrats actuellement déclarés

Le manifeste version `0.1.0` déclare deux opérations avec consentement humain
requis, sans réseau, sans GPU et sans cache :

| Opération | Entrées → sorties déclarées | Limites déclarées | Pertes et portée |
| --- | --- | --- | --- |
| `video.synthesize.png-sequence-to-mp4` | De 1 à 120 PNG ordonnés → un MP4 | 32 Mio/image, 128 Mio cumulés, 1920×1080, 24 images/s, durée maximale 5 s, sortie 256 Mio, temporaire 384 Mio, un thread, délai de processus 60 s | Cadence fixe et encodage avec perte; les timings originaux, octets PNG et métadonnées non déclarées ne sont pas restitués. Aucun inverse exact n’est déclaré. |
| `video.analyze.metadata-and-frame` | Un MP4 → rapport JSON et une PNG échantillonnée au milieu | Entrée 128 Mio, durée maximale 300 s, 1920×1080, 8 flux, JSON 1 Mio, image 16 Mio, temporaire 160 Mio, un thread, délai de processus 60 s | Le rapport garde seulement un sous-ensemble structurel; une seule frame est extraite. Pas d’audio, OCR, transcription, résumé sémantique ou reconstruction de la vidéo. |

Le manifeste exige des exécutables système `ffmpeg` et/ou `ffprobe` déjà
fournis par l’opérateur. Ce ne sont pas des dépendances Python et aucune
installation n’est automatique. Il déclare une vérification de leur présence
après consentement explicite et un nouveau contrôle avant l’exécution. Le
manifeste ne prouve pas qu’un chemin, encodeur ou muxer existe sur une machine.

Les plafonds mémoire annoncés sont des estimations. Un thread et un délai de
processus borné ne garantissent pas un plafond RSS ni une isolation CPU; aucun
sandbox du décodeur multimédia n’est revendiqué. Les paramètres opérateur ne
doivent pas être interpolés dans une chaîne de shell ni exposés comme options
FFmpeg libres.

## Grille des preuves et vérifications différées

| Domaine | Contrôle statique avant intégration | Validation fonctionnelle |
| --- | --- | --- |
| Manifeste et registre | Vérifier les contrats contre les schémas et `AdapterManifest`, l’égalité des operation/contract IDs, entrypoint, directions, formats, ports, cardinalités, versions et extensions. Confirmer `implementation_available` seulement si les handlers correspondants sont livrés et raccordés. La découverte doit traiter les formats inconnus comme opaques et ne doit ni importer le plugin ni sonder un exécutable. | `DEFERRED_USER` — vérifier la découverte et les capacités sans consentement, puis le blocage clair quand plugin, binaire ou encodeur est absent. |
| Activation et consentement | Confirmer l’activation distincte et explicite, le fingerprint lié au code/package et le recontrôle avant chaque run. L’activation d’un plugin Python in-process ne constitue pas un sandbox. Aucun binaire ne doit être lancé à la découverte ou à la planification. | `DEFERRED_USER` — confirmer qu’aucun import ni processus ne précède le consentement exact, puis tester le refus, le changement de fingerprint et l’absence de dépendance système. |
| Invocation subprocess | Vérifier des listes d’arguments fixes et séparés, sans shell, commande ni option FFmpeg issue directement d’une valeur utilisateur. N’accepter que des fichiers locaux temporaires contrôlés; exclure les protocoles réseau et les entrées distantes. Refuser les chemins de sortie préexistants et ne jamais écrire dans une source ou un emplacement fourni hors du répertoire temporaire privé. | `DEFERRED_USER` — vérifier les arguments observés, l’absence de réseau, les chemins hostilement formés et la suppression du processus enfant sur erreur/expiration. |
| Entrées et signatures | Vérifier une lecture en blocs bornés des `ArtifactReader`, sans `subprocess.run(input=...)` ni mise en mémoire intégrale d’un média. Pour la synthèse, contrôler la signature/IHDR PNG, dimensions, cardinalité, ordre et budgets avant conversion. Pour l’analyse, borner le staging local du MP4 avant les deux outils. | `DEFERRED_USER` — vérifier les fichiers malformés, les tailles limites et dépassements, changements de source, arrêts anticipés et nettoyage temporaire. |
| Sorties et publication | Vérifier le plafonnement de chaque flux et du total, ainsi que l’arrêt/kill du processus en cas de timeout ou dépassement. Le handler doit fermer/nettoyer les enfants et fichiers temporaires si le consommateur ferme le générateur. Aucune sortie partielle ne doit être publiée comme résultat final; la provenance doit rattacher sorties, contrat, version plugin et sources. | `DEFERRED_USER` — vérifier les sorties valides/invalides, dépassements, arrêt du consommateur, erreurs de publication, absence de clobber et reprise du run. |
| Ressources, réseau et cache | Confirmer l’absence de dépendance média Python, de modèle, d’accès réseau/GPU et de binaire inclus. Les commandes fixent un seul thread; le timeout enfant et les bornes d’octets, de durée et d’espace temporaire doivent être appliqués par le handler. Le contrat reste non cacheable tant que l’environnement FFmpeg/ffprobe et codecs ne sont pas fingerprintés. Ne pas présenter ces contrôles comme limitation RSS/CPU. | `DEFERRED_USER` — mesurer les consommations locales et confirmer qu’un dépassement interrompt l’enfant; les mesures ne valent pas garantie de confinement. Vérifier qu’aucun cache n’est réutilisé. |
| Exactitude et limites sémantiques | Vérifier que l’analyse n’annonce que des métadonnées structurelles et une frame médiane; aucun audio, OCR, transcription ou résumé n’est annoncé. Vérifier la mention des pertes, l’absence d’inverse exact, et qu’un chemin MP4→frame→nouvelle vidéo ne prétend pas restituer la vidéo source. | `DEFERRED_USER` — comparer visuellement les échantillons et inspecter les métadonnées pour quelques fichiers compatibles, uniquement après la demande de validation. |
| Documentation et installation | Vérifier que les guides donnent une procédure manuelle sans installation automatique, identifient les exécutables système requis, montrent les blocages en leur absence et rappellent limites, consentement, ressources et pertes. | `DEFERRED_USER` — suivre le guide localement après achèvement et autorisation; vérifier les messages sans divulgation de chemins ou données brutes. |

## Risques à ne pas masquer

La déclaration « sans réseau » dans un manifeste ne confine pas à elle seule
un processus tiers. Le handler doit n’accepter que les entrées locales
préparées dans un espace temporaire privé et restreindre les protocoles
multimédias; aucune URL ni ressource référencée externe ne doit être traitée.
Le décodeur FFmpeg est un processus natif et ses limites RSS/CPU ne sont pas
garanties par OWOW.

Une image extraite au milieu d’une vidéo est une réduction très partielle. La
synthèse fixe une cadence et produit un encodage avec perte. La provenance
permet de retrouver les artefacts source du run, mais ne rend pas les sorties
inversibles. Aucun rendu 3D, décodage audio ou interprétation du contenu vidéo
n’est fourni par ce jalon.

## Statut de validation

La revue de ce jalon est documentaire et statique. `git diff --check` est le
seul contrôle autorisé des changements. Aucun comportement, disponibilité
d’outil, compatibilité codec, timeout réel, limite de sortie, nettoyage de
sous-processus ou rendu n’est déclaré vérifié. Tous ces critères restent
`DEFERRED_USER` jusqu’à une demande ultérieure de validation concrète.
