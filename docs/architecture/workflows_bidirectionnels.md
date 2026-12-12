# Parcours opérateur bidirectionnels

**Statut :** spécification UX du jalon 1; ces parcours ne sont ni implémentés
ni exécutés. Aucun modèle d'IA ou service VastAI n'est requis par le noyau.

## Point de départ : un objectif, une source, un chemin vérifiable

L'interface ne demande pas à l'utilisateur de suivre une succession fixe
d'étapes T0–T9. Elle lui demande :

1. **Quelle est la source ?** Un brief, une vidéo, un fichier 3D, un document ou
   tout autre artefact reconnu. La source enregistrée est un `Artifact` avec
   son format, son empreinte et son propriétaire.
2. **Quel résultat est attendu ?** Par exemple une vidéo H.264, un rapport texte
   ou un modèle glTF. Le format cible est explicite.
3. **Quel chemin convient ?** Le planificateur propose les `TransformContract`
   compatibles. Chaque exécution prévue devient un `TransformRun` consigné
   avec ses entrées, sorties et sa provenance.

Un parcours est représenté comme un graphe orienté : une opération peut
consommer plusieurs artefacts et produire plusieurs artefacts. L'interface
peut donc montrer des branches, des convergences et des chemins retour. Une
opération qui analyse une vidéo et une opération qui fabrique une vidéo sont
deux contrats distincts. Le graphe peut être parcouru dans les deux sens
seulement lorsqu'il existe un contrat applicable dans chaque sens.

## Ce que montre chaque opération

Avant de planifier une chaîne, l'utilisateur peut ouvrir la fiche de chaque
transformation :

- les artefacts d'entrée et de sortie, avec leurs types et formats;
- son rôle : `analyze`, `synthesize`, `convert` ou `package`;
- le plugin et sa version, ses capacités et ses dépendances;
- si elle tourne localement ou transmet des données à un service externe;
- ses besoins estimés en temps, mémoire, stockage et éventuels frais, lorsque
  le plugin sait les estimer;
- son profil de pertes : champs conservés, champs estimés, champs supprimés et
  informations impossibles à retrouver;
- si le contrat déclare un inverse réellement disponible. L'interface ne
  déduit jamais un inverse du seul fait qu'une conversion existe.

Une opération exacte et déterministe peut être marquée comme telle. Une
extraction estimative indique son degré de confiance si le plugin le fournit;
sinon, elle est simplement qualifiée d'estimative. Les coûts inconnus restent
« non estimés » au lieu d'être présentés comme nuls.

Le résultat est toujours un nouvel `Artifact`. Les entrées humaines demeurent
verrouillées et intactes. L'interface demande une confirmation distincte avant
toute action explicitement destructive telle que supprimer une version ou
remplacer un fichier; l'action par défaut conserve la source. Une opération
externe, payante ou nécessitant un accès distant doit aussi être révélée avant
son lancement et demander un accord explicite.

Si aucun chemin n'existe, l'interface montre le premier prérequis manquant
(format non lu, plugin absent, dépendance indisponible ou consentement requis)
et propose de s'arrêter, d'ajouter un plugin ou de choisir une autre cible. Elle
ne marque pas la chaîne prête tant que ce blocage subsiste.

## Parcours A — brief texte vers vidéo puis contenu 3D associé

**But :** partir d'un brief décrivant un personnage et une scène, obtenir une
vidéo finale et un fichier 3D associé, puis comprendre ce que la vidéo permet
de récupérer.

| Étape | Artefact ou opération | Ce qui est présenté à l'utilisateur |
| --- | --- | --- |
| 1 | Brief texte fourni par la personne (`owner: human`) | Le brief est conservé comme source verrouillée. Si son format est du texte brut, le système peut le cataloguer sans prétendre en comprendre l'intention. |
| 2 | `analyze`: brief structuré → champs de projet | Une saisie structurée peut être enregistrée directement. L'interprétation automatique d'un texte libre exige un plugin d'analyse; le résultat est une proposition à relire, pas une vérité garantie. |
| 3 | `synthesize`: champs de projet → storyboard et spécification de scène | Le parcours peut utiliser un storyboard écrit par la personne ou un plugin déclaré. Les plans et paramètres retenus apparaissent dans le graphe avant leur utilisation. |
| 4 | `synthesize`: spécification de scène → scène 3D (`.glb`) | Un moteur procédural déterministe peut créer la géométrie qu'il sait décrire. Une création organique depuis le texte dépend d'un plugin dédié, absent par défaut. Le format 3D et les limites sont affichés. |
| 5 | `synthesize`: scène, plans et médias disponibles → vidéo (`.mp4`) | Un renderer peut animer une caméra ou assembler les médias fournis. Le rendu déterministe exige les outils et codecs déclarés par le plugin. La création d'images, de voix ou de mouvements absents n'est pas implicite. |
| 6 | `package`: vidéo, sous-titres et métadonnées → livrable | La vidéo finale et ses artefacts sources sont inscrits séparément avec leurs empreintes et liens de provenance. |

