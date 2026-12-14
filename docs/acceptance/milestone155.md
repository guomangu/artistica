# Jalon 155 — contrat de correction labiale segmentée

## Portée et état de validation

Cette grille couvre uniquement le contrat versionné et neutre vis-à-vis du
fournisseur pour décrire une correction segmentée et sa provenance. Elle ne
valide pas un moteur de synchronisation et n'autorise aucun rendu.

La revue porte sur la correspondance du manifeste, des schémas et des guides.
Les champs dont les relations traversent plusieurs artefacts restent des
obligations de validation sémantique; une instance qui passe le JSON Schema ne
prouve pas que ces relations sont vraies. Toute validation comportementale,
qualité de synchronisation et revue visuelle restent **`DEFERRED_USER`**.

## Grille d’acceptation statique

| Critère | État | Revue statique attendue |
| --- | --- | --- |
| Identité et versions du contrat | PASS coeur / prior-plan à vérifier | Le plugin `owow.media.lipsync-correction-reference` déclare l'opération facultative `video.synthesize.segmented-lipsync-correction` et la capability du même identifiant (`synthesize`). Les formats versionnés distincts sont `owow-segmented-lipsync-correction-plan-v1` et `owow-segmented-lipsync-correction-report-v1`, chacun en `schema_version: 1.0.0`, Draft 2020-12. Le snapshot courant a source vidéo 1, audio choisi 1, plan 1, prior vidéo/rapport optionnels, vidéo dérivée 1 et rapport 1; le port `prior_plan` annoncé n'y est pas encore. Les deux schémas ont des clés fermées au niveau racine et dans les sous-objets JSON Schema. Les IDs/formats/version/schema concordent. |
| Conformité du contrat au schéma central | BLOCKER | Le contrat intégré doit respecter `transform-contract.schema.json` : `reversibility` et `execution` sont requis; `requirements` n'autorise pas `implementation_status`. Le manifeste d'opération interdit `max_output_bytes` à son niveau et ne permet `max_input_bytes` qu'avec `input_mode: bounded-buffer`; le couple actuel `stream` + cap d'entrée est invalide. Les deux caps peuvent être consignés dans `extensions.owow.adapter`. Corriger la représentation contractuelle sans modifier le schéma central. |
| Cardinalités des entrées facultatives | BLOCKER | `prior_video`/`prior_report` sont chacun optionnels, maximum 1, et doivent être fournis ensemble. Dans un port facultatif la clé `optional: true` porte l'absence; `min_artifacts: 0` viole le schéma central qui exige un minimum positif. Déclarer une cardinalité valide et laisser l'appariement du couple comme obligation sémantique ou conditionnel explicite. |
| Caps et refus des structures excessives | BLOCKER — DB follow-up en attente | Les valeurs prévues après ajout de l'ancien plan : vidéo de travail/prior ≤256 MiB chacune, audio ≤128 MiB, plan courant/prior ≤1 MiB chacun, rapport prior/produit ≤4 MiB chacun, nouvelle vidéo ≤256 MiB. Entrées agrégées ≤646 MiB (677 380 096 octets) avec reprise ou ≤385 MiB (403 701 760 octets) sans reprise; sorties ≤260 MiB (272 629 760 octets); staging média ≤896 MiB (939 524 096 octets); buffers JSON ≤10 MiB (10 485 760 octets). Durées vidéo/audio/prior ≤300 000 ms; 1–4096 segments, 0–4097 gaps, 1–128 cibles, 1–4096 IDs sélectionnés. Le snapshot `a1a8187` antérieur à l'ajout de `prior_plan` déclare encore 645 MiB/9 MiB; les caps ne sont pas encore concordants. Les limites locales `maxItems`/`minItems` sont structurelles, cumul et octets sont des obligations sémantiques futures. Aucun budget RAM/CPU ou délai réel n'est déclaré sans moteur. |
| Provenance hash-bound des entrées | BLOCKER — DB follow-up en attente | Le plan lie les SHA-256 exacts de `working_video` et `selected_audio_track`, ainsi que les hashes exacts `prior_video_sha256`, `prior_report_sha256` et `prior_plan_sha256` lorsqu'un prior est utilisé; les trois sont nuls ensemble sans reprise et liés à leurs artefacts fournis avec reprise. Le rapport lie plan courant, vidéo/audio, ancien plan/rapport/MP4 et nouvelle sortie. Le rapport lui-même demeure hashable comme artefact distinct, sans auto-hash récursif. SHA-256 identifie les octets retenus mais ne prouve ni authenticité, ni origine, ni droits. Les sources restent immuables et la sortie est un nouveau fichier. Ces exigences ne sont pas satisfaites par le snapshot DB `a1a8187`, qui ne prend pas l'ancien plan. |
| Sélection et bornes temporelles | PASS forme / obligation runtime différée | Le plan impose une sélection `selected_segment_ids` explicite (1–4096); aucune sélection par défaut. Les segments utilisent `start_ms`/`end_ms` entiers dans [0, 300 000], avec `start_ms < end_ms`, ordre strict/non-chevauchement et cible face `target_id` explicite. L’offset plan `audio_offset_ms` est obligatoire, signé et borné à ±300 000 ms. La plage audio est `[start_ms + audio_offset_ms, end_ms + audio_offset_ms)` calculée en entiers et doit être dans la durée réelle du flux audio; aucune durée globale égale n'est requise ni aucun auto-sync. Les boîtes normalisées ont `x_ppm/y_ppm` dans [0,1 000 000], `width_ppm/height_ppm` dans [1,1 000 000]; sommes x+width/y+height≤1 000 000 et cohérence de cible sont des contrôles inter-champs. Quatre réglages sont obligatoires, entiers ppm [0,1 000 000] : `correction_strength_ppm`, `identity_preservation_ppm`, `expression_preservation_ppm`, `temporal_smoothing_ppm`. Aucun flottant, booléen numérique ou défaut implicite ne doit remplacer ces valeurs. |
| Portée segmentée et reprise | BLOCKER — DB follow-up en attente | Le rapport distingue `processed_segment_ids`, `reused_segment_ids` et `preserved_segment_ids`. Le contrat exige `processed = selected`, trois ensembles disjoints dont l'union correspond exactement à tous les IDs de segments du plan. Les gaps temporels explicites sont pass-through, jamais interpolés. Le prior doit inclure MP4/rapport/plan liés par hashes; l'ancien plan permet de comparer exact les plages, cibles et réglages avant réutilisation. Le snapshot `a1a8187` ne fournit pas cet ancien plan et ne peut pas prouver l'équivalence; le DB annonce un port `prior_plan` et son hash pour corriger cela. La sortie et le rapport restent de nouveaux artefacts, sans écrasement des sources. |
| Paramètres et résultats par segment | PASS statique | Le rapport fermé sépare réglages appliqués (`applied_settings`), paramètres effectifs non secrets par segment (`applied_parameters`, ≤512), pertes (`losses`, ≤128), scores automatiques (`automatic_scores`, ≤8192), mapping audio/segments et taille/durée/hash de la vidéo de sortie. Le contrat interdit les valeurs provider-specific par défaut dans le plan. Les tableaux bornés sont explicites; les relations avec les IDs demeurent sémantiques. |
| Sortie vidéo et politique audio | BLOCKER — DB follow-up en attente; docs PASS | Le contrat doit déclarer que le MP4 produit est vidéo seule, sans flux audio. Le WAV/AAC choisi est une entrée pour l'inférence de correction labiale uniquement; `audio_offset_ms` mappe les intervalles utilisés pour l'inférence et ne place pas une piste musicale dans la sortie. Le rapport fermé porte `output_audio_policy: "video_only_no_audio"`. Le snapshot DB `a1a8187` ne contient pas ce champ. Le guide/README frontend `2ae2b49` exclut bien un master A/V, le muxage final et le transcodage audio implicite. |
| Provenance moteur, composants et droits | BLOCKER — DB follow-up en attente | Le rapport réserve des provenances `provider`, `engine`, `model` et ≤64 composants : identifiant, version, licence, `source_ref`, hash de code et hash de poids explicites (les valeurs nulles signalent indisponible/non applicable, pas vérifié). La politique future bloque licence manquante/inconnue, termes non commerciaux incompatibles ou usage interdit, et `license_gate: approved` seul n'accorde pas de droits. Le plan doit fournir `declared_use` explicite (commercial/noncommercial) pour contextualiser le gate; ce champ n'existe pas dans le snapshot `a1a8187`. |
| Scores et jugement humain distincts | PASS statique | `automatic_scores` (score ppm, méthode/version et segment) est séparé de `visual_review` et `singing_quality_review`; ces deux revues humaines sont des objets distincts avec statut/notes/date, attachés au rapport de sortie exact. Aucune mesure n'est assimilée à la qualité de chant/voix/mixage ou à une validation visuelle. Aucune garantie de synchronisation labiale n'est annoncée. |
| Implémentation désactivée | PASS statique | `implementation_available: false` et `contract_only_unavailable` sont explicites; le manifeste ne déclare ni entrypoint, handler, package, exécutable ou dependency. Aucun provider/engine/modèle n'est sélectionné, activé, installé ou téléchargé et aucun appel distant n'est effectué. Il n'existe pas de rendu ou score J155 exécutable dans ce jalon. |
| Benchmarks, licence et limites | PASS statique documentaire | BENCHMARKS consulté au 2026-12-14 présente VocaLiST, MuseTalk, LatentSync et Wav2Lip uniquement comme repères conceptuels; aucun code, modèle, poids, actif ou dépendance n'est repris. Les caveats distinguent CC BY-NC/tiers mixtes, code MuseTalk MIT des poids/dépendances, code LatentSync Apache-2.0 des poids OpenRAIL++ à clarifier, et restriction non commerciale Wav2Lip. VocaLiST inclut le chant dans son domaine publié, mais cela ne valide pas le rap français; niveau de détail, identité et jitter restent des limites observées. Les issues LatentSync sont datées et ne prétendent pas qu'aucune réponse postérieure n'existe. |
| Exemples et limites produit cohérents | BLOCKER — docs prior-plan à compléter | README et guide commit `2ae2b49` décrivent le contrat sans moteur, les champs `preserved_segment_ids`, l'égalité `processed=selected`, les trois ensembles disjoints couvrant exactement les IDs, les gaps pass-through, les caps, le silent MP4 (`output_audio_policy`), l'usage de l'audio uniquement pour les fenêtres, et le blocage des licences inconnues/NC incompatibles/interdites. Ils décrivent encore la reprise avec seulement le couple ancien MP4/rapport. Si le contrat ajoute `prior_plan`, les docs doivent inclure ce port/hash et la vérification des plages/cibles/settings avant de pouvoir réutiliser. |

