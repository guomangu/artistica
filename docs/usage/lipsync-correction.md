# Plan de correction labiale segmenté (Jalon 155)

Le plugin facultatif `examples/plugins/lipsync_correction_reference/`
déclare `video.synthesize.segmented-lipsync-correction` et la capability du
même identifiant. Le contrat versionné est neutre vis-à-vis du fournisseur;
il prépare la provenance et la portée d'une correction segmentée, sans rendre
de média. Toute sortie future est une vidéo silencieuse de revue, non un clip
audio/vidéo final ni un master. Le manifeste
[adapter.json](../../examples/plugins/lipsync_correction_reference/adapter.json) indique
`implementation_available: false` : il n'existe aucun entrypoint, moteur,
fournisseur ou modèle utilisable ou activé. Aucun fournisseur, modèle,
paramètre ou segment n'est choisi par défaut; OWOW ne télécharge ni n'installe
de poids ou de dépendance. Ce contrat ne promet pas qu'une correction puisse
être exécutée.

## Plan explicite et provenance

Les formats source sont `owow-segmented-lipsync-correction-plan-v1` et
`owow-segmented-lipsync-correction-report-v1`. Leurs schémas fermés
plugin-owned sont [plan.schema.json](../../examples/plugins/lipsync_correction_reference/plan.schema.json)
et [report.schema.json](../../examples/plugins/lipsync_correction_reference/report.schema.json).
Le plan lie par SHA-256 les octets exacts de la vidéo MP4 et de la piste audio
choisie (WAV ou AAC), et déclare explicitement leurs index de flux globaux
0–7 ainsi que leurs durées, chacune au plus 300 000 ms. Le champ obligatoire
`declared_use` vaut explicitement `commercial` ou `noncommercial` dans le plan
et le rapport, sans défaut.
`declared_use_description` est obligatoire dans le plan et le rapport (1–512
caractères, avec un plafond de 512 octets UTF-8).
En reprise, le triplet `prior_plan`, `prior_video` et `prior_report` est fourni
ensemble ou absent ensemble. Le plan lie l'ancien plan avec
`prior_plan_sha256`; le rapport courant consigne aussi le hash exact de ce plan
antérieur.

La piste `selected_audio_track` et `audio_offset_ms` servent uniquement à
borner et mapper les fenêtres audio utilisées par la correction visuelle des
lèvres. Ils ne placent ni ne muxent une piste audio dans la vidéo de sortie.
Le rapport exige `output_audio_policy: "video_only_no_audio"`; le MP4 dérivé
est vidéo seule.

Le plan comporte 1–128 cibles de face (`face_track` et
`reference_box_ppm:{x_ppm,y_ppm,width_ppm,height_ppm}`) et quatre réglages
globaux obligatoires, chacun entier dans [0, 1 000 000] ppm :
`correction_strength_ppm`, `identity_preservation_ppm`,
`expression_preservation_ppm` et `temporal_smoothing_ppm`. Il contient
1–4096 segments explicites (`segment_id`, `start_ms`, `end_ms`, `target_id`),
une liste `selected_segment_ids` explicite de 1–4096 IDs et 0–4097 intervalles
`gaps` sans correction. Aucun segment n'est sélectionné par défaut.
Le plan impose un seul axe vidéo et un `audio_offset_ms` signé obligatoire,
sans valeur par défaut. Pour chaque plage vidéo semi-ouverte
`[start_ms, end_ms)`, sa plage audio correspondante est calculée par addition
entière exacte : `[start_ms + audio_offset_ms, end_ms + audio_offset_ms)`.
Cette plage doit rester dans la durée de la piste audio; aucune durée égale
entre les fichiers n'est exigée et aucune synchronisation automatique n'est
inférée. Les segments sont les intervalles candidats, ordonnés et non
chevauchants. Leur union avec `gaps` doit former une partition complète de
l'axe vidéo : chaque intervalle vide entre segments candidats, ainsi que tout
espace en tête ou en fin, est représenté par un gap explicite. Les gaps sont
des plages pass-through sans correction; ils ne sont jamais interpolés. Cette
couverture structurelle n'impose pas de traiter tous les candidats :
`selected_segment_ids` désigne explicitement les segments à recalculer et peut
être un sous-ensemble strict. Le rapport classe les candidats en
`processed_segment_ids` (identiques à la sélection), `reused_segment_ids`
(non sélectionnés réutilisés uniquement depuis le triplet antérieur lié par
hash) et `preserved_segment_ids` (les autres candidats
non sélectionnés, copiés inchangés depuis la vidéo source de travail). Ces
trois ensembles doivent être deux à deux disjoints et leur union doit égaler
l'ensemble de tous les `segment_id` du plan; c'est un invariant requis du
futur handler. Les gaps pass-through sont distincts et ne sont jamais
interpolés. Les segments et gaps déclarés ne peuvent pas se chevaucher.
Un candidat n'est réutilisable que si le plan antérieur a le même `segment_id`,
les mêmes bornes, cible/boîte et réglages; le rapport antérieur doit relier le
plan et la vidéo antérieurs ainsi que les mêmes hashes source, flux, durées et
`audio_offset_ms`. Il doit aussi classer l'ID comme `processed_segment_ids` ou
`reused_segment_ids`. Le contexte `declared_use` et sa description doivent
correspondre, ou la revue courante doit réapprouver explicitement le contexte
antérieur. Toute autre incompatibilité laisse l'ID `preserved_segment_ids`,
inchangé depuis la vidéo de travail. Le gate de licence est réévalué à chaque
run et consigné dans `license_review`, un objet
fermé obligatoire du rapport : `manual_approval: true`, `approved_by`,
`reviewed_at_utc` (UTC avec suffixe `Z`), `rationale`, `approval_reference` et
`prior_context_action` (`not_applicable`, `matched_prior` ou
`reapproved_prior_context`). Sans reprise, l'action est `not_applicable`; un
contexte antérieur identique est marqué `matched_prior`; tout contexte changé
exige une réapprobation explicite et `reapproved_prior_context`. Une licence
inconnue ou incompatible, ou un usage non commercial sans autorisation
explicite, bloque l'approbation. Cette revue est une décision humaine
déclarée, pas une preuve juridique.
Les bornes, unicités, références de cibles et cohérences entre sources sont
des contraintes inter-champs; sans moteur, leur validation comportementale
n'a pas été démontrée.

