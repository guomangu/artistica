# Grille de revue statique — Jalon 1

**Statut :** critères à vérifier à la fin de l'implémentation. Ce document est
une grille de revue, pas une preuve d'exécution.

## Portée de cette livraison

Cette livraison ne valide aucun comportement en exécution. Aucun test, build,
serveur, CLI de projet, rendu multimédia, modèle d'IA ou service VastAI n'a été
lancé. Conformément à la demande utilisateur, les tests et l'exécution concrète
seront faits après l'achèvement du framework. Les critères ci-dessous décrivent
les preuves à examiner à ce moment-là.

## Critères d'acceptation

| Critère | Preuves attendues à l'achèvement | Décision |
| --- | --- | --- |
| Graphe composable, navigable dans les deux sens | Le modèle distingue les nœuds `Artifact` et les opérations `TransformContract`; les entrées/sorties à cardinalité multiple forment des hyperarêtes. Le planificateur peut proposer un chemin de la source vers une cible depuis un point d'entrée quelconque et aussi des chemins de déconstruction. | `À VÉRIFIER`. Refuser si la logique est un tunnel T0→T9 ou si elle ne planifie que des conversions fichier-à-fichier. |
| Création, extraction, conversion et packaging distincts | Les contrats exposent une direction unique (`analyze`, `synthesize`, `convert`, `package`), des formats acceptés/produits, les prérequis, les capacités et les coûts connus. | `À VÉRIFIER`. Un contrat ne doit pas changer de rôle implicitement pendant un run. |
| Inverse et pertes annoncés honnêtement | Chaque opération déclare un profil de pertes; `reversible` pointe vers un `inverse_contract_id` réellement disponible. Les estimations restent distinguées des mesures exactes et les informations perdues sont nommées. | `À VÉRIFIER`. Échec si le système invente l'inverse en échangeant simplement entrée et sortie, ou s'il promet un retour bit-à-bit après une opération avec perte. |
| Format opaque sans plugin | Un fichier dont le format ou la sémantique n'est pas prise en charge peut être enregistré avec MIME/extension observée, taille et empreinte, puis exporté comme contenu opaque. Aucun plan d'analyse/conversion n'est proposé sans capacité compatible. | `À VÉRIFIER`. L'extension d'un format au catalogue ne compte pas comme un décodeur. |
| Provenance, empreintes, reprise et cache | Le manifeste versionné conserve les artefacts et objectifs; chaque `TransformRun` consigne références et hashes d'entrées/sorties, versions de contrat/plugin, paramètres normalisés, statut et checkpoint. Une clé de cache inclut toutes les versions et entrées pertinentes; une entrée modifiée invalide ses dérivés. | `À VÉRIFIER`. Ne pas réutiliser un résultat si sa provenance ne concorde pas. |
| Protection des fichiers humains | Un artefact `owner=human` est verrouillé et une transformation écrit vers un nouvel artefact dérivé. Le remplacement exige une action distincte ciblant l'identifiant et le hash attendus; une divergence de hash annule le remplacement. | `À VÉRIFIER`. Échec si une opération peut écraser implicitement un fichier humain. |
| Sobriété et plugins | Le noyau découvre/valide des contrats sans importer les dépendances média/GPU des plugins. Les besoins mémoire, CPU, disque, réseau et coûts inconnus sont visibles; un plan dépassant la limite choisie ou exigeant une capacité absente est bloqué avant lancement. | `À VÉRIFIER`. Aucun modèle, poids, runtime GPU ou fournisseur distant ne doit être obligatoire pour le noyau. |
| UX des coûts, prérequis et pertes | Avant toute planification, l'opérateur voit le plugin/version, les entrées/sorties, les prérequis manquants, coûts connus/inconnus, pertes et opérations externes/payantes. L'application conserve la source par défaut et demande confirmation avant suppression/remplacement. | `À VÉRIFIER`. Un coût non estimé ne doit pas apparaître comme nul et un service distant ne doit pas démarrer silencieusement. |
| Exemple brief texte → vidéo → 3D | Les documents décrivent un plan composable qui part d'un brief, passe par données/storyboard et médias/scene, produit une vidéo puis des artefacts 3D associés. Chaque étape générative identifie le renderer ou plugin requis; sans lui le plan est bloqué et n'invente pas de résultat. | `À VÉRIFIER`. L'exemple est une démonstration de contrats/planification, pas une promesse que le noyau seul génère une vidéo ou un mesh. |
| Exemple scène 3D → vidéo → texte et retour | L'analyse d'une scène relève uniquement les champs du format supporté; le rendu vidéo requiert un renderer déclaré; l'analyse vidéo extrait des données observables, avec OCR/transcription/synopsis conditionnés à leurs plugins. Le texte peut guider une nouvelle vidéo, mais ne restaure pas magiquement la géométrie source. | `À VÉRIFIER`. Le retour fidèle vers la 3D source utilise l'artefact original et sa provenance; une reconstruction depuis des frames est explicitement approximative. |

## Règles de vérification finale

1. Vérifier la concordance des champs entre les schémas, le contrat moteur, le
   manifeste et les parcours opérateur.
2. Pour chaque chemin d'exemple, vérifier les capacités et formats de chaque
   opération, y compris les raisons de blocage lorsqu'un plugin manque.
3. Vérifier la politique de cache à partir des entrées, paramètres, versions et
   dépendances déclarées, ainsi que l'invalidation après modification.
4. Vérifier qu'une opération ne reçoit pas les octets d'une entrée humaine en
   destination d'écriture sans confirmation explicite.
5. À la fin du développement, lancer les validations prévues dans une phase
   distincte. Ne pas marquer les critères comme exécutés sur la base de cette
   revue documentaire.

## Limites

Un graphe extensible ne garantit pas la prise en charge immédiate de chaque
codec, schéma, langage ou format propriétaire. Cette prise en charge dépend de
plugins compatibles. La revue statique peut repérer des contrats incohérents,
mais elle ne prouve ni la conformité des schémas à un validateur, ni les
résultats d'un rendu ou d'une conversion.
