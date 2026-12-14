# J150 — extraire des clips séparés depuis le catalogue J149

## Rapport statique indépendant — revue finale

**État : PASS statique sur les commits examinés** : backend `a51f7f9`, DB
`c7c7b98` + `a28f69b`, frontend `53ac362` + `1fe4cc2`. Les identifiants,
formats, versions, caps, schéma et docs sont alignés. Le handler vérifie le
`time_base` et le premier PTS de chaque intervalle par une branche `showinfo`
intégrée à l’encodage; cela ne rajoute pas de processus FFmpeg. Un mismatch est
découvert dans le processus d’encodage concerné et échoue avant publication du
lot, pas avant le début de l’encodage. Les sorties restent privées et hashées
jusqu’à validation de tout le lot; le lease nettoie le staging en cas d’abandon.
La couverture complète de la fin et le nombre de frames de sortie ne sont pas
vérifiés et sont explicitement présentés comme limites des proxies. La
validation comportementale reste `DEFERRED_USER`.

## Grille d’acceptation statique

| Critère | État statique | Preuve à inspecter après intégration |
| --- | --- | --- |
| L’opération facultative `video.synthesize.selected-scene-intervals-to-mp4` a la direction `synthesize` et la capability `video.synthesize.selected-scene-interval-clips`. Elle consomme exactement un MP4 et un rapport J149 v1.0.0; elle reçoit `candidate_indexes` explicitement et produit `clips` (batch MP4 ordonné) plus un rapport JSON fermé et hash-bound. | Revue statique requise | Les identifiants, formats, directions, ports, cardinalités, versions et chemins de schéma concordent entre handler, manifeste, schéma et docs; la direction appartient à l’enum du contrat. |
| `candidate_indexes` est obligatoire, une liste de 1 à 32 entiers JSON exacts, sans booléens, uniques et strictement croissants. Chaque index doit correspondre à un `candidate_index` présent dans `intervals` du rapport J149; chaque sortie conserve le même ordre. Aucun index n’est choisi implicitement. | Revue statique requise | Le validateur refuse paramètres absents/supplémentaires, listes vides/trop longues, booléens, flottants, doublons, ordre décroissant et indexes hors catalogue. |
| Les octets exacts du MP4 sont hachés et comparés à `source_sha256` du catalogue J149; les octets exacts du rapport sont hachés et enregistrés. Le rapport J149 v1.0.0 est fermé, lié au même MP4, au même flux vidéo global, au même `time_base` et à des intervalles exacts cohérents. Les empreintes J147/J148 dans le catalogue sont une lignée transitive, pas des entrées relues par J150. | Revue statique requise | Lecture/hash bornés des deux entrées directes; comparaison du hash source; validation fermée des champs J149 et des relations PTS/flux; la provenance ne prétend pas avoir revérifié les rapports J147/J148 séparés. |
| Les bornes source d’un clip sont exactement `start_pts` et `end_pts_exclusive` de l’intervalle J149, en unités entières du `time_base` source; la fin reste exclusive. `trim` filtre ces PTS avant le réencodage. `setpts=PTS-STARTPTS` ne s’applique qu’après le trim pour établir une origine de sortie zéro; le rapport conserve les bornes source et mesure `output_start_pts=0` et `output_time_base`. Une branche `showinfo` intégrée à chaque encodage vérifie le time_base effectif du filtre et le premier PTS de l’intervalle. | Revue statique requise | Filtre `trim` avec les champs PTS du catalogue sans conversion en secondes; ordre du filtre `setpts`; branche `showinfo` par clip et compareur exact PTS/time_base. Toute divergence est découverte après que l’encodage de cette sortie a commencé, mais avant la publication du lot; tout staging privé est nettoyé. |
| Le profil ne convertit que les valeurs de PTS admises par le filtre d’origine zéro : `abs(start_pts)`, `abs(end_pts_exclusive)` et `duration_pts` ne dépassent pas `2^53`. J149 conserve son espace int64 plus large; J150 échoue fermé pour les intervalles non représentables exactement par le calcul `setpts`. | Revue statique requise | Bornes `2^53` appliquées avant FFmpeg; manifeste, schéma et docs annoncent la restriction; aucun `float` ne remplace le PTS source. |
| Un clip autonome silencieux est associé à chaque index demandé. Chaque MP4 de sortie est confirmé par ffprobe comme conteneur MP4 à un seul flux vidéo `mpeg4`/`yuv420p`, time_base rationnel positif, dimensions bornées et début mesuré à zéro. Le rapport lie chaque index, bornes/durée PTS source, hash et taille de sortie, codec, format pixel, dimensions, time_base de sortie et origine zéro. | Revue statique requise | Mapping ordered `candidate_indexes` ↔ `clips`, compte exact, hash/bytes du fichier stagé et validations ffprobe; `-map` sélectionne seulement le flux vidéo et `-an -sn -dn` exclut audio/sous-titres. |
| Le profil est fixe, logiciel et annoncé avant encodage : encodeur FFmpeg natif `mpeg4`, `-q:v 5`, `yuv420p`, muxeur MP4 fragmenté, un thread. Si l’encodeur ou le muxeur manque, l’opération échoue sans fallback. Aucun NVENC, GPU, `libx264`, dépendance, installation ou téléchargement n’est présumé. Les fMP4 peuvent être moins compatibles avec certains lecteurs. MPEG-4 q5 est avec perte : les clips sont des proxies de revue/correction, pas des masters; tout rendu final doit repartir du MP4 original et du catalogue J149. | Revue documentaire requise | Préflight strict des listings FFmpeg; provenance de profil mesuré; pertes/compatibilité/licence prudentes dans manifeste et docs; benchmark conceptuel seulement, aucun code/dependency copié. |
| Le lot est atomique : source et toutes les sorties restent en staging temporaire privé; le retour n’expose aucun clip ou rapport avant que tous les clips et caps soient vérifiés. Une erreur/timeout/abandon nettoie le staging; les entrées ne sont jamais modifiées. L’adapter ne contacte pas Vast.ai. Un traitement distant futur regroupe le lot dans un seul job, jamais une instance par clip. | Revue statique requise | Retour unique après validation complète via `AdapterOutputBatch`/lease; flux de clip depuis fichiers temporaires, pas de bytes MP4 matérialisés en mémoire; cleanup pour toutes les branches d’échec/abandon; aucune API/SSH/Vast. |
| Les caps sont cohérentes entre code, manifeste, schéma, docs et grille : MP4 ≤128 MiB, durée ≤300 s, ≤8 flux, source ≤1920×1080; J149 ≤256 KiB; 1–32 clips, ≤256 MiB chacun et ≤512 MiB cumulés; staging source+clips ≤640 MiB; rapport ≤256 KiB; ffprobe stdout JSON ≤1 MiB source et ≤64 KiB par clip, stderr ffprobe redirigé vers `DEVNULL` sans capture ni cap revendiqué; listings FFmpeg combined stdout/stderr ≤1 MiB par commande et ≤2 MiB au total; stderr FFmpeg d’encodage (showinfo inclus) ≤64 KiB par encodage et ≤2 MiB cumulé; diagnostics capturés ≤4 MiB. Maximum 34 processus FFmpeg (2 listings + 32 encodages, showinfo sans processus supplémentaire) et 33 ffprobe (source + sorties); protocoles `file`/`pipe`; deadline globale ≤3600 s et un thread de média. | Revue statique requise | Constantes, compteurs, limites stdout/stderr, staging, nombres d’invocations et scopes de capture comparés entre handler, manifeste et docs; le plafond disque ne comprend pas les rapports en mémoire. |
| Le temps, le coût et la qualité ne sont pas benchmarkés. La validation des fins/durations exactes des MP4 de sortie et du nombre de frames n’est pas déclarée comme garantie si le handler ne la mesure pas; seules les bornes source J149 sont la provenance demandée. Ce sont des proxies de révision avec limites documentées; les performances dépendent du codec, du GOP et du build FFmpeg. | Revue documentaire requise | Manifeste/schéma/docs distinguent PTS source exacts et couverture effective du clip; les caps et 3600 s sont des plafonds d’échec, pas une garantie. |

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| MP4 exact et rapport J149 v1.0.0 concordants; indexes valides dans l’ordre | Un MP4 silencieux validé par index et un rapport hash-bound, dans le même ordre, sans mutation des sources. | `DEFERRED_USER` |
| Hash source ou rapport périmé, JSON malformé/dupliqué, clés inconnues, version invalide, flux/time_base/PTS incohérents | Échec fermé, sans rapport ni clip partiel. | `DEFERRED_USER` |
| Paramètres absents, supplémentaires, vide, >32 indexes, booléens/flottants, doublons, ordre non strict ou index absent du catalogue | Rejet avant tout lancement FFmpeg; aucune sélection implicite. | `DEFERRED_USER` |
| PTS aux frontières ±`2^53`, puis PTS ou durée au-delà | Valeurs admises seulement si les trois bornes restent exactement représentables; sinon échec fermé avant FFmpeg. | `DEFERRED_USER` |
| La branche showinfo d’un encodage signale un time_base différent de ffprobe, un PTS initial inattendu, une configuration absente/ambiguë/tronquée | L’encodage de cette sortie peut déjà avoir commencé, mais aucun clip ni rapport n’est publié; tout le staging est nettoyé. | `DEFERRED_USER` |
| Encodeur/muxeur indisponible, FFmpeg/ffprobe absent, taille/durée/dimension/flux/log au-dessus des caps, timeout ou erreur d’un seul clip | Le batch entier échoue et le staging complet est nettoyé; aucun artefact partiel. | `DEFERRED_USER` |
| Un ou plusieurs clips sont interrompus ou leurs hashes/metadata de sortie changent après staging | Aucun clip/report n’est exposé; le lease supprime tout le lot. | `DEFERRED_USER` |
| MP4 fMP4 produit sur un lecteur/éditeur cible; rendu final demandé | La compatibilité utilisateur et la qualité restent à vérifier; le master ultérieur repart du MP4 original et des bornes J149, jamais d’un proxy. | `DEFERRED_USER` |

## Limites de validation

- Cette grille et la revue associée sont statiques. Aucun test exécutable n’est ajouté ou lancé.
- Aucun build, import du projet, runtime, fichier MP4/AAC, binaire FFmpeg/ffprobe, réseau/API, modèle/téléchargement, GPU, Vast.ai ou SSH n’est utilisé.
- Aucune qualité d’image, couverture de fin, performance, compatibilité lecteur, comportement de codec ou coût d’instance n’est validé ici; ces critères restent **`DEFERRED_USER`**.

## Références conceptuelles

- FFmpeg `trim` accepte des bornes en PTS d’entrée avec fin exclusive; `setpts` sert ici seulement à rétablir l’origine autonome. Le muxeur `segment` est écarté car il peut dépendre des keyframes.
- La licence FFmpeg dépend de la configuration locale (LGPL 2.1+ par défaut, composants optionnels GPL); aucune portion de code ou dépendance n’est reprise.
