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
| Identité et versions du contrat | PASS statique | Le plugin `owow.media.lipsync-correction-reference` déclare l'opération facultative `video.synthesize.segmented-lipsync-correction` et la capability du même identifiant (`synthesize`). Les formats versionnés distincts sont `owow-segmented-lipsync-correction-plan-v1` et `owow-segmented-lipsync-correction-report-v1`, chacun en `schema_version: 1.0.0`, Draft 2020-12. Ports : source vidéo 1, audio choisi 1, plan 1, paire prior vidéo/rapport optionnelle, vidéo dérivée 1 et rapport 1. Les deux schémas ont des clés fermées au niveau racine et dans les sous-objets JSON Schema. Les identifiants, formats, versions, ports et refs de schémas concordent statiquement entre manifeste et guide. |
| Caps et refus des structures excessives | PASS statique | Les caps du manifeste et du guide concordent : vidéo de travail/prior ≤256 MiB chacune, audio choisi ≤128 MiB, plan ≤1 MiB, rapport prior ≤4 MiB, nouvelle vidéo ≤256 MiB et rapport produit ≤4 MiB. Entrées agrégées ≤645 MiB avec reprise (676 331 520 octets) ou ≤385 MiB sans reprise; sorties ≤260 MiB (272 629 760 octets); staging média ≤896 MiB (939 524 096 octets) et buffers JSON ≤9 MiB (9 437 184 octets). Durées déclarées vidéo, audio et prior ≤300 000 ms; 1–4096 segments, 0–4097 gaps, 1–128 cibles et 1–4096 IDs sélectionnés. Les limites locales `maxItems`/`minItems` sont dans les schémas; les caps agrégées sont des obligations sémantiques futures. Aucun budget RAM/CPU ou délai réel n'est déclaré sans moteur. |
| Provenance hash-bound des entrées | PASS statique | Le plan lie les SHA-256 exacts de `working_video` et `selected_audio_track`; il lie facultativement `prior_video` et `prior_report` par deux champs nuls ou deux hashes (paire à valider sémantiquement). Le rapport porte les hashes exacts du plan, des sources, des deux artefacts antérieurs et de la sortie vidéo. Le rapport lui-même demeure hashable comme artefact distinct, sans auto-hash récursif. SHA-256 identifie les octets retenus mais ne prouve ni authenticité, ni origine, ni droits. Les sources restent immuables et la sortie est un nouveau fichier. |
| Sélection et bornes temporelles | PASS forme / obligation runtime différée | Le plan impose une sélection `selected_segment_ids` explicite (1–4096); aucune sélection par défaut. Les segments utilisent `start_ms`/`end_ms` entiers dans [0, 300 000], avec `start_ms < end_ms`, ordre strict/non-chevauchement et cible face `target_id` explicite. L’offset plan `audio_offset_ms` est obligatoire, signé et borné à ±300 000 ms. La plage audio est `[start_ms + audio_offset_ms, end_ms + audio_offset_ms)` calculée en entiers et doit être dans la durée réelle du flux audio; aucune durée globale égale n'est requise ni aucun auto-sync. Les boîtes normalisées ont `x_ppm/y_ppm` dans [0,1 000 000], `width_ppm/height_ppm` dans [1,1 000 000]; sommes x+width/y+height≤1 000 000 et cohérence de cible sont des contrôles inter-champs. Quatre réglages sont obligatoires, entiers ppm [0,1 000 000] : `correction_strength_ppm`, `identity_preservation_ppm`, `expression_preservation_ppm`, `temporal_smoothing_ppm`. Aucun flottant, booléen numérique ou défaut implicite ne doit remplacer ces valeurs. |
| Portée segmentée et reprise | PASS forme / obligation runtime différée | Le rapport distingue `processed_segment_ids`, `reused_segment_ids` et `preserved_segment_ids`. Le contrat demande `processed = selected`, trois ensembles disjoints dont l'union correspond exactement à tous les IDs de segments du plan. Si un prior est fourni, ancien MP4 et rapport sont obligatoirement appariés et hash-liés; seuls les segments non sélectionnés attestés traités par le rapport antérieur et repris des octets du prior vidéo peuvent être `reused`; le reste est `preserved` depuis la source de travail. Les gaps temporels explicites sont pass-through, jamais interpolés. Toute modification d'entrée/plan ou rapport antérieur périmé doit invalider la reprise. La sortie et le rapport sont nouveaux; aucune source ni segment hors portée n'est écrasé. |
| Paramètres et résultats par segment | PASS statique | Le rapport fermé sépare réglages appliqués (`applied_settings`), paramètres effectifs non secrets par segment (`applied_parameters`, ≤512), pertes (`losses`, ≤128), scores automatiques (`automatic_scores`, ≤8192), mapping audio/segments et taille/durée/hash de la vidéo de sortie. Le contrat interdit les valeurs provider-specific par défaut dans le plan. Les tableaux bornés sont explicites; les relations avec les IDs demeurent sémantiques. |
| Provenance moteur, composants et droits | PASS politique déclarée / vérification d'une utilisation future différée | Le rapport réserve des provenances `provider`, `engine`, `model` et ≤64 composants : identifiant, version, licence, `source_ref`, hash de code et hash de poids explicites (les valeurs nulles signalent indisponible/non applicable, pas vérifié). La politique du manifeste bloque licence manquante/inconnue, termes non commerciaux incompatibles ou usage interdit. La simple chaîne `license` ni `license_gate: approved` n'accordent des droits; l'approbation doit être substantivée avant activation. La portée légale d'un usage réel reste à vérifier par l'utilisateur. |
| Scores et jugement humain distincts | PASS statique | `automatic_scores` (score ppm, méthode/version et segment) est séparé de `visual_review` et `singing_quality_review`; ces deux revues humaines sont des objets distincts avec statut/notes/date, attachés au rapport de sortie exact. Aucune mesure n'est assimilée à la qualité de chant/voix/mixage ou à une validation visuelle. Aucune garantie de synchronisation labiale n'est annoncée. |
| Implémentation désactivée | PASS statique | `implementation_available: false` et `contract_only_unavailable` sont explicites; le manifeste ne déclare ni entrypoint, handler, package, exécutable ou dependency. Aucun provider/engine/modèle n'est sélectionné, activé, installé ou téléchargé et aucun appel distant n'est effectué. Il n'existe pas de rendu ou score J155 exécutable dans ce jalon. |
| Benchmarks, licence et limites | PASS statique documentaire | BENCHMARKS consulté au 2026-12-14 présente VocaLiST, MuseTalk, LatentSync et Wav2Lip uniquement comme repères conceptuels; aucun code, modèle, poids, actif ou dépendance n'est repris. Les caveats distinguent CC BY-NC/tiers mixtes, code MuseTalk MIT des poids/dépendances, code LatentSync Apache-2.0 des poids OpenRAIL++ à clarifier, et restriction non commerciale Wav2Lip. VocaLiST inclut le chant dans son domaine publié, mais cela ne valide pas le rap français; niveau de détail, identité et jitter restent des limites observées. Les issues LatentSync sont datées et ne prétendent pas qu'aucune réponse postérieure n'existe. |
| Exemples et limites produit cohérents | Revue docs à compléter | README et guide décrivent le contrat comme plan/provenance sans moteur. Le guide détaille le format, l'offset, la sélection, la partition segments/gaps et les caps. Le guide n'a pas encore été confirmé sur les nouveaux champs de sortie `preserved_segment_ids` et la partition exacte `processed/reused/preserved`; exiger leur ajout ou constater l'alignement avant clôture. |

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
