# Culture du projet OWOW

Ce document résume les principes du projet pour orienter les décisions de
conception. Le [cahier des charges](CAHIER_DES_CHARGES.md) reste la source
autoritaire des objectifs, des contraintes et des conditions de fin. En cas de
différence, le cahier des charges et les demandes explicites de l’utilisateur
prévalent.

## Construire un cadre commun, sans promettre l’impossible

OWOW fournit un registre d’artefacts et un graphe commun pour les opérations
d’analyse, de création, de transformation et de déconstruction. Son ambition
est d’accepter des parcours depuis différents types de contenus et de reprendre
à une étape intermédiaire. « Universel » qualifie le cadre d’extension : un
format n’est exploitable que si un adaptateur compatible déclare l’opération,
les formats d’entrée et de sortie, les prérequis, les coûts et les pertes
pertinents. Un artefact inconnu peut rester opaque; le noyau ne prétend pas
comprendre un format sans adaptateur.

Les transformations doivent indiquer ce qu’elles préservent, estiment ou
perdent. Une opération avec perte ou non réversible ne doit pas être présentée
comme un aller-retour exact. Les opérations d’analyse et de synthèse doivent
pouvoir être décrites par des contrats composables dans le graphe.

## Préserver les sources et rendre les reprises compréhensibles

Les artefacts apportés explicitement par une personne restent immuables par
défaut. Une nouvelle écriture produit une nouvelle version ou un nouvel
artefact; remplacer une source exige une action explicite. La provenance,
l’historique, les empreintes et les checkpoints servent à expliquer une
transformation et à reprendre le travail lorsque c’est possible. Une reprise ou
un cache ne doit pas être présenté comme déterministe si ses entrées ou ses
conditions ne le justifient pas.

## Garder le noyau sobre et les extensions explicites

Le noyau vise un poste disposant de 8 Go de RAM et évite les dépendances lourdes,
les téléchargements automatiques de modèles et les prérequis GPU. Les capacités
optionnelles restent isolées dans des adaptateurs déclarés et activés
explicitement. Les moteurs locaux, distants ou assistés par IA peuvent être
envisagés comme extensions; ils ne sont ni requis ni activés par défaut.

Pendant la phase de développement, OWOW et ses tests ne sont pas exécutés,
aucun média n’est généré et aucune instance VastAI ni modèle d’IA n’est lancé.
Les essais concrets et les validations de bout en bout sont réservés à la phase
ultérieure explicitement prévue par le cahier des charges et demandée par
l’utilisateur.

## Références de décision

Le [registre des benchmarks](BENCHMARKS.md) consigne les idées comparées, leurs
limites et les licences des sources. Il ne supplante pas le cahier des charges
et ne transforme pas les exemples externes en exigences produit.
