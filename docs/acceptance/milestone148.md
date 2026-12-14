# J148 — produire des aperçus des coupes choisies

## Grille d’acceptation statique

| Critère | État statique | Preuve à inspecter après intégration |
| --- | --- | --- |
| L’opération facultative `video.analyze.mp4-selected-scene-previews` consomme exactement un MP4 et un rapport de coupes J147 `schema_version: "1.1.0"`. Elle vérifie le SHA-256 des octets MP4 exacts, l’index global du flux vidéo et le `time_base` de ce flux contre le rapport et le ffprobe courant. Les rapports J147 v1.0 sans PTS sont refusés. | Revue statique requise | Contrat du manifeste, validation fermée du rapport v1.1, hash calculé pendant staging, comparaison de l’index et du time_base au flux courant avant lancement FFmpeg. |
| Le paramètre `candidate_indexes` est obligatoire, entier-list strict d’au moins un et au plus 32 valeurs. Chaque entrée est un entier Python exact (les booléens sont refusés), est un index zéro-based dans le tableau `candidates`, existe dans ce tableau, et la liste est distincte et strictement croissante. Aucun candidat n’est sélectionné implicitement. | Revue statique requise | Set exact des paramètres, validation du type sans coercition, cardinalité, ordre et bornes par rapport au rapport sélectionné. |
| Les positions viennent uniquement des champs `pts` signés du rapport v1.1; aucun timestamp fourni librement par l’appelant n’est accepté. Un PTS dont la valeur absolue dépasse `2^53` est refusé avant FFmpeg, car l’évaluateur AVExpr de `select` utilise `double` et ne peut pas comparer exactement tous les entiers int64. Aucun arrondi ne peut être présenté comme exact. | Revue statique requise | Construction du sélecteur exclusivement depuis les PTS validés; borne de précision exacte; paramètres sans timestamp libre ni chemin d’interprétation arrondi. |
| FFmpeg conserve les timestamps sources avec `-copyts`. Il n’émet que les frames demandées et aucun flux audio, sous-titres ou données. Le time_base réel indiqué par `showinfo` doit correspondre exactement au flux global vérifié; les PTS observés doivent correspondre à la sélection dans le même ordre et avec la même cardinalité. Toute valeur absente, invalide, répétée, inattendue ou réordonnée échoue fermé. | Revue statique requise | Arguments explicites de flux/filtre/mapping, whitelist `file`/`pipe`, analyse bornée des lignes `showinfo`, vérifications PTS et time_base avant publication. Aucun scan complet ou extraction de frames non choisies. |
| Un PNG validé est produit par candidat, dans l’ordre demandé. Le rapport fermé et versionné relie chaque index de candidat au PTS et `time_base` sources, au SHA-256 du PNG et à ses dimensions. `timestamp_seconds` du rapport J147 est une valeur décimale d’affichage; l’autorité de position exacte est le PTS entier avec le `time_base`, sans exiger une égalité décimale rationnelle exacte. | Revue statique requise | Nouveau schéma JSON plugin-owned et fermé; hash et dimensions mesurés sur chaque PNG stagé; correspondance ordonnée candidat/image; le texte de l’opération conserve clairement la distinction entre affichage et position exacte. |
| Le MP4 source n’est pas modifié. Toutes les images et le rapport sont validés avant qu’une sortie ne soit exposée; sur toute erreur, le staging est nettoyé et aucun lot partiel n’est retourné. Les PNG utilisent le transport batch/lease déjà disponible. | Revue statique requise | Aucun chemin d’écriture visant la source; réutilisation du lease `AdapterOutputBatch`; retour unique après validation du compte, des PNG, des hashes et du rapport. |
| Les caps sont cohérents entre handler, manifeste, schémas et documentation : MP4 ≤128 MiB et durée ≤300 s; ≤8 flux; source preview ≤1920×1080; sélection 1–32; PNG ≤16 MiB chacune et ≤128 MiB au total; staging ≤256 MiB; rapport ≤256 KiB; délai global ≤600 s; un thread; sorties et logs bornés; protocoles `file`/`pipe` uniquement. | Revue statique requise | Constantes et vérifications handler comparées aux limites de l’adapter et du schéma; le plafond dimensionnel 1920×1080 est documenté comme profil preview conservateur. |
| La documentation présente ces images comme des aperçus bas niveau destinés au choix humain. L’opération ne choisit pas de scènes, n’élabore pas de plan sémantique et ne prétend pas interpréter le contenu de la vidéo. | Revue documentaire requise | README, BENCHMARKS et guides audiovisual/adapters/extraction cohérents; limitation et contrôle utilisateur explicites. |

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| Rapport v1.1 correspondant au MP4 exact, au flux vidéo et au time_base actuels; indexes valides `[0]` ou plusieurs indexes ordonnés | Un PNG valide et un rapport cohérent sont produits pour chaque index demandé, dans le même ordre. | `DEFERRED_USER` |
| Rapport v1.0, rapport malformé/ambigu, hash source obsolète, index global absent ou time_base différent | Échec fermé avant publication d’image ou rapport. | `DEFERRED_USER` |
| `candidate_indexes` vide, trop longue, non entière, contenant booléen, négatif/hors limites, absent du rapport, dupliqué ou non ordonné | Rejet des paramètres sans sélection implicite ni coercition. | `DEFERRED_USER` |
| PTS avec `abs(pts) <= 2^53` puis PTS hors de cette plage | Le premier est comparé exactement; le second est refusé avant FFmpeg. | `DEFERRED_USER` |
| `showinfo` rapporte un time_base absent, ambigu ou différent; PTS sélectionné absent, extra, dupliqué ou mal ordonné | Échec fermé; aucune image ou rapport partiel. | `DEFERRED_USER` |
| PNG tronqué, invalide, dimensions hors profil ou taille excessive; total/staging/rapport au-dessus du cap | L’opération entière échoue et le staging temporaire est nettoyé. | `DEFERRED_USER` |
| Timeout, FFmpeg/filter manquant, sortie/log tronqué ou processus en erreur | L’opération échoue sans artefact partiel et sans modification du MP4 source. | `DEFERRED_USER` |

## Limites de validation

- Cette grille J148 est documentaire et statique; aucun test exécutable n’est ajouté ou lancé.
- Aucun build, import du projet, installation, runtime, MP4/AAC, binaire FFmpeg/ffprobe, réseau, modèle, téléchargement, API/Vast, SSH ou GPU n’est utilisé.
- L’implémentation ne sera pas considérée comportementalement validée par la seule inspection; compatibilité du build FFmpeg, vérification des PTS et qualité des aperçus restent **`DEFERRED_USER`**.

## Références primaires

- Documentation FFmpeg [`select`](https://ffmpeg.org/ffmpeg-filters.html#select) et [évaluation d’expressions](https://ffmpeg.org/ffmpeg-utils.html#Expression-Evaluation).
- API FFmpeg [`AVExpr`](https://ffmpeg.org/doxygen/trunk/eval_8h.html).

Références déjà consultées par l’orchestrateur principal le 2026-12-14; aucune recherche réseau n’a été effectuée dans ce jalon.