## Garanties structurelles et obligations sémantiques

À distinguer explicitement lors de la revue finale :

- **Structurelles** : types exacts, énumérations, formats de hash, champs
  obligatoires/facultatifs, clés fermées, bornes locales `minimum` / `maximum`,
  `minItems` / `maxItems`, tailles/longueurs exprimables dans le schéma.
- **Sémantiques inter-champs** : hash des octets réellement fournis égale au
  hash déclaré; références vidéo/audio/plan/rapport cohérentes; segments dans
  la durée du média; plages sans chevauchement; identifiants uniques;
  sélection/résultat correspondant à la portée demandée; reprise liée à un
  rapport valide et non périmé; sources inchangées; sorties absentes tant que
  tout le lot n'est pas validé; rapport d'évaluation lié à l'artefact exact.
- **Hors de portée du contrat seul** : exécution correcte d'un moteur,
  disponibilité des composants, validité d'une licence pour un cas d'usage,
  authenticité d'une provenance externe, qualité perceptuelle, réussite du
  lip-sync, revue visuelle effective et qualité du chant/rap.

Une structure conforme au schéma n'établit pas à elle seule une garantie
sémantique ou comportementale.

## Scénarios comportementaux réservés

| Scénario | Résultat attendu | État |
| --- | --- | --- |
| Hash vidéo/audio, plan ou rapport périmé, ou octets modifiés après planification | Refus fermé; aucune source réécrite ni artefact dérivé partiel. | `DEFERRED_USER` |
| Segment absent, dupliqué, implicitement sélectionné, hors durée, invalide ou chevauchant | Refus avant traitement; les segments hors portée ne sont pas modifiés. | `DEFERRED_USER` |
| Reprise demandant un sous-ensemble valide du rapport précédent, puis une cible hors de ce sous-ensemble | Seul le sous-ensemble autorisé est repris; cible non couverte rejetée. | `DEFERRED_USER` |
| Modèle/fournisseur manquant, non activé, provenance/licence inconnue ou usage NC/interdit | Aucun téléchargement/activation implicite; refus si une exécution est tentée. | `DEFERRED_USER` |
| Score automatique favorable mais revue visuelle absente ou qualité chant/rap faible | Les trois évaluations restent distinctes; aucune conclusion favorable n'est inférée de l'une à l'autre. | `DEFERRED_USER` |
| Une correction d'un segment est publiée | Nouvelle sortie et rapport hash-bound; entrées sources et segments hors portée restent inchangés. | `DEFERRED_USER` |
| Sortie J155 et piste audio choisie | La sortie est sans flux audio; l'audio n'a servi qu'à l'inférence, l'offset ne place pas de piste finale et aucun transcodage audio n'est implicite. | `DEFERRED_USER` |

## Limites de validation

- Revue documentaire et statique uniquement : `git diff --check`, parsing JSON
  et revue des schémas/manifeste/docs si présents. Aucun test exécutable n'est
  ajouté ou lancé.
- Aucun build, import, exécution OWOW/plugin/CLI/runtime, lecture/analyse de
  média, FFmpeg/ffprobe réel, réseau/API/Vast.ai, SSH, GPU, modèle ou
  téléchargement n'est autorisé pour J155.
- L'implémentation moteur, la licence adaptée à un usage réel, les valeurs
  automatiques, la synchronisation, les pertes observées, la qualité visuelle
  humaine et la qualité musicale/vocale sont **`DEFERRED_USER`**.
