# J151 — plan éditable de placement scènes/transcript

## Revue statique indépendante

**État : PASS statique** sur les commits backend `7630ab7` et `3a8180b`, DB
`88b541d`, `5c33349` et `0e2b8e8`, frontend `107d0f6`, `9931487` et
`f5050e0` (intégrés dans le principal jusqu’à `43c36f3`). Les identifiants,
ports, formats, caps, schémas et explications du workflow concordent. La revue
a vérifié le handler, le manifeste, les deux schémas et les
guides/README/BENCHMARKS. `git diff --check` est propre; le parseur JSON a lu
les trois fichiers JSON du manifeste et des schémas, et `ast.parse` a analysé
la syntaxe du handler sans l’importer.

La validation comportementale reste **`DEFERRED_USER`**. Aucun test exécutable
n’a été ajouté ou lancé.

## Grille d’acceptation statique

| Critère | État statique | Vérification |
| --- | --- | --- |
| L’opération facultative `video.package.selected-scene-transcript-edit-plan` est déclarée en direction `package` et capability `video.package.scene-transcript-edit-plan`. Elle consomme exactement les ports `video`, `interval_report`, `transcript`, `plan` et ne produit que `report`. Le plan source est `data.timeline`; le rapport dérivé est `analysis_report`. | PASS | L’ID, la direction, capability, cardinalités, formats, types d’artefacts, entrypoint et handler sont cohérents entre `adapter.json`, le code et les guides. Aucun changement du validateur central ou des schémas globaux. |
| Le plan source éditable est fermé, versionné (`format=owow-scene-transcript-edit-plan-v1`, `schema_version=1.0.0`) et comporte les hashes du MP4, catalogue J149, transcript, index global de flux, `time_base` et 1–32 entrées explicites. Une entrée nomme candidate, segment, `word_index` nul ou entier, bord `start`/`end`, offset signé et position de timeline. | PASS | `edit-plan.schema.json` ferme les clés; le handler exige exactement ces champs, types numériques entiers non-booléens, version et valeurs de format. Les exemples et workflow décrivent le plan source séparé de son rapport dérivé. |
| Les SHA-256 correspondent aux octets exacts du MP4, catalogue, transcript et plan. Le MP4 est lu en flux uniquement pour son hash, sans staging, décodage, FFmpeg ou ffprobe. Le hash lie le contenu mais n’est ni signature ni preuve d’authenticité. Aucun audio n’est fourni pour établir que le transcript provient de la musique. | PASS | Les lectures JSON sont bornées; le hash MP4 est streaming avec plafond 128 Mio; les liens de hashes sont vérifiés avant publication. Manifest/schema/docs précisent les limites de provenance, l’absence d’audio et la nécessité de le lier lors d’un rendu futur. |
| Le catalogue J149 v1.0.0 est fermé, borné à 256 Kio et cohérent en source, stream, `time_base`, PTS et durées. Le plan ne relit pas J147/J148 ni ne réinterroge le MP4 : J149 porte leur lignée transitive et sert de référence pour le flux/temps. | PASS | Le handler vérifie les champs J149, hashes, intervalles, `duration_pts=end_pts_exclusive-start_pts`, bornes du flux, membership des candidates, PTS ordonnés et valeurs entières signées/non signées dans leurs plages. Le `time_base` positif est limité à 12 chiffres par composant dans le handler et les schémas. Docs disent explicitement que J147/J148 ne sont pas des entrées relues et que les rapports ne sont pas signés. |
| Les références transcript sont vérifiées avec des entiers exacts : version, forme fermée, segments et mots ≤4096 cumulés, durée ≤359999999 ms, bornes positives, ordre et non-chevauchement des segments/mots, confinement des mots au segment, confiance ppm et ancre réellement présente. L’ancre segment/mot et son bord sont explicites. | PASS | `_validate_transcript` rejette clés inconnues, booléens/flottants numériques, mauvais types/plages, segments/mots mal ordonnés ou hors parent/durée et dépassement du total; `_validate_plan` résout l’index demandé et le bord choisi. La grille distingue ces invariants inter-champs des garanties structurelles des schémas. |
| Candidate indexes dans le montage sont uniques mais peuvent être réordonnés. Les `timeline_start_ms` explicites sont strictement croissants et vérifiés par `timeline_start_ms = anchor_ms + offset_ms`, dans `[0, transcript.duration_ms]`. Chaque entrée conserve tout l’intervalle J149 à vitesse d’origine, sur une piste unique sans transition ni overlay; les gaps sont permis, overlaps et fins hors transcript refusés. | PASS | Le handler ne trie pas et préserve l’ordre du plan; il rejette les candidates dupliquées et les positions non croissantes. Pour `time_base=num/den`, il calcule `end_scaled = timeline_start_ms*den + duration_pts*num*1000` en entiers arbitraires, exige `end_scaled <= transcript.duration_ms*den` et `next_timeline_start_ms*den >= end_scaled`. Aucun flottant ou arrondi ne convertit les unités. |
| Le rapport est un nouvel artefact fermé/versionné, ≤256 Kio, sans média, et relie hashes, flux/time_base, durée transcript, entrées ordonnées, bornes PTS exactes, hash/dimensions preview et ancrage/offset/placement résolus. Une erreur ne publie aucun rapport partiel. | PASS | Le schéma de rapport a des clés exactes et caps structurels; le handler construit puis borne entièrement le JSON avant le retour, sans écriture sur les entrées. Les relations inter-artifacts et l’arithmétique sont explicitement attribuées au handler. |
| Les caps sont cohérentes : MP4 ≤128 Mio; catalogue J149 ≤256 Kio; transcript ≤1 Mio; plan ≤256 Kio; rapport ≤256 Kio; entrées totales ≤135790592 octets; 1–32 lignes; durée transcript ≤359999999 ms; offset ±86400000 ms; deadline globale 600 s; staging média = 0. | PASS | Constantes du handler, `adapter.json`, schémas et docs correspondent. Le MP4 n’est pas copié; les autres buffers restent dans leurs caps. La deadline est contrôlée de façon coopérative entre lectures et ne préempte pas une lecture bloquée; le coût/délai ne sont pas mesurés. |
| Aucun modèle, génération de synchronisation, inférence de lip-sync/phonèmes/BPM/intention, choix de scène implicite, rendu, coupe, audio ou contact Vast n’est présent dans cette étape. | PASS | Le code local ne lance aucun processus et ne retourne qu’un rapport. Manifest, README et guides décrivent une association/position manuelles et les limites correspondantes. |

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| Plan valide avec 1 à 32 scènes, candidates uniques en ordre non linéaire et positions croissantes alignées sur des ancres segment/mot | Un rapport hash-bound, en ordre de montage, avec PTS/time_base source intacts et sans média. | `DEFERRED_USER` |
| Hash source/catalogue/transcript/plan périmé, JSON malformé ou à clés dupliquées/inconnues, version ou port invalide | Échec fermé, sans rapport partiel et sans modification des sources. | `DEFERRED_USER` |
| Ancre de segment/mot absente, mot hors segment, texte/temps/types invalides, booléens, floats, ordre ou cumul transcript invalides | Rejet avant toute sortie. | `DEFERRED_USER` |
| Candidate absente/dupliquée, position non croissante, offset ou position incohérents | Rejet fermé; aucun tri ou choix implicite n’est appliqué. | `DEFERRED_USER` |
| Intervalles espacés exactement d’une frontière, séparés par un gap, puis cas d’overlap ou fin rationnelle hors durée transcript | Contiguïté/gap acceptés; overlap et dépassement rejetés sans arrondi en ms. | `DEFERRED_USER` |
| Entrées aux caps, dépassement d’une taille/durée, lecture qui revient après l’échéance coopérative, lecteur interrompu | L’échéance est contrôlée entre lectures et un dépassement détecté échoue sans artefact partiel; une lecture bloquée n’est pas préemptée par une garantie système. Aucune écriture source/staging vidéo. | `DEFERRED_USER` |

## Limites de validation

- Revue statique uniquement : `git diff --check`, parsing JSON et analyse de syntaxe AST sans import du projet.
- Aucun test, build, import/runtime OWOW, fichier média, FFmpeg/ffprobe, API/réseau, GPU, modèle/téléchargement, Vast.ai ou SSH n’a été utilisé.
- La deadline de 600 s est vérifiée entre lectures synchrones, mais n’est pas un timeout système préemptif.
- L’égalité d’octets est vérifiée par hash, mais aucune signature ne prouve l’authenticité des rapports J149 ou la provenance musicale du transcript. Aucune qualité de montage, pertinence artistique ou synchronisation réelle n’est évaluée; tout reste **`DEFERRED_USER`**.