Le graphe conserve la branche de scène 3D comme source du rendu. Pour remonter
de la vidéo vers son scénario ou sa scène, un parcours peut analyser les
métadonnées, la timeline, les images-clés et les sous-titres. Les métadonnées
inscrites à la production peuvent être retrouvées sans ambiguïté; une
description sémantique du contenu visuel nécessite un plugin adapté. La
géométrie originale n'est pas récupérable d'une vidéo plate par simple
conversion. Elle reste disponible parce que la scène `.glb` d'origine est
conservée dans le graphe.

**Chemin retour illustratif :** vidéo finale → extraction exacte du flux et de
la durée → échantillonnage des images et de leurs temps → lecture de sous-titres
présents → synopsis estimatif, si un plugin de vision est configuré. Le synopsis
peut guider une nouvelle édition ou un nouveau brief; il ne recrée pas à lui
seul le modèle 3D source.

## Parcours B — scène 3D vers vidéo vers texte

**But :** rendre une scène 3D en vidéo, en extraire une description et revenir
ensuite à une vidéo ou à la scène originale.

1. La scène `.glb` ou un format pris en charge entre au registre comme
   `Artifact`. Un contrat d'analyse peut relever exactement les métadonnées
   exposées par le fichier : objets, matériaux référencés, caméras, animations
   et dimensions, selon les capacités du plugin.
2. Si la scène est statique, l'interface peut proposer une transformation
   explicite `synthesize` « créer une animation de tour de caméra » avec durée,
   angles et format cible. L'utilisateur valide ces paramètres; ce n'est pas
   présenté comme une animation déjà présente dans la source.
3. Un renderer de scène produit la vidéo. Un encodeur compatible peut ensuite
   remuxer ou convertir le conteneur. Le rendu est déterministe uniquement
   lorsque le contrat, les versions d'outils et les paramètres le garantissent.
4. Des opérations `analyze` séparées peuvent extraire la durée et les pistes,
   choisir des images à certains temps, lire un texte incrusté si un plugin
   OCR est disponible, et transcrire une piste audio si un plugin de
   reconnaissance est configuré. Les frames sont observables; les légendes
   visuelles sont estimatives; une transcription n'existe que si une piste
   sonore contient de la parole ou si du texte est fourni.
5. L'utilisateur peut produire un résumé texte, un storyboard annoté ou de
   nouveaux sous-titres à partir des informations extraites. L'interface
   distingue les métadonnées exactes, le texte réellement présent et les
   descriptions déduites.

**Chemin retour :** le texte extrait peut servir à éditer des légendes, puis à
assembler une nouvelle vidéo si un renderer/encodeur compatible est disponible.
Le plan propose la scène 3D originale comme entrée si elle existe toujours. Le
chemin « synopsis → nouvelle géométrie 3D » est une nouvelle synthèse, pas une
restauration; son plugin doit déclarer son caractère estimatif et sa perte.

## Parcours C — reprise depuis un artefact humain

Lorsqu'une personne fournit une vidéo, un fichier audio, un modèle ou un
storyboard déjà produit, l'interface l'enregistre comme entrée d'origine avec
son propriétaire, son empreinte et son verrou. Le planificateur part de cet
artefact et ne réclame que les transformations en aval nécessaires à la cible.
Si le fichier existe déjà dans le projet, il ne le réimporte pas sous un autre
nom sans signaler le doublon. Une modification se fait dans un nouvel artefact;
le remplacement ou l'effacement demande une confirmation dédiée.

À la reprise, l'interface distingue : artefacts humains verrouillés, résultats
réutilisables dont la provenance correspond encore aux entrées, résultats
devenus obsolètes et opérations manquantes. Elle peut proposer de reprendre
depuis n'importe quel nœud connu sans imposer le point d'entrée historique.

## Parcours D — format inconnu ou plugin absent

Si aucun adaptateur ne reconnaît le format, le système peut enregistrer le
fichier comme artefact opaque, conserver son nom, sa taille et son empreinte et
permettre son export. Il ne prétend ni l'analyser, ni le convertir, ni
l'indexer sémantiquement. L'interface affiche la capacité manquante et permet
d'ajouter un plugin ou de poursuivre avec un autre fichier connu. L'ajout d'un
plugin ne réinterprète pas silencieusement les anciens résultats; le nouvel
aperçu de capacité est présenté avant toute opération.

## Limites de promesse

- Un graphe extensible peut accueillir de nouveaux formats; cela ne signifie
  pas que tout format est compris sans adaptateur.
- Deux contrats d'orientation opposée ne garantissent pas une restitution
  bit-à-bit ou sémantique : pertes, arrondis, variantes de rendu et éléments
  latents doivent rester visibles.
- Le noyau ne nécessite ni modèle, ni accélérateur, ni service distant. Les
  plugins ultérieurs peuvent proposer de telles opérations, avec dépendances,
  coût et destination des données clairement présentés.
- Une transformation ne démarre qu'après la décision explicite de l'opérateur
  de produire le chemin planifié. La planification et l'affichage du graphe
  restent distincts de l'exécution.
