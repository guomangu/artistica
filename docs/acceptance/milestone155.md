# Jalon 155 — contrat de correction labiale segmentée

## Portée et état de validation

Cette grille couvre uniquement le contrat versionné et neutre vis-à-vis du
fournisseur pour décrire une correction segmentée et sa provenance. Elle ne
valide pas un moteur de synchronisation et n'autorise aucun rendu.

La revue couvre le contrat DB `9c2a2d4` et les guides frontend `334be86`. La revue est statique uniquement; les obligations entre artefacts ne sont pas exécutées.
Les champs dont les relations traversent plusieurs artefacts restent des
obligations de validation sémantique; une instance qui passe le JSON Schema ne
prouve pas que ces relations sont vraies. Toute validation comportementale,
qualité de synchronisation et revue visuelle restent **`DEFERRED_USER`**.

## Grille d’acceptation statique

| Critère | État | Revue statique attendue |
| --- | --- | --- |
| Identité et versions du contrat | PASS DB/docs | Le plugin `owow.media.lipsync-correction-reference` déclare l'opération facultative `video.synthesize.segmented-lipsync-correction` et la capability du même identifiant (`synthesize`). Les formats distincts sont `owow-segmented-lipsync-correction-plan-v1` et `owow-segmented-lipsync-correction-report-v1`, chacun en `schema_version: 1.0.0`, Draft 2020-12. Ports : source vidéo 1, audio choisi 1, plan courant 1, trio prior vidéo/rapport/plan optionnel, nouvelle vidéo 1 et rapport 1. Les schémas ont des clés fermées à la racine et dans les sous-objets JSON Schema. Les IDs/formats/version/références concordent statiquement; les guides frontend `334be86` décrivent le contrat courant. |
| Conformité du contrat au schéma central | PASS statique | `reversibility` et `execution` sont présents avec des champs/enum permis; `requirements` contient des notes valides. `extensions.owow.adapter` garde `input_mode: stream`; les caps spécifiques sont dans `extensions.owow.segmented_lipsync_correction.resource_limits`, sans ajouter de champs au contrat central. Aucun changement du schéma central. |
| Cardinalités des entrées facultatives | PASS forme / relation déclarée | Les ports `prior_video`, `prior_report` et `prior_plan` ont `optional: true`, maximum 1, `min_artifacts: 1`. Les trois hashs antérieurs sont tous nuls ou tous des SHA-256 (`oneOf`); les artefacts correspondants sont absents ensemble ou présents ensemble. |
| Caps et refus des structures excessives | PASS DB/docs | Vidéo de travail/prior ≤256 MiB chacune, audio ≤128 MiB, plan courant/prior ≤1 MiB chacun, rapport prior/produit ≤4 MiB chacun, sortie vidéo ≤256 MiB. Entrées agrégées ≤646 MiB (677 380 096 octets) avec reprise ou ≤385 MiB (403 701 760 octets) sans reprise; sorties ≤260 MiB (272 629 760 octets); staging média ≤896 MiB (939 524 096 octets); buffers JSON ≤10 MiB (10 485 760 octets). Durées vidéo/audio/prior ≤300 000 ms; 1–4096 segments, 0–4097 gaps, 1–128 cibles, 1–4096 IDs sélectionnés. Les limites locales `maxItems`/`minItems` sont structurelles, et les cumuls octets restent des obligations sémantiques futures. Aucun budget RAM/CPU ou délai réel n'est déclaré sans moteur. Le manifeste conserve les limites dans l'extension plugin `resource_limits`; les guides `334be86` concordent sur les caps. |
| Provenance hash-bound des entrées | PASS statique DB | Le plan lie les SHA-256 exacts de `working_video` et `selected_audio_track`, et de `prior_plan`, `prior_video`, `prior_report` tous absents ensemble ou liés ensemble. Le rapport lie plan/source vidéo/audio, plan/vidéo/rapport antérieurs et nouvelle sortie vidéo. Le rapport lui-même reste hashable comme artefact distinct, sans auto-hash récursif. SHA-256 identifie les octets retenus mais ne prouve ni authenticité, ni origine, ni droits. Les sources sont immuables et la sortie est un nouveau fichier. |
| Sélection et bornes temporelles | PASS forme / obligation runtime différée | Le plan impose une sélection `selected_segment_ids` explicite (1–4096); aucune sélection par défaut. Les segments utilisent `start_ms`/`end_ms` entiers dans [0, 300 000], avec `start_ms < end_ms`, ordre strict/non-chevauchement et cible face `target_id` explicite. L’offset plan `audio_offset_ms` est obligatoire, signé et borné à ±300 000 ms. La plage audio est `[start_ms + audio_offset_ms, end_ms + audio_offset_ms)` calculée en entiers et doit être dans la durée réelle du flux audio; aucune durée globale égale n'est requise ni aucun auto-sync. Les boîtes normalisées ont `x_ppm/y_ppm` dans [0,1 000 000], `width_ppm/height_ppm` dans [1,1 000 000]; sommes x+width/y+height≤1 000 000 et cohérence de cible sont des contrôles inter-champs. Quatre réglages sont obligatoires, entiers ppm [0,1 000 000] : `correction_strength_ppm`, `identity_preservation_ppm`, `expression_preservation_ppm`, `temporal_smoothing_ppm`. Aucun flottant, booléen numérique ou défaut implicite ne doit remplacer ces valeurs. |
| Portée segmentée et reprise | PASS forme / obligation runtime différée | `processed_segment_ids = selected_segment_ids`; `reused_segment_ids` et `preserved_segment_ids` sont disjoints de l'ensemble traité et leur union égale tous les IDs du plan. Le prior MP4/rapport/plan est hash-bound; le rapport prior lie son plan et sa sortie, et sa source/flux/durée/offset/use/description doit correspondre à l'ancien plan. Une reprise ne réutilise un ID que si plan ancien/courant s'accordent exactement sur ID, plage, cible/boîte et réglages; les autres candidats restent `preserved` depuis la source de travail. Un contexte d'usage différent ne permet la réutilisation qu'après `reapproved_prior_context` couvrant les artefacts repris. Les gaps sont pass-through. Ces relations sont contractuelles mais non exécutées. |
| Paramètres et résultats par segment | PASS statique | Le rapport fermé sépare réglages appliqués (`applied_settings`), paramètres effectifs non secrets par segment (`applied_parameters`, ≤512), pertes (`losses`, ≤128), scores automatiques (`automatic_scores`, ≤8192), mapping audio/segments et taille/durée/hash de la vidéo de sortie. Le contrat interdit les valeurs provider-specific par défaut dans le plan. Les tableaux bornés sont explicites; les relations avec les IDs demeurent sémantiques. |
| Sortie vidéo et politique audio | PASS DB/docs | Le rapport exige `output_audio_policy: "video_only_no_audio"`; la vidéo est silencieuse. WAV/AAC est une référence pour les fenêtres d'inférence, et `audio_offset_ms` ne place/muxe pas de piste finale. README et guide `334be86` disent aussi qu'il n'y a pas de master A/V, de muxage ni de transcodage implicite. La validation effective des streams reste `DEFERRED_USER`. |
| Provenance moteur, composants et droits | PASS DB/docs pour le contrat | Plan et rapport exigent `declared_use` (`commercial`/`noncommercial`) et `declared_use_description` (1–512 caractères; futur handler borne aussi à 512 octets UTF-8). Le rapport réserve des provenances `provider`, `engine`, `model` et ≤64 composants : identifiant, version, licence, `source_ref`, hash de code/poids; les hash nuls indiquent absent/non applicable, pas vérifié. La politique bloque les licences manquantes/inconnues, incompatibles avec le contexte et toute utilisation interdite; aucune chaîne seule n'accorde des droits. Le rapport de réussite exige aussi l'objet fermé `license_review` : `manual_approval: true`, `approved_by`, `reviewed_at_utc` finissant par `Z`, `rationale`, `approval_reference` et `prior_context_action` parmi `not_applicable`, `matched_prior`, `reapproved_prior_context`. Revue manuelle revalidée par run; changement du contexte exige une approbation explicite couvrant les artefacts réutilisés. Les guides `334be86` décrivent ces champs et la politique. |
| Scores et jugement humain distincts | PASS statique | `automatic_scores` (score ppm, méthode/version et segment) est séparé de `visual_review` et `singing_quality_review`; ces deux revues humaines sont des objets distincts avec statut/notes/date, attachés au rapport de sortie exact. Aucune mesure n'est assimilée à la qualité de chant/voix/mixage ou à une validation visuelle. Aucune garantie de synchronisation labiale n'est annoncée. |
| Implémentation désactivée | PASS statique | `implementation_available: false` et `contract_only_unavailable` sont explicites; le manifeste ne déclare ni entrypoint, handler, package, exécutable ou dependency. Aucun provider/engine/modèle n'est sélectionné, activé, installé ou téléchargé et aucun appel distant n'est effectué. Il n'existe pas de rendu ou score J155 exécutable dans ce jalon. |
| Benchmarks, licence et limites | PASS statique documentaire | BENCHMARKS consulté au 2026-12-14 présente VocaLiST, MuseTalk, LatentSync et Wav2Lip uniquement comme repères conceptuels; aucun code, modèle, poids, actif ou dépendance n'est repris. Les caveats distinguent CC BY-NC/tiers mixtes, code MuseTalk MIT des poids/dépendances, code LatentSync Apache-2.0 des poids OpenRAIL++ à clarifier, et restriction non commerciale Wav2Lip. VocaLiST inclut le chant dans son domaine publié, mais cela ne valide pas le rap français; niveau de détail, identité et jitter restent des limites observées. Les issues LatentSync sont datées et ne prétendent pas qu'aucune réponse postérieure n'existe. |
| Exemples et limites produit cohérents | PASS documentaire statique | README et guide `334be86` couvrent `prior_plan` et son hash avec les deux autres hashes, `declared_use_description`, les champs de `license_review`, les caps, la compatibilité précise de reprise, la partition `processed`/`reused`/`preserved` et la vidéo silencieuse. La documentation ne rend pas le contrat exécutable ni ne valide une licence réelle. |