Les empreintes identifient les octets retenus, mais ne prouvent ni leur
authenticité, ni leur origine, ni l'accord du titulaire des droits. Le rapport
lie les hashes vidéo, audio, plan, rapport antérieur, plan antérieur et
nouvelle sortie, ainsi que l'usage déclaré et la revue de licence de ce run.
Il enregistre `processed_segment_ids`, `reused_segment_ids` et
`preserved_segment_ids` séparément. Une reprise n'est valide qu'avec les
trois artefacts antérieurs ensemble et leur provenance concordante; les
segments sélectionnés sont recalculés depuis la vidéo de travail, ceux
réutilisés proviennent du triplet antérieur hash-bound, et les autres restent
inchangés depuis la vidéo de travail. Le gate licence s'applique à chaque run.

Les sources vidéo/audio restent immuables. Toute correction ultérieure crée
des artefacts dérivés distincts, qui gardent leur propre provenance et ne
remplacent pas silencieusement les originaux. Une modification de l'entrée ou
du plan invalide le résultat dérivé correspondant; il faut générer une
nouvelle sortie pour la portée de segments choisie.

## Ports et plafonds déclarés

| Port | Cardinalité | Format / limite |
| --- | ---: | --- |
| `source_video` | 1 | MP4, ≤256 MiB |
| `selected_audio_track` | 1 | WAV ou AAC, ≤128 MiB |
| `plan` | 1 | JSON, ≤1 MiB |
| `prior_plan` | 0–1 | JSON, ≤1 MiB; fourni avec la vidéo et le rapport antérieurs ou absent avec eux |
| `prior_video` | 0–1 | MP4, ≤256 MiB; fourni avec le plan et le rapport antérieurs ou absent avec eux |
| `prior_report` | 0–1 | JSON, ≤4 MiB; fourni avec le plan et la vidéo antérieurs ou absent avec eux |
| `video` | 1 | nouveau MP4 vidéo seule, ≤256 MiB |
| `report` | 1 | provenance JSON, ≤4 MiB |

Le total d'entrées est ≤646 MiB (677 380 096 octets) avec le triplet de reprise
et ≤385 MiB (403 701 760 octets) sans lui. Les sorties sont ≤260 MiB
(272 629 760 octets), le staging média ≤896 MiB et les buffers JSON ≤10 MiB.
La durée est ≤300 s et le plan contient ≤4096 segments. Ce sont des plafonds
contractuels, pas une estimation de mémoire d'un moteur ni une promesse de
temps d'exécution ou de débit. Comme aucun moteur n'est disponible, le
fournisseur ne peut pas encore attester la manière dont ces limites seraient
appliquées aux ressources de calcul. Le muxage final d'une piste audio est une
étape séparée, hors J155; ce jalon ne livre pas un clip audiovisuel final.

## Trois évaluations différentes

Le rapport réserve des champs séparés à la provenance provider/engine/model,
aux composants et licences, paramètres, pertes et scores automatiques en ppm,
ainsi qu'à `visual_review` et `singing_quality_review`. Un score de
synchronisation décrit uniquement la mesure que le moteur déclare et la
portée réellement évaluée. Il ne prouve pas qu'une personne a vérifié la vidéo,
ni que les mouvements de bouche sont naturels ou convaincants. La revue
visuelle humaine doit rester séparée et rattachée à la sortie exacte examinée.
La qualité de chant, de voix, de mixage ou de musique est encore un autre
jugement; aucun score labial n'en tient lieu. Le manifeste indisponible ne
produit actuellement ni score ni revue.

Le contrat ne garantit pas la synchronisation pour le rap français, le chant,
les paroles rapides, les accents, les prises de vue ou les personnes hors du
profil pris en charge par un éventuel moteur. Il ne détecte pas les phonèmes,
le sens des paroles ou l'intention artistique et ne promet pas que les
corrections soient perceptuellement bonnes. Toute implémentation future doit
déclarer explicitement son moteur, sa version, sa licence et les limites
mesurées; une licence du code ne confère pas automatiquement les droits sur
les poids, dépendances, identités ou contenus. Une licence inconnue,
incompatible avec l'usage prévu ou limitée au non commercial bloque le
traitement jusqu'à ce que l'usage soit clarifié et autorisé; aucune licence
n'est acceptée par défaut.

## Références de contrat

Le contrat exige le refus des overlaps, d'une partition incomplète et des
plages audio calculées par offset qui sortent de la piste; il ne corrige pas
ces écarts et n'infère pas un offset automatiquement. Les schémas et le
manifeste définissent les propriétés normatives; cette page explique leur
portée produit sans les remplacer.
L'implémentation demeure indisponible et les validations comportementales
restent **`DEFERRED_USER`**. Aucun moteur n'est exécuté dans le cadre de J155.
