# Exemples opérateur bidirectionnels

Ces exemples décrivent des chemins que des plugins optionnels pourraient
déclarer; ils ne signifient pas que les adaptateurs média ou 3D sont fournis
ou activés. Les flèches d'analyse ne sont pas automatiquement les inverses
des flèches de synthèse. Chaque chemin doit passer par `discover`, inspection,
`preview`, consentement explicite et planification avant `run`.

Les coûts ci-dessous sont inconnus tant qu'un manifeste installé ne les estime
pas. L'opérateur doit demander le consentement plugin pour chaque activation ou
invocation externe. Un coût externe positif, réseau, GPU requis, effet de bord
ou gate déclaré demande aussi l'approbation métier correspondante; la politique
du projet doit autoriser les ressources. Aucun de ces parcours n'est réalisable
par le noyau seul.

## Création : texte → spécification → scène 3D → vidéo

```mermaid
flowchart LR
  A[Brief texte humain verrouillé] -->|analyse proposée| B[Story et spécification]
  B -->|synthèse géométrique| C[Scène 3D]
  C -->|rendu et encodage| D[Vidéo]
```

| Flèche / contrat illustratif | Adaptateur facultatif et capacités | Coût et gate | Information préservée et perte | Inverse réel |
| --- | --- | --- | --- | --- |
| Brief → story/spécification (`analyze`) | `story.text-to-spec`, `text.story.spec`; compréhension sémantique du texte. Pas d'adaptateur natif équivalent. | Coût inconnu sans manifeste. Gate si coût positif, réseau/GPU, effet de bord ou approbation déclarée. | Le brief humain d'origine reste intact et hashé. L'intention ambiguë, le ton ou les détails omis dans la spécification sont perdus ou interprétés; la proposition demande une revue humaine. | Aucun inverse exact. Une spécification ne reconstitue pas le texte source. |
| Story/spécification → scène 3D (`synthesize`) | `scene.spec-to-3d`, `scene.build`; géométrie, matériaux et objets explicitement pris en charge. | Coût/temps/mémoire inconnus; scène complexe peut dépasser une machine de 8 Go. Gate selon les besoins et le profil déclaré. | La spécification et les paramètres sont conservés comme artefacts sources; seule la géométrie et les propriétés déclarées sont produites. Les détails non spécifiés ne sont pas inventés avec garantie. | Aucun inverse exact par défaut; la géométrie ne conserve pas le texte de conception complet. |
| Scène 3D → vidéo (`synthesize`/`render`) | `scene.render.video`, `scene.render` et `video.encode`; moteur 3D, codec/conteneur et formats compatibles requis. | Rendu potentiellement long, stockage important, dépendance codec et GPU optionnelle. Coût externe inconnu; gate réseau/GPU/coût selon contrat. | La scène, caméra et paramètres de rendu restent dans le graphe. La vidéo ne montre que les vues rendues; géométrie cachée, topologie, matériaux et profondeur ne sont pas récupérables exactement depuis les pixels. | Aucune inversion vidéo → scène originale. Conserver l'artefact 3D d'origine. |

La vidéo finale et tous les artefacts intermédiaires sont des sorties distinctes
avec hash et provenance. La vidéo seule ne suffit pas à retrouver la scène 3D.
Un résultat d'analyse ou de génération estimative ne remplace jamais le brief,
la spécification ou la scène d'origine.

## Déconstruction : vidéo → métadonnées/images → estimation 3D → texte

```mermaid
flowchart LR
  V[Vidéo source verrouillée] -->|sondage/décodage| M[Métadonnées]
  V -->|décodage à des temps choisis| F[Images échantillonnées]
  F -->|reconstruction estimative| S[Scène 3D estimée]
  M --> T[Rapport texte]
  S -->|description estimative| T
```

| Flèche / contrat illustratif | Adaptateur facultatif et capacités | Coût et gate | Information préservée et perte | Inverse réel |
| --- | --- | --- | --- | --- |
| Vidéo → métadonnées (`analyze`) | `video.inspect`, `video.container.metadata`; bibliothèque qui reconnaît le conteneur. Le sondage natif du noyau ne décode pas la vidéo. | CPU et lecture locale; coût externe inconnu. Gate si le plugin requiert réseau/GPU/coût ou le déclare. | Les champs présents et effectivement lus (durée, pistes, codec déclaré) peuvent être extraits; ce ne sont pas des preuves que les pistes sont décodables ou sémantiquement comprises. Les frames et contenus absents des métadonnées ne sont pas récupérés. | Aucun inverse exact des métadonnées vers la vidéo. |
| Vidéo → images à des temps choisis (`analyze`/`extract`) | `video.frames.extract`, `video.decode.frames`; décodeur correspondant au codec. | CPU, mémoire et espace temporaire selon taille/durée; GPU ou coût externe seulement si manifeste le déclare. Consentement plugin explicite requis. | Les images décodées aux timestamps demandés sont conservées comme nouveaux artefacts. Les frames non échantillonnées, audio et métadonnées non exportées ne figurent pas dans ces images. | Aucun inverse exact; un ensemble d'images n'est pas le flux vidéo original. |
| Images → estimation de scène 3D (`analyze`/`synthesize`) | `scene.photogrammetry.estimate`, `scene.reconstruct`; outil de reconstruction multi-vues. Aucun adaptateur natif ne fournit cette capacité. | Peut demander beaucoup de CPU, mémoire/GPU, espace et temps; coûts inconnus jusqu'au manifeste. Bloquer si les limites locales/politique sont dépassées. | Le rapport peut estimer les surfaces visibles, pose et échelle selon les données disponibles. Surfaces cachées, mouvement, profondeur ambiguë, reflets et textures sont incomplets ou estimés. | Aucun inverse exact vers la vidéo ni vers la scène 3D originale; le résultat est une nouvelle estimation. |
| Métadonnées/estimation → texte (`synthesize`) | `report.scene-to-text`, `scene.caption`; gabarit déterministe ou analyse sémantique distincte. Un modèle, s'il est requis, est un plugin facultatif. | Coût inconnu. Gate pour réseau, GPU, coût externe ou approbation déclarée; sans plugin, aucun texte sémantique n'est promis. | Le texte peut citer séparément faits lus et inférences. Il réduit les données géométriques et temporelles à une description; confiance et inconnues doivent rester visibles. | Aucun inverse exact du texte vers la scène ou la vidéo. |

Les deux branches de déconstruction peuvent être planifiées séparément puis
réunies pour le rapport texte si leurs ports le permettent. Les artefacts images,
métadonnées et vidéo originale restent préservés par le graphe. Un chemin de
retour vers une vidéo ou une scène est une nouvelle synthèse et non une
restauration.

## Réversibilité native vérifiée

L'inspection statique du registre natif actuel ne fournit aucun couple de
contrats déclaré réversible : les opérations textuelles disponibles portent
`reversible=false`, `loss_profile=known_loss` et une liste de pertes. En
particulier, CSV → enregistrements JSON puis JSON → CSV peut retrouver certaines
valeurs de cellules, mais perd les choix de quoting et les fins de ligne; cette
paire n'est donc pas un inverse exact. L'opérateur ne doit afficher un inverse
que si le manifeste nomme explicitement le contrat inverse et que sa relation
est réellement validée.