## Garanties structurelles et obligations sémantiques

À distinguer explicitement lors de la revue finale :

- **Structurelles** : types exacts, énumérations `declared_use`, formats de hash, champs obligatoires/facultatifs, clés fermées, bornes locales `minimum` / `maximum`, `minItems` / `maxItems`, `declared_use_description` (1–512 caractères) et objet `license_review` requis avec `manual_approval`, `approved_by`, horodatage UTC finissant par Z, rationale, référence d’approbation et action sur le contexte prior.
- **Sémantiques inter-champs** : hash des octets réellement fournis égal au hash déclaré; références vidéo/audio/plan/prior cohérentes; longueur UTF-8 réelle de `declared_use_description` ≤512 octets; segments dans la durée et non chevauchants; sélection/résultat correspondant à la portée; reprise liée au triplet antérieur et compatibilité exacte des IDs/plages/cibles/boîtes/réglages; contextes de licence égaux ou réapprobation explicite; hash/source inchangés; revue de licence applicable et validée humainement; rapport d’évaluation lié à l’artefact exact.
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
| Modèle/fournisseur manquant, non activé, provenance/licence inconnue ou usage incompatible/interdit | Aucun téléchargement/activation implicite; aucun rapport de réussite sans `license_review` manuelle complète pour l’usage déclaré. | `DEFERRED_USER` |
| Reprise avec `declared_use` ou description différente du prior | Pas de reuse sans `prior_context_action: reapproved_prior_context` et approbation couvrant explicitement les artefacts repris; sinon IDs préservés depuis la source de travail. | `DEFERRED_USER` |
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
