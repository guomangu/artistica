# Cahier des charges — OWOW, framework universel de contenu

## Objectif

Construire un framework local, modulaire et extensible pour créer, transformer,
analyser et déconstruire des contenus numériques. Un même projet doit pouvoir
entrer par n'importe quel artefact reconnu, reprendre à une étape intermédiaire,
et parcourir un graphe de transformations dans les deux sens : texte, images,
audio, vidéo, scènes et maillages 3D, CAO, documents et formats ajoutés par des
plugins.

Le terme « universel » décrit le contrat d'extension et le graphe commun. Un
format n'est réellement transformable que si un adaptateur compatible est
installé et déclare ses capacités. Le planificateur doit signaler clairement
les pertes d'information, les limites et les étapes non réversibles; il ne doit
pas promettre une conversion sémantique impossible.

## Exigences prioritaires

1. **Graphe bidirectionnel** : les artefacts sont des nœuds typés; les
   transformations sont des arêtes déclarant leurs formats d'entrée et de
   sortie, leur sens, leur coût, leur caractère réversible ou avec perte, et
   leurs prérequis. Le planificateur calcule des chemins source-cible
   indépendamment du sens de la chaîne historique T0-T9.
2. **Création et déconstruction** : chaque plugin peut exposer des opérations
   d'analyse/extraction et de synthèse/assemblage. Les deux opérations peuvent
   partager des contrats et se composer dans le graphe.
3. **Reprise et provenance** : manifestes versionnés, historique des
   transformations, empreintes de contenu, checkpoints et cache déterministe
   quand c'est possible.
4. **Protection humaine** : les fichiers explicitement apportés par une
   personne restent immuables par défaut. Toute écriture produit une nouvelle
   version ou un nouvel artefact; un remplacement exige une action explicite.
5. **Architecture à plugins** : chargement paresseux, capacités déclarées,
   dépendances optionnelles et absence de dépendance lourde dans le noyau. Les
   formats inconnus restent stockables, catalogués et exportables comme
   artefacts opaques.
6. **Sobriété** : noyau compatible avec un poste de 8 Go de RAM, pas de
   téléchargement automatique de poids de modèles ni de dépendances GPU.
   Pendant le développement, aucun modèle d'IA ni instance VastAI ne sera
   lancé; le framework lui-même ne sera pas exécuté et ses tests ne seront pas
   lancés avant l'achèvement du développement.
7. **Extensibilité** : interfaces neutres permettant d'ajouter plus tard des
   moteurs locaux, distants ou assistés par IA, sans qu'ils soient requis pour
   le noyau ni activés par défaut.

## Flux de référence

Un brief texte peut être décomposé en spécification, storyboard, image, scène
3D, vidéo et livrables; une vidéo peut être déconstruite en métadonnées,
timeline, plans, audio, images et texte; une scène 3D peut être analysée en
géométrie, matériaux, caméras et description, ou servir de source à une vidéo.
Chaque flux passe par le même registre d'artefacts et le même planificateur.
Les conversions aller-retour déclarent explicitement ce qui est conservé,
estimé ou perdu.

## Hiérarchie des sources

- Les demandes explicites de l'utilisateur définissent les contraintes
  d'exécution et les priorités.
- Le white paper OWOW V2 fournit des idées de domaines, de contrats, de reprise,
  de qualité et de livrables. Ses propositions VastAI, GPU, modèles, essais
  concrets et séquence strictement linéaire ne sont pas des consignes à suivre
  lorsqu'elles contredisent les contraintes ci-dessus.
- `projets inspiration initial/musicamical` sert de référence d'architecture
  et de qualité; ne pas en recopier le code ou les assets dans le nouveau
  noyau.

## Hors périmètre pendant le développement

- Lancement d'instances VastAI, téléchargement ou exécution de modèles d'IA.
- Exécution du projet, rendu d'exemples, installation d'outils médias lourds,
  génération d'artefacts multimédias ou lancement des tests avant l'achèvement
  du framework.
- Promesse qu'un format arbitraire est compris sans plugin capable de le lire.

## Conditions de fin

Le framework doit avoir son noyau, ses contrats de plugins, son graphe de
transformations bidirectionnel, la reprise/provenance, ses adaptateurs
déterministes documentés, son interface utilisateur finale et ses consignes
d'installation. Les tests et l'exécution de bout en bout seront reportés à la
phase explicitement réservée après l'achèvement du développement.
